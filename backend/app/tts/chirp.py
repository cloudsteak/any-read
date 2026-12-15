"""Cloud Text-to-Speech, Chirp 3: HD voices. Hungarian (hu-HU) is generally available."""

from __future__ import annotations

from google.cloud import texttospeech

from .base import Audio

_LOCALE = {"hu": "hu-HU", "en": "en-US"}


class ChirpSynthesizer:
    def __init__(self, voices: dict[str, str]) -> None:
        self._voices = voices
        self._client = texttospeech.TextToSpeechClient()
        self.identity = "chirp3hd-" + "-".join(f"{k}={v}" for k, v in sorted(voices.items()))

    def synthesize(self, text: str, language: str) -> Audio:
        response = self._client.synthesize_speech(
            input=texttospeech.SynthesisInput(text=text),
            voice=texttospeech.VoiceSelectionParams(language_code=_LOCALE[language], name=self._voices[language]),
            audio_config=texttospeech.AudioConfig(audio_encoding=texttospeech.AudioEncoding.MP3),
        )
        return Audio(data=response.audio_content, mime="audio/mpeg", ext="mp3")
