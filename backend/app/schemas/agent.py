from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.personalized import JobMatchEvidence, PersonalizedJobResult
from app.schemas.profile import ProfileRead

ToolName = Literal["search_jobs", "get_profile", "update_preferences", "explain_match"]
AgentErrorCode = Literal[
    "agent_not_configured",
    "model_unavailable",
    "model_authentication_failed",
    "model_rate_limited",
    "tool_unavailable",
    "invalid_tool_arguments",
    "tool_limit_reached",
    "clarification_required",
    "preference_conflict",
    "job_not_found",
    "checkpoint_unavailable",
    "conversation_busy",
    "conversation_incomplete",
]


class AgentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    conversation_id: UUID | None = None
    message: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=2000, pattern=r"^[^\x00]+$"
        ),
    ]


class AgentError(BaseModel):
    code: AgentErrorCode
    message: str


class AgentChatResponse(BaseModel):
    conversation_id: UUID | None = None
    assistant_response: str
    tools_invoked: list[ToolName]
    recommendations: list[PersonalizedJobResult]
    profile: ProfileRead | None = None
    match_explanation: JobMatchEvidence | None = None
    error: AgentError | None = None


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ConversationHistory(BaseModel):
    conversation_id: UUID
    messages: list[ConversationMessage]
