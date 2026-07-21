"""Render burned-in captions as transparent PNG overlays (Arabic-aware).

Instagram/TikTok content lives or dies by legible captions. We draw them with
Pillow into an RGBA overlay the exact size of the video frame, with a soft
shadow/plate for contrast, correct RTL shaping for Arabic, and word wrapping.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

from content_studio.core.localization import is_rtl, shape_for_display
from content_studio.utils.logging import get_logger

log = get_logger("captions")

# Candidate fonts that ship on many systems and cover Arabic + Latin.
_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]


def _load_font(size: int, font_path: Optional[str] = None):
    from PIL import ImageFont

    paths = [font_path] if font_path else []
    paths += _FONT_CANDIDATES
    for p in paths:
        if p and Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap(draw, text: str, font, max_width: int) -> List[str]:
    words = text.split()
    if not words:
        return []
    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def render_caption_overlay(
    text: str,
    size: Tuple[int, int],
    *,
    language: str = "ar",
    font_path: Optional[str] = None,
    position: str = "lower",
    accent: str = "#00E5A0",
    font_scale: float = 1.0,
) -> Optional["object"]:
    """Return an RGBA PIL image (transparent) with the caption drawn on it.

    ``position`` is one of ``upper`` / ``center`` / ``lower``.
    Returns ``None`` if Pillow is unavailable (caller should skip captions).
    """

    try:
        from PIL import Image, ImageDraw
    except Exception:  # pragma: no cover - Pillow missing
        return None

    if not text.strip():
        return Image.new("RGBA", size, (0, 0, 0, 0))

    w, h = size
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_size = int(min(w, h) * 0.055 * font_scale)
    font = _load_font(font_size, font_path)
    max_text_width = int(w * 0.86)

    shaped = shape_for_display(text, language)
    lines = _wrap(draw, shaped, font, max_text_width)

    line_h = int(font_size * 1.35)
    block_h = line_h * len(lines)

    if position == "upper":
        y0 = int(h * 0.16)
    elif position == "center":
        y0 = (h - block_h) // 2
    else:  # lower
        y0 = int(h * 0.72) - block_h // 2

    rtl = is_rtl(language)
    for i, line in enumerate(lines):
        tw = draw.textlength(line, font=font)
        x = (w - tw) / 2  # centered looks best on Reels regardless of direction
        y = y0 + i * line_h
        # soft shadow / outline for legibility over any footage
        for dx, dy in ((-2, -2), (2, -2), (-2, 2), (2, 2), (0, 3)):
            draw.text((x + dx, y + dy), line, font=font, fill=(0, 0, 0, 210))
        draw.text((x, y), line, font=font, fill=(255, 255, 255, 255))

    # accent underline bar beneath the block
    try:
        bar_w = int(w * 0.12)
        bx = (w - bar_w) // 2
        by = y0 + block_h + int(font_size * 0.3)
        draw.rectangle([bx, by, bx + bar_w, by + max(4, font_size // 12)], fill=_hex_rgba(accent))
    except Exception:
        pass

    return overlay


def _hex_rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    hex_color = hex_color.lstrip("#")
    if len(hex_color) == 3:
        hex_color = "".join(c * 2 for c in hex_color)
    try:
        r, g, b = (int(hex_color[i : i + 2], 16) for i in (0, 2, 4))
    except Exception:
        r, g, b = (0, 229, 160)
    return (r, g, b, alpha)


def save_overlay(overlay, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    overlay.save(path)
    return path
