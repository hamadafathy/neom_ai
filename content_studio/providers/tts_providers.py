"""Concrete voice/TTS providers.

* :class:`XTTSProvider` — local, open-source Coqui XTTS-v2. Clones a voice from
  a short reference sample; supports Arabic and English. Needs a GPU-ish box
  and the ``TTS`` package, so it degrades gracefully when absent.
* :class:`ElevenLabsProvider` — cloud voice cloning. Enroll once to get a voice
  id, then synthesize multilingual speech. Great quality, needs an API key.
* :class:`TogetherTTSProvider` — Together.ai hosted TTS (Cartesia Sonic). Not a
  clone of the user's voice, but a fast professional voice option.
* :class:`SilenceProvider` — always-available fallback that writes silent WAV
  sized to the text so the video timeline is still correct offline.
"""

from __future__ import annotations

import struct
import wave
from pathlib import Path
from typing import Optional

from content_studio.config import Settings, get_settings
from content_studio.providers.tts_base import (
    SynthesisResult,
    TTSProvider,
    VoiceProfile,
)
from content_studio.utils import files as fileutils
from content_studio.utils.http import request_bytes
from content_studio.utils.logging import get_logger

log = get_logger("tts")


def _wav_duration(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate() or 1
            return frames / float(rate)
    except Exception:
        return 0.0


def _estimate_duration(text: str, language: str) -> float:
    """Estimate speech length. Arabic ~ 2.3 words/sec, English ~ 2.6 words/sec."""

    words = max(1, len(text.split()))
    wps = 2.3 if language.startswith("ar") else 2.6
    return max(1.2, words / wps)


# --------------------------------------------------------------------------
class SilenceProvider(TTSProvider):
    """Fallback that emits silence of the estimated duration (never fails)."""

    name = "silence"

    def is_available(self) -> bool:
        return True

    def supports_cloning(self) -> bool:
        return False

    def synthesize(self, text, out_path, *, language="ar", voice=None) -> SynthesisResult:
        duration = _estimate_duration(text, language)
        _write_silence(Path(out_path), duration)
        return SynthesisResult(
            audio_path=Path(out_path),
            duration=duration,
            provider=self.name,
            warnings=["Used silent placeholder audio (no TTS provider available)."],
        )


def _write_silence(path: Path, seconds: float, rate: int = 24000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(seconds * rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        silence = struct.pack("<h", 0) * n
        wf.writeframes(silence)


# --------------------------------------------------------------------------
class XTTSProvider(TTSProvider):
    """Local Coqui XTTS-v2 voice cloning (open source)."""

    name = "xtts"

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self._model = None

    def is_available(self) -> bool:
        try:
            import TTS  # noqa: F401

            return True
        except Exception:
            return False

    def supports_cloning(self) -> bool:
        return True

    def _load(self):  # pragma: no cover - heavy optional path
        if self._model is None:
            from TTS.api import TTS as CoquiTTS

            self._model = CoquiTTS("tts_models/multilingual/multi-dataset/xtts_v2")
        return self._model

    def synthesize(self, text, out_path, *, language="ar", voice=None) -> SynthesisResult:  # pragma: no cover
        out_path = Path(out_path)
        model = self._load()
        speaker_wav = str(voice.reference_audio) if voice and voice.reference_audio else None
        lang = "ar" if language.startswith("ar") else language[:2]
        if speaker_wav:
            model.tts_to_file(text=text, speaker_wav=speaker_wav, language=lang, file_path=str(out_path))
        else:
            model.tts_to_file(text=text, language=lang, file_path=str(out_path))
        return SynthesisResult(
            audio_path=out_path, duration=_wav_duration(out_path), provider=self.name
        )


# --------------------------------------------------------------------------
class ElevenLabsProvider(TTSProvider):
    """Cloud voice cloning + multilingual TTS via ElevenLabs."""

    name = "elevenlabs"
    MULTILINGUAL_MODEL = "eleven_multilingual_v2"

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()

    def is_available(self) -> bool:
        return self.settings.has_elevenlabs

    def supports_cloning(self) -> bool:
        return True

    def clone_voice(self, name: str, sample_path: Path) -> str:
        """Register a cloned voice from a sample and return its voice id."""

        import requests  # local import; requests already a dependency

        url = f"{self.settings.elevenlabs_base_url.rstrip('/')}/v1/voices/add"
        with open(sample_path, "rb") as fh:
            resp = requests.post(
                url,
                headers={"xi-api-key": self.settings.elevenlabs_api_key},
                data={"name": name},
                files={"files": (Path(sample_path).name, fh, "audio/mpeg")},
                timeout=self.settings.request_timeout,
            )
        resp.raise_for_status()
        return resp.json()["voice_id"]

    def synthesize(self, text, out_path, *, language="ar", voice=None) -> SynthesisResult:
        out_path = Path(out_path)
        voice_id = None
        if voice and voice.provider_voice_id:
            voice_id = voice.provider_voice_id
        elif voice and voice.reference_audio and Path(voice.reference_audio).exists():
            voice_id = self.clone_voice(voice.name, Path(voice.reference_audio))
            if voice:
                voice.provider_voice_id = voice_id
        # Fall back to a stock multilingual voice id when nothing was cloned.
        voice_id = voice_id or "EXAVITQu4vr4xnSDxMaL"

        url = (
            f"{self.settings.elevenlabs_base_url.rstrip('/')}"
            f"/v1/text-to-speech/{voice_id}"
        )
        audio = request_bytes(
            "POST",
            url,
            headers={
                "xi-api-key": self.settings.elevenlabs_api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            json_body={
                "text": text,
                "model_id": self.MULTILINGUAL_MODEL,
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.85},
            },
            timeout=self.settings.request_timeout,
            max_retries=self.settings.max_retries,
        )
        mp3_path = out_path.with_suffix(".mp3")
        fileutils.write_bytes(mp3_path, audio)
        wav_path = _to_wav(mp3_path, out_path)
        return SynthesisResult(
            audio_path=wav_path, duration=_wav_duration(wav_path), provider=self.name
        )


# --------------------------------------------------------------------------
class TogetherTTSProvider(TTSProvider):
    """Hosted TTS on Together.ai (professional voice, not a personal clone)."""

    name = "together"

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()

    def is_available(self) -> bool:
        return self.settings.has_together

    def supports_cloning(self) -> bool:
        return False

    def synthesize(self, text, out_path, *, language="ar", voice=None) -> SynthesisResult:
        out_path = Path(out_path)
        url = f"{self.settings.together_base_url.rstrip('/')}/audio/generations"
        audio = request_bytes(
            "POST",
            url,
            headers={
                "Authorization": f"Bearer {self.settings.together_api_key}",
                "Content-Type": "application/json",
            },
            json_body={
                "model": self.settings.together_tts_model,
                "input": text,
                "voice": "friendly",
                "response_format": "wav",
            },
            timeout=self.settings.request_timeout,
            max_retries=self.settings.max_retries,
        )
        fileutils.write_bytes(out_path, audio)
        return SynthesisResult(
            audio_path=out_path, duration=_wav_duration(out_path), provider=self.name
        )


def _to_wav(src: Path, dst: Path) -> Path:
    """Convert an audio file to WAV using pydub/ffmpeg; fall back to the source."""

    try:  # pragma: no cover - depends on ffmpeg
        from pydub import AudioSegment

        seg = AudioSegment.from_file(src)
        dst = dst.with_suffix(".wav")
        seg.export(dst, format="wav")
        return dst
    except Exception:
        return src
