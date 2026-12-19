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


def test_groups_in_the_template_stay_separated_by_a_blank_line(project: Project) -> None:
    project.write(b"DB_HOST=x\nDB_PORT=1\nDB_PASSWORD=p\n")
    project.run("--yes")
    assert "\n\n# Used to sign things\nAPP_SECRET_KEY=change-me-too\n" in project.env.read_text(
        encoding="utf-8"
    )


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


def test_values_are_not_printed_when_the_file_cannot_be_decoded(
    project: Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.write(b"\xff\xfe" + CANARY_MINE.encode())
    assert project.run("--check") == 2
    _assert_no_canary(capsys)


def test_crlf_file_stays_crlf_and_old_bytes_are_untouched(project: Project) -> None:
    original = b"# my notes\r\nDB_HOST=x\r\n\r\nZZ=1\r\n"
    project.write(original)
    assert project.run("--yes") == 0
    data = project.env.read_bytes()
    assert data.startswith(original)
    assert b"\n" not in data.replace(b"\r\n", b"")


def test_lf_file_stays_lf(project: Project) -> None:
    project.write(b"DB_HOST=x\n")
    project.run("--yes")
    assert b"\r" not in project.env.read_bytes()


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


def test_byte_order_mark_is_kept(project: Project) -> None:
    project.write(b"\xef\xbb\xbfDB_HOST=x\n")
    project.run("--yes")
    data = project.env.read_bytes()
    assert data.startswith(b"\xef\xbb\xbfDB_HOST=x\n")
    assert data.count(b"\xef\xbb\xbf") == 1


def test_without_a_terminal_nothing_is_written(
    project: Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.write(b"DB_HOST=x\n")
    assert project.run() == 1
    assert project.env.read_bytes() == b"DB_HOST=x\n"
    assert project.leftovers() == []
    assert "--yes" in capsys.readouterr().err


def test_eof_on_the_prompt_means_no(
    project: Project, answer: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project.write(b"DB_HOST=x\n")

    def eof(_prompt: str) -> str:
        raise EOFError

    monkeypatch.setattr(sync_env, "_ask", eof)
    assert project.run() == 1
    assert project.env.read_bytes() == b"DB_HOST=x\n"


@pytest.mark.parametrize("reply", ["", "n", "no", "maybe", "  "])
def test_anything_but_yes_declines(project: Project, answer: list[str], reply: str) -> None:
    project.write(b"DB_HOST=x\n")
    answer.append(reply)
    assert project.run() == 1
    assert project.env.read_bytes() == b"DB_HOST=x\n"
    assert project.leftovers() == []


@pytest.mark.parametrize("reply", ["y", "Y", "yes", " yes ", "c", "có"])
def test_yes_writes(project: Project, answer: list[str], reply: str) -> None:
    project.write(b"DB_HOST=x\n")
    answer.append(reply)
    assert project.run() == 0
    assert "DB_PORT=15432" in project.env.read_text(encoding="utf-8")


@pytest.mark.parametrize("before", [b"DB_HOST=x\n", None])
def test_edits_made_while_the_question_is_open_are_kept(
    project: Project, answer: list[str], monkeypatch: pytest.MonkeyPatch, before: bytes | None
) -> None:
    project.write(before)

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


def test_extra_and_optional_variables_are_reported_but_not_changed(
    project: Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.write(
        b"DB_HOST=1\nDB_PORT=2\nDB_PASSWORD=3\nAPP_SECRET_KEY=4\nLLM_MODEL=5\nMY_EXTRA=6\n"
    )
    assert project.run("--check") == 0
    out = capsys.readouterr().out
    assert "MY_EXTRA" in out
    assert "API_CORS_ORIGINS" in out
    assert project.run("--yes") == 0
    text = project.env.read_text(encoding="utf-8")
    assert "MY_EXTRA=6" in text
    assert "API_CORS_ORIGINS" not in text


def test_differing_non_secret_names_are_listed_but_secret_ones_are_not(
    project: Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.write(
        b"DB_HOST=1\nDB_PORT=2\nDB_PASSWORD=real-one\nAPP_SECRET_KEY=real-two\nLLM_MODEL=5\n"
    )
    project.run("--check")
    out = capsys.readouterr().out
    assert "DB_HOST" in out
    assert "LLM_MODEL" in out
    assert "DB_PASSWORD" not in out
    assert "APP_SECRET_KEY" not in out


def test_secret_left_at_the_template_placeholder_is_flagged(
    project: Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.write(b"DB_HOST=1\nDB_PORT=2\nDB_PASSWORD=change-me\nAPP_SECRET_KEY=k\nLLM_MODEL=5\n")
    project.run("--check")
    assert "DB_PASSWORD" in capsys.readouterr().out


def test_added_secrets_are_not_generated_and_the_user_is_reminded(
    project: Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.write(b"DB_HOST=1\n")
    project.run("--yes")
    out = capsys.readouterr().out
    assert "DB_PASSWORD=change-me\n" in project.env.read_text(encoding="utf-8")
    assert "DB_PASSWORD" in out
    assert "APP_SECRET_KEY" in out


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


def test_env_is_not_created_without_a_terminal(project: Project) -> None:
    project.write(None)
    assert project.run() == 1
    assert not project.env.exists()
    assert project.run("--check") == 1
    assert not project.env.exists()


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


@needs_git
def test_gitignore_change_is_part_of_the_plan_and_needs_consent(
    project: Project, capsys: pytest.CaptureFixture[str]
) -> None:
    _git_init(project.root, "")
    project.write(b"DB_HOST=x\n")
    assert project.run("--check") == 1
    assert ".gitignore" in capsys.readouterr().out
    assert (project.root / ".gitignore").read_text(encoding="utf-8") == ""


@needs_git
def test_untracked_ignored_state_is_not_touched_when_already_ignored(project: Project) -> None:
    _git_init(project.root, ".env\n.env.*\n!.env.example\n")
    before = (project.root / ".gitignore").read_bytes()
    project.write(b"DB_HOST=x\n")
    project.run("--yes")
    assert (project.root / ".gitignore").read_bytes() == before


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


def test_a_backup_created_by_someone_else_in_the_meantime_is_not_replaced(tmp_path: Path) -> None:
    taken = tmp_path / ".env.bak.x"
    taken.write_bytes(b"first")
    with pytest.raises(FileExistsError):
        sync_env._write_backup(taken, b"second")
    assert taken.read_bytes() == b"first"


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


def test_write_goes_through_a_temp_file_in_the_same_directory(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    project.write(b"DB_HOST=x\n")
    seen: list[tuple[str, str]] = []
    real_replace = os.replace

    def spy(source: str | Path, target: str | Path) -> None:
        seen.append((str(Path(source).parent), str(target)))
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", spy)
    project.run("--yes")
    assert seen == [(str(project.root), str(project.env))]


def test_missing_template_is_an_error(project: Project) -> None:
    project.env.write_bytes(b"A=1\n")
    assert project.run("--yes") == 2
    assert project.env.read_bytes() == b"A=1\n"


class TestParsing:
    def test_assignment_forms(self) -> None:
        parsed = sync_env.parse_env(
            "export A=1\n"
            "B = 2\n"
            'C="quoted # not a comment"\n'
            "D='single'\n"
            "E=\n"
            "F=value # trailing comment\n"
            "  G=indented\n"
            "# H=commented\n"
            "\n"
        )
        assert parsed.values == {
            "A": "1",
            "B": "2",
            "C": "quoted # not a comment",
            "D": "single",
            "E": "",
            "F": "value",
            "G": "indented",
        }
        assert parsed.invalid_lines == []

    def test_duplicates_and_invalid_lines(self) -> None:
        parsed = sync_env.parse_env("A=1\nnot an assignment\nA=2\n=3\n9X=1\n")
        assert parsed.values["A"] == "2"
        assert parsed.duplicates == ["A"]
        assert parsed.invalid_lines == [2, 4, 5]

    def test_unterminated_quote_does_not_crash(self) -> None:
        assert sync_env.parse_env('A="never closed\n').values == {"A": "never closed"}

    def test_export_form_counts_as_present(self, project: Project) -> None:
        project.write(b"export DB_HOST=1\nexport  DB_PORT = 2\n")
        project.run("--yes")
        text = project.env.read_text(encoding="utf-8")
        assert text.count("DB_HOST") == 1
        assert text.count("DB_PORT") == 1

    def test_empty_value_counts_as_present_and_is_reported(
        self, project: Project, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project.write(b"DB_HOST=\nDB_PORT=2\nDB_PASSWORD=p\nAPP_SECRET_KEY=k\nLLM_MODEL=m\n")
        assert project.run("--check") == 0
        assert "DB_HOST" in capsys.readouterr().out

    def test_duplicate_and_invalid_lines_are_reported_without_content(
        self, project: Project, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project.write(
            f"DB_HOST=1\nDB_HOST=2\nsecret stuff {CANARY_SECRET}\nDB_PORT=1\n"
            "DB_PASSWORD=p\nAPP_SECRET_KEY=k\nLLM_MODEL=m\n".encode()
        )
        assert project.run("--check") == 0
        captured = capsys.readouterr()
        assert "DB_HOST" in captured.out
        assert "3" in captured.out
        assert CANARY_SECRET not in captured.out + captured.err
