"""Assemble scenes into a polished vertical video.

Uses MoviePy (which drives ffmpeg) when available. Each scene becomes a clip
that:

* fills the exact platform resolution (cover-crop, no letterboxing),
* has a subtle Ken Burns zoom for motion,
* carries its voiceover audio, and
* shows a burned-in caption inside the platform's safe zone.

Optionally a talking-avatar clip is inset in a corner, and background music is
mixed under the narration. Falls back to an ffmpeg-concat path, and finally to
writing a storyboard if no video tooling exists — so the pipeline always
returns *something* and never hard-crashes offline.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

from content_studio.core.captions import render_caption_overlay, save_overlay
from content_studio.core.models import Scene, VideoScript
from content_studio.templates.presets import Preset
from content_studio.utils import files as fileutils
from content_studio.utils.logging import get_logger

log = get_logger("compose")


class VideoComposer:
    def __init__(self, brand_color: str = "#00E5A0"):
        self.brand_color = brand_color

    def compose(
        self,
        script: VideoScript,
        preset: Preset,
        run_dir: Path,
        *,
        music_path: Optional[Path] = None,
        avatar_video: Optional[Path] = None,
        caption_position: str = "lower",
    ) -> Path:
        run_dir = Path(run_dir)
        out_path = run_dir / "final_video.mp4"

        if _moviepy_available():
            try:
                return self._compose_moviepy(
                    script, preset, run_dir, out_path,
                    music_path=music_path, avatar_video=avatar_video,
                    caption_position=caption_position,
                )
            except Exception as exc:  # pragma: no cover - depends on env
                log.warning("MoviePy composition failed (%s); trying ffmpeg", exc)

        if shutil.which("ffmpeg"):
            try:
                return self._compose_ffmpeg(script, preset, run_dir, out_path, music_path)
            except Exception as exc:  # pragma: no cover
                log.warning("ffmpeg composition failed (%s); writing storyboard", exc)

        return self._storyboard(script, preset, run_dir)

    # -- MoviePy path ----------------------------------------------------
    def _compose_moviepy(
        self, script, preset, run_dir, out_path, *, music_path, avatar_video, caption_position
    ) -> Path:  # pragma: no cover - requires moviepy+ffmpeg at runtime
        from moviepy.editor import (
            AudioFileClip,
            CompositeAudioClip,
            CompositeVideoClip,
            ImageClip,
            VideoFileClip,
            concatenate_videoclips,
        )

        W, H = preset.width, preset.height
        clips = []
        overlay_dir = run_dir / "overlays"
        overlay_dir.mkdir(exist_ok=True)

        for scene in script.scenes:
            duration = max(1.5, scene.duration)
            base = (
                ImageClip(str(scene.image_path))
                .set_duration(duration)
                .resize(height=H)
            )
            base = self._cover(base, W, H)
            base = base.resize(lambda t: 1 + 0.04 * t)  # gentle Ken Burns zoom
            base = base.set_position(("center", "center"))

            layers = [CompositeVideoClip([base], size=(W, H)).set_duration(duration)]

            caption_text = scene.on_screen_text or ""
            overlay_img = render_caption_overlay(
                caption_text, (W, H),
                language=script.language, position=caption_position,
                accent=self.brand_color,
                font_scale=preset.caption_scale,
            )
            if overlay_img is not None:
                ov_path = save_overlay(overlay_img, overlay_dir / f"cap_{scene.index:02d}.png")
                layers.append(ImageClip(str(ov_path)).set_duration(duration))

            scene_clip = CompositeVideoClip(layers, size=(W, H)).set_duration(duration)
            if scene.audio_path and Path(scene.audio_path).exists():
                try:
                    scene_clip = scene_clip.set_audio(AudioFileClip(str(scene.audio_path)))
                except Exception:
                    pass
            clips.append(scene_clip.crossfadein(0.25) if scene.index else scene_clip)

        video = concatenate_videoclips(clips, method="compose")

        # Optional talking-avatar inset (picture-in-picture).
        if avatar_video and Path(avatar_video).exists():
            try:
                av = VideoFileClip(str(avatar_video)).resize(width=int(W * 0.34))
                av = av.set_position((int(W * 0.62), int(H * 0.66)))
                video = CompositeVideoClip([video, av.set_duration(min(av.duration, video.duration))], size=(W, H))
            except Exception as exc:
                log.warning("Could not inset avatar (%s)", exc)

        # Background music, ducked under narration.
        if music_path and Path(music_path).exists():
            try:
                music = AudioFileClip(str(music_path)).volumex(0.12)
                music = music.set_duration(video.duration)
                narration = video.audio
                video = video.set_audio(
                    CompositeAudioClip([music, narration]) if narration else music
                )
            except Exception as exc:
                log.warning("Could not mix music (%s)", exc)

        video.write_videofile(
            str(out_path),
            fps=preset.fps,
            codec="libx264",
            audio_codec="aac",
            preset="medium",
            threads=4,
            logger=None,
        )
        self._write_thumbnail(script, run_dir)
        return out_path

    @staticmethod
    def _cover(clip, W, H):  # pragma: no cover - moviepy runtime
        """Scale+crop a clip to fully cover WxH without bars."""
        from moviepy.video.fx.all import crop

        if clip.w / clip.h > W / H:
            clip = clip.resize(height=H)
        else:
            clip = clip.resize(width=W)
        return crop(clip, width=W, height=H, x_center=clip.w / 2, y_center=clip.h / 2)

    # -- ffmpeg fallback -------------------------------------------------
    def _compose_ffmpeg(self, script, preset, run_dir, out_path, music_path) -> Path:  # pragma: no cover
        W, H = preset.width, preset.height
        concat_file = run_dir / "concat.txt"
        seg_dir = run_dir / "segments"
        seg_dir.mkdir(exist_ok=True)
        lines = []
        for scene in script.scenes:
            seg = seg_dir / f"seg_{scene.index:02d}.mp4"
            cmd = [
                "ffmpeg", "-y", "-loop", "1", "-i", str(scene.image_path),
            ]
            has_audio = scene.audio_path and Path(scene.audio_path).exists()
            if has_audio:
                cmd += ["-i", str(scene.audio_path)]
            vf = (
                f"scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},format=yuv420p"
            )
            cmd += ["-vf", vf, "-t", str(scene.duration), "-r", str(preset.fps)]
            if has_audio:
                cmd += ["-c:a", "aac", "-shortest"]
            cmd += ["-c:v", "libx264", str(seg)]
            subprocess.run(cmd, check=True, capture_output=True)
            lines.append(f"file '{seg.resolve()}'")
        concat_file.write_text("\n".join(lines), encoding="utf-8")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
             "-c", "copy", str(out_path)],
            check=True, capture_output=True,
        )
        self._write_thumbnail(script, run_dir)
        return out_path

    # -- last-resort storyboard -----------------------------------------
    def _storyboard(self, script: VideoScript, preset: Preset, run_dir: Path) -> Path:
        """No video tooling: emit a storyboard JSON describing the intended cut."""

        log.warning(
            "No MoviePy/ffmpeg available — writing a storyboard instead of an MP4. "
            "Install moviepy + ffmpeg to render the final video."
        )
        board = {
            "note": "Storyboard only. Install moviepy + ffmpeg to render MP4.",
            "resolution": [preset.width, preset.height],
            "fps": preset.fps,
            "script": script.to_dict(),
        }
        path = run_dir / "storyboard.json"
        fileutils.write_json(path, board)
        return path

    def _write_thumbnail(self, script: VideoScript, run_dir: Path) -> Optional[Path]:
        if not script.scenes or not script.scenes[0].image_path:
            return None
        try:
            shutil.copyfile(script.scenes[0].image_path, run_dir / "thumbnail.png")
            return run_dir / "thumbnail.png"
        except Exception:
            return None


def _moviepy_available() -> bool:
    try:
        import moviepy.editor  # noqa: F401

        return True
    except Exception:
        return False
