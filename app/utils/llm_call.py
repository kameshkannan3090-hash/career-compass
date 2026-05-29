"""
Shared helper for the LLM-call + log + parse boilerplate used by every
service. Removes the structural duplication pylint flags as R0801 and gives
the four services one place to evolve the call protocol from.
"""
from app.ai.base import BaseAIClient
from app.schemas.common import LLMMeta
from app.utils.logger import logger
from app.utils.parse_utils import parse_json_response


async def call_ai_and_parse(
    ai_client: BaseAIClient, prompt: str
) -> tuple[dict, LLMMeta]:
    """
    Run a single prompt through the AI client, log model + token usage at INFO,
    and JSON-parse the response.

    Returns:
        A `(data, meta)` pair where `data` is the parsed dict (empty when the
        LLM emitted nothing parseable) and `meta` is the call's LLMMeta.
    """
    ai_resp = await ai_client.complete(prompt)
    logger.info(
        "LLM call: model=%s prompt_tokens=%d completion_tokens=%d total_tokens=%d",
        ai_resp.meta.model,
        ai_resp.meta.prompt_tokens,
        ai_resp.meta.completion_tokens,
        ai_resp.meta.total_tokens,
    )
    return parse_json_response(ai_resp.text) or {}, ai_resp.meta


def raise_if_validation_error(data: dict) -> None:
    """
    Detect the shared LLM-side validation contract and raise.

    Every service prompt now instructs the LLM to return
        {"validation_error": "<user-facing one-sentence explanation>"}
    when the input doesn't make semantic sense for the task (gibberish
    skills, unrecognisable target role, contradictory experience level,
    etc.). When the parsed response carries such a key, raise ValueError
    so the API layer maps it to HTTP 400 with the LLM's explanation.

    Args:
        data: parsed dict returned from `call_ai_and_parse`.

    Raises:
        ValueError: when `data["validation_error"]` is a non-empty string.
    """
    err = data.get("validation_error")
    if isinstance(err, str) and err.strip():
        logger.info("LLM rejected request: %s", err.strip())
        raise ValueError(err.strip())
