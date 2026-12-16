"""Line-counting rules of scripts/count_loc.py. No database is needed."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "count_loc.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("count_loc", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["count_loc"] = module
    spec.loader.exec_module(module)
    return module


count_loc = _load_script()


def _python(source: str) -> tuple[int, int, int, int, int]:
    counts = count_loc.count_python(source)
    return counts.total, counts.blank, counts.comment, counts.docstring, counts.code


def _generic(language: str, source: str) -> tuple[int, int, int, int]:
    counts = count_loc.count_with_syntax(source, count_loc.SYNTAXES[language])
    return counts.total, counts.blank, counts.comment, counts.code


def test_hash_inside_string_is_code_not_comment() -> None:
    assert _python('x = "# not a comment"\n') == (1, 0, 0, 0, 1)


def test_line_with_code_and_trailing_comment_is_code() -> None:
    assert _python("x = 1  # why\n# alone\n") == (2, 0, 1, 0, 1)


def test_docstrings_of_module_class_and_function_are_counted_separately() -> None:
    source = (
        '"""Module doc.\n'
        "\n"
        'More."""\n'
        "\n"
        "class A:\n"
        '    """Class doc."""\n'
        "\n"
        "    def run(self) -> None:\n"
        '        """Function\n'
        "        doc.\n"
        '        """\n'
        "        return None\n"
    )
    assert _python(source) == (12, 3, 0, 6, 3)


def test_multiline_string_data_is_code_including_its_blank_lines() -> None:
    source = 'QUERY = """\nselect 1\n\nfrom t\n"""\n'
    assert _python(source) == (5, 0, 0, 0, 5)


def test_bare_string_after_first_statement_is_not_a_docstring() -> None:
    assert _python('x = 1\n"""not a docstring"""\n') == (2, 0, 0, 0, 2)


def test_multiline_fstring_counts_as_code() -> None:
    source = 'name = "a"\nmessage = f"""\nhello {name}\n\nbye\n"""\n'
    assert _python(source) == (6, 0, 0, 0, 6)


def test_line_continuation_lines_are_code() -> None:
    assert _python("total = 1 + \\\n    2\n") == (2, 0, 0, 0, 2)


def test_total_equals_sum_of_categories() -> None:
    counts = count_loc.count_python('"""d"""\n\n# c\nx = 1\n')
    assert counts.total == counts.blank + counts.comment + counts.docstring + counts.code


def test_python_syntax_error_falls_back_with_warning() -> None:
    counts = count_loc.count_python("def broken(:\n# note\n\nx = 1\n")
    assert (counts.total, counts.blank, counts.comment, counts.code) == (4, 1, 1, 2)
    assert counts.note


def test_unterminated_triple_quote_does_not_crash() -> None:
    counts = count_loc.count_python('x = """open\nstill open\n')
    assert counts.total == 2
    assert counts.note


@pytest.mark.parametrize(
    ("raw", "expected_total"),
    [
        (b"", 0),
        (b"x = 1", 1),
        (b"x = 1\n", 1),
        (b"x = 1\r\ny = 2\r\n", 2),
        (b"x = 1\ry = 2\r", 2),
        (b"\n", 1),
        (b"x = 1\n\n\n", 3),
    ],
)
def test_line_endings_and_missing_final_newline(raw: bytes, expected_total: int) -> None:
    text = count_loc.decode(raw)
    assert count_loc.count_python(text).total == expected_total


def test_crlf_and_lf_give_the_same_counts() -> None:
    lf = b'"""d"""\n\n# c\nx = 1\n'
    assert count_loc.count_python(count_loc.decode(lf)) == count_loc.count_python(
        count_loc.decode(lf.replace(b"\n", b"\r\n"))
    )


def test_utf8_bom_is_ignored_and_invalid_utf8_is_rejected() -> None:
    assert count_loc.decode(b"\xef\xbb\xbfx = 1\n") == "x = 1\n"
    assert count_loc.decode(b"x = '\xff'\n") is None


def test_typescript_comments_and_strings() -> None:
    source = (
        "// line\n"
        "/* block\n"
        "\n"
        "   more */\n"
        'const url = "http://x.test"; // trailing\n'
        "const t = `a\n"
        "\n"
        "b`;\n"
    )
    assert _generic("TypeScript", source) == (8, 1, 3, 4)


def test_css_html_sql_and_shell_comments() -> None:
    assert _generic("CSS", "/* c */\na { color: red; } /* t */\n") == (2, 0, 1, 1)
    assert _generic("HTML", "<!-- c -->\n<p>don't</p>\n") == (2, 0, 1, 1)
    assert _generic("SQL", "-- c\nselect '--x'; /* t */\n/* b\n*/\n") == (4, 0, 3, 1)
    assert _generic("Shell", "# c\necho '#x' # t\n") == (2, 0, 1, 1)
    assert _generic("PowerShell", "<# a\nb #>\nWrite-Host 1\n") == (3, 0, 2, 1)


def test_unterminated_single_line_string_does_not_swallow_the_next_lines() -> None:
    assert _generic("TypeScript", "const a = 'oops\n// real comment\n") == (2, 0, 1, 1)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("backend/src/helpdesk/core/db.py", ("Python", "source")),
        ("backend/tests/unit/test_x.py", ("Python", "test")),
        ("backend/tests/conftest.py", ("Python", "test")),
        ("scripts/count_loc.py", ("Python", "tooling")),
        ("backend/src/helpdesk/cli.py", ("Python", "source")),
        ("web/src/App.tsx", ("TypeScript", "source")),
        ("web/src/App.test.tsx", ("TypeScript", "test")),
        ("backend/pyproject.toml", ("TOML", "config")),
        ("docker-compose.yml", ("YAML", "config")),
        ("knowledge/kb/KB-001.md", ("Markdown", "content")),
        ("backend/src/helpdesk/agent/prompts/system.v1.md", ("Markdown", "content")),
    ],
)
def test_classification_by_path(path: str, expected: tuple[str, str]) -> None:
    assert count_loc.classify(path) == expected


@pytest.mark.parametrize(
    "path",
    [
        "web/node_modules/pkg/index.js",
        "backend/.venv/Lib/site.py",
        "vendor/lib.py",
        "web/dist/app.js",
        "a/__pycache__/x.py",
        "backend/uv.lock",
        "web/package-lock.json",
        "web/app.min.js",
        "web/app.js.map",
    ],
)
def test_library_build_and_lock_paths_are_excluded(path: str) -> None:
    assert count_loc.path_exclusion_reason(path)


def test_ordinary_source_paths_are_not_excluded() -> None:
    assert count_loc.path_exclusion_reason("backend/src/helpdesk/build_report.py") is None


def _write(root: Path, name: str, data: bytes) -> None:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def test_analyze_excludes_generated_binary_undecodable_missing_and_unknown(tmp_path: Path) -> None:
    _write(tmp_path, "ok.py", b"x = 1\n")
    _write(tmp_path, "gen.py", b"# Code generated by tool. DO NOT EDIT.\nx = 1\n")
    _write(tmp_path, "mentions.py", b'"""Rows generated by the seed."""\nx = 1\n')
    _write(tmp_path, "blob.py", b"x = 1\x00\x00\n")
    _write(tmp_path, "latin.py", b"x = '\xff'\n")
    _write(tmp_path, "pic.png", b"not really a png")
    _write(tmp_path, "LICENSE", b"text\n")
    paths = [
        "ok.py",
        "gen.py",
        "mentions.py",
        "blob.py",
        "latin.py",
        "pic.png",
        "LICENSE",
        "gone.py",
    ]

    report = count_loc.analyze(tmp_path, paths)

    assert sorted(item.path for item in report.files) == ["mentions.py", "ok.py"]
    assert sorted(path for path, _ in report.excluded) == [
        "LICENSE",
        "blob.py",
        "gen.py",
        "gone.py",
        "latin.py",
        "pic.png",
    ]


def test_analyze_skips_symlinks(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    repo = tmp_path / "repo"
    outside.mkdir()
    repo.mkdir()
    _write(outside, "secret.py", b"x = 1\n")
    try:
        (repo / "link.py").symlink_to(outside / "secret.py")
    except OSError:
        pytest.skip("symlinks are not permitted on this machine")

    report = count_loc.analyze(repo, ["link.py"])

    assert not report.files
    assert [path for path, _ in report.excluded] == ["link.py"]


def test_real_code_total_excludes_config_and_content(tmp_path: Path) -> None:
    _write(tmp_path, "app.py", b"x = 1\ny = 2\n")
    _write(tmp_path, "tests/test_app.py", b"assert True\n")
    _write(tmp_path, "notes.md", b"a\nb\nc\n")
    _write(tmp_path, "conf.yaml", b"k: v\n")

    totals = count_loc.summarize(
        count_loc.analyze(tmp_path, ["app.py", "tests/test_app.py", "notes.md", "conf.yaml"])
    )

    assert totals["source"].code == 2
    assert totals["test"].code == 1
    assert totals["content"].total == 3
    assert totals["config"].total == 1
    assert count_loc.real_code_lines(totals) == 3


def _git(root: Path, *args: str) -> None:
    git = shutil.which("git")
    assert git
    subprocess.run([git, "-C", str(root), *args], check=True, capture_output=True)  # noqa: S603


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_repo_listing_honours_gitignore_and_includes_new_files(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    _write(tmp_path, ".gitignore", b"ignored/\n")
    _write(tmp_path, "tracked.py", b"x = 1\n")
    _write(tmp_path, "deleted.py", b"x = 1\n")
    _write(tmp_path, "ignored/skip.py", b"x = 1\n")
    _git(tmp_path, "add", ".gitignore", "tracked.py", "deleted.py")
    (tmp_path / "deleted.py").unlink()
    _write(tmp_path, "tài-liệu/mới.py", b"x = 1\n")

    listed = count_loc.list_repo_files(tmp_path)

    assert "tracked.py" in listed
    assert "tài-liệu/mới.py" in listed
    assert "ignored/skip.py" not in listed
    assert listed.count("tracked.py") == 1
    report = count_loc.analyze(tmp_path, listed)
    assert ("deleted.py", "đã xóa trên đĩa") in report.excluded


def test_listing_outside_a_git_repository_fails_clearly(tmp_path: Path) -> None:
    with pytest.raises(count_loc.RepoError, match="git"):
        count_loc.list_repo_files(tmp_path / "missing")
