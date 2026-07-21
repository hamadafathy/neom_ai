"""Turn a short brief into a professional, platform-aware content script.

The LLM (via Together.ai) is prompted to return strict JSON describing the
hook, scenes (narration + on-screen caption + an English image prompt),
caption and hashtags. When Together is unavailable we fall back to a
deterministic template so the pipeline still produces something usable and the
rest of the code stays testable offline.
"""

from __future__ import annotations

import json
from typing import List, Optional

from content_studio.core.localization import resolve_language
from content_studio.core.models import Scene, VideoScript
from content_studio.providers.together_client import TogetherClient, TogetherError
from content_studio.templates.presets import get_preset
from content_studio.utils.logging import get_logger

log = get_logger("script")

_SYSTEM = """You are an award-winning short-form social video scriptwriter and \
creative director for Instagram Reels, TikTok and YouTube Shorts. You write \
punchy, scroll-stopping content for creators and brands. You are fully \
bilingual in Arabic and English and write natural, native-quality copy in \
whichever language is requested. You always return STRICT, VALID JSON only — \
no markdown, no commentary."""

_USER_TEMPLATE = """Create a {duration}-second {platform} video script.

TOPIC / BRIEF:
{brief}

REQUIREMENTS:
- Narration language: {language_name} ({language_code}). Write ALL "narration" \
and "on_screen_text" fields natively in this language.
- Keep every "image_prompt" in ENGLISH (image models perform best in English), \
cinematic and highly detailed, describing one clear visual per scene.
- {scene_count} scenes. Scene 1 must be a strong hook in the first 2 seconds.
- Tone: {tone}. Make it professional, modern and platform-native.
- End with a clear call to action.
{brand_line}

Return JSON with EXACTLY this shape:
{{
  "title": "short internal title",
  "hook": "the opening hook line (in {language_code})",
  "scenes": [
    {{
      "narration": "spoken line for this scene (in {language_code})",
      "on_screen_text": "very short caption to overlay (in {language_code})",
      "image_prompt": "detailed cinematic English image prompt"
    }}
  ],
  "caption": "engaging post caption (in {language_code})",
  "hashtags": ["#tag1", "#tag2"],
  "call_to_action": "final CTA line (in {language_code})",
  "music_mood": "one of: uplifting, cinematic, energetic, calm, corporate, luxury"
}}"""


class ScriptWriter:
    def __init__(self, client: Optional[TogetherClient] = None):
        self.client = client or TogetherClient()

    def write(
        self,
        brief: str,
        *,
        language: str = "ar",
        platform: str = "instagram_reel",
        duration: int = 20,
        tone: str = "energetic and inspiring",
        scene_count: Optional[int] = None,
        brand_name: str = "",
    ) -> VideoScript:
        preset = get_preset(platform)
        lang = resolve_language(language)
        if scene_count is None:
            # ~4s of screen time per scene feels natural for Reels.
            scene_count = max(3, min(8, round(duration / 4)))

        brand_line = (
            f"- Weave in the brand '{brand_name}' naturally (do not over-mention it)."
            if brand_name
            else ""
        )
        user = _USER_TEMPLATE.format(
            duration=duration,
            platform=preset.human_name,
            brief=brief.strip(),
            language_name=lang.english_name,
            language_code=lang.code,
            scene_count=scene_count,
            tone=tone,
            brand_line=brand_line,
        )

        raw: Optional[str] = None
        try:
            raw = self.client.complete_json(_SYSTEM, user, temperature=0.75)
            data = _loads_lenient(raw)
            return self._from_json(data, language=lang.code, platform=platform)
        except (TogetherError, ValueError, KeyError) as exc:
            log.warning("Falling back to template script (%s)", exc)
            return self._fallback(
                brief, lang.code, platform, scene_count, brand_name
            )

    # -- parsing ---------------------------------------------------------
    def _from_json(self, data: dict, *, language: str, platform: str) -> VideoScript:
        scenes_in = data.get("scenes") or []
        if not scenes_in:
            raise ValueError("script JSON had no scenes")
        scenes: List[Scene] = []
        for i, s in enumerate(scenes_in):
            scenes.append(
                Scene(
                    index=i,
                    narration=str(s.get("narration", "")).strip(),
                    on_screen_text=str(s.get("on_screen_text", "")).strip(),
                    image_prompt=str(s.get("image_prompt", "")).strip()
                    or "cinematic professional social media visual, high detail",
                )
            )
        return VideoScript(
            title=str(data.get("title", "Untitled")).strip(),
            language=language,
            platform=platform,
            hook=str(data.get("hook", "")).strip(),
            scenes=scenes,
            caption=str(data.get("caption", "")).strip(),
            hashtags=[str(h).strip() for h in (data.get("hashtags") or []) if h],
            call_to_action=str(data.get("call_to_action", "")).strip(),
            music_mood=str(data.get("music_mood", "uplifting")).strip() or "uplifting",
        )

    # -- offline fallback ------------------------------------------------
    def _fallback(
        self,
        brief: str,
        language: str,
        platform: str,
        scene_count: int,
        brand_name: str,
    ) -> VideoScript:
        is_ar = language == "ar"
        brief = brief.strip() or ("محتوى" if is_ar else "content")
        scenes: List[Scene] = []
        for i in range(scene_count):
            if is_ar:
                narration = f"{brief} — الجزء {i + 1}."
                caption = f"نقطة {i + 1}"
            else:
                narration = f"{brief} — point {i + 1}."
                caption = f"Point {i + 1}"
            scenes.append(
                Scene(
                    index=i,
                    narration=narration,
                    on_screen_text=caption,
                    image_prompt=(
                        f"cinematic professional visual illustrating '{brief}', "
                        "scene {n}, vivid colors, high detail, social media ready"
                    ).format(n=i + 1),
                )
            )
        hook = ("لا تفوّت هذا! " + brief) if is_ar else ("Don't scroll past this! " + brief)
        cta = ("تابعنا للمزيد" if is_ar else "Follow for more")
        caption = (f"{brief}\n\n{cta}")
        return VideoScript(
            title=brief[:40],
            language=language,
            platform=platform,
            hook=hook,
            scenes=scenes,
            caption=caption,
            hashtags=(["#ريلز", "#محتوى", "#انستقرام"] if is_ar else ["#reels", "#content", "#instagram"]),
            call_to_action=cta,
            music_mood="uplifting",
        )


def _loads_lenient(raw: str) -> dict:
    """Parse JSON that may be wrapped in code fences or have leading prose."""

    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        # drop a possible language tag on the first line
        if "\n" in raw:
            raw = raw.split("\n", 1)[1]
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1:
        raw = raw[start : end + 1]
    return json.loads(raw)
