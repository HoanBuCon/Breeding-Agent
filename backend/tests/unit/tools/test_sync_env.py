"""Safety rules of scripts/sync_env.py. Fake data in tmp_path; no database and no real .env."""

import importlib.util
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "sync_env.py"
CANARY_MINE = "mine-canary-7391"
CANARY_TEMPLATE = "template-canary-5528"
CANARY_SECRET = "secret-canary-9046"
CANARIES = (CANARY_MINE, CANARY_TEMPLATE, CANARY_SECRET)
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("sync_env", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["sync_env"] = module
    spec.loader.exec_module(module)
    return module


sync_env = _load_script()

TEMPLATE = (
    "# Copy to .env\n"
    "\n"
    "# --- Database ---\n"
    "DB_HOST=127.0.0.1\n"
    "# Kept below 49152\n"
    "DB_PORT=15432\n"
    "DB_PASSWORD=change-me\n"
    "\n"
    "# Used to sign things\n"
    "APP_SECRET_KEY=change-me-too\n"
    "LLM_MODEL=model-a\n"
    "\n"
    "# Optional\n"
    "# API_CORS_ORIGINS=[]\n"
)


class Project:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.env = root / ".env"
        self.example = root / ".env.example"

    def write(self, env: bytes | None, template: str = TEMPLATE) -> None:
        self.example.write_bytes(template.encode("utf-8"))
        if env is not None:
            self.env.write_bytes(env)

    def run(self, *args: str) -> int:
        return sync_env.main(["--root", str(self.root), *args])

    def leftovers(self) -> list[str]:
        return sorted(
            p.name
            for p in self.root.iterdir()
            if p.name.startswith(".env.") and p.name != ".env.example"
        )


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project(tmp_path)


@pytest.fixture
def answer(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Pretend stdin is a terminal; the list holds the answers that will be given, in order."""
    answers: list[str] = []
    monkeypatch.setattr(sync_env, "_is_interactive", lambda: True)

    def ask(_prompt: str) -> str:
        return answers.pop(0)

    monkeypatch.setattr(sync_env, "_ask", ask)
    return answers


@pytest.fixture(autouse=True)
def not_interactive_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync_env, "_is_interactive", lambda: False)


def _git(*args: str) -> int:
    return subprocess.run(["git", *args], check=False).returncode  # noqa: S603, S607


def _is_ignored(root: Path, relative: str) -> bool:
    return _git("-C", str(root), "check-ignore", "-q", relative) == 0


def _git_init(root: Path, gitignore: str = "") -> None:
    assert _git("init", "-q", str(root)) == 0
    (root / ".gitignore").write_text(gitignore, encoding="utf-8")


def _assert_no_canary(capsys: pytest.CaptureFixture[str]) -> None:
    captured = capsys.readouterr()
    for canary in CANARIES:
        assert canary not in captured.out + captured.err


def test_missing_variables_are_appended_with_their_comments(project: Project) -> None:
    project.write(b"DB_HOST=1.2.3.4\nDB_PORT=1\n")
    assert project.run("--yes") == 0
    text = project.env.read_text(encoding="utf-8")
    assert text.startswith("DB_HOST=1.2.3.4\nDB_PORT=1\n")
    assert "# Used to sign things\nAPP_SECRET_KEY=change-me-too\n" in text
    assert "DB_PASSWORD=change-me\n" in text
    assert "LLM_MODEL=model-a\n" in text
    assert "DB_HOST=127.0.0.1" not in text


def test_existing_values_are_never_overwritten(project: Project) -> None:
    project.write(f"DB_HOST={CANARY_MINE}\nLLM_MODEL=other\n".encode())
    assert project.run("--yes") == 0
    values = sync_env.parse_env(project.env.read_text(encoding="utf-8")).values
    assert values["DB_HOST"] == CANARY_MINE
    assert values["LLM_MODEL"] == "other"
    assert values["DB_PORT"] == "15432"


def test_values_are_never_printed(project: Project, capsys: pytest.CaptureFixture[str]) -> None:
    template = TEMPLATE.replace("change-me-too", CANARY_TEMPLATE).replace(
        "DB_HOST=127.0.0.1", f"DB_HOST={CANARY_TEMPLATE}"
    )
    project.write(
        (
            f"DB_HOST={CANARY_MINE}\nDB_PASSWORD={CANARY_SECRET}\nEXTRA={CANARY_MINE}\n"
            f"broken line with {CANARY_MINE}\n"
        ).encode(),
        template,
    )
    for args in (["--check"], [], ["--yes"], ["--yes"]):
        project.run(*args)
        _assert_no_canary(capsys)


def test_crlf_file_stays_crlf_and_old_bytes_are_untouched(project: Project) -> None:
    original = b"# my notes\r\nDB_HOST=x\r\n\r\nZZ=1\r\n"
    project.write(original)
    assert project.run("--yes") == 0
    data = project.env.read_bytes()
    assert data.startswith(original)
    assert b"\n" not in data.replace(b"\r\n", b"")


def test_file_without_final_newline_is_handled(project: Project) -> None:
    project.write(b"DB_HOST=x\nDB_PORT=1\nDB_PASSWORD=p\nAPP_SECRET_KEY=k\nLLM_MODEL=m")
    assert project.run("--yes") == 0
    data = project.env.read_bytes()
    assert data.startswith(b"DB_HOST=x\nDB_PORT=1\nDB_PASSWORD=p\nAPP_SECRET_KEY=k\nLLM_MODEL=m")
    assert project.run("--check") == 0

    project.write(b"DB_HOST=x")
    project.run("--yes")
    values = sync_env.parse_env(project.env.read_text(encoding="utf-8")).values
    assert values["DB_HOST"] == "x"
    assert values["DB_PORT"] == "15432"


def test_without_a_terminal_nothing_is_written(
    project: Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.write(b"DB_HOST=x\n")
    assert project.run() == 1
    assert project.env.read_bytes() == b"DB_HOST=x\n"
    assert project.leftovers() == []
    assert "--yes" in capsys.readouterr().err


def test_anything_but_yes_declines(project: Project, answer: list[str]) -> None:
    project.write(b"DB_HOST=x\n")
    answer.append("")
    assert project.run() == 1
    assert project.env.read_bytes() == b"DB_HOST=x\n"
    assert project.leftovers() == []


def test_yes_writes(project: Project, answer: list[str]) -> None:
    project.write(b"DB_HOST=x\n")
    answer.append("y")
    assert project.run() == 0
    assert "DB_PORT=15432" in project.env.read_text(encoding="utf-8")


def test_edits_made_while_the_question_is_open_are_kept(
    project: Project, answer: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project.write(b"DB_HOST=x\n")

    def edit_then_agree(_prompt: str) -> str:
        project.env.write_bytes(b"DB_HOST=edited\n")
        return "y"

    monkeypatch.setattr(sync_env, "_ask", edit_then_agree)
    assert project.run() == 2
    assert project.env.read_bytes() == b"DB_HOST=edited\n"
    assert project.leftovers() == []


def test_check_never_writes_and_reports_by_exit_code(project: Project) -> None:
    project.write(b"DB_HOST=x\n")
    assert project.run("--check") == 1
    assert project.run("--check", "--yes") == 1
    assert project.env.read_bytes() == b"DB_HOST=x\n"
    assert project.leftovers() == []

    project.run("--yes")
    assert project.run("--check") == 0


def test_second_run_changes_nothing(project: Project) -> None:
    project.write(b"DB_HOST=1\n")
    project.run("--yes")
    after_first = project.env.read_bytes()
    names_after_first = project.leftovers()
    assert project.run("--yes") == 0
    assert project.env.read_bytes() == after_first
    assert project.leftovers() == names_after_first


def test_env_is_created_from_the_template_after_asking(project: Project, answer: list[str]) -> None:
    project.write(None, TEMPLATE)
    project.example.write_bytes(TEMPLATE.replace("\n", "\r\n").encode())
    answer.append("")
    assert project.run() == 1
    assert not project.env.exists()
    answer.append("y")
    assert project.run() == 0
    assert project.env.read_bytes() == project.example.read_bytes()


@needs_git
def test_backup_is_made_before_writing_and_is_git_ignored(project: Project) -> None:
    _git_init(project.root, ".env\n.env.*\n!.env.example\n")
    project.write(b"DB_HOST=x\n")
    assert project.run("--yes") == 0
    backups = [n for n in project.leftovers() if n.startswith(".env.bak.")]
    assert len(backups) == 1
    assert (project.root / backups[0]).read_bytes() == b"DB_HOST=x\n"
    assert _is_ignored(project.root, backups[0])


@needs_git
def test_gitignore_gets_the_missing_patterns_before_the_backup_is_written(
    project: Project,
) -> None:
    _git_init(project.root, "node_modules/\n")
    project.write(b"DB_HOST=x\n")
    assert project.run("--yes") == 0
    gitignore = (project.root / ".gitignore").read_text(encoding="utf-8")
    assert gitignore.startswith("node_modules/\n")
    for relative in (".env", next(n for n in project.leftovers() if "bak" in n)):
        assert _is_ignored(project.root, relative)


def test_an_existing_backup_is_never_overwritten(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixed = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    monkeypatch.setattr(sync_env, "_utc_now", lambda: fixed)
    project.write(b"DB_HOST=first\n")
    project.run("--yes")
    backups = [n for n in project.leftovers() if n.startswith(".env.bak.")]
    assert len(backups) == 1
    first_backup = project.root / backups[0]
    first_content = first_backup.read_bytes()

    project.write(b"DB_HOST=second\n")
    project.run("--yes")
    assert first_backup.read_bytes() == first_content
    assert len([n for n in project.leftovers() if n.startswith(".env.bak.")]) == 2


def test_failed_replace_leaves_the_original_and_no_temp_file(
    project: Project, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project.write(b"DB_HOST=x\n")

    def fail(*_args: object, **_kwargs: object) -> None:
        raise OSError("disk says no")

    monkeypatch.setattr(os, "replace", fail)
    assert project.run("--yes") == 2
    assert "disk says no" in capsys.readouterr().err
    assert project.env.read_bytes() == b"DB_HOST=x\n"
    assert not [n for n in project.leftovers() if n.endswith(".tmp")]


def test_exported_and_empty_assignments_count_as_present(project: Project) -> None:
    project.write(b"export DB_HOST=1\nexport  DB_PORT = 2\nDB_PASSWORD=\n")
    project.run("--yes")
    text = project.env.read_text(encoding="utf-8")
    assert [text.count(n) for n in ("DB_HOST", "DB_PORT", "DB_PASSWORD")] == [1, 1, 1]


def test_byte_order_mark_is_kept(project: Project) -> None:
    project.write(b"\xef\xbb\xbfDB_HOST=x\n")
    project.run("--yes")
    data = project.env.read_bytes()
    assert data.startswith(b"\xef\xbb\xbfDB_HOST=x\n")
    assert data.count(b"\xef\xbb\xbf") == 1
