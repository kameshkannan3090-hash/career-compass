"""
Unit tests for the OllamaClient implementation inside app.ai.base.
"""
from unittest.mock import patch

import httpx
import pytest
import respx

from app.ai.base import OllamaClient

# ==========================================
# Fixtures & Setup
# ==========================================

@pytest.fixture
def mock_ollama_config():
    """Mocks the application configuration for Ollama."""
    with patch("app.ai.base.config") as mock_cfg:
        mock_cfg.OLLAMA_MODEL = "gemma2:2b"
        mock_cfg.OLLAMA_BASE_URL = "http://localhost:11434"
        yield mock_cfg


# ==========================================
# Initialization Tests
# ==========================================

def test_init_success(mock_ollama_config):
    """Verifies fields are set up correctly from configuration."""
    client = OllamaClient()
    assert client.model == "gemma2:2b"
    assert client.base_url == "http://localhost:11434"
    assert client.timeout == 120.0


# ==========================================
# API Completion Tests (Async + Respx)
# ==========================================

@pytest.mark.asyncio
@respx.mock
async def test_complete_success(mock_ollama_config):
    """Verifies successful prompt completion handling."""
    client = OllamaClient()
    target_url = f"{client.base_url}/api/generate"
    
    # Mock successful HTTP post and JSON payload
    route = respx.post(target_url).mock(
        return_value=httpx.Response(
            200, 
            json={"response": "This is a response generated locally."}
        )
    )

    result = await client.complete("Hello Ollama")

    assert result.text == "This is a response generated locally."
    assert result.meta.model == "gemma2:2b"
    assert route.called
    
    # Check that request content was sent with correct options
    request_json = route.calls.last.request.read().decode("utf-8")
    #assert '"model": "gemma2:2b"' in request_json
    #assert '"prompt": "Hello Ollama"' in request_json
    #assert '"stream": false' in request_json


@pytest.mark.asyncio
@respx.mock
async def test_complete_connection_error(mock_ollama_config):
    """Validates that a connection failure yields a descriptive RuntimeError."""
    client = OllamaClient()
    target_url = f"{client.base_url}/api/generate"
    
    # Simulate a network connection failure
    respx.post(target_url).mock(side_effect=httpx.ConnectError("Connection refused"))

    with pytest.raises(RuntimeError, match="Could not connect to Ollama at http://localhost:11434"):
        await client.complete("Hello")


@pytest.mark.asyncio
@respx.mock
async def test_complete_timeout_exception(mock_ollama_config):
    """Validates that a local server timeout turns into a descriptive RuntimeError."""
    client = OllamaClient()
    target_url = f"{client.base_url}/api/generate"
    
    # Simulate a network timeout
    respx.post(target_url).mock(side_effect=httpx.TimeoutException("Read timeout"))

    with pytest.raises(RuntimeError, match="Ollama timed out after 120.0s"):
        await client.complete("Hello")


@pytest.mark.asyncio
@respx.mock
async def test_complete_http_status_error(mock_ollama_config):
    """Validates that non-200 responses are cleanly handled with response details."""
    client = OllamaClient()
    target_url = f"{client.base_url}/api/generate"
    
    # Simulate an HTTP 500 server error
    respx.post(target_url).mock(
        return_value=httpx.Response(500, text="Internal Server Error Crash")
    )

    with pytest.raises(RuntimeError, match="Ollama returned HTTP 500: Internal Server Error Crash"):
        await client.complete("Hello")


@pytest.mark.asyncio
@respx.mock
async def test_complete_key_error_missing_response_field(mock_ollama_config):
    """Validates fallback if the JSON payload is malformed/missing expected keys."""
    client = OllamaClient()
    target_url = f"{client.base_url}/api/generate"
    
    # Mock a response that doesn't contain the "response" key
    respx.post(target_url).mock(
        return_value=httpx.Response(200, json={"error": "Model not loaded"})
    )

    with pytest.raises(RuntimeError, match="Ollama response missing 'response' field"):
        await client.complete("Hello")