from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..config import Settings


@dataclass(frozen=True)
class Audio:
    data: bytes
    mime: str
    ext: str


class Synthesizer(Protocol):
    #: Part of the audio cache key. Change the voice or model and cached audio is not reused.
    identity: str

    def synthesize(self, text: str, language: str) -> Audio: ...


def build_synthesizer(settings: Settings) -> Synthesizer:
    if settings.tts_provider == "chirp3hd":
        from .chirp import ChirpSynthesizer

        return ChirpSynthesizer(settings.voices)
    if settings.tts_provider == "gemini":
        from .gemini import GeminiSynthesizer

        return GeminiSynthesizer(
            project_id=settings.project_id,
            location=settings.vertex_location,
            model=settings.gemini_tts_model,
            voice=settings.gemini_voice,
        )
    raise RuntimeError(f"Unknown TTS_PROVIDER: {settings.tts_provider}")
