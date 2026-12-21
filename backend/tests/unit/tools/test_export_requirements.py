"""scripts/export_requirements.py: requirements files generated from uv.lock, checked for drift."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "export_requirements.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("export_requirements", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


exporter = _load()


def _fake_export(content: dict[str, str]):
    """A runner that writes ``content[file name]`` where uv export would write the file."""

    def run(command: list[str]) -> None:
        output = Path(command[command.index("--output-file") + 1])
        output.write_bytes(content[output.name].encode("utf-8"))  # LF, as uv writes it

    return run


FRESH = {"requirements.txt": "a==1 \\\n    --hash=sha256:aa\n", "requirements-rag.txt": "b==2\n"}


def test_the_command_pins_from_the_lock_and_leaves_out_what_pip_does_not_need():
    command = exporter.export_command(("rag",), Path("out.txt"))
    for flag in ("--locked", "--no-dev", "--no-emit-project", "--no-header"):
        assert flag in command
    assert command[command.index("--extra") + 1] == "rag"
    assert "--no-hashes" not in command


def test_the_base_file_has_no_extra_group():
    assert "--extra" not in exporter.export_command((), Path("out.txt"))
    assert exporter.TARGETS["requirements-rag.txt"] == ("rag",)


def test_files_equal_to_a_fresh_export_are_not_stale(tmp_path: Path):
    for name, text in FRESH.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert exporter.stale_files(tmp_path, _fake_export(FRESH)) == []


def test_a_hand_edited_version_is_stale(tmp_path: Path):
    for name, text in FRESH.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("a==0 \\\n    --hash=sha256:aa\n", encoding="utf-8")
    assert exporter.stale_files(tmp_path, _fake_export(FRESH)) == ["requirements.txt"]


def test_a_missing_file_is_stale(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text(FRESH["requirements.txt"], encoding="utf-8")
    assert exporter.stale_files(tmp_path, _fake_export(FRESH)) == ["requirements-rag.txt"]


def test_windows_line_endings_alone_are_not_a_difference(tmp_path: Path):
    for name, text in FRESH.items():
        (tmp_path / name).write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert exporter.stale_files(tmp_path, _fake_export(FRESH)) == []


def test_check_mode_fails_when_a_file_is_stale(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setattr(exporter, "BACKEND", tmp_path)
    assert exporter.main(["--check"], _fake_export(FRESH)) == 1
    for name, text in FRESH.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert exporter.main(["--check"], _fake_export(FRESH)) == 0


def test_the_committed_files_match_the_lock():
    """The same check as CI, on the real files (runs uv export, no network)."""
    assert exporter.main(["--check"]) == 0


def test_an_unknown_argument_is_refused():
    assert exporter.main(["--force"]) == 2
