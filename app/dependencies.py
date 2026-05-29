"""
Main entry point for the Career Compass FastAPI application.

This module initializes the FastAPI app instance, configures CORS middleware,
registers API routers with key-based authentication dependencies, sets up global
exception handlers, and defines core system health check endpoints.
"""
from app.ai.base import get_ai_client
from app.ai.base import BaseAIClient


# ── AI client ─────────────────────────────────────────────
def get_ai_dependency() -> BaseAIClient:
    """
    FastAPI dependency that returns the configured AI client.
    Reads AI_PROVIDER from config and returns GeminiClient
    or OllamaClient accordingly.
    Inject with: ai_client=Depends(get_ai_dependency)
    """
    return get_ai_client()
