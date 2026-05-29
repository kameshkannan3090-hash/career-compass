"""
Unit tests for the LLM-side validation contract helper.

`raise_if_validation_error` is the single point where every service detects
an AI-flagged input problem and converts it into a ValueError that the API
layer maps to HTTP 400.
"""
import pytest

from app.utils.llm_call import raise_if_validation_error


def test_returns_none_when_no_validation_error_key():
    """A normal analysis response should pass through silently."""
    assert raise_if_validation_error({"required_skills": ["Python"]}) is None


def test_returns_none_when_validation_error_key_missing():
    assert raise_if_validation_error({}) is None


def test_raises_with_the_llm_message_when_set():
    with pytest.raises(ValueError, match="skills look like gibberish"):
        raise_if_validation_error(
            {"validation_error": "The provided skills look like gibberish."}
        )


def test_strips_whitespace_from_the_raised_message():
    with pytest.raises(ValueError, match="^bad input$"):
        raise_if_validation_error({"validation_error": "  bad input  "})


def test_ignores_empty_string_validation_error():
    """An empty/blank string is treated as 'no error', not a 400 trigger."""
    assert raise_if_validation_error({"validation_error": ""}) is None
    assert raise_if_validation_error({"validation_error": "   "}) is None


def test_ignores_non_string_validation_error():
    """Defensive: an LLM emitting {validation_error: true} or a number should not crash."""
    assert raise_if_validation_error({"validation_error": True}) is None
    assert raise_if_validation_error({"validation_error": 42}) is None
    assert raise_if_validation_error({"validation_error": None}) is None