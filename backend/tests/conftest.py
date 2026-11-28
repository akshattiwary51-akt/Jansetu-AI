import os
import uuid

import pytest

TEST_DB = os.getenv("TEST_DATABASE_URL",
                    "postgresql+psycopg://jansetu@127.0.0.1:55432/jansetu_test")
if not TEST_DB.rsplit("/", 1)[-1].endswith("_test"):
    raise RuntimeError("Tests drop all tables: use a database whose name ends in _test")
os.environ.update(APP_ENV="test", DATABASE_URL=TEST_DB, SECRET_KEY="t" * 48,
                  JWT_SECRET_KEY="j" * 48, COOKIE_SECURE="false", REDIS_URL="memory://")

from app import create_app  # noqa: E402
from app.extensions import db, limiter  # noqa: E402
from app.seed import seed  # noqa: E402

PASSWORD = "Synthetic-pass-123"


@pytest.fixture()
def app(tmp_path):
    application = create_app({
        "TESTING": True, "STORAGE_PATH": str(tmp_path), "CHROMA_PATH": "", "CHROMA_URL": "",
        "CHROMA_COLLECTION": f"test-{uuid.uuid4().hex[:12]}", "LLM_PROVIDER": "none",
        "TASKS_MODE": "inline"})
    with application.app_context():
        db.drop_all()
        db.create_all()
        seed(PASSWORD)
        limiter.reset()
        yield application
        db.session.remove()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def login(client):
    def _login(email: str, password: str = PASSWORD):
        response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.json
        return {"Authorization": f"Bearer {response.json['access_token']}"}

    return _login
