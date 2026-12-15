from .conftest import auth, upload


def test_audio_is_generated_once_then_cached(client, tts):
    doc = upload(client).json()
    url = f"/v1/documents/{doc['id']}/chunks/0/audio"
    first = client.get(url, headers=auth())
    second = client.get(url, headers=auth())
    assert first.status_code == second.status_code == 200
    assert first.headers["content-type"] == "audio/mpeg"
    assert first.content == second.content
    assert len(tts.calls) == 1
    assert tts.calls[0][1] == "hu"


def test_language_is_passed_to_the_model(client, tts):
    doc = upload(client, language="en").json()
    client.get(f"/v1/documents/{doc['id']}/chunks/0/audio", headers=auth())
    assert tts.calls[0][1] == "en"


def test_cached_audio_is_still_served_when_the_daily_limit_is_used_up(settings):
    from dataclasses import replace
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.store import MemoryStore
    from app.blobs import MemoryBlobs
    from .conftest import FakeTts, fake_verifier

    probe = TestClient(create_app(settings, verifier=fake_verifier, store=MemoryStore(), blobs=MemoryBlobs(), synthesizer=FakeTts()))
    doc = upload(probe).json()
    first_len = len(probe.get(f"/v1/documents/{doc['id']}/chunks/0", headers=auth()).json()["text"])

    tight = TestClient(
        create_app(replace(settings, daily_char_limit=first_len), verifier=fake_verifier, store=MemoryStore(), blobs=MemoryBlobs(), synthesizer=FakeTts())
    )
    doc = upload(tight).json()
    base = f"/v1/documents/{doc['id']}/chunks"
    assert tight.get(f"{base}/0/audio", headers=auth()).status_code == 200
    assert tight.get(f"{base}/1/audio", headers=auth()).status_code == 429  # limit used up
    assert tight.get(f"{base}/0/audio", headers=auth()).status_code == 200  # cache costs nothing


def test_limit_returns_429(client, settings):
    from dataclasses import replace
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.store import MemoryStore
    from app.blobs import MemoryBlobs
    from .conftest import FakeTts, fake_verifier

    tiny = TestClient(
        create_app(replace(settings, daily_char_limit=10), verifier=fake_verifier, store=MemoryStore(), blobs=MemoryBlobs(), synthesizer=FakeTts())
    )
    doc = upload(tiny).json()
    assert tiny.get(f"/v1/documents/{doc['id']}/chunks/0/audio", headers=auth()).status_code == 429


def test_failed_synthesis_is_502_and_not_charged(client, tts):
    doc = upload(client).json()
    tts.fail = True
    res = client.get(f"/v1/documents/{doc['id']}/chunks/0/audio", headers=auth())
    assert res.status_code == 502
    assert client.get("/v1/me", headers=auth()).json()["usage"]["chars_today"] == 0
    tts.fail = False
    assert client.get(f"/v1/documents/{doc['id']}/chunks/0/audio", headers=auth()).status_code == 200


def test_progress_is_saved_and_resumes(client):
    a = upload(client, title="A").json()
    b = upload(client, title="B").json()
    assert client.put(f"/v1/documents/{a['id']}/progress", headers=auth(), json={"chunk": 1, "position_s": 12.5}).status_code == 204

    listed = client.get("/v1/documents", headers=auth()).json()
    assert [d["title"] for d in listed][0] == "A"  # most recently listened first
    assert listed[0]["progress"]["chunk"] == 1
    assert listed[0]["progress"]["position_s"] == 12.5
    assert listed[0]["progress"]["updated"]

    client.put(f"/v1/documents/{b['id']}/progress", headers=auth(), json={"chunk": 0, "position_s": 3})
    assert client.get("/v1/documents", headers=auth()).json()[0]["title"] == "B"


def test_progress_validation(client):
    doc = upload(client).json()
    url = f"/v1/documents/{doc['id']}/progress"
    assert client.put(url, headers=auth(), json={"chunk": doc["chunk_count"], "position_s": 0}).status_code == 422
    assert client.put(url, headers=auth(), json={"chunk": -1, "position_s": 0}).status_code == 422
    assert client.put(url, headers=auth(), json={"chunk": 0, "position_s": -1}).status_code == 422
