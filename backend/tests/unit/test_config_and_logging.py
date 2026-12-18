import json
import logging

import pytest
from app.core.config import Settings
from app.core.logging import JsonFormatter


@pytest.mark.unit
def test_settings_loads_environment_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings should read database and runtime config from environment variables."""
    monkeypatch.setenv("APP_NAME", "EVENTRA-TEST")
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://user:pass@db.internal:5432/eventra_staging",
    )
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    settings = Settings()

    assert settings.app_name == "EVENTRA-TEST"
    assert settings.app_env == "staging"
    assert "db.internal:5432/eventra_staging" in settings.database_url
    assert settings.log_level == "DEBUG"


@pytest.mark.unit
def test_json_formatter_produces_structured_payload() -> None:
    """Structured JSON formatter should emit valid JSON with level, logger, and message."""
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="eventra.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="health check executed",
        args=(),
        exc_info=None,
    )

    rendered = formatter.format(record)
    payload = json.loads(rendered)

    assert payload["level"] == "INFO"
    assert payload["logger"] == "eventra.test"
    assert payload["message"] == "health check executed"
    assert "timestamp" in payload


@pytest.mark.unit
def test_settings_normalizes_paas_database_url_and_comma_cors() -> None:
    """Managed PaaS URLs (postgres://, postgresql://) must normalize to psycopg3."""
    s1 = Settings(database_url="postgres://user:pass@host:5432/db")
    s2 = Settings(database_url="postgresql://user:pass@host:5432/db")
    s3 = Settings(cors_origins="https://web.example.com, https://admin.example.com")  # type: ignore[arg-type]

    assert s1.database_url == "postgresql+psycopg://user:pass@host:5432/db"
    assert s2.database_url == "postgresql+psycopg://user:pass@host:5432/db"
    assert s3.cors_origins == ["https://web.example.com", "https://admin.example.com"]
