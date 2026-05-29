"""
Utility functions for parsing and sanitizing unstructured LLM outputs.

This module provides tools to extract, clean, and fix JSON payloads returned by
AI models, including handling markdown code fences, embedded prose, common formatting
anomalies, and safely normalizing target data field types.
"""
import json
import re
from app.utils.logger import logger

def parse_json_response(raw: str) -> dict:
    """
    Parse a JSON response from an AI model.
    Handles common issues like markdown code fences,
    leading/trailing prose, and slightly malformed JSON.
    """

    # Step 1 — strip markdown code fences if present
    # e.g. ```json { ... } ``` or ``` { ... } ```
    cleaned = re.sub(r"```(?:json)?", "", raw).strip()

    # Step 2 — attempt direct parse first (happy path)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        logger.error("Failed to parse AI response: %s", raw)

    # Step 3 — AI sometimes wraps JSON in prose
    # e.g. "Here is the result: { ... } Hope that helps!"
    # Extract the first { ... } block
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            logger.error("Failed to parse extracted JSON block: %s", match.group())


    # Step 4 — attempt to fix common JSON issues
    # e.g. trailing commas, single quotes instead of double
    fixed = _attempt_fix(cleaned)
    try:
        return json.loads(fixed)
    except json.JSONDecodeError:
        logger.error("Error decoding JSON")

    # Step 5 — nothing worked, raise with context
    raise ValueError(
        f"Could not parse AI response as JSON. "
        f"First 1000 chars: {cleaned[:10000]}"
    )


def _attempt_fix(raw: str) -> str:
    """
    Attempt to fix common JSON formatting issues
    produced by AI models.
    """

    # Replace single quotes with double quotes
    # (only when used as JSON string delimiters)
    fixed = re.sub(r"(?<![\\])'", '"', raw)

    # Remove trailing commas before closing braces/brackets
    # e.g. {"key": "value",} or ["a", "b",]
    fixed = re.sub(r",\s*([}\]])", r"\1", fixed)

    # Remove JavaScript-style comments
    # e.g. // comment or /* comment */
    fixed = re.sub(r"//.*?\n", "\n", fixed)
    fixed = re.sub(r"/\*.*?\*/", "", fixed, flags=re.DOTALL)

    return fixed.strip()


def extract_list_field(data: dict, field: str) -> list[str]:
    """
    Safely extract a list field from a parsed dict.
    Handles cases where the AI returns a comma-separated
    string instead of a proper JSON array.

    Example:
        data = {"skills": "Python, SQL, Tableau"}
        extract_list_field(data, "skills")
        → ["Python", "SQL", "Tableau"]
    """
    value = data.get(field, [])

    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]

    if isinstance(value, str) and value.strip():
        return [v.strip() for v in value.split(",") if v.strip()]

    return []


def extract_int_field(data: dict, field: str, default: int = 0) -> int:
    """
    Safely extract an integer field from a parsed dict.
    Handles cases where the AI returns a number as a string.

    Example:
        data = {"estimated_transition_months": "9"}
        extract_int_field(data, "estimated_transition_months")
        → 9
    """
    value = data.get(field, default)
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def extract_float_field(data: dict, field: str, default: float = 0.0) -> float:
    """
    Safely extract a float field from a parsed dict.
    Handles cases where the AI returns a float as a string
    or as a percentage integer (e.g. 75 instead of 0.75).

    Example:
        data = {"match_score": "0.75"}
        extract_float_field(data, "match_score")
        → 0.75
    """
    value = data.get(field, default)
    try:
        result = float(value)
        # Normalise percentage integers to 0.0–1.0 range
        if result > 1.0:
            result = result / 100.0
        return round(result, 2)
    except (ValueError, TypeError):
        return default
