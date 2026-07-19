"""Dataclasses shared across the pipeline (the 'domain model')."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


@dataclass
class Scene:
    """A single beat of the video: a line of narration + a visual."""

    index: int
    narration: str            # spoken text, in the target language
    on_screen_text: str       # short caption/hook overlaid on the frame
    image_prompt: str         # English prompt for the image model (FLUX)
    duration: float = 3.5     # seconds; refined later to match the voiceover
    image_path: Optional[Path] = None
    audio_path: Optional[Path] = None

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "narration": self.narration,
            "on_screen_text": self.on_screen_text,
            "image_prompt": self.image_prompt,
            "duration": self.duration,
            "image_path": str(self.image_path) if self.image_path else None,
            "audio_path": str(self.audio_path) if self.audio_path else None,
        }


@dataclass
class VideoScript:
    """A full content script produced by the LLM from a brief."""

    title: str
    language: str
    platform: str
    hook: str
    scenes: List[Scene]
    caption: str = ""              # the Instagram/social post caption
    hashtags: List[str] = field(default_factory=list)
    call_to_action: str = ""
    music_mood: str = "uplifting"

    @property
    def full_narration(self) -> str:
        return " ".join(s.narration for s in self.scenes)

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "language": self.language,
            "platform": self.platform,
            "hook": self.hook,
            "caption": self.caption,
            "hashtags": self.hashtags,
            "call_to_action": self.call_to_action,
            "music_mood": self.music_mood,
            "scenes": [s.to_dict() for s in self.scenes],
        }


@dataclass
class VideoResult:
    """The final artefact returned to the caller."""

    video_path: Path
    script: VideoScript
    run_dir: Path
    thumbnail_path: Optional[Path] = None
    duration: float = 0.0
    width: int = 1080
    height: int = 1920
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "video_path": str(self.video_path),
            "thumbnail_path": str(self.thumbnail_path) if self.thumbnail_path else None,
            "run_dir": str(self.run_dir),
            "duration": self.duration,
            "width": self.width,
            "height": self.height,
            "warnings": self.warnings,
            "script": self.script.to_dict(),
        }
