"""Language and bidirectional-text helpers.

Arabic and English are first-class. Arabic requires two things that Latin text
does not: contextual letter *shaping* (joining forms) and *visual reordering*
for right-to-left display. When the optional ``arabic-reshaper`` and
``python-bidi`` packages are installed we do this properly; otherwise we fall
back gracefully so the rest of the pipeline never breaks.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Dict

# Human-readable names + native names for the languages we officially support.
LANGUAGE_NAMES: Dict[str, Dict[str, str]] = {
    "ar": {"english": "Arabic", "native": "العربية"},
    "en": {"english": "English", "native": "English"},
    "fr": {"english": "French", "native": "Français"},
    "es": {"english": "Spanish", "native": "Español"},
    "ur": {"english": "Urdu", "native": "اردو"},
    "hi": {"english": "Hindi", "native": "हिन्दी"},
}

# Scripts that render right-to-left.
_RTL_LANGS = {"ar", "ur", "fa", "he"}


@dataclass(frozen=True)
class LanguageInfo:
    code: str
    english_name: str
    native_name: str
    is_rtl: bool


def resolve_language(code: str) -> LanguageInfo:
    """Return metadata for a (possibly messy) language code."""

    code = (code or "en").strip().lower()[:2]
    names = LANGUAGE_NAMES.get(code, {"english": code.upper(), "native": code.upper()})
    return LanguageInfo(
        code=code,
        english_name=names["english"],
        native_name=names["native"],
        is_rtl=code in _RTL_LANGS,
    )


def is_rtl(code: str) -> bool:
    return resolve_language(code).is_rtl


def contains_arabic(text: str) -> bool:
    """True if the string contains any Arabic-script character."""

    for ch in text:
        if "؀" <= ch <= "ۿ" or "ݐ" <= ch <= "ݿ":
            return True
    return False


def detect_language(text: str) -> str:
    """Very small heuristic language detector (ar vs en).

    Good enough to pick a rendering direction / voice when the caller did not
    specify one. Not a substitute for a real detector on exotic input.
    """

    if not text:
        return "en"
    arabic = sum(1 for ch in text if "؀" <= ch <= "ۿ")
    latin = sum(1 for ch in text if "a" <= ch.lower() <= "z")
    if arabic > latin:
        return "ar"
    return "en"


def shape_for_display(text: str, language: str | None = None) -> str:
    """Prepare text for correct visual rendering (esp. Arabic on a canvas).

    Image/video libraries such as Pillow draw glyphs left-to-right in logical
    order, which mangles Arabic. This reshapes + reorders the string so it
    displays correctly. For LTR text (or when the libs are unavailable) the
    input is returned unchanged.
    """

    lang = language or detect_language(text)
    if not is_rtl(lang) and not contains_arabic(text):
        return text

    try:  # pragma: no cover - depends on optional deps
        import arabic_reshaper
        from bidi.algorithm import get_display

        reshaped = arabic_reshaper.reshape(text)
        return get_display(reshaped)
    except Exception:  # pragma: no cover
        # Graceful fallback: at least reverse RTL runs so words aren't backwards.
        return text


def normalize(text: str) -> str:
    """Normalise unicode (NFC) and collapse whitespace."""

    text = unicodedata.normalize("NFC", text or "")
    return " ".join(text.split())
