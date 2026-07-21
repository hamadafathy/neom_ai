"""Text-to-image generation for scene visuals.

Wraps the Together FLUX client, snaps requested sizes to FLUX-friendly
multiples, adds a reusable "professional look" style layer, and writes images
to disk. When Together is unavailable (offline/no key) it renders a clean
gradient placeholder so the downstream video still assembles.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from content_studio.core.models import Scene
from content_studio.providers.together_client import (
    GeneratedImage,
    TogetherClient,
    TogetherError,
)
from content_studio.templates.presets import Preset
from content_studio.utils import files as fileutils
from content_studio.utils.logging import get_logger

log = get_logger("t2i")

# A style suffix that nudges FLUX toward polished, ad-grade frames.
STYLE_SUFFIX = (
    "professional commercial photography, cinematic lighting, high dynamic range, "
    "sharp focus, ultra detailed, 8k, trending on social media, colour graded"
)

NEGATIVE = (
    "low quality, blurry, watermark, text, logo, distorted, deformed, "
    "extra limbs, jpeg artifacts, cluttered"
)


def _snap(value: int, multiple: int = 64, lo: int = 512, hi: int = 1440) -> int:
    value = max(lo, min(hi, value))
    return int(round(value / multiple) * multiple)


class TextToImage:
    def __init__(self, client: Optional[TogetherClient] = None):
        self.client = client or TogetherClient()

    def _dims_for(self, preset: Preset) -> tuple[int, int]:
        """Pick a FLUX-friendly resolution matching the preset's aspect ratio."""

        w, h = preset.width, preset.height
        if h >= w:  # portrait / square
            gh = _snap(1440 if h > w else 1024)
            gw = _snap(int(gh * w / h))
        else:  # landscape
            gw = _snap(1440)
            gh = _snap(int(gw * h / w))
        return gw, gh

    def render_scene(
        self,
        scene: Scene,
        preset: Preset,
        out_dir: Path,
        *,
        style: str = STYLE_SUFFIX,
        seed: Optional[int] = None,
    ) -> Path:
        prompt = f"{scene.image_prompt.strip()}. {style}".strip(". ")
        gw, gh = self._dims_for(preset)
        path = Path(out_dir) / f"scene_{scene.index:02d}.png"

        try:
            img: GeneratedImage = self.client.generate_image(
                prompt,
                width=gw,
                height=gh,
                seed=seed,
                negative_prompt=NEGATIVE,
            )
            fileutils.write_bytes(path, img.data)
            log.info("Rendered scene %s (%sx%s)", scene.index, gw, gh)
        except TogetherError as exc:
            log.warning("Image gen unavailable for scene %s (%s); placeholder", scene.index, exc)
            _write_placeholder(path, gw, gh, scene.on_screen_text or scene.image_prompt)
        scene.image_path = path
        return path

    def render_all(
        self,
        scenes: List[Scene],
        preset: Preset,
        out_dir: Path,
        *,
        style: str = STYLE_SUFFIX,
        base_seed: Optional[int] = None,
    ) -> List[Path]:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        paths: List[Path] = []
        for scene in scenes:
            seed = None if base_seed is None else base_seed + scene.index
            paths.append(self.render_scene(scene, preset, out_dir, style=style, seed=seed))
        return paths


def _write_placeholder(path: Path, width: int, height: int, label: str) -> None:
    """Render a tasteful gradient placeholder using Pillow (or a stub file)."""

    try:
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (width, height))
        top = (18, 22, 40)
        bottom = (10, 90, 78)
        px = img.load()
        for y in range(height):
            t = y / max(1, height - 1)
            px_row = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            for x in range(width):
                px[x, y] = px_row
        draw = ImageDraw.Draw(img)
        draw.rectangle([40, 40, width - 40, height - 40], outline=(255, 255, 255), width=3)
        img.save(path)
    except Exception:  # pragma: no cover - Pillow missing
        fileutils.write_bytes(path, b"")
