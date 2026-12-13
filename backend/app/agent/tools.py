from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.agent.intent import ambiguous_categories, authorizes_patch, search_policy
from app.schemas.agent import AgentError, AgentErrorCode, ToolName
from app.schemas.personalized import JobMatchEvidence, PersonalizedSearchRequest, PersonalizedSearchResponse
from app.schemas.profile import ProfilePatch, ProfileRead
from app.schemas.search import SearchRequest
from app.services import personalized_service, profile_service

ToolResult = PersonalizedSearchResponse | ProfileRead | JobMatchEvidence


@dataclass(frozen=True)
class ToolContext:
    profile_id: UUID
    message: str
    open_session: Callable[[], Session]
    prior_job_ids: frozenset[UUID] = frozenset()
    read_only: bool = False


class ToolRejected(Exception):
    def __init__(self, code: AgentErrorCode, message: str) -> None:
        super().__init__(message)
        self.error = AgentError(code=code, message=message)


class NoArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExplainArguments(NoArguments):
    job_id: UUID


def build_tools(context: ToolContext) -> dict[ToolName, StructuredTool]:
    def search_jobs(query: str, limit: int = 5) -> PersonalizedSearchResponse:
        narrowing = search_policy(context.message)
        if ambiguous_categories(context.message, narrowing):
            raise ToolRejected(
                "clarification_required", "Which work modes or employment types should the search allow?"
            )
        request = PersonalizedSearchRequest(profile_id=context.profile_id, query=query, limit=min(limit, 5) if context.read_only else limit)
        with context.open_session() as db:
            result = personalized_service.search_personalized(
                db, request, additional_policy=narrowing, synthetic_only=context.read_only,
            )
        if result is None:
            raise ToolRejected("tool_unavailable", "The demo profile is unavailable.")
        return result

    def get_profile() -> ProfileRead:
        with context.open_session() as db:
            result = profile_service.get_profile(db, context.profile_id)
        if result is None:
            raise ToolRejected("tool_unavailable", "The demo profile is unavailable.")
        return result

    def update_preferences(**changes) -> ProfileRead:
        patch = ProfilePatch.model_validate(changes)
        if not authorizes_patch(context.message, patch):
            raise ToolRejected(
                "clarification_required",
                "Your original message must explicitly name the preferences and values to save.",
            )
        with context.open_session() as db:
            result = profile_service.update_profile(db, context.profile_id, patch)
        if result is None:
            raise ToolRejected("tool_unavailable", "The demo profile is unavailable.")
        return result

    def explain_match(job_id: UUID) -> JobMatchEvidence:
        named = any(value in context.message.casefold() for value in (str(job_id), job_id.hex))
        if not named and job_id not in context.prior_job_ids:
            raise ToolRejected("clarification_required", "Please include the job UUID you want explained.")
        with context.open_session() as db:
            result = personalized_service.explain_job_match(
                db, context.profile_id, job_id, synthetic_only=context.read_only,
            )
        if result is None:
            raise ToolRejected("job_not_found", "That job could not be found.")
        return result

    tools: dict[ToolName, StructuredTool] = {
        "search_jobs": StructuredTool.from_function(
            search_jobs,
            name="search_jobs",
            description="Find jobs using the current profile and its mandatory constraints.",
            args_schema=SearchRequest,
        ),
        "get_profile": StructuredTool.from_function(
            get_profile, name="get_profile", description="Read the active demo profile.",
            args_schema=NoArguments,
        ),
        "explain_match": StructuredTool.from_function(
            explain_match, name="explain_match",
            description="Check current evidence for a named job UUID or one of this conversation's prior recommendations.",
            args_schema=ExplainArguments,
        ),
    }
    if not context.read_only:
        tools["update_preferences"] = StructuredTool.from_function(
            update_preferences, name="update_preferences",
            description="Save explicitly requested profile fields. Put mandatory allowlists under constraints.hard_constraints. Omit untouched fields.",
            args_schema=ProfilePatch,
        )
    return tools
