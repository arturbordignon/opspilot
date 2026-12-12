"""Governing the agents: versioned policy, what-if simulation, trust and lessons."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from opspilot.api.deps import guard
from opspilot.core import lessons, policy, simulator, trust
from opspilot.core.policy import Policy

router = APIRouter(prefix="/api", tags=["governance"])


@router.get("/policy")
def get_policy() -> dict:
    current = policy.active_version()
    draft = policy.draft()
    return {
        "active": current, "draft": draft, "versions": policy.versions(),
        "changes": policy.diff(current["body"], draft["body"]) if current and draft else [],
        "schema": Policy.model_json_schema(),
    }


class DraftBody(BaseModel):
    body: dict
    author: str = "ops.lead"
    note: str = ""


@router.put("/policy/draft")
def save_draft(req: DraftBody) -> dict:
    guard(policy.save_draft, req.body, req.author, req.note)
    return get_policy()


@router.delete("/policy/draft")
def discard_draft() -> dict:
    policy.discard_draft()
    return get_policy()


class Publish(BaseModel):
    author: str = "ops.lead"
    note: str = ""


@router.post("/policy/publish")
def publish(req: Publish) -> dict:
    guard(policy.publish, req.author, req.note)
    return get_policy()


@router.post("/policy/rollback/{version_id}")
def rollback(version_id: int, req: Publish) -> dict:
    guard(policy.rollback, version_id, req.author)
    return get_policy()


class Simulation(BaseModel):
    body: dict | None = None
    autonomy: dict[str, str] | None = None
    days: int = 30


@router.post("/policy/simulate")
def simulate(req: Simulation) -> dict:
    if req.body is not None:
        candidate = guard(Policy.model_validate, req.body)
    else:
        draft = policy.draft()
        candidate = Policy.model_validate(draft["body"]) if draft else policy.active()
    return simulator.simulate(candidate, req.autonomy, req.days)


@router.get("/trust")
def get_trust() -> list[dict]:
    return trust.all_agents()


@router.get("/lessons")
def list_lessons() -> list[dict]:
    return lessons.list_all()


class NewLesson(BaseModel):
    agent: str
    correction: str
    author: str = "ops.lead"


@router.post("/lessons", status_code=201)
def add_lesson(req: NewLesson) -> dict:
    if not req.correction.strip():
        raise HTTPException(422, "write the lesson first")
    return {"id": lessons.add_manual(req.agent, req.correction, req.author)}


class LessonState(BaseModel):
    active: bool


@router.put("/lessons/{lesson_id}")
def toggle_lesson(lesson_id: int, req: LessonState) -> list[dict]:
    lessons.set_active(lesson_id, req.active)
    return lessons.list_all()


@router.get("/lessons/{lesson_id}/eval-case")
def lesson_eval_case(lesson_id: int) -> dict:
    return guard(lessons.to_eval_case, lesson_id)
