"""Pydantic request/response models for the API."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class GenerateVideoRequest(BaseModel):
    brief: str = Field(..., description="Topic or creative brief for the video")
    language: str = Field("ar", description="Narration language: 'ar' or 'en'")
    platform: str = Field("instagram_reel", description="Target platform preset")
    duration: int = Field(20, ge=5, le=180, description="Target length in seconds")
    tone: str = Field("energetic and inspiring")
    scene_count: Optional[int] = Field(None, ge=1, le=12)

    # voice
    voice_profile_path: Optional[str] = Field(
        None, description="Path to a saved voice profile JSON (from /voice/enroll)"
    )
    voice_recording_path: Optional[str] = Field(
        None, description="Path to a voice recording to clone on the fly"
    )

    # avatar
    use_avatar: bool = False
    avatar_image_path: Optional[str] = None
    avatar_description: Optional[str] = None

    # extras
    music_path: Optional[str] = None
    caption_position: str = Field("lower", description="upper | center | lower")
    seed: Optional[int] = None
    brand_name: str = ""


class ScriptRequest(BaseModel):
    brief: str
    language: str = "ar"
    platform: str = "instagram_reel"
    duration: int = 20
    tone: str = "energetic and inspiring"
    scene_count: Optional[int] = None
    brand_name: str = ""


class SceneOut(BaseModel):
    index: int
    narration: str
    on_screen_text: str
    image_prompt: str
    duration: float


class ScriptOut(BaseModel):
    title: str
    language: str
    platform: str
    hook: str
    caption: str
    hashtags: List[str]
    call_to_action: str
    music_mood: str
    scenes: List[SceneOut]


class VideoOut(BaseModel):
    video_path: str
    thumbnail_path: Optional[str]
    run_dir: str
    duration: float
    width: int
    height: int
    warnings: List[str]
    script: ScriptOut


class EnrollResponse(BaseModel):
    profile_path: str
    provider: str
    provider_voice_id: Optional[str] = None
    message: str


class HealthResponse(BaseModel):
    status: str
    version: str
    settings: dict
    together: dict
