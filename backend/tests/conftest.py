"""Shared pytest fixtures for the CyberCircle backend test suite.

Every test gets a private copy of a once-seeded SQLite database (the template is
built and seeded once per session so bcrypt hashing is not repeated per test).
"""

import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app import models  # noqa: E402,F401  (registers every table on Base.metadata)
from app.core.config import Settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.seed import (  # noqa: E402
    MODERATOR_EMAIL,
    MODERATOR_PASSWORD,
    PARENT_EMAIL,
    PARENT_PASSWORD,
    STUDENT_EMAIL,
    STUDENT_PASSWORD,
    seed_database,
)
from app.main import create_app  # noqa: E402

TEST_SECRET = "test-secret-key-not-for-production"
API = "/api/v1"


def make_settings(database_url: str, **overrides) -> Settings:
    values = {
        "database_url": database_url,
        "environment": "test",
        "secret_key": TEST_SECRET,
        "rate_limit_enabled": False,
        "cors_origins": "http://localhost:3000",
        "session_cookie_secure": False,
        # Test isolation: Groq provider is UNCONFIGURED by default so tests
        # never accidentally make real provider requests. Tests that need a
        # configured provider must explicitly override these values.
        "groq_api_key": "",
        "groq_model": "",
        "groq_base_url": "https://provider.invalid/v1",
    }
    values.update(overrides)
    return Settings(**values)


def sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


@pytest.fixture(autouse=True)
def _reset_ai_reliability_guards():
    """H2: the circuit breaker and quota caps are process-lifetime
    singletons; every test starts and ends with clean guard state so
    results cannot leak between tests."""
    from app.ai.reliability import reset_guards_for_tests
    from app.core.security import reset_login_tracker_for_tests

    reset_guards_for_tests()
    reset_login_tracker_for_tests()
    yield
    reset_guards_for_tests()
    reset_login_tracker_for_tests()


@pytest.fixture(scope="session")
def seeded_template(tmp_path_factory) -> Path:
    db_path = tmp_path_factory.mktemp("cybercircle") / "template.db"
    application = create_app(make_settings(sqlite_url(db_path)))
    Base.metadata.create_all(application.state.db.engine)
    try:
        with application.state.db.session() as session:
            seed_database(session)
    finally:
        application.state.db.dispose()
    return db_path


@pytest.fixture
def settings(tmp_path, seeded_template) -> Settings:
    db_path = tmp_path / "test.db"
    shutil.copyfile(seeded_template, db_path)
    return make_settings(sqlite_url(db_path))


@pytest.fixture
def app(settings):
    application = create_app(settings)
    yield application
    application.state.db.dispose()


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


class ApiClient:
    """Thin wrapper around TestClient that remembers the session CSRF token."""

    def __init__(self, client: TestClient) -> None:
        self.http = client
        self.csrf: str | None = None
        self.user: dict | None = None

    def login(self, email: str, password: str) -> dict:
        response = self.http.post(f"{API}/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        data = response.json()
        self._remember(data)
        return data

    def _remember(self, data: dict) -> None:
        if "csrf_token" in data:
            self.csrf = data["csrf_token"]
        if "user" in data:
            self.user = data["user"]

    def _headers(self, headers, with_csrf: bool) -> dict:
        merged = dict(headers or {})
        if with_csrf and self.csrf is not None:
            merged.setdefault("X-CSRF-Token", self.csrf)
        return merged

    def get(self, url: str, **kwargs):
        return self.http.get(url, **kwargs)

    def post(self, url: str, *, json=None, headers=None, csrf: bool = True):
        return self.http.post(url, json=json, headers=self._headers(headers, csrf))

    def put(self, url: str, *, json=None, headers=None, csrf: bool = True):
        return self.http.put(url, json=json, headers=self._headers(headers, csrf))

    def patch(self, url: str, *, json=None, headers=None, csrf: bool = True):
        return self.http.patch(url, json=json, headers=self._headers(headers, csrf))

    def delete(self, url: str, *, headers=None, csrf: bool = True):
        return self.http.delete(url, headers=self._headers(headers, csrf))


@pytest.fixture
def anon(app):
    # Each simulated user gets an independent cookie jar on the shared app/DB.
    with TestClient(app) as http:
        yield ApiClient(http)


@pytest.fixture
def student(app):
    with TestClient(app) as http:
        api = ApiClient(http)
        api.login(STUDENT_EMAIL, STUDENT_PASSWORD)
        yield api


@pytest.fixture
def parent(app):
    with TestClient(app) as http:
        api = ApiClient(http)
        api.login(PARENT_EMAIL, PARENT_PASSWORD)
        yield api


@pytest.fixture
def moderator(app):
    with TestClient(app) as http:
        api = ApiClient(http)
        api.login(MODERATOR_EMAIL, MODERATOR_PASSWORD)
        yield api
