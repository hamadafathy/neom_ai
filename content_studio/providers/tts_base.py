"""Common interface for text-to-speech / voice-cloning back-ends.

Every voice provider implements :class:`TTSProvider`. This keeps the pipeline
agnostic to *how* audio is produced — local open-source cloning (XTTS), a cloud
cloning API (ElevenLabs), a hosted non-cloned voice (Together/Cartesia), or a
silent fallback — behind one small contract.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class VoiceProfile:
    """A speaker identity the user enrolled from a recording.

    ``reference_audio`` is a path to a clean sample of the user's voice (ideally
    6–30 seconds). ``provider_voice_id`` holds an id returned by a cloud provider
    after cloning (e.g. an ElevenLabs voice id), when applicable.
    """

    name: str
    language: str = "ar"
    reference_audio: Optional[Path] = None
    provider: str = "auto"
    provider_voice_id: Optional[str] = None
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "language": self.language,
            "reference_audio": str(self.reference_audio) if self.reference_audio else None,
            "provider": self.provider,
            "provider_voice_id": self.provider_voice_id,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VoiceProfile":
        ref = data.get("reference_audio")
        return cls(
            name=data["name"],
            language=data.get("language", "ar"),
            reference_audio=Path(ref) if ref else None,
            provider=data.get("provider", "auto"),
            provider_voice_id=data.get("provider_voice_id"),
            description=data.get("description", ""),
        )


@dataclass
class SynthesisResult:
    audio_path: Path
    duration: float = 0.0
    provider: str = ""
    warnings: list = field(default_factory=list)


class TTSProvider(abc.ABC):
    """Abstract voice back-end."""

    name: str = "base"

    @abc.abstractmethod
    def is_available(self) -> bool:
        """Cheap check for whether this provider can run right now."""

    @abc.abstractmethod
    def supports_cloning(self) -> bool:
        """Whether the provider can mimic a user's enrolled voice."""

    @abc.abstractmethod
    def synthesize(
        self,
        text: str,
        out_path: Path,
        *,
        language: str = "ar",
        voice: Optional[VoiceProfile] = None,
    ) -> SynthesisResult:
        """Render ``text`` to ``out_path`` (WAV) and return metadata."""
