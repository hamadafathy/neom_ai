"""Unit tests for the Together client parsing/response handling (mocked HTTP)."""

from __future__ import annotations

import base64

import pytest

from content_studio.config import Settings
from content_studio.providers.together_client import TogetherClient, TogetherError


def _settings_with_key():
    return Settings(together_api_key="test-key", offline_mode=False)


def test_chat_parses_content(monkeypatch):
    client = TogetherClient(_settings_with_key())

    def fake_request_json(method, url, **kwargs):
        assert url.endswith("/chat/completions")
        return {"choices": [{"message": {"content": " hello "}}]}

    monkeypatch.setattr("content_studio.providers.together_client.request_json", fake_request_json)
    assert client.chat([{"role": "user", "content": "hi"}]) == "hello"


def test_generate_image_decodes_b64(monkeypatch):
    client = TogetherClient(_settings_with_key())
    raw = b"\x89PNG-fake-bytes"
    b64 = base64.b64encode(raw).decode()

    def fake_request_json(method, url, **kwargs):
        assert url.endswith("/images/generations")
        return {"data": [{"b64_json": b64}]}

    monkeypatch.setattr("content_studio.providers.together_client.request_json", fake_request_json)
    img = client.generate_image("a cat", width=512, height=512)
    assert img.data == raw
    assert img.width == 512


def test_chat_raises_without_key():
    client = TogetherClient(Settings(together_api_key="", offline_mode=False))
    with pytest.raises(TogetherError):
        client.chat([{"role": "user", "content": "hi"}])


def test_extract_image_bytes_errors_on_empty():
    with pytest.raises(TogetherError):
        TogetherClient._extract_image_bytes({"data": []})
