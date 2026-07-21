"""Talking-avatar generation with lip-sync.

Given a portrait image (or a generated avatar) and a voiceover audio track,
produce a video of the avatar speaking with synced lips. Back-ends are
pluggable:

* ``did``       — D-ID cloud API (no local GPU needed; needs an API key).
* ``sadtalker`` — local SadTalker (expressive full-head talking avatar).
* ``wav2lip``   — local Wav2Lip (fast, mouth-only lip sync).
* ``none``      — disabled; the pipeline shows the static portrait instead.

Local engines are invoked as external processes if their repos are installed
(paths via env), so this module has no hard dependency on them.
"""

from __future__ import annotations

import base64
import os
import subprocess
import time
from pathlib import Path
from typing import Optional

from content_studio.config import Settings, get_settings
from content_studio.providers.together_client import TogetherClient, TogetherError
from content_studio.utils import files as fileutils
from content_studio.utils.http import request_json
from content_studio.utils.logging import get_logger

log = get_logger("avatar")


class AvatarError(RuntimeError):
    pass


class AvatarStudio:
    def __init__(self, settings: Optional[Settings] = None, together: Optional[TogetherClient] = None):
        self.settings = settings or get_settings()
        self.together = together or TogetherClient()

    # -- avatar image ----------------------------------------------------
    def generate_avatar_image(
        self,
        description: str,
        out_path: Path,
        *,
        width: int = 1024,
        height: int = 1024,
    ) -> Path:
        """Create a photoreal presenter portrait with FLUX from a description."""

        prompt = (
            f"professional studio portrait of {description}, looking at camera, "
            "neutral background, soft key light, shallow depth of field, "
            "photorealistic, high detail, upper body, centered face"
        )
        out_path = Path(out_path)
        try:
            img = self.together.generate_image(prompt, width=width, height=height)
            fileutils.write_bytes(out_path, img.data)
        except TogetherError as exc:
            log.warning("Avatar image generation unavailable (%s); placeholder", exc)
            from content_studio.core.text_to_image import _write_placeholder

            _write_placeholder(out_path, width, height, "avatar")
        return out_path

    # -- lip sync --------------------------------------------------------
    def _resolve_provider(self) -> str:
        choice = self.settings.lipsync_provider.lower()
        if choice != "auto":
            return choice
        if self.settings.has_did:
            return "did"
        if os.environ.get("SADTALKER_DIR"):
            return "sadtalker"
        if os.environ.get("WAV2LIP_DIR"):
            return "wav2lip"
        return "none"

    def lip_sync(
        self,
        avatar_image: Path,
        audio_path: Path,
        out_path: Path,
    ) -> Optional[Path]:
        """Return a talking-avatar video, or ``None`` if lip-sync is unavailable."""

        provider = self._resolve_provider()
        avatar_image = Path(avatar_image)
        audio_path = Path(audio_path)
        out_path = Path(out_path)
        log.info("Lip-sync via '%s'", provider)

        try:
            if provider == "did":
                return self._did(avatar_image, audio_path, out_path)
            if provider == "sadtalker":
                return self._sadtalker(avatar_image, audio_path, out_path)
            if provider == "wav2lip":
                return self._wav2lip(avatar_image, audio_path, out_path)
        except Exception as exc:  # keep the pipeline resilient
            log.warning("Lip-sync provider '%s' failed (%s); using static avatar", provider, exc)
            return None
        log.info("No lip-sync provider configured; using static avatar")
        return None

    # -- D-ID cloud ------------------------------------------------------
    def _did(self, avatar_image: Path, audio_path: Path, out_path: Path) -> Path:  # pragma: no cover - network
        if not self.settings.has_did:
            raise AvatarError("D-ID API key not configured")
        base = self.settings.did_base_url.rstrip("/")
        auth = base64.b64encode(f"{self.settings.did_api_key}:".encode()).decode()
        headers = {"Authorization": f"Basic {auth}", "Content-Type": "application/json"}

        img_b64 = base64.b64encode(Path(avatar_image).read_bytes()).decode()
        create = request_json(
            "POST",
            f"{base}/talks",
            headers=headers,
            json_body={
                "source_url": f"data:image/png;base64,{img_b64}",
                "script": {"type": "audio", "audio_url": self._upload_did_audio(audio_path, headers, base)},
            },
            timeout=self.settings.request_timeout,
            max_retries=2,
        )
        talk_id = create["id"]
        # poll for completion
        for _ in range(60):
            status = request_json("GET", f"{base}/talks/{talk_id}", headers=headers, max_retries=2)
            if status.get("status") == "done":
                from content_studio.utils.http import request_bytes

                data = request_bytes("GET", status["result_url"], max_retries=3)
                return fileutils.write_bytes(out_path, data)
            if status.get("status") == "error":
                raise AvatarError(f"D-ID error: {status}")
            time.sleep(2)
        raise AvatarError("D-ID talk timed out")

    def _upload_did_audio(self, audio_path: Path, headers, base) -> str:  # pragma: no cover - network
        import requests

        with open(audio_path, "rb") as fh:
            resp = requests.post(
                f"{base}/audios",
                headers={"Authorization": headers["Authorization"]},
                files={"audio": (Path(audio_path).name, fh, "audio/wav")},
                timeout=self.settings.request_timeout,
            )
        resp.raise_for_status()
        return resp.json()["url"]

    # -- local engines ---------------------------------------------------
    def _sadtalker(self, avatar_image: Path, audio_path: Path, out_path: Path) -> Path:  # pragma: no cover - external
        root = os.environ["SADTALKER_DIR"]
        cmd = [
            "python", os.path.join(root, "inference.py"),
            "--source_image", str(avatar_image),
            "--driven_audio", str(audio_path),
            "--result_dir", str(out_path.parent),
            "--still", "--preprocess", "full",
        ]
        subprocess.run(cmd, check=True, cwd=root)
        produced = sorted(out_path.parent.glob("**/*.mp4"))
        if not produced:
            raise AvatarError("SadTalker produced no output")
        produced[-1].replace(out_path)
        return out_path

    def _wav2lip(self, avatar_image: Path, audio_path: Path, out_path: Path) -> Path:  # pragma: no cover - external
        root = os.environ["WAV2LIP_DIR"]
        ckpt = os.environ.get("WAV2LIP_CHECKPOINT", os.path.join(root, "checkpoints", "wav2lip_gan.pth"))
        cmd = [
            "python", os.path.join(root, "inference.py"),
            "--checkpoint_path", ckpt,
            "--face", str(avatar_image),
            "--audio", str(audio_path),
            "--outfile", str(out_path),
        ]
        subprocess.run(cmd, check=True, cwd=root)
        return out_path
