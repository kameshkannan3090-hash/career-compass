"""
Unit tests for FallbackAIClient, the _build_client / get_ai_client factory,
and the transient-error predicates in app.ai.base.
"""
import asyncio
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.ai.base import (
    AIResponse,
    BaseAIClient,
    FallbackAIClient,
    GeminiClient,
    OllamaClient,
    StreamChunk,
    _build_client,
    _is_transient_gemini,
    _is_transient_httpx,
    get_ai_client,
)
from app.schemas.common import LLMMeta


# ─── Helpers ────────────────────────────────────────────────────────────────

def _meta() -> LLMMeta:
    return LLMMeta(model="x", prompt_tokens=0, completion_tokens=0, total_tokens=0)


class _StubClient(BaseAIClient):
    """
    Minimal concrete BaseAIClient. Lets each test wire up `complete` /
    `stream` behavior without dragging in AsyncMock spec quirks.
    """
    def __init__(self):
        self.complete_calls = 0
        self.stream_calls = 0
        self.complete_result = AIResponse(text="ok", meta=_meta())
        self.complete_raises: BaseException | None = None
        self.stream_chunks: list[StreamChunk] = [
            StreamChunk(text="hi", meta=None),
            StreamChunk(text="", meta=_meta()),
        ]
        self.stream_raises_before_yield: BaseException | None = None
        self.stream_raises_after_first: BaseException | None = None

    async def complete(self, prompt: str) -> AIResponse:
        self.complete_calls += 1
        if self.complete_raises is not None:
            raise self.complete_raises
        return self.complete_result

    async def stream(self, prompt: str):
        self.stream_calls += 1
        if self.stream_raises_before_yield is not None:
            raise self.stream_raises_before_yield
        for i, chunk in enumerate(self.stream_chunks):
            yield chunk
            if i == 0 and self.stream_raises_after_first is not None:
                raise self.stream_raises_after_first


# ─── Transient-error predicates ────────────────────────────────────────────

def test_is_transient_httpx_timeout_and_connect():
    assert _is_transient_httpx(httpx.TimeoutException("slow"))
    assert _is_transient_httpx(httpx.ConnectError("nope"))


def test_is_transient_httpx_5xx_and_429_yes_4xx_no():
    req = httpx.Request("POST", "http://x")
    assert _is_transient_httpx(
        httpx.HTTPStatusError("e", request=req, response=httpx.Response(500, request=req))
    )
    assert _is_transient_httpx(
        httpx.HTTPStatusError("e", request=req, response=httpx.Response(429, request=req))
    )
    assert _is_transient_httpx(
        httpx.HTTPStatusError("e", request=req, response=httpx.Response(408, request=req))
    )
    # 4xx (other than 408/429) is permanent.
    assert not _is_transient_httpx(
        httpx.HTTPStatusError("e", request=req, response=httpx.Response(400, request=req))
    )
    # Plain exception is not transient.
    assert not _is_transient_httpx(ValueError("x"))


def test_is_transient_gemini_network_errors():
    assert _is_transient_gemini(TimeoutError())
    assert _is_transient_gemini(asyncio.TimeoutError())
    assert _is_transient_gemini(ConnectionError())
    assert not _is_transient_gemini(ValueError("permanent"))


def test_is_transient_gemini_gax_exceptions():
    """Ensures google.api_core exceptions are detected as transient."""
    from google.api_core import exceptions as gax  # pylint: disable=import-outside-toplevel
    assert _is_transient_gemini(gax.ServiceUnavailable("503"))
    assert _is_transient_gemini(gax.DeadlineExceeded("timeout"))
    assert _is_transient_gemini(gax.ResourceExhausted("429"))
    assert _is_transient_gemini(gax.InternalServerError("500"))
    assert _is_transient_gemini(gax.Aborted("abort"))


# ─── FallbackAIClient ───────────────────────────────────────────────────────

def test_fallback_init_rejects_empty():
    with pytest.raises(ValueError, match="at least one client"):
        FallbackAIClient([])


@pytest.mark.asyncio
async def test_fallback_complete_uses_primary_when_healthy():
    primary, secondary = _StubClient(), _StubClient()
    fb = FallbackAIClient([primary, secondary])

    result = await fb.complete("x")
    assert result.text == "ok"
    assert primary.complete_calls == 1
    assert secondary.complete_calls == 0


@pytest.mark.asyncio
async def test_fallback_complete_falls_back_on_runtime_error():
    primary, secondary = _StubClient(), _StubClient()
    primary.complete_raises = RuntimeError("primary down")
    fb = FallbackAIClient([primary, secondary])

    result = await fb.complete("x")
    assert result.text == "ok"
    assert primary.complete_calls == 1
    assert secondary.complete_calls == 1


@pytest.mark.asyncio
async def test_fallback_complete_value_error_does_not_fall_back():
    """ValueError (safety / bad input) is permanent — no fallback attempted."""
    primary, secondary = _StubClient(), _StubClient()
    primary.complete_raises = ValueError("blocked")
    fb = FallbackAIClient([primary, secondary])

    with pytest.raises(ValueError, match="blocked"):
        await fb.complete("x")
    assert secondary.complete_calls == 0


@pytest.mark.asyncio
async def test_fallback_complete_all_clients_fail_raises_runtime():
    primary, secondary = _StubClient(), _StubClient()
    primary.complete_raises = RuntimeError("a")
    secondary.complete_raises = RuntimeError("b")
    fb = FallbackAIClient([primary, secondary])

    with pytest.raises(RuntimeError, match="All AI providers failed"):
        await fb.complete("x")


@pytest.mark.asyncio
async def test_fallback_stream_uses_primary_when_healthy():
    primary, secondary = _StubClient(), _StubClient()
    fb = FallbackAIClient([primary, secondary])

    out = [c async for c in fb.stream("x")]
    assert len(out) == 2
    assert primary.stream_calls == 1
    assert secondary.stream_calls == 0


@pytest.mark.asyncio
async def test_fallback_stream_falls_back_before_first_yield():
    primary, secondary = _StubClient(), _StubClient()
    primary.stream_raises_before_yield = RuntimeError("connect refused")
    fb = FallbackAIClient([primary, secondary])

    out = [c async for c in fb.stream("x")]
    assert len(out) == 2  # secondary's chunks
    assert primary.stream_calls == 1
    assert secondary.stream_calls == 1


@pytest.mark.asyncio
async def test_fallback_stream_reraises_when_already_streaming():
    """If the primary errors AFTER yielding, fallback is not safe — re-raise."""
    primary, secondary = _StubClient(), _StubClient()
    primary.stream_raises_after_first = RuntimeError("midstream blowup")
    fb = FallbackAIClient([primary, secondary])

    with pytest.raises(RuntimeError, match="midstream blowup"):
        async for _ in fb.stream("x"):
            pass
    assert secondary.stream_calls == 0


@pytest.mark.asyncio
async def test_fallback_stream_value_error_propagates_without_fallback():
    primary, secondary = _StubClient(), _StubClient()
    primary.stream_raises_before_yield = ValueError("blocked")
    fb = FallbackAIClient([primary, secondary])

    with pytest.raises(ValueError, match="blocked"):
        async for _ in fb.stream("x"):
            pass
    assert secondary.stream_calls == 0


@pytest.mark.asyncio
async def test_fallback_stream_all_clients_fail():
    primary, secondary = _StubClient(), _StubClient()
    primary.stream_raises_before_yield = RuntimeError("a")
    secondary.stream_raises_before_yield = RuntimeError("b")
    fb = FallbackAIClient([primary, secondary])

    with pytest.raises(RuntimeError, match="All AI providers failed to stream"):
        async for _ in fb.stream("x"):
            pass


# ─── Factory: _build_client / get_ai_client ────────────────────────────────

def test_build_client_unknown_provider_raises():
    with pytest.raises(ValueError, match="Unknown AI_PROVIDER"):
        _build_client("magic-ai")


def test_build_client_ollama_returns_ollama_instance():
    with patch("app.ai.base.config") as cfg:
        cfg.OLLAMA_MODEL = "gemma2:2b"
        cfg.OLLAMA_BASE_URL = "http://localhost:11434"
        client = _build_client("ollama")
    assert isinstance(client, OllamaClient)


def test_build_client_gemini_returns_gemini_instance():
    with patch("app.ai.base.config") as cfg, patch("app.ai.base.genai") as g:
        cfg.GEMINI_API_KEY = "fake"
        cfg.GEMINI_MODEL = "gemini-1.5-pro"
        client = _build_client("Gemini")  # case-insensitive
        g.configure.assert_called_once_with(api_key="fake")
    assert isinstance(client, GeminiClient)


def test_get_ai_client_without_fallback_returns_primary():
    with patch("app.ai.base.config") as cfg:
        cfg.AI_PROVIDER = "ollama"
        cfg.AI_FALLBACK_PROVIDER = None
        cfg.OLLAMA_MODEL = "gemma2:2b"
        cfg.OLLAMA_BASE_URL = "http://localhost:11434"
        client = get_ai_client()
    assert isinstance(client, OllamaClient)


def test_get_ai_client_with_fallback_returns_fallback_wrapper():
    with patch("app.ai.base.config") as cfg, patch("app.ai.base.genai") as g:
        cfg.AI_PROVIDER = "gemini"
        cfg.AI_FALLBACK_PROVIDER = "ollama"
        cfg.GEMINI_API_KEY = "fake"
        cfg.GEMINI_MODEL = "gemini-1.5-pro"
        cfg.OLLAMA_MODEL = "gemma2:2b"
        cfg.OLLAMA_BASE_URL = "http://localhost:11434"
        client = get_ai_client()
        g.configure.assert_called_once_with(api_key="fake")
    assert isinstance(client, FallbackAIClient)
    assert len(client.clients) == 2
    assert isinstance(client.clients[0], GeminiClient)
    assert isinstance(client.clients[1], OllamaClient)