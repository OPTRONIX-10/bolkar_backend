"""Speech to text through Sarvam AI, built for Indian languages and code-mixing."""

import io
import logging
import wave

import httpx
import numpy as np

from ..config import Settings

log = logging.getLogger(__name__)
URL = "https://api.sarvam.ai/speech-to-text"
MIN_SPEECH_SNR_DB = 6.0


class SpeechToText:
    def __init__(self, settings: Settings):
        self._key = settings.sarvam_key

    @property
    def enabled(self) -> bool:
        return bool(self._key)

    def transcribe(self, wav: bytes) -> dict:
        """`noisy` means the audio must not be used: the citizen is asked to repeat."""
        if speech_to_noise(wav) < MIN_SPEECH_SNR_DB:
            return {"text": "", "noisy": True, "confidence": None}
        try:
            response = httpx.post(
                URL, timeout=15, headers={"api-subscription-key": self._key},
                files={"file": ("speech.wav", wav, "audio/wav")},
                data={"model": "saaras:v4", "mode": "codemix", "language_code": "unknown"},
            )
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as error:
            log.warning("Speech service failed: %s", type(error).__name__)
            return {"text": "", "noisy": True, "confidence": None}
        # The service reports confidence in the detected language, not in the words.
        return {"text": body.get("transcript") or "", "noisy": False, "confidence": body.get("language_probability")}


def speech_to_noise(wav: bytes) -> float:
    """Decibels between the loud (speech) and quiet (room) parts of 16-bit mono audio."""
    with wave.open(io.BytesIO(wav)) as audio:
        if audio.getsampwidth() != 2 or audio.getnchannels() != 1:
            raise ValueError("expected 16-bit mono WAV")
        rate, samples = audio.getframerate(), np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
    frame = max(1, rate // 50)
    count = len(samples) // frame
    if count < 5:
        return 0.0
    energy = np.sqrt((samples[:count * frame].reshape(count, frame).astype(np.float64) ** 2).mean(axis=1)) + 1
    return float(20 * np.log10(np.percentile(energy, 90) / np.percentile(energy, 10)))
