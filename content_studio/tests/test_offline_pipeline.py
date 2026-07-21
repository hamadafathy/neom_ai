"""Offline tests: the pipeline must run end-to-end with no API keys.

These exercise the resilient fallbacks (template script, placeholder images,
silent audio, storyboard/ffmpeg) so CI works without secrets or a GPU.
"""

from __future__ import annotations

import os

import pytest

# Force offline before importing settings-consuming modules.
os.environ["STUDIO_OFFLINE"] = "1"
os.environ["TOGETHER_API_KEY"] = ""

from content_studio.agent.studio_agent import ContentStudioAgent, VideoRequest  # noqa: E402
from content_studio.config import reset_settings_cache, get_settings  # noqa: E402
from content_studio.core.localization import (  # noqa: E402
    detect_language,
    is_rtl,
    resolve_language,
    shape_for_display,
)
from content_studio.templates.presets import get_preset  # noqa: E402


@pytest.fixture(autouse=True)
def _offline(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OFFLINE", "1")
    monkeypatch.setenv("TOGETHER_API_KEY", "")
    monkeypatch.setenv("STUDIO_OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("STUDIO_CACHE_DIR", str(tmp_path / "cache"))
    reset_settings_cache()
    yield
    reset_settings_cache()


def test_language_helpers():
    assert is_rtl("ar") is True
    assert is_rtl("en") is False
    assert resolve_language("AR").native_name == "العربية"
    assert detect_language("مرحبا بالعالم") == "ar"
    assert detect_language("hello world") == "en"
    # shaping must never raise, even without optional deps
    assert isinstance(shape_for_display("مرحبا", "ar"), str)


def test_presets_aspect_ratios():
    reel = get_preset("reel")
    assert (reel.width, reel.height) == (1080, 1920)
    assert reel.is_vertical
    square = get_preset("post")
    assert square.width == square.height


def test_script_fallback_arabic():
    agent = ContentStudioAgent()
    script = agent.script_writer.write("نصائح للإنتاجية", language="ar", scene_count=3)
    assert script.language == "ar"
    assert len(script.scenes) == 3
    assert script.hashtags
    assert all(s.image_prompt for s in script.scenes)


def test_full_pipeline_offline(tmp_path):
    agent = ContentStudioAgent()
    req = VideoRequest(
        brief="5 tips for morning productivity",
        language="en",
        platform="instagram_reel",
        duration=12,
        scene_count=3,
    )
    result = agent.generate_video(req)

    # A run directory with a script and images must exist.
    assert result.run_dir.exists()
    assert (result.run_dir / "script.json").exists()
    images = list((result.run_dir / "images").glob("*.png"))
    assert len(images) == 3
    # Audio (silent fallback) produced for each scene.
    audio = list((result.run_dir / "audio").glob("*.wav"))
    assert len(audio) == 3
    # Some final artefact was produced (mp4 or storyboard.json).
    assert result.video_path.exists()
    # Offline -> silent-audio warning should be surfaced.
    assert any("placeholder" in w.lower() or "silent" in w.lower() for w in result.warnings)


def test_settings_summary_redacts_keys(monkeypatch):
    monkeypatch.setenv("TOGETHER_API_KEY", "secret-value")
    reset_settings_cache()
    summary = get_settings().summary()
    assert summary["together_api_key"] == "set"
    assert "secret-value" not in str(summary)
