"""
Configuration module for the Career Compass AI application.

This module loads environment variables from the project's root `.env` file
and exposes system-wide configuration constants for the application, 
including AI providers (Gemini, Ollama), server settings, and database URLs.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

env_path = BASE_DIR / ".env"

load_dotenv(dotenv_path=env_path)

# ── AI provider ───────────────────────────────────────────
AI_PROVIDER        = os.getenv("AI_PROVIDER", "ollama")
# Optional: if set (e.g. "ollama"), get_ai_client() wraps the primary in a
# FallbackAIClient that falls back to this provider when the primary fails.
AI_FALLBACK_PROVIDER = os.getenv("AI_FALLBACK_PROVIDER")

# ── Gemini ────────────────────────────────────────────────
GEMINI_API_KEY     = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL       = os.getenv("GEMINI_MODEL", "gemini-flash-latest")

GEMINI_URL = os.getenv("GEMINI_URL")

# ── Ollama ────────────────────────────────────────────────
OLLAMA_MODEL       = os.getenv("OLLAMA_MODEL", "gemma2:2b")
OLLAMA_BASE_URL    = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

# ── App ───────────────────────────────────────────────────
APP_ENV            = os.getenv("APP_ENV", "development")
APP_HOST           = os.getenv("APP_HOST", "0.0.0.0")
APP_PORT           = int(os.getenv("APP_PORT", "8000"))
DEBUG              = os.getenv("DEBUG", "false").lower() == "true"

# ── Database ──────────────────────────────────────────────
DATABASE_URL       = os.getenv("DATABASE_URL")
