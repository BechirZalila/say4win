import sys

import pytest


def pytest_collection_modifyitems(config, items):
    """Les tests marqués `windows` sont ignorés hors de Windows."""
    if sys.platform == "win32":
        return
    ignorer = pytest.mark.skip(reason="nécessite Windows")
    for item in items:
        if "windows" in item.keywords:
            item.add_marker(ignorer)
