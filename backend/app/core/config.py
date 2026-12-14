import os
from functools import cache
from pathlib import Path
from typing import Self

from certifi import where as certifi_bundle
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

EMBEDDING_MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
EMBEDDING_DIMENSION = 384
EMBEDDING_CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache" / "models"
PUBLIC_DATABASE = "rolelens_demo"
PUBLIC_READER = "rolelens_demo_reader"


def authentication_enabled() -> bool:
    return os.environ.get("ROLELENS_AUTH_ENABLED") == "1"


def public_demo_enabled() -> bool:
    mode = os.environ.get("ROLELENS_PUBLIC_DEMO", "0")
    if mode not in {"0", "1"}:
        raise RuntimeError("ROLELENS_PUBLIC_DEMO must be 0 or 1.")
    return mode == "1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
        frozen=True,
    )

    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(default=5433, ge=1, le=65535)
    postgres_db: str = "rolelens"
    postgres_user: str = "rolelens"
    postgres_password: SecretStr = Field(min_length=1, repr=False)
    postgres_sslmode: str | None = None
    postgres_sslrootcert: str | None = None

    @model_validator(mode="after")
    def validate_certificate_verification(self) -> Self:
        if self.postgres_sslrootcert == "certifi" and self.postgres_sslmode != "verify-full":
            raise ValueError("POSTGRES_SSLROOTCERT=certifi requires POSTGRES_SSLMODE=verify-full.")
        return self

    @property
    def database_url(self) -> URL:
        root_certificate = certifi_bundle() if self.postgres_sslrootcert == "certifi" else self.postgres_sslrootcert
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
            query={key: value for key, value in {
                "sslmode": self.postgres_sslmode, "sslrootcert": root_certificate,
            }.items() if value},
        )


@cache
def get_settings() -> Settings:
    secrets_dir = Path("/run/secrets")
    return Settings(_secrets_dir=secrets_dir if secrets_dir.is_dir() else None)
