"""
Unit tests for the GeminiClient implementation inside app.ai.base.
"""

from unittest.mock import MagicMock, AsyncMock, patch
import pytest
import google.generativeai as genai
from app.ai.base import GeminiClient


# ==============================================================================
# Fixtures & Setup
# ==============================================================================

@pytest.fixture
def mock_gemini_config():
    """Mocks the application configuration module inside app.ai.base."""
    with patch("app.ai.base.config") as mock_cfg:
        mock_cfg.GEMINI_API_KEY = "fake-api-key-123"
        mock_cfg.GEMINI_MODEL = "gemini-1.5-pro"
        yield mock_cfg


@pytest.fixture
def mock_genai():
    """Mocks the external google.generativeai package infrastructure."""
    with patch("app.ai.base.genai") as mock_g:
        # Assign real exception types to the mock so catch blocks evaluate correctly
        mock_g.types.BlockedPromptException = genai.types.BlockedPromptException
        mock_g.types.StopCandidateException = genai.types.StopCandidateException
        mock_g.GenerationConfig = genai.GenerationConfig
        
        # Build standard underlying GenerativeModel mocks
        mock_model_instance = MagicMock()
        mock_model_instance.generate_content_async = AsyncMock()
        mock_g.GenerativeModel.return_value = mock_model_instance
        yield mock_g


@pytest.fixture
def mock_logger():
    """Mocks the event tracer logger instance inside app.ai.base."""
    with patch("app.ai.base.logger") as mock_log:
        yield mock_log


# ==============================================================================
# Initialization Tests
# ==============================================================================

def test_init_success(mock_gemini_config, mock_genai):
    """Verifies successful initialization when API key is present."""
    client = GeminiClient()
    
    mock_genai.configure.assert_called_once_with(api_key="fake-api-key-123")
    mock_genai.GenerativeModel.assert_called_once_with("gemini-1.5-pro")
    assert client.model == mock_genai.GenerativeModel.return_value


def test_init_missing_api_key(mock_gemini_config, mock_genai):
    """Ensures a ValueError is thrown if GEMINI_API_KEY is missing or empty."""
    mock_gemini_config.GEMINI_API_KEY = None
    
    with pytest.raises(ValueError, match="GEMINI_API_KEY is not set"):
        GeminiClient()


# ==============================================================================
# API Completion Tests (Async)
# ==============================================================================

@pytest.mark.asyncio
async def test_complete_success(mock_gemini_config, mock_genai, mock_logger):
    """Verifies successful prompt completion handling."""
    client = GeminiClient()
    
    mock_model = mock_genai.GenerativeModel.return_value

    # Setup standard model mock response values
    mock_response = MagicMock()
    mock_response.text = "This is a successful response from Gemini."
    mock_response.usage_metadata = MagicMock(
        prompt_token_count=11,
        candidates_token_count=22,
        total_token_count=33,
    )
    mock_model.generate_content_async.return_value = mock_response

    result = await client.complete("Hello Gemini")

    assert result.text == "This is a successful response from Gemini."
    assert result.meta.model == "gemini-1.5-pro"
    assert result.meta.prompt_tokens == 11
    assert result.meta.completion_tokens == 22
    assert result.meta.total_tokens == 33
    mock_logger.info.assert_any_call("Gemini client call made")
    
    # Verify parameter passing
    mock_model.generate_content_async.assert_called_once()
    _, kwargs = mock_model.generate_content_async.call_args
    assert "generation_config" in kwargs


@pytest.mark.asyncio
async def test_complete_blocked_prompt_exception(mock_gemini_config, mock_genai, mock_logger):
    """Validates that a BlockedPromptException converts cleanly into a ValueError."""
    client = GeminiClient()
    
    # Simulate an actual Google SDK safety violation trigger
    client.model.generate_content_async.side_effect = genai.types.BlockedPromptException(
        "Prompt fell foul of safety threshold parameters."
    )

    with pytest.raises(ValueError, match="Prompt was blocked by Gemini safety filters."):
        await client.complete("Some risky prompt")
        
    mock_logger.info.assert_any_call("Gemini blocked a prompt due to safety filters.")


@pytest.mark.asyncio
async def test_complete_stop_candidate_exception(mock_gemini_config, mock_genai, mock_logger):
    """Validates that a StopCandidateException converts cleanly into a ValueError."""
    client = GeminiClient()
    
    # Simulate an premature token limit exhaustion exception
    client.model.generate_content_async.side_effect = genai.types.StopCandidateException(
        "Max tokens exhausted prematurely."
    )

    with pytest.raises(ValueError, match="Gemini stopped generating — response may be incomplete."):
        await client.complete("Generate infinity")

    mock_logger.info.assert_any_call(
        "Gemini stopped generating content before reaching max tokens."
    )


@pytest.mark.asyncio
async def test_complete_unhandled_generic_exception(mock_gemini_config, mock_genai, mock_logger):
    """Validates that unexpected runtime errors wrap gracefully into a RuntimeError."""
    client = GeminiClient()
    client.model.generate_content_async.side_effect = Exception("API Connection Timeout")

    with pytest.raises(RuntimeError, match="Gemini API error: API Connection Timeout"):
        await client.complete("Hello")

    mock_logger.info.assert_any_call("Unhandled error: %s", "API Connection Timeout")
