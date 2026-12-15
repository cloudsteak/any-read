"""Settings read from the environment. Cloud Run gets them from OpenTofu (infra/10-fundamentals/cloud_run.tf)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


@dataclass(frozen=True)
class Settings:
    google_client_id: str = ""
    allowed_origins: tuple[str, ...] = ()
    store: str = "firestore"  # firestore | memory
    blobs: str = "gcs"  # gcs | memory
    project_id: str = ""
    firestore_database: str = "any-read"
    data_bucket: str = ""
    tts_provider: str = "chirp3hd"  # chirp3hd | gemini
    vertex_location: str = "us-central1"
    gemini_tts_model: str = "gemini-2.5-flash-tts"
    gemini_voice: str = "Kore"
    voices: dict[str, str] = field(
        default_factory=lambda: {
            "hu": "hu-HU-Chirp3-HD-Aoede",
            "en": "en-US-Chirp3-HD-Aoede",
        }
    )
    max_upload_bytes: int = 25 * 1024 * 1024
    max_document_chars: int = 1_000_000
    max_documents_per_tenant: int = 20
    max_chunk_bytes: int = 3000
    daily_char_limit: int = 60_000

    @staticmethod
    def from_env() -> "Settings":
        origins = tuple(o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip())
        voices = {
            "hu": os.environ.get("VOICE_HU", "hu-HU-Chirp3-HD-Aoede"),
            "en": os.environ.get("VOICE_EN", "en-US-Chirp3-HD-Aoede"),
        }
        return Settings(
            google_client_id=os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
            allowed_origins=origins,
            store=os.environ.get("STORE", "firestore"),
            blobs=os.environ.get("BLOBS", "gcs"),
            project_id=os.environ.get("GCP_PROJECT_ID", ""),
            firestore_database=os.environ.get("FIRESTORE_DATABASE", "any-read"),
            data_bucket=os.environ.get("DATA_BUCKET", ""),
            tts_provider=os.environ.get("TTS_PROVIDER", "chirp3hd"),
            vertex_location=os.environ.get("VERTEX_LOCATION", "us-central1"),
            gemini_tts_model=os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-tts"),
            gemini_voice=os.environ.get("GEMINI_VOICE", "Kore"),
            voices=voices,
            max_upload_bytes=_int("MAX_UPLOAD_BYTES", 25 * 1024 * 1024),
            max_document_chars=_int("MAX_DOCUMENT_CHARS", 1_000_000),
            max_documents_per_tenant=_int("MAX_DOCUMENTS_PER_TENANT", 20),
            max_chunk_bytes=_int("MAX_CHUNK_BYTES", 3000),
            daily_char_limit=_int("DAILY_CHAR_LIMIT", 60_000),
        )
