"""Write the API's OpenAPI document to a file without starting a server or touching the database.

Usage (from backend/): uv run python ../scripts/export_openapi.py ../frontend/openapi.json
"""

import json
import sys
from pathlib import Path

from helpdesk.api.app import create_app


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("openapi.json")
    document = create_app().openapi()
    target.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
