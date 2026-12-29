from __future__ import annotations

from app.core.config import settings
from app.shared.db import get_sqlite_client
from app.shared.repositories.in_memory import (
    InMemoryAttemptRepository,
    InMemoryEventRepository,
    InMemorySkillRepository,
)
from app.shared.repositories.interfaces import (
    AttemptRepository,
    EventRepository,
    ProfileRepository,
    SkillRepository,
    StudyPlanRepository,
    TopicRepository,
)
from app.shared.repositories.scheduler import (
    InMemoryProfileRepository,
    InMemoryStudyPlanRepository,
    InMemoryTopicRepository,
    SupabaseProfileRepository,
    SupabaseStudyPlanRepository,
    SupabaseTopicRepository,
    create_scheduler_repositories,
)
from app.shared.repositories.coding import (
    InMemoryCodingRepository,
    SupabaseCodingRepository,
    create_coding_repository,
)
from app.shared.repositories.question import (
    InMemoryQuestionRepository,
    SupabaseQuestionRepository,
    create_question_repository,
)
from app.shared.repositories.srs import (
    InMemorySRSRepository,
    SupabaseSRSRepository,
    create_srs_repository,
)
from app.shared.repositories.supabase import (
    SupabaseAttemptRepository,
    SupabaseEventRepository,
    SupabaseSkillRepository,
    create_supabase_repositories,
)


if settings.db_backend == "sqlite":
    _sqlite_client = get_sqlite_client(settings.resolved_sqlite_path())
    skill_repository = SupabaseSkillRepository(_sqlite_client)
    event_repository = SupabaseEventRepository(_sqlite_client)
    attempt_repository = SupabaseAttemptRepository(_sqlite_client)
    topic_repository = SupabaseTopicRepository(_sqlite_client)
    profile_repository = SupabaseProfileRepository(_sqlite_client)
    study_plan_repository = SupabaseStudyPlanRepository(_sqlite_client)
    coding_repository = SupabaseCodingRepository(_sqlite_client)
    question_repository = SupabaseQuestionRepository(_sqlite_client)
    srs_repository = SupabaseSRSRepository(_sqlite_client)
elif settings.db_backend == "supabase" and settings.supabase_url and settings.supabase_service_role_key:
    skill_repository, event_repository, attempt_repository = create_supabase_repositories(
        settings.supabase_url,
        settings.supabase_service_role_key,
    )
    topic_repository, profile_repository, study_plan_repository = create_scheduler_repositories(
        settings.supabase_url,
        settings.supabase_service_role_key,
    )
    coding_repository = create_coding_repository(settings.supabase_url, settings.supabase_service_role_key)
    question_repository = create_question_repository(settings.supabase_url, settings.supabase_service_role_key)
    srs_repository = create_srs_repository(settings.supabase_url, settings.supabase_service_role_key)
else:
    skill_repository = InMemorySkillRepository()
    event_repository = InMemoryEventRepository()
    attempt_repository = InMemoryAttemptRepository()
    topic_repository = InMemoryTopicRepository()
    profile_repository = InMemoryProfileRepository()
    study_plan_repository = InMemoryStudyPlanRepository()
    coding_repository = InMemoryCodingRepository()
    question_repository = InMemoryQuestionRepository()
    srs_repository = InMemorySRSRepository()


__all__ = [
    "AttemptRepository",
    "EventRepository",
    "SkillRepository",
    "InMemoryAttemptRepository",
    "InMemoryEventRepository",
    "InMemorySkillRepository",
    "attempt_repository",
    "event_repository",
    "skill_repository",
    "ProfileRepository",
    "StudyPlanRepository",
    "TopicRepository",
    "profile_repository",
    "study_plan_repository",
    "topic_repository",
    "coding_repository",
    "question_repository",
    "srs_repository",
    "QuestionRepository",
    "SRSRepository",
    "get_user_weak_topics",
    "register_diagnostic_store",
]

from .diagnostic import get_user_weak_topics, register_diagnostic_store
