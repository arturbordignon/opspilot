"""The business view of one client: outcomes, value delivered, billing, profile."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from opspilot.api.deps import guard
from opspilot.core import ledger, workspace

router = APIRouter(prefix="/api", tags=["business"])


@router.get("/value")
def value(month: str | None = None) -> dict:
    return ledger.summary(month)


@router.get("/outcomes")
def outcomes(limit: int = 50) -> list[dict]:
    return ledger.recent(limit)


@router.get("/statement", response_class=PlainTextResponse)
def statement(month: str | None = None, format: str = "md") -> PlainTextResponse:
    if format == "csv":
        return PlainTextResponse(ledger.statement_csv(month), media_type="text/csv")
    return PlainTextResponse(ledger.statement_markdown(month), media_type="text/markdown")


@router.get("/profile")
def get_profile() -> dict:
    return workspace.profile().model_dump()


@router.put("/profile")
def put_profile(body: dict) -> dict:
    current = workspace.profile().model_dump()
    merged = {**current, **{k: v for k, v in body.items() if k not in ("slug", "template", "created_at")}}
    return guard(lambda: workspace.save_profile(workspace.Profile.model_validate(merged)).model_dump())
