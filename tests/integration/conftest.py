"""
Auto-apply the `integration` marker to every test collected under tests/integration/.
"""
import pytest


def pytest_collection_modifyitems(config, items):
    for item in items:
        if "tests/integration/" in str(item.fspath).replace("\\", "/"):
            item.add_marker(pytest.mark.integration)