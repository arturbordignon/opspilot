"""Autopilot: the loop that makes OpsPilot run on its own.

Every tick it
1. pulls new mail from the mailbox folder (drop .eml or .json files in; a real deployment
   swaps this for IMAP, Gmail push or a helpdesk webhook),
2. works queued and retry-due messages with bounded concurrency,
3. starts any scheduled mission that is due.

On start it recovers work a crash left half-done, so nothing is silently dropped.
"""

from __future__ import annotations

import email
import email.utils
import json
import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from email import policy
from pathlib import Path

from opspilot.autonomy import missions, orchestrator
from opspilot.core import db, events, state
from opspilot.core.config import get_settings
from opspilot.core.llm import LLM, default_llm

log = logging.getLogger("opspilot.autopilot")


def read_mail_file(path: Path) -> dict:
    if path.suffix == ".json":
        data = json.loads(path.read_text())
        return {"sender": data["sender"], "subject": data.get("subject", ""), "body": data["body"]}
    msg = email.message_from_bytes(path.read_bytes(), policy=policy.default)
    body = msg.get_body(preferencelist=("plain",))
    return {
        "sender": email.utils.parseaddr(msg.get("From", ""))[1],
        "subject": msg.get("Subject", ""),
        "body": body.get_content() if body else "",
    }


def poll_mailbox(folder: Path) -> int:
    """Move each new mail file into the inbox queue. Returns how many were taken."""
    folder.mkdir(parents=True, exist_ok=True)
    done = folder / "processed"
    done.mkdir(exist_ok=True)
    taken = 0
    for path in sorted(folder.iterdir()):
        if path.suffix not in (".eml", ".json") or not path.is_file():
            continue
        try:
            mail = read_mail_file(path)
            orchestrator.submit(mail["sender"], mail["subject"], mail["body"], source="mailbox")
            taken += 1
        except Exception as exc:  # noqa: BLE001 - one bad file must not block the mailbox
            events.emit("mailbox", f"could not read {path.name}: {exc}", level="error")
        path.rename(done / path.name)
    return taken


def recover() -> int:
    """Requeue messages a previous process left mid-flight."""
    stuck = db.query("SELECT id FROM inbound WHERE status IN ('routing', 'working')")
    for row in stuck:
        db.execute("UPDATE inbound SET status = 'retry', next_attempt_at = 0 WHERE id = ?", (row["id"],))
    db.execute("UPDATE runs SET status = 'failed', error = 'interrupted by restart' WHERE status = 'running'")
    if stuck:
        events.emit("autopilot", f"recovered {len(stuck)} interrupted message(s)", level="warning")
    return len(stuck)


class Autopilot:
    def __init__(self, llm_factory: Callable[[], LLM] = default_llm, tick_s: float = 2.0):
        self.settings = get_settings()
        self.llm_factory = llm_factory
        self.tick_s = tick_s
        self.pool = ThreadPoolExecutor(max_workers=self.settings.concurrency + 1, thread_name_prefix="autopilot")
        self.inflight: set[str] = set()
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    # --- lifecycle -----------------------------------------------------------------
    def start(self) -> None:
        recover()
        self.thread = threading.Thread(target=self._loop, name="autopilot", daemon=True)
        self.thread.start()
        events.emit("autopilot", "online and watching the inbox", level="success")

    def stop(self, wait: bool = True) -> None:
        """Stop ticking, drop work not yet started, and by default let running work finish.

        Anything cut off by a hard exit is requeued by `recover()` on the next start.
        """
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)
        self.pool.shutdown(wait=wait, cancel_futures=True)

    def _loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - keep the loop alive no matter what
                log.exception("autopilot tick failed")
            self.stop_event.wait(self.tick_s)

    # --- one tick ------------------------------------------------------------------
    def tick(self) -> None:
        state.put("autopilot.heartbeat", time.time())
        if not state.autopilot_enabled():
            return
        poll_mailbox(self.settings.mailbox_dir)

        with self.lock:
            busy = sum(1 for key in self.inflight if key.startswith("inbound:"))
        free = self.settings.concurrency - busy
        if free > 0:
            ready = db.query(
                "SELECT id FROM inbound WHERE status = 'queued' OR (status = 'retry' AND next_attempt_at <= ?) "
                "ORDER BY id LIMIT ?",
                (time.time(), free + len(self.inflight)),
            )
            for row in ready:
                if free <= 0:
                    break
                if self._launch(f"inbound:{row['id']}", orchestrator.process, row["id"], self.llm_factory()):
                    free -= 1

        for name in missions.due():
            self._launch(f"mission:{name}", missions.run, name, self.llm_factory)

    def _launch(self, key: str, fn, *args) -> bool:
        with self.lock:
            if key in self.inflight:
                return False
            self.inflight.add(key)

        def work():
            try:
                fn(*args)
            except Exception as exc:  # noqa: BLE001
                log.exception("autopilot job %s failed", key)
                events.emit("autopilot", f"{key} crashed: {exc}", level="error")
            finally:
                with self.lock:
                    self.inflight.discard(key)

        self.pool.submit(work)
        return True

    def status(self) -> dict:
        beat = state.get("autopilot.heartbeat") or 0
        with self.lock:
            inflight = sorted(self.inflight)
        return {"enabled": state.autopilot_enabled(), "alive": time.time() - beat < 10,
                "inflight": inflight, "concurrency": self.settings.concurrency}
