from .conftest import SAMPLE, auth, make_pdf, upload


def test_upload_chunks_and_text(client):
    res = upload(client, title="Próba")
    assert res.status_code == 201
    doc = res.json()
    assert doc["title"] == "Próba"
    assert doc["language"] == "hu"
    assert doc["chunk_count"] >= 2
    assert doc["progress"] == {"chunk": 0, "position_s": 0.0, "updated": None}

    parts = []
    for i in range(doc["chunk_count"]):
        chunk = client.get(f"/v1/documents/{doc['id']}/chunks/{i}", headers=auth()).json()
        assert chunk["index"] == i
        parts.append(chunk["text"])
    assert " ".join(parts) == SAMPLE


def test_title_defaults_to_file_name(client):
    assert upload(client).json()["title"] == "book"


def test_language_must_be_hu_or_en(client):
    assert upload(client, language="de").status_code == 422
    assert upload(client, language="en").status_code == 201


def test_rejects_non_pdf(client):
    res = client.post(
        "/v1/documents", headers=auth(), files={"file": ("x.pdf", b"hello", "application/pdf")}, data={"language": "hu"}
    )
    assert res.status_code == 422


def test_rejects_pdf_without_text(client):
    assert upload(client, text="").status_code == 422


def test_rejects_oversized_upload(client, settings):
    big = make_pdf("x" * 10)
    from fastapi.testclient import TestClient
    from dataclasses import replace
    from app.main import create_app
    from app.store import MemoryStore
    from app.blobs import MemoryBlobs
    from .conftest import FakeTts, fake_verifier

    small = TestClient(
        create_app(replace(settings, max_upload_bytes=len(big) - 1), verifier=fake_verifier, store=MemoryStore(), blobs=MemoryBlobs(), synthesizer=FakeTts())
    )
    res = small.post("/v1/documents", headers=auth(), files={"file": ("x.pdf", big, "application/pdf")}, data={"language": "hu"})
    assert res.status_code == 413


def test_document_limit_per_tenant(client):
    for _ in range(3):
        assert upload(client).status_code == 201
    assert upload(client).status_code == 409
    assert upload(client, token="token-b").status_code == 201  # other tenants are unaffected


def test_delete_removes_text_and_audio(client, blobs):
    doc = upload(client).json()
    client.get(f"/v1/documents/{doc['id']}/chunks/0/audio", headers=auth())
    assert any(p.startswith("audio/1001/") for p in blobs.paths())
    assert client.delete(f"/v1/documents/{doc['id']}", headers=auth()).status_code == 204
    assert blobs.paths() == []
    assert client.get(f"/v1/documents/{doc['id']}", headers=auth()).status_code == 404


def test_chunk_index_bounds(client):
    doc = upload(client).json()
    assert client.get(f"/v1/documents/{doc['id']}/chunks/{doc['chunk_count']}", headers=auth()).status_code == 404
    assert client.get(f"/v1/documents/{doc['id']}/chunks/-1", headers=auth()).status_code == 404
