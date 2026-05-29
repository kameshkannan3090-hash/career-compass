"""
Contract test against a local Ollama server.

Skipped unless AI_CONTRACT_TESTS=1 and the Ollama server is reachable. Verifies
that the configured local model returns text our JSON cleaner can parse.
"""
import httpx
import pytest

from app import config
from app.ai.base import OllamaClient
from app.utils.parse_utils import parse_json_response
from app.utils.prompt_utils import build_career_recommend_prompt
from app.schemas.career import CareerRecommendRequest


def _ollama_is_up() -> bool:
    try:
        r = httpx.get(f"{config.OLLAMA_BASE_URL}/api/tags", timeout=2.0)
        return r.status_code == 200
    except Exception:  # pylint: disable=broad-exception-caught
        return False


pytestmark = [
    pytest.mark.contract,
    pytest.mark.skipif(
        not _ollama_is_up(),
        reason=f"Ollama not reachable at {config.OLLAMA_BASE_URL}",
    ),
]


@pytest.fixture(scope="module")
def ollama() -> OllamaClient:
    return OllamaClient()


@pytest.mark.asyncio
async def test_ollama_returns_parseable_json_for_career(ollama):
    req = CareerRecommendRequest(
        current_role="Junior Data Analyst",
        skills=["Python", "SQL"],
        years_experience=2,
        interests=["machine learning"],
        experience_level="junior",
    )
    raw = await ollama.complete(build_career_recommend_prompt(req))
    data = parse_json_response(raw)

    assert "recommendations" in data
    assert isinstance(data["recommendations"], list)