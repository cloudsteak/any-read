from .conftest import SAMPLE, make_pdf

A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}


def upload(client, text=SAMPLE, **form):
    files = {"file": ("a.pdf", make_pdf(text), "application/pdf")}
    return client.post("/v1/documents", files=files, data={"language": "hu", **form}, headers=A)


def test_voice_defaults_to_female_and_is_chosen_at_upload(client):
    assert upload(client).json()["voice"] == "female"
    assert upload(client, voice="male").json()["voice"] == "male"
    assert upload(client, voice="robot").status_code == 422


def test_voice_can_be_changed_and_changes_the_audio(client, tts):
    doc = upload(client).json()
    url = f"/v1/documents/{doc['id']}"
    assert client.get(f"{url}/chunks/0/audio", headers=A).status_code == 200
    assert client.patch(url, json={"voice": "male"}, headers=A).json()["voice"] == "male"
    assert client.get(f"{url}/chunks/0/audio", headers=A).status_code == 200
    assert [c[2] for c in tts.calls] == ["female", "male"]
    assert client.get(url, headers=A).json()["voice"] == "male"
    assert client.patch(url, json={"voice": "x"}, headers=A).status_code == 422


def test_patch_of_another_tenants_document_is_404(client):
    doc = upload(client).json()
    assert client.patch(f"/v1/documents/{doc['id']}", json={"voice": "male"}, headers=B).status_code == 404


def test_chunk_endpoint_returns_kind_and_pause(client):
    doc = upload(client).json()
    chunk = client.get(f"/v1/documents/{doc['id']}/chunks/0", headers=A).json()
    assert chunk["kind"] in ("heading", "paragraph") and "pause_ms" in chunk


def test_the_voice_reads_respelled_text_but_the_screen_text_is_unchanged(client, tts):
    doc = upload(client, "Az IT területen sok dolgozó van, ez egy hosszabb mondat.").json()
    url = f"/v1/documents/{doc['id']}/chunks/0"
    assert "IT" in client.get(url, headers=A).json()["text"]
    client.get(f"{url}/audio", headers=A)
    assert "ájtí" in tts.calls[0][0]


def test_glossary_edit_regenerates_audio_and_is_per_tenant(client, tts):
    doc = upload(client, "Az IT területen sok dolgozó van, ez egy hosszabb mondat.").json()
    audio = f"/v1/documents/{doc['id']}/chunks/0/audio"
    client.get(audio, headers=A)
    client.get(audio, headers=A)
    assert len(tts.calls) == 1  # cached
    assert client.put("/v1/glossary", json={"entries": {"IT": "itt"}}, headers=A).status_code == 200
    client.get(audio, headers=A)
    assert len(tts.calls) == 2 and "itt" in tts.calls[1][0]
    assert client.get("/v1/glossary", headers=B).json() == {"entries": {}}


def test_glossary_limits(client):
    too_many = {f"t{i}": "x" for i in range(501)}
    assert client.put("/v1/glossary", json={"entries": too_many}, headers=A).status_code == 422
    assert client.put("/v1/glossary", json={"entries": {"a" * 61: "x"}}, headers=A).status_code == 422
    assert client.put("/v1/glossary", json={"entries": {" ": "x", "ok": ""}}, headers=A).json() == {"entries": {}}
