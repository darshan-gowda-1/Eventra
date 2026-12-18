import pytest
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


def test_api_responses_include_security_headers_and_no_store_on_auth() -> None:
    app = create_app(
        settings_override=Settings(
            app_env="development",
            jwt_secret_key="test-secret-key-with-at-least-32-chars",
        )
    )
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.headers["X-Content-Type-Options"] == "nosniff"
        assert health.headers["X-Frame-Options"] == "DENY"
        assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "Strict-Transport-Security" not in health.headers

        refresh = client.post("/api/auth/refresh")
        assert refresh.headers["Cache-Control"] == "no-store"


def test_production_app_enables_hsts_and_disables_public_docs() -> None:
    prod_settings = Settings(
        app_env="production",
        jwt_secret_key="production-grade-secret-key-at-least-32-bytes-long",
        cors_origins=["https://eventra.example.com"],
    )
    app = create_app(settings_override=prod_settings)
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert "max-age=31536000" in health.headers["Strict-Transport-Security"]

        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_production_rejects_wildcard_cors_origin() -> None:
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            app_env="production",
            jwt_secret_key="production-grade-secret-key-at-least-32-bytes-long",
            cors_origins=["*"],
        )


def test_cookie_auth_endpoints_block_untrusted_cross_site_origin() -> None:
    app = create_app(
        settings_override=Settings(
            app_env="development",
            jwt_secret_key="test-secret-key-with-at-least-32-chars",
            cors_origins=["http://localhost:5173"],
        )
    )
    with TestClient(app) as client:
        for endpoint in ("/api/auth/refresh", "/api/auth/logout"):
            blocked = client.post(
                endpoint,
                headers={"Origin": "https://attacker.example.com"},
            )
            assert blocked.status_code == 403
            assert blocked.json()["error"]["code"] == "CSRF_ORIGIN_MISMATCH"

        allowed = client.post(
            "/api/auth/logout",
            headers={"Origin": "http://localhost:5173"},
        )
        assert allowed.status_code == 204

        spoofed_referer = client.post(
            "/api/auth/refresh",
            headers={"Referer": "https://evil.example.com/phish"},
        )
        assert spoofed_referer.status_code == 403
        assert spoofed_referer.json()["error"]["code"] == "CSRF_ORIGIN_MISMATCH"


def test_production_csrf_rejects_spoofed_forwarded_host_bypass() -> None:
    app = create_app(
        settings_override=Settings(
            app_env="production",
            jwt_secret_key="production-grade-secret-key-at-least-32-bytes-long",
            cors_origins=["https://eventra.example.com"],
        )
    )
    with TestClient(app) as client:
        spoofed = client.post(
            "/api/auth/refresh",
            headers={
                "Origin": "https://evil.example.com",
                "X-Forwarded-Host": "evil.example.com",
                "Host": "evil.example.com",
            },
        )
        assert spoofed.status_code == 403
        assert spoofed.json()["error"]["code"] == "CSRF_ORIGIN_MISMATCH"
