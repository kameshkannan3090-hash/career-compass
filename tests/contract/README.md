# Contract tests

These tests hit the **real** Gemini API or local Ollama server. They are
**opt-in only** — excluded from the default `pytest` run.

## Why

Unit and integration tests use a `FakeAIClient` and verify our wiring. They do
*not* tell us whether the real LLM still:

- accepts our prompts without triggering safety filters
- returns JSON we can actually parse
- meets latency requirements

Run these before a release, after prompt changes, or when bumping AI provider
versions.

## Running

Contract tests are gated three ways: the `contract` pytest marker, an
`AI_CONTRACT_TESTS=1` env var, and provider-specific reachability checks.

```bash
# Gemini (requires GEMINI_API_KEY in .env)
AI_CONTRACT_TESTS=1 .venv/bin/python3 -m pytest -m contract tests/contract/test_gemini_live.py -v

# Ollama (requires `ollama serve` running locally with the configured model)
AI_CONTRACT_TESTS=1 .venv/bin/python3 -m pytest -m contract tests/contract/test_ollama_live.py -v

# Everything contract
AI_CONTRACT_TESTS=1 .venv/bin/python3 -m pytest -m contract -v
```

Without `AI_CONTRACT_TESTS=1`, every test in this directory is skipped — safe
to leave unattended in CI.