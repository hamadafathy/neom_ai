"""Central configuration for Content Studio.

All secrets and tunables are read from environment variables (a local ``.env``
file is loaded automatically when ``python-dotenv`` is installed) so nothing
sensitive is ever hard-coded. See ``.env.example`` for the full list.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import List

# Load a local .env file if python-dotenv is available. This is optional so the
# package still works in environments where secrets are injected directly.
try:  # pragma: no cover - trivial import guard
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# Supported UI / content languages. Arabic and English are the defaults and are
# guaranteed first-class (RTL shaping, bilingual scripts, etc.).
DEFAULT_LANGUAGES: List[str] = ["ar", "en"]


@dataclass
class Settings:
    """Runtime settings resolved from the environment.

    Nothing here should be mutated after construction; use :func:`get_settings`
    to obtain the cached singleton.
    """

    # --- Together.ai (primary provider) ---------------------------------
    together_api_key: str = field(default_factory=lambda: _env("TOGETHER_API_KEY"))
    together_base_url: str = field(
        default_factory=lambda: _env("TOGETHER_BASE_URL", "https://api.together.xyz/v1")
    )
    # Model used for scriptwriting / prompt enhancement / translation.
    llm_model: str = field(
        default_factory=lambda: _env(
            "STUDIO_LLM_MODEL", "meta-llama/Llama-3.3-70B-Instruct-Turbo"
        )
    )
    # FLUX text-to-image model on Together.
    image_model: str = field(
        default_factory=lambda: _env(
            "STUDIO_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell-Free"
        )
    )
    # Optional Together audio (Cartesia Sonic) TTS model for non-cloned voices.
    together_tts_model: str = field(
        default_factory=lambda: _env("STUDIO_TOGETHER_TTS_MODEL", "cartesia/sonic")
    )

    # --- Voice / TTS provider selection ---------------------------------
    # One of: "auto", "xtts", "elevenlabs", "together", "silence".
    voice_provider: str = field(
        default_factory=lambda: _env("STUDIO_VOICE_PROVIDER", "auto")
    )
    elevenlabs_api_key: str = field(default_factory=lambda: _env("ELEVENLABS_API_KEY"))
    elevenlabs_base_url: str = field(
        default_factory=lambda: _env("ELEVENLABS_BASE_URL", "https://api.elevenlabs.io")
    )

    # --- Avatar / lip-sync provider selection ---------------------------
    # One of: "auto", "sadtalker", "wav2lip", "did", "none".
    lipsync_provider: str = field(
        default_factory=lambda: _env("STUDIO_LIPSYNC_PROVIDER", "auto")
    )
    did_api_key: str = field(default_factory=lambda: _env("DID_API_KEY"))
    did_base_url: str = field(
        default_factory=lambda: _env("DID_BASE_URL", "https://api.d-id.com")
    )

    # --- Content defaults -----------------------------------------------
    default_language: str = field(
        default_factory=lambda: _env("STUDIO_DEFAULT_LANGUAGE", "ar")
    )
    languages: List[str] = field(default_factory=lambda: list(DEFAULT_LANGUAGES))
    brand_name: str = field(default_factory=lambda: _env("STUDIO_BRAND_NAME", ""))
    brand_primary_color: str = field(
        default_factory=lambda: _env("STUDIO_BRAND_COLOR", "#00E5A0")
    )

    # --- Networking / behaviour -----------------------------------------
    request_timeout: int = field(
        default_factory=lambda: int(_env("STUDIO_REQUEST_TIMEOUT", "180"))
    )
    max_retries: int = field(
        default_factory=lambda: int(_env("STUDIO_MAX_RETRIES", "4"))
    )
    offline_mode: bool = field(default_factory=lambda: _env_bool("STUDIO_OFFLINE", False))

    # --- Filesystem ------------------------------------------------------
    output_dir: Path = field(
        default_factory=lambda: Path(_env("STUDIO_OUTPUT_DIR", "studio_output"))
    )
    cache_dir: Path = field(
        default_factory=lambda: Path(_env("STUDIO_CACHE_DIR", ".studio_cache"))
    )

    def __post_init__(self) -> None:
        # Normalise language codes and make sure the default is included.
        self.languages = [c.lower() for c in self.languages]
        self.default_language = self.default_language.lower()
        if self.default_language not in self.languages:
            self.languages.insert(0, self.default_language)
        self.output_dir = Path(self.output_dir)
        self.cache_dir = Path(self.cache_dir)

    # -- convenience -----------------------------------------------------
    @property
    def has_together(self) -> bool:
        return bool(self.together_api_key) and not self.offline_mode

    @property
    def has_elevenlabs(self) -> bool:
        return bool(self.elevenlabs_api_key) and not self.offline_mode

    @property
    def has_did(self) -> bool:
        return bool(self.did_api_key) and not self.offline_mode

    def ensure_dirs(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def summary(self) -> dict:
        """A redacted view suitable for logging or a /health endpoint."""

        def redact(value: str) -> str:
            return "set" if value else "missing"

        return {
            "together_api_key": redact(self.together_api_key),
            "elevenlabs_api_key": redact(self.elevenlabs_api_key),
            "did_api_key": redact(self.did_api_key),
            "llm_model": self.llm_model,
            "image_model": self.image_model,
            "voice_provider": self.voice_provider,
            "lipsync_provider": self.lipsync_provider,
            "default_language": self.default_language,
            "languages": self.languages,
            "offline_mode": self.offline_mode,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""

    return Settings()


def reset_settings_cache() -> None:
    """Clear the cached settings (useful in tests after mutating env vars)."""

    get_settings.cache_clear()
