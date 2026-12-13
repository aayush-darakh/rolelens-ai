from functools import cache
from pathlib import Path
from uuid import UUID

from pydantic import AnyHttpUrl, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_MODEL = "openai/gpt-oss-120b"
_BACKEND = Path(__file__).resolve().parents[2]


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_BACKEND.parent / ".env", _BACKEND / ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
        frozen=True,
    )

    demo_profile_id: UUID | None = Field(default=None, validation_alias="ROLELENS_AGENT_DEMO_PROFILE_ID")
    model: str | None = Field(
        default=None, validation_alias="ROLELENS_AGENT_MODEL"
    )
    api_key: SecretStr | None = Field(
        default=None,
        validation_alias="ROLELENS_LLM_API_KEY",
        repr=False,
    )
    base_url: AnyHttpUrl | None = Field(
        default=None,
        validation_alias="ROLELENS_LLM_BASE_URL",
        repr=False,
    )
    max_tool_rounds: int = Field(default=4, ge=1, le=8, validation_alias="ROLELENS_AGENT_MAX_TOOL_ROUNDS")

    @property
    def endpoint(self) -> str:
        return str(self.base_url or GROQ_BASE_URL).rstrip("/")

    @property
    def selected_model(self) -> str:
        configured = (self.model or "").strip()
        if self.endpoint == GROQ_BASE_URL and configured in {"", "qwen/qwen3-32b"}:
            return GROQ_MODEL
        return configured


@cache
def get_agent_settings() -> AgentSettings:
    return AgentSettings()
