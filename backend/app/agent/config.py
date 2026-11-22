from functools import cache
from pathlib import Path
from uuid import UUID

from pydantic import AliasChoices, AnyHttpUrl, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
        frozen=True,
    )

    demo_profile_id: UUID | None = Field(default=None, validation_alias="ROLELENS_AGENT_DEMO_PROFILE_ID")
    model: str | None = Field(
        default=None, validation_alias=AliasChoices("ROLELENS_AGENT_MODEL", "OPENAI_MODEL")
    )
    api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("ROLELENS_LLM_API_KEY", "OPENAI_API_KEY"),
        repr=False,
    )
    base_url: AnyHttpUrl | None = Field(
        default=None,
        validation_alias=AliasChoices("ROLELENS_LLM_BASE_URL", "OPENAI_BASE_URL"),
        repr=False,
    )
    max_tool_rounds: int = Field(default=4, ge=1, le=8, validation_alias="ROLELENS_AGENT_MAX_TOOL_ROUNDS")


@cache
def get_agent_settings() -> AgentSettings:
    return AgentSettings()
