"""Shutting the server down promptly, even with live event streams open.

Uvicorn's graceful shutdown waits for every open response to finish before it runs the app's
shutdown, and a dashboard's event stream stays open for up to an hour. So `serve()` sets
`shutting_down` the moment a stop signal arrives; streams check it and end within a second.
`timeout_graceful_shutdown` is the backstop for anything else that hangs on.
"""

from __future__ import annotations

import threading

import uvicorn

shutting_down = threading.Event()
GRACE_S = 5


class Server(uvicorn.Server):
    def handle_exit(self, sig, frame) -> None:
        shutting_down.set()
        super().handle_exit(sig, frame)


def serve(host: str, port: int) -> None:
    shutting_down.clear()
    config = uvicorn.Config("opspilot.api.app:app", host=host, port=port, timeout_graceful_shutdown=GRACE_S)
    Server(config).run()
