"""One version number: the API reads the backend's, the web package repeats it."""

import json
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).parents[4]


def test_backend_and_frontend_carry_the_same_version():
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert package["version"] == version("helpdesk")
