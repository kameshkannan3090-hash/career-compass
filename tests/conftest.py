"""
Shared pytest fixtures for Career Compass tests.

The `client` fixture overrides FastAPI's `get_ai_client` dependency with a
`FakeAIClient`, removing any dependency on the real AI_PROVIDER setting or
network calls. Tests stage canned responses (or exceptions) on `fake_ai`
before making the HTTP call.
"""
from collections import deque
from typing import Iterator
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.ai.base import AIResponse, StreamChunk
from app.dependencies import get_ai_client
from app.main import app
from app.schemas.common import LLMMeta


_FAKE_META = LLMMeta(
    model="fake-model",
    prompt_tokens=0,
    completion_tokens=0,
    total_tokens=0,
)

# Public alias for service unit tests that mock call_ai_and_parse and need to
# pass a meta alongside the parsed dict.
FAKE_META = _FAKE_META


class WrappingAIMock(AsyncMock):
    """
    AsyncMock for BaseAIClient.complete that auto-wraps string return values in
    an AIResponse. Lets existing tests keep writing
    `mock.complete.return_value = "{...}"` without manually constructing
    AIResponse objects.
    """
    async def _execute_mock_call(self, *args, **kwargs):
        result = await super()._execute_mock_call(*args, **kwargs)
        if isinstance(result, str):
            return AIResponse(text=result, meta=_FAKE_META)
        return result


class WrappingCallMock(AsyncMock):
    """
    AsyncMock for `app.utils.llm_call.call_ai_and_parse` that auto-wraps a
    plain dict return value into the `(dict, LLMMeta)` tuple the real helper
    returns. Lets service tests keep writing
    `mock_parse.return_value = {...}` without restructuring.
    """
    async def _execute_mock_call(self, *args, **kwargs):
        result = await super()._execute_mock_call(*args, **kwargs)
        if isinstance(result, dict):
            return (result, _FAKE_META)
        return result


class FakeAIClient:
    """
    Test double for BaseAIClient.

    Stage responses with `queue(...)` or set `.response`. Stage an exception
    with `.raises = SomeError("msg")` to make `complete()` raise on next call.
    Strings are auto-wrapped in an AIResponse with placeholder meta; pass an
    AIResponse directly when a test needs specific meta values.
    """
    def __init__(self):
        self._responses: deque = deque()
        self._streams: deque = deque()
        self.raises: BaseException | None = None
        self.calls: list[str] = []
        self.stream_calls: list[str] = []

    def queue(self, *responses) -> None:
        self._responses.extend(responses)

    def queue_stream(self, *chunks: str) -> None:
        """
        Queue one streaming call's worth of token chunks. The fake client will
        yield each string as a StreamChunk(text=chunk), then a final marker
        chunk with placeholder meta. Call once per expected stream() invocation.
        """
        self._streams.append(list(chunks))

    @property
    def response(self):
        return self._responses[0] if self._responses else None

    @response.setter
    def response(self, value) -> None:
        self._responses.clear()
        self._responses.append(value)

    async def complete(self, prompt: str) -> AIResponse:
        self.calls.append(prompt)
        if self.raises is not None:
            raise self.raises
        if not self._responses:
            raise AssertionError(
                "FakeAIClient.complete() called but no response was queued."
            )
        value = self._responses.popleft()
        if isinstance(value, AIResponse):
            return value
        return AIResponse(text=value, meta=_FAKE_META)

    async def stream(self, prompt: str):
        self.stream_calls.append(prompt)
        if self.raises is not None:
            raise self.raises
        if not self._streams:
            raise AssertionError(
                "FakeAIClient.stream() called but no stream was queued."
            )
        chunks = self._streams.popleft()
        for c in chunks:
            yield StreamChunk(text=c)
        yield StreamChunk(text="", meta=_FAKE_META)


@pytest.fixture
def fake_ai() -> FakeAIClient:
    return FakeAIClient()


@pytest.fixture
def client(fake_ai: FakeAIClient) -> Iterator[TestClient]:
    app.dependency_overrides[get_ai_client] = lambda: fake_ai
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()