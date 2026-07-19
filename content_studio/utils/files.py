"""Filesystem helpers: deterministic slugs, run directories, safe writes."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(text: str, max_len: int = 48) -> str:
    """A filesystem-safe slug. Non-latin text falls back to a short hash."""

    ascii_text = text.encode("ascii", "ignore").decode("ascii")
    slug = _SLUG_RE.sub("-", ascii_text.lower()).strip("-")
    if not slug:
        slug = "item-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return slug[:max_len].strip("-")


def timestamp_slug() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def new_run_dir(base: Path, name: str) -> Path:
    """Create and return a unique directory for one generation run."""

    run = Path(base) / f"{timestamp_slug()}-{slugify(name)}"
    run.mkdir(parents=True, exist_ok=True)
    return run


def write_bytes(path: Path, data: bytes) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def write_json(path: Path, data: Any) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def decode_data_uri_or_b64(value: str) -> bytes:
    """Decode a base64 payload, tolerating a ``data:...;base64,`` prefix."""

    if "," in value and value.strip().startswith("data:"):
        value = value.split(",", 1)[1]
    return base64.b64decode(value)
