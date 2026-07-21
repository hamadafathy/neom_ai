"""Together.ai client — the primary model provider for Content Studio.

Two capabilities are used:

* **Chat completions** (LLM) — scriptwriting, prompt enhancement, translation
  and hashtag/caption generation. Any Together-hosted instruct model works;
  the default is Llama-3.3-70B-Instruct-Turbo.
* **Image generation** (FLUX) — text-to-image for scene visuals. FLUX renders
  crisp, professional frames suitable for Reels/Stories.

The client is intentionally dependency-light: it talks to the documented REST
endpoints via our shared HTTP helper so it is easy to test and mock.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from content_studio.config import Settings, get_settings
from content_studio.utils import files as fileutils
from content_studio.utils.http import HttpError, request_json
from content_studio.utils.logging import get_logger

log = get_logger("together")


@dataclass
class GeneratedImage:
    """One generated image plus provenance metadata."""

    data: bytes
    prompt: str
    width: int
    height: int
    model: str
    seed: Optional[int] = None


class TogetherError(RuntimeError):
    pass


class TogetherClient:
    """Minimal, well-typed wrapper around the Together.ai REST API."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        if not self.settings.together_api_key:
            log.warning(
                "TOGETHER_API_KEY is not set — Together calls will fail until it is "
                "provided. Set it in your environment or .env file."
            )

    # -- internals -------------------------------------------------------
    @property
    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.together_api_key}",
            "Content-Type": "application/json",
        }

    def _url(self, path: str) -> str:
        return f"{self.settings.together_base_url.rstrip('/')}/{path.lstrip('/')}"

    # -- LLM -------------------------------------------------------------
    def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1200,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Run a chat completion and return the assistant's text content."""

        if not self.settings.has_together:
            raise TogetherError(
                "Together is unavailable (missing API key or offline mode)."
            )

        payload: Dict[str, Any] = {
            "model": model or self.settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format

        data = request_json(
            "POST",
            self._url("chat/completions"),
            headers=self._headers,
            json_body=payload,
            timeout=self.settings.request_timeout,
            max_retries=self.settings.max_retries,
        )
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError) as exc:  # pragma: no cover - defensive
            raise TogetherError(f"Unexpected chat response shape: {data}") from exc

    def complete_json(
        self,
        system: str,
        user: str,
        *,
        model: Optional[str] = None,
        temperature: float = 0.6,
        max_tokens: int = 1500,
    ) -> str:
        """Convenience: system+user prompt asking for a JSON reply."""

        return self.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )

    # -- Images (FLUX) ---------------------------------------------------
    def generate_image(
        self,
        prompt: str,
        *,
        width: int = 1024,
        height: int = 1024,
        model: Optional[str] = None,
        steps: int = 4,
        seed: Optional[int] = None,
        negative_prompt: Optional[str] = None,
    ) -> GeneratedImage:
        """Generate a single image with FLUX and return its bytes."""

        if not self.settings.has_together:
            raise TogetherError(
                "Together is unavailable (missing API key or offline mode)."
            )

        payload: Dict[str, Any] = {
            "model": model or self.settings.image_model,
            "prompt": prompt,
            "width": width,
            "height": height,
            "steps": steps,
            "n": 1,
            "response_format": "b64_json",
        }
        if seed is not None:
            payload["seed"] = seed
        if negative_prompt:
            payload["negative_prompt"] = negative_prompt

        data = request_json(
            "POST",
            self._url("images/generations"),
            headers=self._headers,
            json_body=payload,
            timeout=self.settings.request_timeout,
            max_retries=self.settings.max_retries,
        )

        image_bytes = self._extract_image_bytes(data)
        return GeneratedImage(
            data=image_bytes,
            prompt=prompt,
            width=width,
            height=height,
            model=payload["model"],
            seed=seed,
        )

    @staticmethod
    def _extract_image_bytes(data: Dict[str, Any]) -> bytes:
        """Pull image bytes from Together's response (b64 or url form)."""

        items = data.get("data") or []
        if not items:
            raise TogetherError(f"Image response contained no data: {data}")
        item = items[0]

        if item.get("b64_json"):
            return fileutils.decode_data_uri_or_b64(item["b64_json"])

        url = item.get("url")
        if url:
            from content_studio.utils.http import request_bytes

            return request_bytes("GET", url, max_retries=3)

        raise TogetherError(f"No b64_json or url in image item: {item}")

    # -- health ----------------------------------------------------------
    def healthcheck(self) -> Dict[str, Any]:
        """Lightweight check that credentials/endpoint work."""

        try:
            reply = self.chat(
                [{"role": "user", "content": "Reply with the single word: OK"}],
                max_tokens=5,
                temperature=0.0,
            )
            return {"ok": True, "reply": reply}
        except HttpError as exc:
            return {"ok": False, "error": str(exc), "status": exc.status}
        except TogetherError as exc:
            return {"ok": False, "error": str(exc)}
