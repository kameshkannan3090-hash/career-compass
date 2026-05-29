"""
Unit tests for the streaming code paths in app.ai.base:
  - GeminiClient.stream
  - OllamaClient.stream
"""
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import respx
import google.generativeai as genai

from app.ai.base import GeminiClient, OllamaClient, StreamChunk


# ─── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_gemini_config():
    """Patches config so GeminiClient.__init__ succeeds."""
    with patch("app.ai.base.config") as mock_cfg:
        mock_cfg.GEMINI_API_KEY = "fake-api-key-123"
        mock_cfg.GEMINI_MODEL = "gemini-1.5-pro"
        yield mock_cfg


@pytest.fixture
def mock_genai():
    """Patches the genai SDK and exposes the wrapped GenerativeModel mock."""
    with patch("app.ai.base.genai") as mock_g:
        mock_g.types.BlockedPromptException = genai.types.BlockedPromptException
        mock_g.types.StopCandidateException = genai.types.StopCandidateException
        mock_g.GenerationConfig = genai.GenerationConfig

        mock_model_instance = MagicMock()
        mock_model_instance.generate_content_async = AsyncMock()
        mock_g.GenerativeModel.return_value = mock_model_instance
        yield mock_g


@pytest.fixture
def mock_ollama_config():
    """Patches config so OllamaClient uses deterministic host/model values."""
    with patch("app.ai.base.config") as mock_cfg:
        mock_cfg.OLLAMA_MODEL = "gemma2:2b"
        mock_cfg.OLLAMA_BASE_URL = "http://localhost:11434"
        yield mock_cfg


async def _async_gen(items):
    """Produce an async iterator over the given items."""
    for item in items:
        yield item


def _gemini_chunk(text: str, usage=None):
    """Build a MagicMock that quacks like a Gemini stream chunk."""
    c = MagicMock()
    c.text = text
    c.usage_metadata = usage
    return c


# ─── GeminiClient.stream ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_gemini_stream_emits_text_chunks_then_meta(mock_gemini_config, mock_genai):
    """Each non-empty chunk yields a StreamChunk; final marker carries LLMMeta."""
    client = GeminiClient()
    mock_model = mock_genai.GenerativeModel.return_value

    usage = MagicMock(prompt_token_count=12, candidates_token_count=34, total_token_count=46)
    final_chunk = _gemini_chunk(text="", usage=usage)
    mock_model.generate_content_async.return_value = _async_gen([
        _gemini_chunk("Hello "),
        _gemini_chunk("world"),
        _gemini_chunk("!"),
        final_chunk,
    ])

    out = [chunk async for chunk in client.stream("Hi")]

    # 3 text chunks + 1 final marker.
    assert len(out) == 4
    assert [c.text for c in out[:3]] == ["Hello ", "world", "!"]
    assert all(c.meta is None for c in out[:3])

    marker = out[-1]
    assert marker.text == ""
    assert marker.meta.model == "gemini-1.5-pro"
    assert marker.meta.prompt_tokens == 12
    assert marker.meta.completion_tokens == 34
    assert marker.meta.total_tokens == 46


@pytest.mark.asyncio
async def test_gemini_stream_skips_empty_chunks(mock_gemini_config, mock_genai):
    """Chunks with empty text are filtered out; only meaningful tokens yield."""
    client = GeminiClient()
    mock_model = mock_genai.GenerativeModel.return_value
    mock_model.generate_content_async.return_value = _async_gen([
        _gemini_chunk(""),
        _gemini_chunk("only"),
        _gemini_chunk(""),
        _gemini_chunk("", usage=MagicMock(
            prompt_token_count=1, candidates_token_count=1, total_token_count=2
        )),
    ])

    out = [chunk async for chunk in client.stream("x")]
    # 1 text + 1 marker.
    assert len(out) == 2
    assert out[0].text == "only"
    assert out[1].meta.total_tokens == 2


@pytest.mark.asyncio
async def test_gemini_stream_blocked_prompt_raises_value_error(
    mock_gemini_config, mock_genai
):
    """A safety-block from Gemini should propagate as ValueError."""
    client = GeminiClient()
    mock_model = mock_genai.GenerativeModel.return_value
    mock_model.generate_content_async.side_effect = genai.types.BlockedPromptException(
        "blocked"
    )

    with pytest.raises(ValueError, match="blocked by Gemini safety filters"):
        async for _ in client.stream("risky"):
            pass


@pytest.mark.asyncio
async def test_gemini_stream_stop_candidate_raises_value_error(
    mock_gemini_config, mock_genai
):
    """StopCandidateException during streaming should surface as ValueError."""
    client = GeminiClient()
    mock_model = mock_genai.GenerativeModel.return_value
    mock_model.generate_content_async.side_effect = genai.types.StopCandidateException(
        "max tokens"
    )

    with pytest.raises(ValueError, match="Gemini stopped generating"):
        async for _ in client.stream("x"):
            pass


@pytest.mark.asyncio
async def test_gemini_stream_generic_error_becomes_runtime_error(
    mock_gemini_config, mock_genai
):
    """Non-Gemini-specific exceptions wrap as RuntimeError."""
    client = GeminiClient()
    mock_model = mock_genai.GenerativeModel.return_value
    mock_model.generate_content_async.side_effect = Exception("network exploded")

    with pytest.raises(RuntimeError, match="Gemini streaming error: network exploded"):
        async for _ in client.stream("x"):
            pass


# ─── OllamaClient.stream ────────────────────────────────────────────────────

@pytest.mark.asyncio
@respx.mock
async def test_ollama_stream_parses_ndjson(mock_ollama_config):
    """Ollama NDJSON tokens yield as StreamChunks; final marker has totals."""
    client = OllamaClient()
    url = f"{client.base_url}/api/generate"

    ndjson = "\n".join([
        '{"model":"gemma2:2b","response":"Hello"}',
        '{"model":"gemma2:2b","response":" world"}',
        '{"model":"gemma2:2b","response":"!"}',
        '{"model":"gemma2:2b","done":true,'
        '"prompt_eval_count":7,"eval_count":11}',
    ])
    respx.post(url).mock(return_value=httpx.Response(200, content=ndjson.encode()))

    out = [chunk async for chunk in client.stream("Hi")]

    assert [c.text for c in out[:3]] == ["Hello", " world", "!"]
    marker = out[-1]
    assert marker.text == ""
    assert marker.meta.model == "gemma2:2b"
    assert marker.meta.prompt_tokens == 7
    assert marker.meta.completion_tokens == 11
    assert marker.meta.total_tokens == 18


@pytest.mark.asyncio
@respx.mock
async def test_ollama_stream_blank_lines_are_ignored(mock_ollama_config):
    """Stray blank lines between NDJSON objects should not crash the parser."""
    client = OllamaClient()
    url = f"{client.base_url}/api/generate"

    ndjson = (
        '{"response":"a"}\n'
        '\n'
        '{"response":"b"}\n'
        '{"done":true,"prompt_eval_count":1,"eval_count":2}\n'
    )
    respx.post(url).mock(return_value=httpx.Response(200, content=ndjson.encode()))

    out = [chunk async for chunk in client.stream("x")]
    assert [c.text for c in out if c.text] == ["a", "b"]
    assert out[-1].meta.total_tokens == 3


@pytest.mark.asyncio
@respx.mock
async def test_ollama_stream_connect_error_wraps(mock_ollama_config):
    """ConnectError surfaces as a friendly RuntimeError."""
    client = OllamaClient()
    url = f"{client.base_url}/api/generate"
    respx.post(url).mock(side_effect=httpx.ConnectError("refused"))

    with pytest.raises(RuntimeError, match="Could not connect to Ollama"):
        async for _ in client.stream("x"):
            pass


@pytest.mark.asyncio
@respx.mock
async def test_ollama_stream_timeout_wraps(mock_ollama_config):
    """TimeoutException surfaces as a friendly RuntimeError."""
    client = OllamaClient()
    url = f"{client.base_url}/api/generate"
    respx.post(url).mock(side_effect=httpx.TimeoutException("slow"))

    with pytest.raises(RuntimeError, match="Ollama timed out"):
        async for _ in client.stream("x"):
            pass


@pytest.mark.asyncio
@respx.mock
async def test_ollama_stream_http_error_wraps(mock_ollama_config):
    """A non-2xx response wraps with the status code in the message."""
    client = OllamaClient()
    url = f"{client.base_url}/api/generate"
    respx.post(url).mock(return_value=httpx.Response(500, text="boom"))

    with pytest.raises(RuntimeError, match="Ollama returned HTTP 500"):
        async for _ in client.stream("x"):
            pass


# Sanity check that StreamChunk is the right type so other tests can rely on it.
def test_stream_chunk_defaults():
    c = StreamChunk(text="hi")
    assert c.text == "hi"
    assert c.meta is None