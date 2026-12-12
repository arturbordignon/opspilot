"""Autopilot: the loop that makes OpsPilot run on its own.

Every tick, for every client workspace, it
1. checks the client's daily AI budget (and pauses itself when it is spent),
2. pulls new mail from the client's mailbox folder (drop .eml or .json files in; a real
   deployment swaps this for IMAP, Gmail push or a helpdesk webhook),
3. works queued and retry-due messages with bounded concurrency,
4. starts any scheduled mission that is due.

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
from opspilot.core import db, events, state, workspace
from opspilot.core.config import get_settings
from opspilot.core.llm import LLM, default_llm
from opspilot.demo import live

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


def spent_today() -> float:
    return db.query_one("SELECT COALESCE(SUM(cost_usd), 0) AS c FROM runs WHERE started_at >= date('now')")["c"]


def budget_guard() -> bool:
    """Pause the current client's autopilot once today's AI spend reaches its daily budget."""
    budget = workspace.profile().daily_budget_usd
    spent = spent_today()
    if budget <= 0 or spent < budget:
        return False
    if state.autopilot_enabled():
        state.set_autopilot(False)
        events.emit("budget", f"daily AI budget of ${budget:,.2f} reached (${spent:,.2f} spent); autopilot paused",
                    level="error")
    return True


class Autopilot:
    """One worker for every client workspace. Each job runs inside its client's context."""

    def __init__(self, llm_factory: Callable[[], LLM] = default_llm, tick_s: float = 2.0):
        self.settings = get_settings()
        self.llm_factory = llm_factory
        self.tick_s = tick_s
        self.pool = ThreadPoolExecutor(max_workers=self.settings.concurrency * 2 + 1, thread_name_prefix="autopilot")
        self.inflight: set[str] = set()
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    # --- lifecycle -----------------------------------------------------------------
    def start(self) -> None:
        for slug in workspace.list_slugs():
            with workspace.use(slug):
                recover()
                events.emit("autopilot", "online and watching the inbox", level="success")
        self.thread = threading.Thread(target=self._loop, name="autopilot", daemon=True)
        self.thread.start()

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
        for slug in workspace.list_slugs():
            with workspace.use(slug):
                try:
                    self._tick_workspace(slug)
                except Exception:  # noqa: BLE001 - one broken client must not stop the others
                    log.exception("autopilot tick failed for %s", slug)

    def _tick_workspace(self, slug: str) -> None:
        state.put("autopilot.heartbeat", time.time())
        if not state.autopilot_enabled() or budget_guard():
            return
        poll_mailbox(workspace.mailbox_dir())

        with self.lock:
            busy = sum(1 for key in self.inflight if key.startswith(f"{slug}:inbound:"))
        free = self.settings.concurrency - busy
        if free > 0:
            ready = db.query(
                "SELECT id FROM inbound WHERE status = 'queued' OR (status = 'retry' AND next_attempt_at <= ?) "
                "ORDER BY id LIMIT ?",
                (time.time(), free + busy),
            )
            for row in ready:
                if free <= 0:
                    break
                if self._launch(slug, f"inbound:{row['id']}", orchestrator.process, row["id"], self.llm_factory()):
                    free -= 1

        for name in missions.due():
            self._launch(slug, f"mission:{name}", missions.run, name, self.llm_factory)

        if live.enabled():
            with self.lock:
                idle = not any(key.startswith(f"{slug}:") for key in self.inflight)
            if idle:
                live.tick()

    def _launch(self, slug: str, job: str, fn, *args) -> bool:
        key = f"{slug}:{job}"
        with self.lock:
            if key in self.inflight:
                return False
            self.inflight.add(key)

        def work():
            with workspace.use(slug):
                try:
                    fn(*args)
                except Exception as exc:  # noqa: BLE001
                    log.exception("autopilot job %s failed", key)
                    events.emit("autopilot", f"{job} crashed: {exc}", level="error")
                finally:
                    with self.lock:
                        self.inflight.discard(key)

        self.pool.submit(work)
        return True

    def status(self) -> dict:
        """Status for the current workspace."""
        slug = workspace.current()
        beat = state.get("autopilot.heartbeat") or 0
        with self.lock:
            inflight = sorted(k.split(":", 1)[1] for k in self.inflight if k.startswith(f"{slug}:"))
        return {"enabled": state.autopilot_enabled(), "alive": time.time() - beat < 10,
                "inflight": inflight, "concurrency": self.settings.concurrency,
                "spent_today": round(spent_today(), 4), "daily_budget": workspace.profile().daily_budget_usd}
