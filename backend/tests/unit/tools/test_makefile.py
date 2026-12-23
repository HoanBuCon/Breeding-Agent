"""Guard rails on the Makefile: portable recipes and no target that destroys data by accident."""

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[4]
MAKEFILE = ROOT / "Makefile"
HELP_SCRIPT = ROOT / "scripts" / "make_help.py"
TARGET = re.compile(r"^([A-Za-z0-9_-]+):(?!=)")
NON_PORTABLE = re.compile(
    r"&&|\|\||\bexport\b|\brm\b|\bsleep\b|\[ -|\bcat\b|\becho\b|\bcp\b|\$\(shell"
)
DESTRUCTIVE = re.compile(r"reset-db|create-template|down\b|--volumes|\s-v\b|rm -|prune|--yes")
EXPENSIVE = re.compile(r"\bchat\b|helpdesk-eval|-m llm|pytest.*llm")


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


def _load_help() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_help", HELP_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["make_help"] = module
    spec.loader.exec_module(module)
    return module


def test_every_target_has_a_description_and_is_phony() -> None:
    text = MAKEFILE.read_text(encoding="utf-8")
    phony = " ".join(re.findall(r"^\.PHONY:(.*?)(?=\n\n|\n[A-Za-z#])", text, re.S | re.M))
    phony = phony.replace("\\\n", " ").split()
    for line in text.splitlines():
        match = TARGET.match(line)
        if match:
            assert "##" in line, f"{match.group(1)} has no ## description"
            assert match.group(1) in phony, f"{match.group(1)} is not .PHONY"


def test_recipes_use_only_portable_commands() -> None:
    for target, lines in _recipes().items():
        for line in lines:
            assert not NON_PORTABLE.search(line), f"{target}: {line}"


def test_only_db_reset_can_drop_a_database() -> None:
    for target, lines in _recipes().items():
        for line in lines:
            if DESTRUCTIVE.search(line):
                assert target == "db-reset", f"{target}: {line}"
    assert "--yes" not in " ".join(_recipes()["db-reset"])


def test_db_stop_only_stops_the_db_service() -> None:
    assert _recipes()["db-stop"] == ["docker compose stop db"]


def test_no_target_calls_a_paid_llm() -> None:
    for target, lines in _recipes().items():
        for line in lines:
            assert not EXPENSIVE.search(line), f"{target}: {line}"


def test_help_lists_every_target() -> None:
    listed = "\n".join(_load_help().describe(MAKEFILE.read_text(encoding="utf-8")))
    for target in _recipes():
        assert f"make {target} " in listed + " "


@pytest.mark.parametrize("name", ["env", "env-check"])
def test_env_targets_use_the_sync_script(name: str) -> None:
    assert "scripts/sync_env.py" in " ".join(_recipes()[name])


@pytest.mark.parametrize(
    ("name", "command"), [("db-upgrade", "upgrade-db"), ("worker", "run-worker")]
)
def test_admin_targets_call_their_command(name: str, command: str) -> None:
    assert _recipes()[name] == [f"$(BACKEND) helpdesk-admin {command}"]
