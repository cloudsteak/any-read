from app.auth import AuthError, google_verifier
from app.config import Settings
from app.main import create_app
from app.store import MemoryStore
from app.blobs import MemoryBlobs
from fastapi.testclient import TestClient
import pytest

from .conftest import FakeTts, auth


def test_health_is_open(client):
    assert client.get("/healthz").json() == {"status": "ok"}


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer"}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer nope"}],
)
def test_api_requires_a_valid_bearer_token(client, headers):
    for path in ("/v1/me", "/v1/documents"):
        res = client.get(path, headers=headers)
        assert res.status_code == 401
        assert res.headers["www-authenticate"] == "Bearer"


def test_me(client):
    res = client.get("/v1/me", headers=auth())
    assert res.status_code == 200
    assert res.json()["email"] == "a@example.com"
    assert res.json()["usage"] == {"chars_today": 0, "daily_char_limit": 1000}


def test_auth_unconfigured_is_503_not_open():
    app = create_app(Settings(store="memory", blobs="memory"), store=MemoryStore(), blobs=MemoryBlobs(), synthesizer=FakeTts())
    res = TestClient(app).get("/v1/me", headers=auth())
    assert res.status_code == 503


def test_google_verifier_needs_a_client_id():
    with pytest.raises(RuntimeError):
        google_verifier("")


def test_google_verifier_rejects_garbage_token():
    verify = google_verifier("test-client")
    with pytest.raises(AuthError):
        verify("not-a-jwt")


def test_cors_allows_only_the_frontend_origin(client):
    ok = client.options(
        "/v1/documents",
        headers={"Origin": "https://web.example", "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"},
    )
    assert ok.headers.get("access-control-allow-origin") == "https://web.example"
    other = client.options(
        "/v1/documents",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in other.headers
