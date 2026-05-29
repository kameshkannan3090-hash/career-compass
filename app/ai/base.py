"""
Base AI Client module defining the interface for all AI provider integrations.

Concrete clients (GeminiClient, OllamaClient) wrap their network call in a
tenacity retry policy that only retries transient errors. FallbackAIClient
chains clients so a primary provider's exhaustion falls back to the next one.

`complete()` returns an AIResponse bundling the raw text with an LLMMeta
(model + token usage) describing the call that produced it.
"""
# pylint: disable=too-few-public-methods
import asyncio
import json
import logging
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional, Sequence

import google.generativeai as genai
import httpx
from pydantic import BaseModel
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app import config
from app.schemas.common import LLMMeta
from app.utils.logger import logger


class AIResponse(BaseModel):
    """Bundles the LLM's raw text output with metadata about the call."""
    text: str
    meta: LLMMeta


class StreamChunk(BaseModel):
    """
    A single chunk emitted by a streaming LLM call.

    `text` is the incremental token delta (may be empty on the final marker
    chunk). `meta` is populated only on the final chunk, once the provider
    has reported total token usage.
    """
    text: str
    meta: Optional[LLMMeta] = None


# ── Transient-error predicates ────────────────────────────
def _is_transient_httpx(exc: BaseException) -> bool:
    """True for httpx errors worth retrying (timeouts, connection, 5xx, 408, 429)."""
    if isinstance(exc, (
        httpx.TimeoutException,
        httpx.ConnectError,
        httpx.ReadError,
        httpx.RemoteProtocolError,
    )):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code in (408, 429) or 500 <= code < 600
    return False


def _is_transient_gemini(exc: BaseException) -> bool:
    """True for Gemini errors worth retrying (5xx, rate limit, deadline, network)."""
    try:
        from google.api_core import exceptions as gax  # pylint: disable=import-outside-toplevel
        if isinstance(exc, (
            gax.ServiceUnavailable,
            gax.DeadlineExceeded,
            gax.InternalServerError,
            gax.ResourceExhausted,  # 429
            gax.Aborted,
        )):
            return True
    except ImportError:
        pass
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, ConnectionError)):
        return True
    return False


# Shared retry knobs: up to 3 attempts, exponential backoff capped at 4s.
_RETRY_STOP = stop_after_attempt(3)
_RETRY_WAIT = wait_exponential(multiplier=0.5, max=4)
_retry_before_sleep = before_sleep_log(logger, logging.WARNING)


class BaseAIClient(ABC):
    """
    Abstract base class representing the interface for AI client implementations.
    """
    @abstractmethod
    async def complete(self, prompt: str) -> AIResponse:
        """
        Send a prompt to the AI model and return an AIResponse containing
        the raw text plus LLMMeta (model + token counts) for the call.
        """

    @abstractmethod
    async def stream(self, prompt: str) -> AsyncIterator[StreamChunk]:
        """
        Stream the AI model's response token-by-token.

        Yields StreamChunk objects as the provider emits them. The final
        chunk carries `meta` (model + token totals) and may have empty text.
        No tenacity retry wraps this method: once tokens start flowing,
        retrying would re-emit them.
        """
        if False:  # pragma: no cover  pylint: disable=using-constant-test
            yield  # marks this as an async generator so subclass signatures match


class GeminiClient(BaseAIClient):
    """
    Client for interacting with Google's Gemini generative AI models.
    """

    def __init__(self):
        if not config.GEMINI_API_KEY:
            raise ValueError(
                "GEMINI_API_KEY is not set. "
                "Add it to your .env file."
            )
        genai.configure(api_key=config.GEMINI_API_KEY)
        self.model = genai.GenerativeModel(config.GEMINI_MODEL)

    @retry(
        retry=retry_if_exception(_is_transient_gemini),
        stop=_RETRY_STOP,
        wait=_RETRY_WAIT,
        before_sleep=_retry_before_sleep,
        reraise=True,
    )
    async def _call(self, prompt: str) -> AIResponse:
        """Inner network call wrapped by tenacity. Transient errors are retried."""
        response = await self.model.generate_content_async(
            prompt,
            generation_config=genai.GenerationConfig(
                temperature=0.4,
                max_output_tokens=8192,
            )
        )
        usage = getattr(response, "usage_metadata", None)
        meta = LLMMeta(
            model=config.GEMINI_MODEL,
            prompt_tokens=getattr(usage, "prompt_token_count", 0) or 0,
            completion_tokens=getattr(usage, "candidates_token_count", 0) or 0,
            total_tokens=getattr(usage, "total_token_count", 0) or 0,
        )
        return AIResponse(text=response.text, meta=meta)

    async def complete(self, prompt: str) -> AIResponse:
        """
        Sends a prompt to the Gemini model and returns the text + token metadata.
        Transient errors are retried; safety/stop exceptions propagate immediately.
        """
        try:
            logger.info("Gemini client call made")
            return await self._call(prompt)

        except genai.types.BlockedPromptException as e:
            logger.info("Gemini blocked a prompt due to safety filters.")
            raise ValueError("Prompt was blocked by Gemini safety filters.") from e

        except genai.types.StopCandidateException as e:
            logger.info("Gemini stopped generating content before reaching max tokens.")
            raise ValueError("Gemini stopped generating — response may be incomplete.") from e

        except Exception as e:
            logger.info("Unhandled error: %s", str(e))
            raise RuntimeError(f"Gemini API error: {str(e)}") from e

    async def stream(self, prompt: str):
        """
        Stream Gemini tokens. Yields StreamChunk(text=delta) per chunk; the
        final yield carries StreamChunk(text="", meta=LLMMeta(...)).
        """
        try:
            logger.info("Gemini streaming call")
            response = await self.model.generate_content_async(
                prompt,
                generation_config=genai.GenerationConfig(
                    temperature=0.4,
                    max_output_tokens=8192,
                ),
                stream=True,
            )
            last_usage = None
            async for chunk in response:
                last_usage = getattr(chunk, "usage_metadata", None) or last_usage
                text = getattr(chunk, "text", "") or ""
                if text:
                    yield StreamChunk(text=text)
            yield StreamChunk(
                text="",
                meta=LLMMeta(
                    model=config.GEMINI_MODEL,
                    prompt_tokens=getattr(last_usage, "prompt_token_count", 0) or 0,
                    completion_tokens=getattr(last_usage, "candidates_token_count", 0) or 0,
                    total_tokens=getattr(last_usage, "total_token_count", 0) or 0,
                ),
            )

        except genai.types.BlockedPromptException as e:
            logger.info("Gemini blocked a prompt due to safety filters.")
            raise ValueError("Prompt was blocked by Gemini safety filters.") from e

        except genai.types.StopCandidateException as e:
            logger.info("Gemini stopped generating content before reaching max tokens.")
            raise ValueError("Gemini stopped generating — response may be incomplete.") from e

        except Exception as e:
            logger.info("Gemini streaming error: %s", str(e))
            raise RuntimeError(f"Gemini streaming error: {str(e)}") from e


class OllamaClient(BaseAIClient):
    """
    Client for interacting with local LLMs using Ollama's local generation endpoint.
    """

    def __init__(self):
        """
        Initializes the Ollama client with host, model, and timeout settings.
        """
        self.model    = config.OLLAMA_MODEL
        self.base_url = config.OLLAMA_BASE_URL
        self.timeout  = 120.0  # local models can be slow on first load

    @retry(
        retry=retry_if_exception(_is_transient_httpx),
        stop=_RETRY_STOP,
        wait=_RETRY_WAIT,
        before_sleep=_retry_before_sleep,
        reraise=True,
    )
    async def _call(self, prompt: str) -> AIResponse:
        """Inner network call wrapped by tenacity. Transient errors are retried."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/api/generate",
                json={
                    "model"  : self.model,
                    "prompt" : prompt,
                    "stream" : False,
                    "options": {
                        "temperature" : 0.4,
                        "num_predict" : 8192,
                    }
                }
            )
            response.raise_for_status()
            data = response.json()
            prompt_tokens = int(data.get("prompt_eval_count") or 0)
            completion_tokens = int(data.get("eval_count") or 0)
            meta = LLMMeta(
                model=data.get("model") or self.model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            )
            return AIResponse(text=data["response"], meta=meta)

    async def complete(self, prompt: str) -> AIResponse:
        """
        Asynchronously sends a prompt to Ollama and returns text + token metadata.
        Transient errors are retried; permanent ones are wrapped in RuntimeError.
        """
        try:
            return await self._call(prompt)

        except httpx.ConnectError as exc:
            raise RuntimeError(
                f"Could not connect to Ollama at {self.base_url}. "
                "Is Ollama running? Try: ollama serve"
            ) from exc

        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"Ollama timed out after {self.timeout}s. "
                "Try a smaller model or increase the timeout."
            ) from exc

        except httpx.HTTPStatusError as e:
            raise RuntimeError(
                f"Ollama returned HTTP {e.response.status_code}: "
                f"{e.response.text}"
            ) from e

        except KeyError as exc:
            raise RuntimeError(
                "Ollama response missing 'response' field — "
                "check the model is loaded correctly."
            ) from exc

    async def stream(self, prompt: str):
        """
        Stream tokens from Ollama's NDJSON endpoint. Yields a StreamChunk per
        token, then a final StreamChunk(text="", meta=...) once the provider
        sends `done: true` with the token counts.
        """
        logger.info("Ollama streaming call")
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/api/generate",
                    json={
                        "model"  : self.model,
                        "prompt" : prompt,
                        "stream" : True,
                        "options": {
                            "temperature" : 0.4,
                            "num_predict" : 8192,
                        }
                    },
                ) as response:
                    if response.status_code >= 400:
                        # Buffer body so the error message can include it; in
                        # streaming mode response.text would otherwise raise.
                        await response.aread()
                    response.raise_for_status()
                    model_name = self.model
                    prompt_tokens = 0
                    completion_tokens = 0
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        data = json.loads(line)
                        if data.get("done"):
                            model_name = data.get("model") or model_name
                            prompt_tokens = int(data.get("prompt_eval_count") or 0)
                            completion_tokens = int(data.get("eval_count") or 0)
                            break
                        text = data.get("response", "") or ""
                        if text:
                            yield StreamChunk(text=text)
                    yield StreamChunk(
                        text="",
                        meta=LLMMeta(
                            model=model_name,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                            total_tokens=prompt_tokens + completion_tokens,
                        ),
                    )

        except httpx.ConnectError as exc:
            raise RuntimeError(
                f"Could not connect to Ollama at {self.base_url}. "
                "Is Ollama running? Try: ollama serve"
            ) from exc

        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"Ollama timed out after {self.timeout}s. "
                "Try a smaller model or increase the timeout."
            ) from exc

        except httpx.HTTPStatusError as e:
            raise RuntimeError(
                f"Ollama returned HTTP {e.response.status_code}: "
                f"{e.response.text}"
            ) from e


class FallbackAIClient(BaseAIClient):
    """
    Tries each underlying client in order; on a client's exhausted retries
    (raised exception), falls back to the next. ValueError (safety block,
    bad input) is treated as permanent and propagated without fallback.
    """

    def __init__(self, clients: Sequence[BaseAIClient]):
        if not clients:
            raise ValueError("FallbackAIClient requires at least one client.")
        self.clients = list(clients)

    async def complete(self, prompt: str) -> AIResponse:
        last_exc: BaseException | None = None
        for i, client in enumerate(self.clients):
            try:
                return await client.complete(prompt)
            except ValueError:
                # Permanent (safety filter, malformed input). Don't fall back.
                raise
            except Exception as exc:  # pylint: disable=broad-exception-caught
                logger.warning(
                    "Fallback: client %d (%s) failed after retries: %s",
                    i, type(client).__name__, exc,
                )
                last_exc = exc
        raise RuntimeError(
            f"All AI providers failed. Last error: {last_exc}"
        ) from last_exc

    async def stream(self, prompt: str):
        """
        Stream from the primary client; fall back to the next *only* if the
        current client errors before yielding any chunk. Once a chunk has
        been yielded the downstream has already observed output, so any
        subsequent failure is re-raised.
        """
        last_exc: BaseException | None = None
        for i, client in enumerate(self.clients):
            started = False
            try:
                async for chunk in client.stream(prompt):
                    started = True
                    yield chunk
                return
            except ValueError:
                raise
            except Exception as exc:  # pylint: disable=broad-exception-caught
                if started:
                    # Already streaming to client; can't fall back mid-flight.
                    raise
                logger.warning(
                    "Fallback stream: client %d (%s) failed before yielding: %s",
                    i, type(client).__name__, exc,
                )
                last_exc = exc
        raise RuntimeError(
            f"All AI providers failed to stream. Last error: {last_exc}"
        ) from last_exc


def _build_client(name: str) -> BaseAIClient:
    """Instantiate a single concrete client by provider name."""
    name = name.lower().strip()
    if name == "gemini":
        return GeminiClient()
    if name == "ollama":
        return OllamaClient()
    raise ValueError(
        f"Unknown AI_PROVIDER: '{name}'. "
        "Valid options are 'gemini' or 'ollama'."
    )


def get_ai_client() -> BaseAIClient:
    """
    Factory function returning the configured AI client.

    Reads `AI_PROVIDER` and, optionally, `AI_FALLBACK_PROVIDER`. When the
    fallback is set, returns a FallbackAIClient([primary, secondary]);
    otherwise returns the primary directly.
    """
    primary = _build_client(config.AI_PROVIDER)

    fallback_name = getattr(config, "AI_FALLBACK_PROVIDER", None)
    if fallback_name:
        secondary = _build_client(fallback_name)
        logger.info(
            "AI client: primary=%s, fallback=%s",
            config.AI_PROVIDER, fallback_name,
        )
        return FallbackAIClient([primary, secondary])

    logger.info("AI client: %s (no fallback configured)", config.AI_PROVIDER)
    return primary
