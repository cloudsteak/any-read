"""Settings read from the environment. Cloud Run gets them from OpenTofu (infra/10-fundamentals/cloud_run.tf)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


GENDERS = ("female", "male")
DEFAULT_VOICES = {
    "chirp": {
        "hu": {"female": "hu-HU-Chirp3-HD-Aoede", "male": "hu-HU-Chirp3-HD-Charon"},
        "en": {"female": "en-US-Chirp3-HD-Aoede", "male": "en-US-Chirp3-HD-Charon"},
    },
    "gemini": {"female": "Kore", "male": "Charon"},
}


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
    gemini_style: str = "Read this aloud like a professional audiobook narrator: calm, natural, with clear pauses between paragraphs and a slightly slower, firmer tone for headings."
    # Chirp 3 HD voice per (language, gender). Override with VOICE_HU_FEMALE, VOICE_HU_MALE, VOICE_EN_FEMALE, VOICE_EN_MALE.
    voices: dict[str, dict[str, str]] = field(default_factory=lambda: dict(DEFAULT_VOICES["chirp"]))
    # Gemini prebuilt voices are language independent. Override with GEMINI_VOICE_FEMALE / GEMINI_VOICE_MALE.
    gemini_voices: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_VOICES["gemini"]))
    default_voice: str = "female"
    max_upload_bytes: int = 25 * 1024 * 1024
    max_document_chars: int = 1_000_000
    max_documents_per_tenant: int = 20
    max_glossary_entries: int = 500
    max_chunk_bytes: int = 1200
    daily_char_limit: int = 60_000

    @staticmethod
    def from_env() -> "Settings":
        origins = tuple(o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip())
        voices = {
            lang: {
                g: os.environ.get(f"VOICE_{lang.upper()}_{g.upper()}", DEFAULT_VOICES["chirp"][lang][g])
                for g in GENDERS
            }
            for lang in ("hu", "en")
        }
        gemini_voices = {
            g: os.environ.get(f"GEMINI_VOICE_{g.upper()}", DEFAULT_VOICES["gemini"][g]) for g in GENDERS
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
            gemini_style=os.environ.get("GEMINI_STYLE", Settings.gemini_style),
            voices=voices,
            gemini_voices=gemini_voices,
            default_voice=os.environ.get("DEFAULT_VOICE", "female"),
            max_upload_bytes=_int("MAX_UPLOAD_BYTES", 25 * 1024 * 1024),
            max_document_chars=_int("MAX_DOCUMENT_CHARS", 1_000_000),
            max_documents_per_tenant=_int("MAX_DOCUMENTS_PER_TENANT", 20),
            max_glossary_entries=_int("MAX_GLOSSARY_ENTRIES", 500),
            max_chunk_bytes=_int("MAX_CHUNK_BYTES", 1200),
            daily_char_limit=_int("DAILY_CHAR_LIMIT", 60_000),
        )
