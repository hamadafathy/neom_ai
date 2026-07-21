"""ContentStudioAgent — the brain that runs the full pipeline.

    brief  →  script (LLM)  →  scene images (FLUX)  →  voiceover (your voice)
           →  optional talking avatar (lip-sync)  →  composed video

Every stage is resilient: a missing API key or optional dependency downgrades
that stage (placeholder image, silent audio, static avatar, storyboard) and
records a warning instead of crashing, so a run always returns a result you can
inspect and iterate on.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from content_studio.config import Settings, get_settings
from content_studio.core.avatar import AvatarStudio
from content_studio.core.models import VideoResult, VideoScript
from content_studio.core.script_writer import ScriptWriter
from content_studio.core.text_to_image import TextToImage
from content_studio.core.video_composer import VideoComposer
from content_studio.core.voice import VoiceStudio
from content_studio.providers.tts_base import VoiceProfile
from content_studio.providers.together_client import TogetherClient
from content_studio.templates.presets import Preset, get_preset
from content_studio.utils import files as fileutils
from content_studio.utils.logging import get_logger

log = get_logger("agent")


@dataclass
class VideoRequest:
    """A single content-generation request."""

    brief: str
    language: str = "ar"
    platform: str = "instagram_reel"
    duration: int = 20
    tone: str = "energetic and inspiring"
    scene_count: Optional[int] = None

    # Voice
    voice_profile: Optional[VoiceProfile] = None
    voice_recording: Optional[Path] = None  # enroll on the fly from a recording

    # Avatar
    use_avatar: bool = False
    avatar_image: Optional[Path] = None       # existing portrait to animate
    avatar_description: Optional[str] = None   # or generate one from a description

    # Extras
    music_path: Optional[Path] = None
    caption_position: str = "lower"
    seed: Optional[int] = None
    brand_name: str = ""


@dataclass
class PipelineHooks:
    """Optional progress callbacks (used by the API/CLI to stream status)."""

    on_stage: Optional[callable] = None

    def stage(self, name: str, detail: str = "") -> None:
        log.info("▶ %s %s", name, detail)
        if self.on_stage:
            try:
                self.on_stage(name, detail)
            except Exception:
                pass


class ContentStudioAgent:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.together = TogetherClient(self.settings)
        self.script_writer = ScriptWriter(self.together)
        self.t2i = TextToImage(self.together)
        self.voice = VoiceStudio(self.settings)
        self.avatar = AvatarStudio(self.settings, self.together)
        self.composer = VideoComposer(brand_color=self.settings.brand_primary_color)

    # -- individual stages (also usable à la carte) ----------------------
    def write_script(self, req: VideoRequest) -> VideoScript:
        return self.script_writer.write(
            req.brief,
            language=req.language,
            platform=req.platform,
            duration=req.duration,
            tone=req.tone,
            scene_count=req.scene_count,
            brand_name=req.brand_name or self.settings.brand_name,
        )

    # -- the full run ----------------------------------------------------
    def generate_video(
        self, req: VideoRequest, hooks: Optional[PipelineHooks] = None
    ) -> VideoResult:
        hooks = hooks or PipelineHooks()
        self.settings.ensure_dirs()
        warnings: List[str] = []

        preset: Preset = get_preset(req.platform)
        req.duration = min(req.duration, preset.max_seconds)

        # 1) Script -------------------------------------------------------
        hooks.stage("script", f"{req.language} · {preset.human_name}")
        script = self.write_script(req)
        run_dir = fileutils.new_run_dir(self.settings.output_dir, script.title or req.brief)
        fileutils.write_json(run_dir / "script.json", script.to_dict())

        # 2) Voice enrollment (optional) ---------------------------------
        voice_profile = req.voice_profile
        if voice_profile is None and req.voice_recording:
            hooks.stage("voice-enroll", str(req.voice_recording))
            voice_profile = self.voice.enroll(
                name="user_voice",
                recording_path=Path(req.voice_recording),
                language=req.language,
            )
            self.voice.save_profile(voice_profile, run_dir / "voice_profile.json")

        # 3) Images -------------------------------------------------------
        hooks.stage("images", f"{len(script.scenes)} scenes")
        self.t2i.render_all(
            script.scenes, preset, run_dir / "images", base_seed=req.seed
        )

        # 4) Voiceover ----------------------------------------------------
        hooks.stage("voiceover", voice_profile.name if voice_profile else "default voice")
        synth_results = self.voice.narrate_scenes(
            script.scenes, run_dir / "audio", language=req.language, voice=voice_profile
        )
        for r in synth_results:
            warnings.extend(r.warnings)

        # 5) Avatar + lip-sync (optional) --------------------------------
        avatar_video: Optional[Path] = None
        if req.use_avatar:
            hooks.stage("avatar", "generating talking head")
            avatar_video = self._build_avatar(req, script, run_dir, warnings)

        # 6) Compose ------------------------------------------------------
        hooks.stage("compose", "rendering final video")
        video_path = self.composer.compose(
            script, preset, run_dir,
            music_path=Path(req.music_path) if req.music_path else None,
            avatar_video=avatar_video,
            caption_position=req.caption_position,
        )

        duration = round(sum(s.duration for s in script.scenes), 2)
        thumb = run_dir / "thumbnail.png"
        result = VideoResult(
            video_path=video_path,
            script=script,
            run_dir=run_dir,
            thumbnail_path=thumb if thumb.exists() else None,
            duration=duration,
            width=preset.width,
            height=preset.height,
            warnings=sorted(set(warnings)),
        )
        fileutils.write_json(run_dir / "result.json", result.to_dict())
        hooks.stage("done", str(video_path))
        return result

    def _build_avatar(self, req, script, run_dir, warnings) -> Optional[Path]:
        avatar_dir = run_dir / "avatar"
        avatar_dir.mkdir(exist_ok=True)

        # Get / make the portrait.
        if req.avatar_image and Path(req.avatar_image).exists():
            portrait = Path(req.avatar_image)
        else:
            desc = req.avatar_description or (
                "a friendly professional presenter, warm smile"
            )
            portrait = self.avatar.generate_avatar_image(desc, avatar_dir / "portrait.png")

        # Concatenate scene audio into a single narration track for the avatar.
        narration_audio = self._concat_audio(script, avatar_dir / "narration.wav")
        if narration_audio is None:
            warnings.append("No narration audio to drive the avatar; skipped lip-sync.")
            return None

        out = self.avatar.lip_sync(portrait, narration_audio, avatar_dir / "avatar_talk.mp4")
        if out is None:
            warnings.append(
                "Lip-sync unavailable (configure DID_API_KEY, SADTALKER_DIR or "
                "WAV2LIP_DIR); used a static avatar instead."
            )
        return out

    @staticmethod
    def _concat_audio(script, out_path: Path) -> Optional[Path]:
        paths = [s.audio_path for s in script.scenes if s.audio_path and Path(s.audio_path).exists()]
        if not paths:
            return None
        try:
            from pydub import AudioSegment

            combined = AudioSegment.empty()
            for p in paths:
                combined += AudioSegment.from_file(p)
            combined.export(out_path, format="wav")
            return out_path
        except Exception:
            # Fall back to just the first scene's audio.
            import shutil

            shutil.copyfile(paths[0], out_path)
            return out_path
