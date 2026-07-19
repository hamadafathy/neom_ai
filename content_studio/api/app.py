"""FastAPI application exposing the Content Studio agent.

Endpoints
---------
GET  /health              — provider/config status
GET  /presets             — available platform formats
POST /script              — generate a script only (fast, no media)
POST /voice/enroll        — enroll the user's voice from an uploaded recording
POST /generate            — run the full pipeline and return metadata + paths
GET  /download?path=...   — download a produced file from the output dir
"""

from __future__ import annotations

from pathlib import Path

from content_studio import __version__
from content_studio.agent.studio_agent import ContentStudioAgent, VideoRequest
from content_studio.api.schemas import (
    EnrollResponse,
    GenerateVideoRequest,
    HealthResponse,
    ScriptRequest,
)
from content_studio.config import get_settings
from content_studio.providers.tts_base import VoiceProfile
from content_studio.templates.presets import list_presets

try:
    from fastapi import FastAPI, File, Form, HTTPException, UploadFile
    from fastapi.responses import FileResponse
except Exception as exc:  # pragma: no cover
    raise RuntimeError(
        "FastAPI is required to run the API. Install with: pip install 'fastapi[all]'"
    ) from exc


app = FastAPI(
    title="Content Studio",
    version=__version__,
    description=(
        "AI agent that turns a brief into a professional social video: "
        "text→image, your cloned voice, talking avatars with lip-sync. "
        "Arabic & English first-class. Powered by Together.ai."
    ),
)

_agent: ContentStudioAgent | None = None


def get_agent() -> ContentStudioAgent:
    global _agent
    if _agent is None:
        _agent = ContentStudioAgent()
    return _agent


@app.get("/health", response_model=HealthResponse)
def health():
    settings = get_settings()
    together = get_agent().together.healthcheck() if settings.has_together else {"ok": False, "error": "no api key"}
    return HealthResponse(
        status="ok",
        version=__version__,
        settings=settings.summary(),
        together=together,
    )


@app.get("/presets")
def presets():
    return {
        key: {
            "name": p.human_name,
            "width": p.width,
            "height": p.height,
            "fps": p.fps,
            "max_seconds": p.max_seconds,
            "vertical": p.is_vertical,
        }
        for key, p in list_presets().items()
    }


@app.post("/script")
def script(req: ScriptRequest):
    agent = get_agent()
    vs = agent.script_writer.write(
        req.brief,
        language=req.language,
        platform=req.platform,
        duration=req.duration,
        tone=req.tone,
        scene_count=req.scene_count,
        brand_name=req.brand_name,
    )
    return vs.to_dict()


@app.post("/voice/enroll", response_model=EnrollResponse)
async def enroll_voice(
    name: str = Form("user_voice"),
    language: str = Form("ar"),
    file: UploadFile = File(...),
):
    settings = get_settings()
    settings.ensure_dirs()
    voices_dir = settings.output_dir / "voices"
    voices_dir.mkdir(parents=True, exist_ok=True)

    suffix = Path(file.filename or "sample.wav").suffix or ".wav"
    recording_path = voices_dir / f"{name}{suffix}"
    recording_path.write_bytes(await file.read())

    agent = get_agent()
    profile = agent.voice.enroll(name, recording_path, language=language)
    profile_path = voices_dir / f"{name}.json"
    agent.voice.save_profile(profile, profile_path)

    return EnrollResponse(
        profile_path=str(profile_path),
        provider=profile.provider,
        provider_voice_id=profile.provider_voice_id,
        message=f"Voice '{name}' enrolled. Reference it via voice_profile_path in /generate.",
    )


@app.post("/generate")
def generate(req: GenerateVideoRequest):
    agent = get_agent()

    voice_profile = None
    if req.voice_profile_path:
        try:
            voice_profile = agent.voice.load_profile(Path(req.voice_profile_path))
        except Exception as exc:
            raise HTTPException(400, f"Could not load voice profile: {exc}")

    vr = VideoRequest(
        brief=req.brief,
        language=req.language,
        platform=req.platform,
        duration=req.duration,
        tone=req.tone,
        scene_count=req.scene_count,
        voice_profile=voice_profile,
        voice_recording=Path(req.voice_recording_path) if req.voice_recording_path else None,
        use_avatar=req.use_avatar,
        avatar_image=Path(req.avatar_image_path) if req.avatar_image_path else None,
        avatar_description=req.avatar_description,
        music_path=Path(req.music_path) if req.music_path else None,
        caption_position=req.caption_position,
        seed=req.seed,
        brand_name=req.brand_name,
    )
    result = agent.generate_video(vr)
    return result.to_dict()


@app.get("/download")
def download(path: str):
    settings = get_settings()
    target = Path(path).resolve()
    out_root = settings.output_dir.resolve()
    # Prevent path traversal outside the output directory.
    if out_root not in target.parents and target != out_root:
        raise HTTPException(403, "Path is outside the output directory")
    if not target.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(str(target))
