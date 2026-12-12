import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

from opspilot.api import lifecycle


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(sys.platform == "win32", reason="SIGTERM semantics differ on Windows")
def test_serve_stops_promptly_with_a_live_stream_open(tmp_path):
    port = free_port()
    env = {**os.environ, "OPSPILOT_DATA": str(tmp_path), "OPSPILOT_AUTOPILOT": "1"}
    command = f"import sys; from opspilot.cli import main; sys.exit(main(['serve', '--port', '{port}']))"
    log = tmp_path / "server.log"
    server = subprocess.Popen([sys.executable, "-c", command], env=env,
                              stdout=subprocess.DEVNULL, stderr=log.open("w"))
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                urllib.request.urlopen(f"{base}/api/health", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        stream = urllib.request.urlopen(f"{base}/api/stream?ws=brightline", timeout=10)
        assert stream.readline().startswith(b"retry:")  # the dashboard's live connection is open

        started = time.monotonic()
        server.send_signal(signal.SIGTERM)
        server.wait(timeout=lifecycle.GRACE_S + 5)
        # Well inside the graceful timeout: the stream ended itself rather than being cut off.
        assert time.monotonic() - started < lifecycle.GRACE_S - 1
        # It shut down properly (uvicorn re-raises the signal once it has finished).
        assert server.returncode in (0, -signal.SIGTERM)
        assert "Application shutdown complete" in log.read_text()
    finally:
        if server.poll() is None:
            server.kill()
            server.wait()
