"""Platform presets — the exact dimensions and pacing each network expects.

Getting aspect ratio and safe-margins right is most of what makes output look
"professional" on Instagram/TikTok, so these are treated as first-class config.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Tuple


@dataclass(frozen=True)
class Preset:
    key: str
    human_name: str
    width: int
    height: int
    fps: int = 30
    # Fraction of height kept clear at top/bottom for platform UI (safe zone).
    safe_top: float = 0.14
    safe_bottom: float = 0.18
    max_seconds: int = 90
    caption_scale: float = 1.0

    @property
    def aspect(self) -> Tuple[int, int]:
        return (self.width, self.height)

    @property
    def is_vertical(self) -> bool:
        return self.height > self.width


# Canonical, up-to-date social formats.
PRESETS: Dict[str, Preset] = {
    "instagram_reel": Preset("instagram_reel", "Instagram Reel", 1080, 1920, 30, max_seconds=90),
    "instagram_story": Preset("instagram_story", "Instagram Story", 1080, 1920, 30, max_seconds=60),
    "instagram_post": Preset("instagram_post", "Instagram Post (square)", 1080, 1080, 30, safe_top=0.08, safe_bottom=0.08, max_seconds=60),
    "instagram_portrait": Preset("instagram_portrait", "Instagram Portrait (4:5)", 1080, 1350, 30, max_seconds=60),
    "tiktok": Preset("tiktok", "TikTok", 1080, 1920, 30, max_seconds=180),
    "youtube_short": Preset("youtube_short", "YouTube Short", 1080, 1920, 30, max_seconds=60),
    "youtube_landscape": Preset("youtube_landscape", "YouTube (16:9)", 1920, 1080, 30, safe_top=0.06, safe_bottom=0.06, max_seconds=600),
    "linkedin": Preset("linkedin", "LinkedIn (square)", 1080, 1080, 30, safe_top=0.08, safe_bottom=0.08),
}

# Friendly aliases.
_ALIASES = {
    "reel": "instagram_reel",
    "reels": "instagram_reel",
    "instagram": "instagram_reel",
    "ig": "instagram_reel",
    "story": "instagram_story",
    "post": "instagram_post",
    "square": "instagram_post",
    "shorts": "youtube_short",
    "youtube": "youtube_short",
    "yt": "youtube_short",
}


def get_preset(key: str) -> Preset:
    key = (key or "instagram_reel").strip().lower()
    key = _ALIASES.get(key, key)
    if key not in PRESETS:
        raise KeyError(
            f"Unknown platform preset '{key}'. Available: {', '.join(sorted(PRESETS))}"
        )
    return PRESETS[key]


def list_presets() -> Dict[str, Preset]:
    return dict(PRESETS)
