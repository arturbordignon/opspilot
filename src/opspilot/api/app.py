"""The OpsPilot web app: API routers, A2A endpoints, live events and the dashboard.

Every request is scoped to one client workspace, chosen by the `X-Workspace` header (or the
`ws` query parameter, for event streams). Everything below the request reads and writes only
that client's database.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from opspilot import __version__
from opspilot.api import lifecycle
from opspilot.api.routers import agency, business, governance, operations
from opspilot.core import db, workspace
from opspilot.demo import live
from opspilot.demo.templates import DEMO_WORKSPACES, ensure_demo_workspaces
from opspilot.protocols.a2a_server import router as a2a_router

WEB = Path(__file__).resolve().parent.parent / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    lifecycle.shutting_down.clear()
    if not workspace.list_slugs():
        ensure_demo_workspaces()
    for slug in workspace.list_slugs():
        with workspace.use(slug):
            db.init_db()  # applies new tables to existing workspaces
    if live.enabled():
        ensure_demo_workspaces()
        for slug in DEMO_WORKSPACES:
            live.reset(slug)
    app.state.pilot = None
    if os.environ.get("OPSPILOT_AUTOPILOT", "1") != "0":
        from opspilot.autonomy.autopilot import Autopilot

        app.state.pilot = Autopilot()
        app.state.pilot.start()
    yield
    if app.state.pilot:
        app.state.pilot.stop()


app = FastAPI(title="OpsPilot", version=__version__, lifespan=lifespan)


@app.middleware("http")
async def scope_to_workspace(request: Request, call_next):
    slug = request.headers.get("x-workspace") or request.query_params.get("ws") or workspace.default_slug()
    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/workspaces") \
            and not workspace.exists(slug):
        return JSONResponse({"detail": f"unknown workspace '{slug}'"}, status_code=404)
    with workspace.use(slug):
        response = await call_next(request)
    if request.url.path.startswith("/static/"):
        # revalidate on every load (ETags keep it cheap) so an upgrade never runs stale modules
        response.headers["Cache-Control"] = "no-cache"
    return response


for module in (operations, governance, business, agency):
    app.include_router(module.router)
app.include_router(a2a_router)
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/styleguide", include_in_schema=False)
def styleguide() -> FileResponse:
    return FileResponse(WEB / "styleguide.html")
