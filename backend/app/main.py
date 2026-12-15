"""Any-Read backend: PDF in, speech out, per-tenant library with resume position."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import blobs as blobs_mod
from . import store as store_mod
from .auth import AuthError, Principal, Verifier, google_verifier
from .chunker import normalize, split_document
from .config import GENDERS, Settings
from .pdf import PdfError, extract_text
from .speech import prepare
from .tts import Synthesizer, build_synthesizer

log = logging.getLogger("any-read")
LANGUAGES = ("hu", "en")
_ID_RE = re.compile(r"^[0-9a-f]{32}$")


class ProgressIn(BaseModel):
    chunk: int = Field(ge=0)
    position_s: float = Field(ge=0, le=86_400)


class DocumentPatch(BaseModel):
    voice: str | None = None


class GlossaryIn(BaseModel):
    entries: dict[str, str]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def create_app(
    settings: Settings | None = None,
    *,
    verifier: Verifier | None = None,
    store: store_mod.Store | None = None,
    blobs: blobs_mod.Blobs | None = None,
    synthesizer: Synthesizer | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

    if store is None:
        store = (
            store_mod.MemoryStore()
            if settings.store == "memory"
            else store_mod.FirestoreStore(settings.project_id, settings.firestore_database)
        )
    if blobs is None:
        blobs = (
            blobs_mod.MemoryBlobs()
            if settings.blobs == "memory"
            else blobs_mod.GcsBlobs(settings.project_id, settings.data_bucket)
        )
    if synthesizer is None:
        synthesizer = build_synthesizer(settings)
    if verifier is None and settings.google_client_id:
        verifier = google_verifier(settings.google_client_id)

    app = FastAPI(title="Any-Read backend", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        allow_credentials=False,
        max_age=600,
    )

    synth_locks: dict[str, threading.Lock] = {}
    synth_locks_guard = threading.Lock()

    def lock_for(key: str) -> threading.Lock:
        with synth_locks_guard:
            return synth_locks.setdefault(key, threading.Lock())

    def principal(authorization: str | None = Header(default=None)) -> Principal:
        if verifier is None:
            raise HTTPException(503, "Authentication is not configured (GOOGLE_CLIENT_ID).")
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(401, "Missing bearer token.", headers={"WWW-Authenticate": "Bearer"})
        try:
            return verifier(token.strip())
        except AuthError:
            raise HTTPException(401, "Invalid or expired token.", headers={"WWW-Authenticate": "Bearer"})

    def own_document(doc_id: str, who: Principal) -> dict[str, Any]:
        # Every lookup is scoped to the caller's tenant, so another tenant's id is simply "not found".
        doc = store.get_document(who.tenant_id, doc_id) if _ID_RE.match(doc_id) else None
        if doc is None:
            raise HTTPException(404, "Document not found.")
        return doc

    def view(doc: dict[str, Any]) -> dict[str, Any]:
        out = {k: doc[k] for k in ("id", "title", "language", "chunk_count", "char_count", "created", "progress")}
        out["voice"] = doc.get("voice", settings.default_voice)
        return out

    def check_voice(voice: str) -> str:
        if voice not in GENDERS:
            raise HTTPException(422, "voice must be 'female' or 'male'.")
        return voice

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/v1/me")
    def me(who: Principal = Depends(principal)) -> dict[str, Any]:
        return {
            "email": who.email,
            "name": who.name,
            "usage": {
                "chars_today": store.get_usage(who.tenant_id, _today()),
                "daily_char_limit": settings.daily_char_limit,
            },
        }

    @app.get("/v1/documents")
    def list_documents(who: Principal = Depends(principal)) -> list[dict[str, Any]]:
        docs = store.list_documents(who.tenant_id)
        docs.sort(key=lambda d: (d["progress"]["updated"] or d["created"]), reverse=True)
        return [view(d) for d in docs]

    @app.post("/v1/documents", status_code=201)
    def upload_document(
        file: UploadFile = File(...),
        language: str = Form(...),
        title: str = Form(default=""),
        voice: str = Form(default=""),
        who: Principal = Depends(principal),
    ) -> dict[str, Any]:
        if language not in LANGUAGES:
            raise HTTPException(422, "language must be 'hu' or 'en'.")
        voice = check_voice(voice or settings.default_voice)
        if len(store.list_documents(who.tenant_id)) >= settings.max_documents_per_tenant:
            raise HTTPException(409, "Document limit reached. Delete one first.")
        data = file.file.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            raise HTTPException(413, "File is too large.")
        try:
            text = extract_text(data, settings.max_document_chars)
        except PdfError as exc:
            raise HTTPException(422, str(exc))
        if len(text) < 20:
            raise HTTPException(422, "A PDF-ből nem nyerhető ki szöveg (szkennelt PDF? OCR még nincs).")
        chunks = split_document(text, settings.max_chunk_bytes)

        doc_id = uuid.uuid4().hex
        name = (title.strip() or os.path.splitext(file.filename or "")[0] or "Dokumentum")[:120]
        blobs.put(f"docs/{who.tenant_id}/{doc_id}/chunks.json", json.dumps(chunks).encode(), "application/json")
        doc = {
            "id": doc_id,
            "title": name,
            "language": language,
            "voice": voice,
            "chunk_count": len(chunks),
            "char_count": len(text),
            "created": _now(),
            "progress": {"chunk": 0, "position_s": 0.0, "updated": None},
        }
        store.create_document(who.tenant_id, doc)
        log.info("document created tenant=%s id=%s chunks=%d", who.tenant_id, doc_id, len(chunks))
        return view(doc)

    @app.get("/v1/documents/{doc_id}")
    def get_document(doc_id: str, who: Principal = Depends(principal)) -> dict[str, Any]:
        return view(own_document(doc_id, who))

    @app.patch("/v1/documents/{doc_id}")
    def patch_document(doc_id: str, body: DocumentPatch, who: Principal = Depends(principal)) -> dict[str, Any]:
        doc = own_document(doc_id, who)
        if body.voice is not None:
            doc["voice"] = check_voice(body.voice)
            store.set_voice(who.tenant_id, doc_id, doc["voice"])
        return view(doc)

    @app.get("/v1/glossary")
    def get_glossary(who: Principal = Depends(principal)) -> dict[str, Any]:
        return {"entries": store.get_glossary(who.tenant_id)}

    @app.put("/v1/glossary")
    def put_glossary(body: GlossaryIn, who: Principal = Depends(principal)) -> dict[str, Any]:
        entries = {k.strip(): v.strip() for k, v in body.entries.items() if k.strip() and v.strip()}
        if len(entries) > settings.max_glossary_entries:
            raise HTTPException(422, f"At most {settings.max_glossary_entries} glossary entries.")
        if any(len(k) > 60 or len(v) > 120 for k, v in entries.items()):
            raise HTTPException(422, "A glossary term is at most 60 characters, its pronunciation 120.")
        store.set_glossary(who.tenant_id, entries)
        return {"entries": entries}

    @app.delete("/v1/documents/{doc_id}", status_code=204)
    def delete_document(doc_id: str, who: Principal = Depends(principal)) -> Response:
        own_document(doc_id, who)
        blobs.delete_prefix(f"docs/{who.tenant_id}/{doc_id}/")
        blobs.delete_prefix(f"audio/{who.tenant_id}/{doc_id}/")
        store.delete_document(who.tenant_id, doc_id)
        return Response(status_code=204)

    def load_chunks(doc_id: str, who: Principal) -> list[dict[str, Any]]:
        raw = blobs.get(f"docs/{who.tenant_id}/{doc_id}/chunks.json")
        if raw is None:
            raise HTTPException(404, "Document text is missing.")
        return normalize(json.loads(raw))

    @app.get("/v1/documents/{doc_id}/chunks/{index}")
    def get_chunk(doc_id: str, index: int, who: Principal = Depends(principal)) -> dict[str, Any]:
        doc = own_document(doc_id, who)
        if not 0 <= index < doc["chunk_count"]:
            raise HTTPException(404, "No such chunk.")
        chunk = load_chunks(doc_id, who)[index]
        return {"index": index, "text": chunk["text"], "kind": chunk["kind"], "pause_ms": chunk["pause_ms"]}

    @app.get("/v1/documents/{doc_id}/chunks/{index}/audio")
    def get_audio(doc_id: str, index: int, who: Principal = Depends(principal)) -> Response:
        doc = own_document(doc_id, who)
        if not 0 <= index < doc["chunk_count"]:
            raise HTTPException(404, "No such chunk.")
        gender = check_voice(doc.get("voice", settings.default_voice))
        chunk = load_chunks(doc_id, who)[index]
        # What the voice reads: terms and abbreviations respelled, paragraph ends marked. The glossary is
        # part of the cache key, so editing it makes the next play synthesize again.
        spoken = prepare(chunk["text"], doc["language"], store.get_glossary(who.tenant_id), chunk["kind"])
        key = f"{synthesizer.identity}|{synthesizer.voice_name(doc['language'], gender)}|{doc['language']}|{spoken}"
        prefix = f"audio/{who.tenant_id}/{doc_id}/{hashlib.sha256(key.encode()).hexdigest()[:16]}/{index}"
        headers = {"Cache-Control": "private, max-age=86400"}
        for ext, mime in (("mp3", "audio/mpeg"), ("wav", "audio/wav")):
            cached = blobs.get(f"{prefix}.{ext}")
            if cached is not None:
                return Response(cached, media_type=mime, headers=headers)

        with lock_for(prefix):  # one synthesis per chunk at a time on this instance
            for ext, mime in (("mp3", "audio/mpeg"), ("wav", "audio/wav")):
                cached = blobs.get(f"{prefix}.{ext}")
                if cached is not None:
                    return Response(cached, media_type=mime, headers=headers)
            day = _today()
            if not store.reserve_chars(who.tenant_id, day, len(spoken), settings.daily_char_limit):
                raise HTTPException(429, "A mai felolvasási keret elfogyott. Holnap folytathatod.")
            try:
                audio = synthesizer.synthesize(spoken, doc["language"], gender)
            except Exception:
                store.release_chars(who.tenant_id, day, len(spoken))
                log.exception("synthesis failed tenant=%s doc=%s chunk=%d", who.tenant_id, doc_id, index)
                raise HTTPException(502, "A felolvasás most nem sikerült.")
            blobs.put(f"{prefix}.{audio.ext}", audio.data, audio.mime)
            return Response(audio.data, media_type=audio.mime, headers=headers)

    @app.put("/v1/documents/{doc_id}/progress", status_code=204)
    def put_progress(doc_id: str, body: ProgressIn, who: Principal = Depends(principal)) -> Response:
        doc = own_document(doc_id, who)
        if body.chunk >= doc["chunk_count"]:
            raise HTTPException(422, "chunk is out of range.")
        store.set_progress(
            who.tenant_id, doc_id, {"chunk": body.chunk, "position_s": body.position_s, "updated": _now()}
        )
        return Response(status_code=204)

    return app


def app_factory() -> FastAPI:
    """uvicorn --factory entry point, so tests can import the module without any cloud credentials."""
    return create_app()
