import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("APP_NAME", "EVENTRA")
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://eventra:eventra_dev_password_change_me@localhost:5432/eventra_db",
)

from app.main import create_app


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient bound to a fresh application instance."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
