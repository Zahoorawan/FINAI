import os

os.environ.setdefault("FINAI_DATABASE_URL", "postgresql+psycopg://finai:finai@localhost:5432/finai_test")
# Tests run without the trained categoriser model unless a test passes one in.
os.environ.setdefault("FINAI_CATEGORISER_MODEL_DIR", os.path.join(os.path.dirname(__file__), "no-model-here"))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from finai.cli import init_db
from finai.db import get_engine
from finai.main import create_app


@pytest.fixture(scope="session")
def _database() -> None:
    init_db()


@pytest.fixture
def client(_database) -> TestClient:
    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE users, whatsapp_messages CASCADE"))
    return TestClient(create_app())


@pytest.fixture
def auth_client(client: TestClient) -> TestClient:
    response = client.post(
        "/api/auth/register",
        json={"email": "sana@example.com", "password": "correct horse", "full_name": "Sana Test"},
    )
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
    return client
