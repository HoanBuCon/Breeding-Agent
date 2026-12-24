"""No Makefile target destroys data by accident."""

import re
from pathlib import Path

MAKEFILE = Path(__file__).resolve().parents[4] / "Makefile"
TARGET = re.compile(r"^([A-Za-z0-9_-]+):(?!=)")
DESTRUCTIVE = re.compile(r"reset-db|create-template|down\b|--volumes|\s-v\b|rm -|prune|--yes")


def _recipes() -> dict[str, list[str]]:
    recipes: dict[str, list[str]] = {}
    current = ""
    for line in MAKEFILE.read_text(encoding="utf-8").splitlines():
        match = TARGET.match(line)
        if match:
            current = match.group(1)
            recipes[current] = []
        elif line.startswith("\t") and current:
            recipes[current].append(line.strip())
    return recipes


def test_only_db_reset_can_drop_a_database_and_it_still_asks() -> None:
    for target, lines in _recipes().items():
        for line in lines:
            if DESTRUCTIVE.search(line):
                assert target == "db-reset", f"{target}: {line}"
    assert "--yes" not in " ".join(_recipes()["db-reset"])
