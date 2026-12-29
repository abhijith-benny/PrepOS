from __future__ import annotations

from importlib import import_module

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.deps import get_current_user
from app.shared.events import AttemptRecorded
from app.shared.learner_model import EVENT_BUS, apply_evidence, get_skill_vector
from app.shared.repositories import attempt_repository, profile_repository, topic_repository
from app.shared.schemas import (
    AttemptCreate,
    AttemptResponse,
    HealthResponse,
    MeResponse,
    SkillState,
    TopicRead,
    UserProfileUpdate,
)

app = FastAPI(title="PrepOS API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> dict[str, str]:
    return {"app": "PrepOS API", "status": "running"}


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/me")
def read_me(current_user=Depends(get_current_user)) -> MeResponse:
    user_id = current_user.get("id", current_user.get("sub"))
    profile = profile_repository.get(user_id)
    return MeResponse(
        id=user_id,
        email=current_user.get("email"),
        full_name=profile.get("full_name") or current_user.get("full_name"),
        target_role=profile.get("target_role"),
        target_date=profile.get("target_date"),
        weekly_hours=profile.get("weekly_hours"),
        department=profile.get("department"),
        year_or_semester=profile.get("year_or_semester"),
        known_languages=profile.get("known_languages"),
        leetcode_username=profile.get("leetcode_username"),
    )


@app.patch("/me")
def update_me(
    payload: UserProfileUpdate,
    current_user=Depends(get_current_user),
) -> MeResponse:
    user_id = current_user.get("id", current_user.get("sub"))
    profile = profile_repository.save(user_id, payload.model_dump(exclude_none=True))
    return MeResponse(
        id=user_id,
        email=current_user.get("email"),
        full_name=profile.get("full_name") or current_user.get("full_name"),
        target_role=profile.get("target_role"),
        target_date=profile.get("target_date"),
        weekly_hours=profile.get("weekly_hours"),
        department=profile.get("department"),
        year_or_semester=profile.get("year_or_semester"),
        known_languages=profile.get("known_languages"),
        leetcode_username=profile.get("leetcode_username"),
    )


@app.get("/topics")
def list_topics() -> list[TopicRead]:
    return [TopicRead(**t) for t in topic_repository.list_topics()]


@app.get("/skills/me", response_model=dict[str, SkillState])
def skills_me(current_user=Depends(get_current_user)) -> dict[str, SkillState]:
    user_id = current_user.get("id", current_user.get("sub"))
    return get_skill_vector(user_id)


@app.post("/attempts", response_model=AttemptResponse)
def create_attempt(
    payload: AttemptCreate,
    current_user=Depends(get_current_user),
) -> AttemptResponse:
    user_id = str(current_user.get("id", current_user.get("sub")))
    score = 1.0 if payload.correct else 0.0
    attempt_repository.create(user_id, payload.model_dump())
    skill_vector = apply_evidence(user_id, payload.topic_id, score, payload.source, payload.weight)
    event = AttemptRecorded(
        user_id=user_id,
        payload={
            "question_id": payload.question_id,
            "topic_id": payload.topic_id,
            "correct": payload.correct,
            "source": payload.source,
            "weight": payload.weight,
        },
    )
    EVENT_BUS.emit(event)
    return AttemptResponse(
        user_id=user_id,
        topic_id=payload.topic_id,
        score=score,
        skill_vector=skill_vector,
    )


for module_name in ["auth", "diagnostic", "scheduler", "srs", "interview", "coding_practice"]:
    try:
        module = import_module(f"app.modules.{module_name}.router")
        app.include_router(module.router)
    except ImportError:
        pass
