from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.auth import AuthError, Principal
from app.blobs import MemoryBlobs
from app.config import Settings
from app.main import create_app
from app.store import MemoryStore
from app.tts.base import Audio

USERS = {
    "token-a": Principal(tenant_id="1001", email="a@example.com", name="A"),
    "token-b": Principal(tenant_id="1002", email="b@example.com", name="B"),
}


def fake_verifier(token: str) -> Principal:
    if token not in USERS:
        raise AuthError("bad token")
    return USERS[token]


class FakeTts:
    identity = "fake"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.fail = False

    def voice_name(self, language: str, gender: str) -> str:
        return f"{language}-{gender}"

    def synthesize(self, text: str, language: str, gender: str) -> Audio:
        if self.fail:
            raise RuntimeError("boom")
        self.calls.append((text, language, gender))
        return Audio(data=b"AUDIO:" + text.encode(), mime="audio/mpeg", ext="mp3")


def make_pdf(text: str) -> bytes:
    """A minimal one-page text PDF, built by hand so the tests need no PDF writer."""
    esc = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({esc}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out


SAMPLE = "Ez az elso mondat. Ez a masodik mondat. Es itt van a harmadik, hogy legyen mit felolvasni."


@pytest.fixture
def tts() -> FakeTts:
    return FakeTts()


@pytest.fixture
def blobs() -> MemoryBlobs:
    return MemoryBlobs()


@pytest.fixture
def settings() -> Settings:
    return Settings(
        google_client_id="test-client",
        allowed_origins=("https://web.example",),
        store="memory",
        blobs="memory",
        max_chunk_bytes=60,
        daily_char_limit=1000,
        max_documents_per_tenant=3,
    )


@pytest.fixture
def client(settings, tts, blobs) -> TestClient:
    app = create_app(settings, verifier=fake_verifier, store=MemoryStore(), blobs=blobs, synthesizer=tts)
    return TestClient(app)


def auth(token: str = "token-a") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def upload(client: TestClient, token: str = "token-a", text: str = SAMPLE, language: str = "hu", title: str = ""):
    return client.post(
        "/v1/documents",
        headers=auth(token),
        files={"file": ("book.pdf", make_pdf(text), "application/pdf")},
        data={"language": language, "title": title},
    )
