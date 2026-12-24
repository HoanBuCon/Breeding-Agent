"""Write the OpenAPI documents to files without starting a server or touching a database.

Usage (from backend/):
    uv run python ../scripts/export_openapi.py ../frontend/openapi.json
    uv run python ../scripts/export_openapi.py --internal ../docs/api
"""

import json
import sys
from pathlib import Path
from typing import Any, cast

from agent67.api import create_agent_app
from helpdesk.api.app import create_app
from helpdesk.api.internal import create_core_internal_app
from helpdesk.contract.core_client import CoreClient

# The two sides of the internal API (FR-SVC-09); CI fails when a committed file is out of date.
INTERNAL_DOCUMENTS = ("core-internal.openapi.json", "agent-internal.openapi.json")


def _write(document: dict[str, Any], target: Path) -> None:
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    target.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    if sys.argv[1:2] == ["--internal"]:
        folder = Path(sys.argv[2])
        folder.mkdir(parents=True, exist_ok=True)
        # The routes are only described, so nothing has to answer them.
        core = create_core_internal_app(cast("CoreClient", None), "")
        for name, app in zip(INTERNAL_DOCUMENTS, (core, create_agent_app()), strict=True):
            _write(app.openapi(), folder / name)
        return
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("openapi.json")
    _write(create_app().openapi(), target)


if __name__ == "__main__":
    main()
