"""
Content Studio — a strong AI agent for social-media content creation.

Pipeline:  brief/topic  →  script (LLM)  →  scene images (text-to-image)
           →  voiceover (your cloned voice)  →  talking avatar (lip-sync)
           →  professionally composed video (Reels / Story / Post).

Primary model provider is Together.ai (LLM + FLUX image generation). Voice
cloning and lip-sync are pluggable so you can run fully local (open source) or
via managed cloud APIs. Arabic and English are first-class, bidirectional
languages throughout.
"""

from content_studio.config import Settings, get_settings

__all__ = ["Settings", "get_settings", "__version__"]

__version__ = "0.1.0"
