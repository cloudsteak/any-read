"""Multi-tenancy: tenant B must never see, read, change or delete tenant A's data."""

from .conftest import auth, upload


def test_other_tenant_gets_404_everywhere(client):
    doc = upload(client, token="token-a").json()
    base = f"/v1/documents/{doc['id']}"
    b = auth("token-b")

    assert client.get("/v1/documents", headers=b).json() == []
    assert client.get(base, headers=b).status_code == 404
    assert client.get(f"{base}/chunks/0", headers=b).status_code == 404
    assert client.get(f"{base}/chunks/0/audio", headers=b).status_code == 404
    assert client.put(f"{base}/progress", headers=b, json={"chunk": 0, "position_s": 1}).status_code == 404
    assert client.delete(base, headers=b).status_code == 404

    # and A still has everything
    assert client.get(base, headers=auth("token-a")).status_code == 200


def test_ids_that_are_not_ours_are_not_found(client):
    for bad in ("../x", "00", "A" * 32, "1" * 31):
        assert client.get(f"/v1/documents/{bad}", headers=auth()).status_code in (404, 405)


def test_daily_usage_is_per_tenant(client, tts):
    a = upload(client, token="token-a").json()
    client.get(f"/v1/documents/{a['id']}/chunks/0/audio", headers=auth("token-a"))
    assert client.get("/v1/me", headers=auth("token-a")).json()["usage"]["chars_today"] > 0
    assert client.get("/v1/me", headers=auth("token-b")).json()["usage"]["chars_today"] == 0


def test_audio_is_stored_under_the_tenant_prefix(client, blobs):
    a = upload(client, token="token-a").json()
    b = upload(client, token="token-b").json()
    client.get(f"/v1/documents/{a['id']}/chunks/0/audio", headers=auth("token-a"))
    client.get(f"/v1/documents/{b['id']}/chunks/0/audio", headers=auth("token-b"))
    for path in blobs.paths():
        tenant = path.split("/")[1]
        assert tenant in ("1001", "1002")
    assert any(p.startswith("audio/1001/") for p in blobs.paths())
    assert any(p.startswith("audio/1002/") for p in blobs.paths())
