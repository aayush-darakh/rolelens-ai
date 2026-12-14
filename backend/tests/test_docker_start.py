import os
from unittest.mock import Mock

import certifi
import pytest
from pydantic import ValidationError

from app import docker_start
from app.core.config import Settings
from app.search.embeddings import EmbeddingError


def test_database_password_can_come_from_a_mounted_secret(tmp_path, monkeypatch):
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    monkeypatch.delenv("postgres_password", raising=False)
    (tmp_path / "postgres_password").write_text("fixture-password\n", encoding="utf-8")
    settings = Settings(_env_file=None, _secrets_dir=tmp_path, postgres_host="db", postgres_port=5432)
    assert settings.database_url.host == "db"
    assert settings.database_url.port == 5432
    assert settings.database_url.password == "fixture-password"
    assert "fixture-password" not in str(settings.database_url)


@pytest.mark.parametrize("root", ["certifi", "system", "/mounted/root.pem"])
def test_database_tls_preserves_hostname_verification(root):
    settings = Settings(
        _env_file=None, postgres_password="fixture-password",
        postgres_sslmode="verify-full", postgres_sslrootcert=root,
    )
    assert settings.database_url.query == {
        "sslmode": "verify-full", "sslrootcert": certifi.where() if root == "certifi" else root,
    }


@pytest.mark.parametrize("mode", [None, "require", "verify-ca"])
def test_certifi_requires_verify_full(mode):
    with pytest.raises(ValidationError, match="requires POSTGRES_SSLMODE=verify-full"):
        Settings(
            _env_file=None, postgres_password="fixture-password",
            postgres_sslmode=mode, postgres_sslrootcert="certifi",
        )


def test_container_warms_once_per_start_and_uses_offline_cache_on_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(docker_start, "EMBEDDING_CACHE_DIR", tmp_path)
    monkeypatch.setattr(docker_start, "get_settings", Mock())
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    offline_modes = []
    monkeypatch.setattr(docker_start, "encode_search_query", lambda _: offline_modes.append(os.getenv("HF_HUB_OFFLINE")))
    uvicorn = Mock()
    monkeypatch.setattr(docker_start.uvicorn, "run", uvicorn)

    assert docker_start.main() == 0
    assert docker_start.main() == 0
    assert offline_modes == ["0", "1"]
    assert uvicorn.call_count == 2
    uvicorn.assert_called_with("app.main:app", host="0.0.0.0", port=8000)


def test_failed_warmup_does_not_publish_readiness(tmp_path, monkeypatch):
    monkeypatch.setattr(docker_start, "EMBEDDING_CACHE_DIR", tmp_path)
    monkeypatch.setattr(docker_start, "get_settings", Mock())
    monkeypatch.setattr(docker_start, "encode_search_query", Mock(side_effect=EmbeddingError))
    uvicorn = Mock()
    monkeypatch.setattr(docker_start.uvicorn, "run", uvicorn)
    assert docker_start.main() == 1
    assert not list(tmp_path.iterdir())
    uvicorn.assert_not_called()
