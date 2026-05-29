"""
Shared Pydantic field-validator helpers used across request schemas.

Every request that takes a list of free-text items (skills, interests, etc.)
or a single free-text identifier (current_role, target_role, goal, name) ends
up enforcing the same hygiene rules:

  - strip surrounding whitespace
  - reject whitespace-only / empty entries
  - reject over-length entries
  - for identifier strings, require at least one alphabetic character so we
    don't pass punctuation-only or numeric-only "roles" to the LLM

Centralising the rules here keeps the per-schema validators down to a
two-line wrapper and means a future tweak (e.g. raising the cap) lands in
one place.
"""
from typing import Iterable


def normalize_string_list(
    value: Iterable,
    *,
    field_label: str,
    max_len: int,
) -> list[str]:
    """
    Strip + reject empty/whitespace-only/over-length entries in a list.

    Raises:
        ValueError: with a user-facing message naming `field_label`.
    """
    cleaned: list[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise ValueError(f"Each {field_label} entry must be a string.")
        stripped = raw.strip()
        if not stripped:
            raise ValueError(
                f"{field_label} entries cannot be empty or whitespace-only."
            )
        if len(stripped) > max_len:
            raise ValueError(
                f"{field_label} entries cannot exceed {max_len} characters; "
                f"got: {stripped[:30]!r}…"
            )
        cleaned.append(stripped)
    return cleaned


def normalize_alpha_string(
    value: str,
    *,
    field_label: str,
    max_len: int,
) -> str:
    """
    Strip + reject empty / punctuation-only / over-length identifier strings.

    Raises:
        ValueError: with a user-facing message naming `field_label`.
    """
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_label} cannot be empty or whitespace-only.")
    if not any(ch.isalpha() for ch in stripped):
        raise ValueError(
            f"{field_label} must contain at least one alphabetic character."
        )
    if len(stripped) > max_len:
        raise ValueError(
            f"{field_label} cannot exceed {max_len} characters."
        )
    return stripped


def normalize_substantive_text(
    value: str,
    *,
    field_label: str,
    min_alpha_chars: int,
    max_len: int,
) -> str:
    """
    Strip + reject identifier-style text that's too thin to be meaningful.

    Stricter than `normalize_alpha_string`: requires at least
    `min_alpha_chars` alphabetic characters, so "idk", ".", "?" fail. Used
    for fields like an interview question or candidate answer where the LLM
    needs real content to work with.
    """
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_label} cannot be empty or whitespace-only.")
    alpha_count = sum(1 for ch in stripped if ch.isalpha())
    if alpha_count < min_alpha_chars:
        raise ValueError(
            f"{field_label} is too thin to analyze "
            f"(needs at least {min_alpha_chars} alphabetic characters)."
        )
    if len(stripped) > max_len:
        raise ValueError(
            f"{field_label} cannot exceed {max_len} characters."
        )
    return stripped
