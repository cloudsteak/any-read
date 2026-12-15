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
    #: Part of the audio cache key (provider and model).
    identity: str

    def voice_name(self, language: str, gender: str) -> str:
        """The concrete voice for this language and gender. Part of the audio cache key."""
        ...

    def synthesize(self, text: str, language: str, gender: str) -> Audio: ...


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
            voices=settings.gemini_voices,
            style=settings.gemini_style,
        )
    raise RuntimeError(f"Unknown TTS_PROVIDER: {settings.tts_provider}")
