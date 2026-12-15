"""Gemini speech models through Vertex AI. Switch on with TTS_PROVIDER=gemini.

Hungarian support of these models is not confirmed; run the model comparison first.
The model returns raw 16-bit PCM at 24 kHz, which is wrapped as WAV here.
"""

from __future__ import annotations

import io
import wave

from .base import Audio


class GeminiSynthesizer:
    def __init__(self, project_id: str, location: str, model: str, voice: str) -> None:
        from google import genai

        self._genai = genai
        self._client = genai.Client(vertexai=True, project=project_id or None, location=location)
        self._model = model
        self._voice = voice
        self.identity = f"gemini-{model}-{voice}"

    def synthesize(self, text: str, language: str) -> Audio:
        types = self._genai.types
        response = self._client.models.generate_content(
            model=self._model,
            contents=text,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=self._voice)
                    )
                ),
            ),
        )
        pcm = response.candidates[0].content.parts[0].inline_data.data
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(pcm)
        return Audio(data=buffer.getvalue(), mime="audio/wav", ext="wav")
