"""Shared request models and helpers for the API routers."""

from __future__ import annotations

import threading
from collections.abc import Callable

from fastapi import HTTPException
from pydantic import BaseModel

from opspilot.core import workspace
from opspilot.core.tools import ToolError


class Toggle(BaseModel):
    enabled: bool


def in_background(fn: Callable, *args) -> None:
    """Run work on a thread, inside the current client's workspace."""
    slug = workspace.current()

    def run():
        with workspace.use(slug):
            fn(*args)

    threading.Thread(target=run, daemon=True).start()


def guard(fn: Callable, *args, **kwargs):
    """Turn business-rule errors into HTTP errors the dashboard can show."""
    try:
        return fn(*args, **kwargs)
    except ToolError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (ValueError, LookupError) as exc:
        raise HTTPException(422, str(exc)) from exc
