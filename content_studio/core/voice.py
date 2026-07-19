"""Voice enrollment and narration synthesis.

`VoiceStudio` is the single entry point the pipeline uses to (a) enroll the
user's voice from a recording and (b) turn narration text into audio in that
voice. It chooses a concrete provider based on settings and availability:

    auto  →  the best available cloning provider, else a hosted voice, else silence
    xtts / elevenlabs / together / silence  →  force a specific provider

The user's recording is stored as a :class:`VoiceProfile` (JSON on disk) so it
can be reused across many videos without re-uploading.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from content_studio.config import Settings, get_settings
from content_studio.core.localization import detect_language
from content_studio.core.models import Scene
from content_studio.providers.tts_base import SynthesisResult, TTSProvider, VoiceProfile
from content_studio.providers.tts_providers import (
    ElevenLabsProvider,
    SilenceProvider,
    TogetherTTSProvider,
    XTTSProvider,
)
from content_studio.utils.logging import get_logger

log = get_logger("voice")


class VoiceStudio:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        # Registry in preference order for "auto" (cloning first).
        self._registry: Dict[str, TTSProvider] = {
            "xtts": XTTSProvider(self.settings),
            "elevenlabs": ElevenLabsProvider(self.settings),
            "together": TogetherTTSProvider(self.settings),
            "silence": SilenceProvider(),
        }

    # -- provider selection ---------------------------------------------
    def select_provider(self, prefer_cloning: bool = True) -> TTSProvider:
        choice = self.settings.voice_provider.lower()
        if choice != "auto" and choice in self._registry:
            provider = self._registry[choice]
            if provider.is_available():
                return provider
            log.warning("Requested voice provider '%s' unavailable; falling back", choice)

        order: List[str] = (
            ["elevenlabs", "xtts", "together", "silence"]
            if prefer_cloning
            else ["together", "elevenlabs", "xtts", "silence"]
        )
        for key in order:
            provider = self._registry[key]
            if provider.is_available():
                if prefer_cloning and not provider.supports_cloning() and key != "silence":
                    # keep looking for a cloning provider, but remember this one
                    continue
                return provider
        # If nothing cloning was found, accept any available provider.
        for key in order:
            if self._registry[key].is_available():
                return self._registry[key]
        return self._registry["silence"]

    # -- enrollment ------------------------------------------------------
    def enroll(
        self,
        name: str,
        recording_path: Path,
        *,
        language: str = "ar",
        description: str = "",
    ) -> VoiceProfile:
        """Register the user's voice from a recording (wav/mp3/m4a).

        Cloud providers that need a pre-registered voice id (ElevenLabs) are
        primed here so later synthesis is fast.
        """

        recording_path = Path(recording_path)
        if not recording_path.exists():
            raise FileNotFoundError(f"Voice recording not found: {recording_path}")

        profile = VoiceProfile(
            name=name,
            language=language,
            reference_audio=recording_path,
            provider=self.settings.voice_provider,
            description=description,
        )

        provider = self.select_provider(prefer_cloning=True)
        if isinstance(provider, ElevenLabsProvider) and provider.is_available():
            try:  # pragma: no cover - network path
                profile.provider_voice_id = provider.clone_voice(name, recording_path)
                profile.provider = "elevenlabs"
                log.info("Cloned voice '%s' on ElevenLabs (id=%s)", name, profile.provider_voice_id)
            except Exception as exc:
                log.warning("ElevenLabs cloning failed, will clone at synth time (%s)", exc)
        else:
            log.info("Enrolled voice '%s' for provider '%s'", name, provider.name)
        return profile

    def save_profile(self, profile: VoiceProfile, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(profile.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def load_profile(self, path: Path) -> VoiceProfile:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return VoiceProfile.from_dict(data)

    # -- synthesis -------------------------------------------------------
    def synthesize(
        self,
        text: str,
        out_path: Path,
        *,
        language: Optional[str] = None,
        voice: Optional[VoiceProfile] = None,
    ) -> SynthesisResult:
        language = language or (voice.language if voice else None) or detect_language(text)
        provider = self.select_provider(prefer_cloning=bool(voice))
        log.info("Synthesizing %s chars with '%s' (%s)", len(text), provider.name, language)
        return provider.synthesize(text, Path(out_path), language=language, voice=voice)

    def narrate_scenes(
        self,
        scenes: List[Scene],
        out_dir: Path,
        *,
        language: str = "ar",
        voice: Optional[VoiceProfile] = None,
    ) -> List[SynthesisResult]:
        """Synthesize each scene's narration and update its duration/audio path."""

        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        results: List[SynthesisResult] = []
        for scene in scenes:
            audio_path = out_dir / f"scene_{scene.index:02d}.wav"
            text = scene.narration.strip() or scene.on_screen_text.strip() or "."
            result = self.synthesize(text, audio_path, language=language, voice=voice)
            scene.audio_path = result.audio_path
            if result.duration > 0:
                # leave a small tail so speech doesn't feel clipped
                scene.duration = round(result.duration + 0.4, 2)
            results.append(result)
        return results
