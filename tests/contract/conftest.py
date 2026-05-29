"""
Gating for contract tests — only runs when AI_CONTRACT_TESTS=1 in the environment.
"""
import os

import pytest


def pytest_collection_modifyitems(config, items):
    if os.environ.get("AI_CONTRACT_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="Set AI_CONTRACT_TESTS=1 to run contract tests")
    for item in items:
        if "contract" in [m.name for m in item.iter_markers()]:
            item.add_marker(skip)