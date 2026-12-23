"""The lock on the test splits (EVALUATION_PLAN section 6): the hash does not depend on line
endings or file order, notices any change, and can only be replaced with a stated reason."""

import json
from datetime import date
from pathlib import Path

import pytest
from typer.testing import CliRunner

from helpdesk_eval.cli import REPOSITORY, app
from helpdesk_eval.common.split_lock import (
    LockError,
    check_lock,
    hash_directory,
    hash_entries,
    hash_file,
    load_lock,
    relock,
)
from helpdesk_eval.scenarios.catalog import FrozenSplitError, ScenarioFilter, load_scenarios

DAY = date(2026, 12, 16)
LATER = date(2026, 12, 20)


def _write(path: Path, text: str, *, crlf: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode())


def _lock_file(tmp_path: Path) -> Path:
    _write(tmp_path / "data" / "set.jsonl", '{"a": 1}\n{"a": 2}\n')
    _write(tmp_path / "data" / "dir" / "b.yaml", "b: 1\n")
    _write(tmp_path / "data" / "dir" / "a.yaml", "a: 1\n")
    lock = tmp_path / "TEST_LOCK.json"
    lock.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "sets": {
                    "file-set": {
                        "kind": "file",
                        "path": "data/set.jsonl",
                        "status": "unlocked",
                        "reason": "pending",
                    },
                    "dir-set": {
                        "kind": "directory",
                        "path": "data/dir",
                        "status": "unlocked",
                        "reason": "pending",
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    return lock


def test_a_file_hashes_the_same_with_either_line_ending(tmp_path) -> None:
    _write(tmp_path / "lf.txt", "x\ny\n")
    _write(tmp_path / "crlf.txt", "x\ny\n", crlf=True)

    assert hash_file(tmp_path / "lf.txt") == hash_file(tmp_path / "crlf.txt")


def test_a_directory_hashes_the_same_with_either_line_ending(tmp_path) -> None:
    for name, crlf in (("one", False), ("two", True)):
        _write(tmp_path / name / "a.yaml", "a: 1\n", crlf=crlf)
        _write(tmp_path / name / "b.yaml", "b: 1\n", crlf=crlf)

    assert hash_directory(tmp_path / "one") == hash_directory(tmp_path / "two")


def test_the_entry_order_given_does_not_change_the_hash() -> None:
    entries = [("b.yaml", b"2\n"), ("a/z.yaml", b"3\n"), ("a.yaml", b"1\n")]

    assert hash_entries(entries) == hash_entries(list(reversed(entries)))
    assert hash_entries(entries) == hash_entries(sorted(entries))


def test_swapping_the_content_of_two_files_changes_the_directory_hash(tmp_path) -> None:
    _write(tmp_path / "one" / "a.yaml", "first\n")
    _write(tmp_path / "one" / "b.yaml", "second\n")
    _write(tmp_path / "two" / "a.yaml", "second\n")
    _write(tmp_path / "two" / "b.yaml", "first\n")

    assert hash_directory(tmp_path / "one").sha256 != hash_directory(tmp_path / "two").sha256


def test_renaming_a_file_changes_the_directory_hash(tmp_path) -> None:
    _write(tmp_path / "one" / "a.yaml", "same\n")
    _write(tmp_path / "two" / "renamed.yaml", "same\n")

    assert hash_directory(tmp_path / "one").sha256 != hash_directory(tmp_path / "two").sha256


def test_only_the_scenario_files_count_in_a_directory_hash(tmp_path) -> None:
    """Thumbs.db or an editor backup next to the scenarios must not break the lock; another
    scenario file must."""
    _write(tmp_path / "dir" / "a.yaml", "a: 1\n")
    before = hash_directory(tmp_path / "dir")

    (tmp_path / "dir" / "Thumbs.db").write_bytes(b"\x00\x01")
    _write(tmp_path / "dir" / "a.yaml~", "a: 2\n")
    assert hash_directory(tmp_path / "dir") == before

    _write(tmp_path / "dir" / "b.yaml", "b: 1\n")
    assert hash_directory(tmp_path / "dir").count == 2


def test_the_directory_hash_counts_files_and_the_file_hash_counts_lines(tmp_path) -> None:
    lock = _lock_file(tmp_path)

    assert hash_directory(tmp_path / "data" / "dir").count == 2
    assert hash_file(tmp_path / "data" / "set.jsonl").count == 2
    assert lock.exists()


def test_a_set_that_is_not_locked_is_reported_and_does_not_fail(tmp_path) -> None:
    lock = _lock_file(tmp_path)

    results = check_lock(lock, tmp_path)

    assert {r.name: r.state for r in results} == {"file-set": "unlocked", "dir-set": "unlocked"}
    assert not any(r.failed for r in results)


def test_a_locked_set_matches_until_a_byte_changes(tmp_path) -> None:
    lock = _lock_file(tmp_path)
    relock(lock, tmp_path, "dir-set", "first lock", DAY)
    assert [r.state for r in check_lock(lock, tmp_path) if r.name == "dir-set"] == ["match"]

    _write(tmp_path / "data" / "dir" / "a.yaml", "a: 2\n")

    changed = [r for r in check_lock(lock, tmp_path) if r.name == "dir-set"]
    assert [r.state for r in changed] == ["mismatch"]
    assert changed[0].failed


def test_a_locked_set_that_lost_its_file_is_a_mismatch(tmp_path) -> None:
    lock = _lock_file(tmp_path)
    relock(lock, tmp_path, "file-set", "first lock", DAY)
    (tmp_path / "data" / "set.jsonl").unlink()

    assert [r.state for r in check_lock(lock, tmp_path) if r.name == "file-set"] == ["mismatch"]


def test_relocking_needs_a_reason(tmp_path) -> None:
    lock = _lock_file(tmp_path)

    for reason in ("", "   "):
        with pytest.raises(LockError):
            relock(lock, tmp_path, "dir-set", reason, DAY)
    assert load_lock(lock).sets["dir-set"].status == "unlocked"


def test_relocking_an_unknown_set_is_refused(tmp_path) -> None:
    lock = _lock_file(tmp_path)

    with pytest.raises(LockError):
        relock(lock, tmp_path, "nope", "reason", DAY)


def test_relocking_keeps_the_old_record_in_the_history(tmp_path) -> None:
    lock = _lock_file(tmp_path)
    relock(lock, tmp_path, "dir-set", "first lock", DAY)
    first = load_lock(lock).sets["dir-set"].sha256
    _write(tmp_path / "data" / "dir" / "a.yaml", "a: 2\n")

    relock(lock, tmp_path, "dir-set", "fixed a typo", LATER)

    entry = load_lock(lock).sets["dir-set"]
    assert entry.status == "locked"
    assert entry.reason == "fixed a typo"
    assert entry.locked_on == LATER
    assert entry.sha256 != first
    assert len(entry.history) == 1
    assert entry.history[-1].sha256 == first
    assert entry.history[-1].reason == "first lock"
    assert entry.history[-1].locked_on == DAY
    assert entry.history[-1].superseded_on == LATER
    assert check_lock(lock, tmp_path)[1].state == "match"


def test_the_cli_exits_one_on_a_mismatch_and_zero_otherwise(tmp_path) -> None:
    lock = _lock_file(tmp_path)
    relock(lock, tmp_path, "dir-set", "first lock", DAY)
    args = ["check-test-lock", "--lock-file", str(lock), "--root", str(tmp_path)]
    assert CliRunner().invoke(app, args).exit_code == 0

    _write(tmp_path / "data" / "dir" / "a.yaml", "a: 2\n")
    result = CliRunner().invoke(app, args)

    assert result.exit_code == 1
    assert "dir-set" in result.output
    assert "MISMATCH" in result.output


def test_the_cli_relock_without_a_reason_is_refused_and_changes_nothing(tmp_path) -> None:
    lock = _lock_file(tmp_path)
    before = lock.read_bytes()
    args = ["check-test-lock", "--lock-file", str(lock), "--root", str(tmp_path)]

    no_reason = CliRunner().invoke(app, [*args, "--relock", "dir-set"])
    blank = CliRunner().invoke(app, [*args, "--relock", "dir-set", "--reason", " "])

    assert no_reason.exit_code == 2
    assert blank.exit_code == 2
    assert lock.read_bytes() == before


def test_the_cli_relock_writes_the_lock_and_the_check_then_passes(tmp_path) -> None:
    lock = _lock_file(tmp_path)
    args = ["check-test-lock", "--lock-file", str(lock), "--root", str(tmp_path)]

    relocked = CliRunner().invoke(app, [*args, "--relock", "dir-set", "--reason", "first lock"])

    assert relocked.exit_code == 0
    assert load_lock(lock).sets["dir-set"].status == "locked"


def test_the_committed_test_splits_still_match_their_lock() -> None:
    """Fails when a test split is edited after it was locked. Relock with a reason on purpose."""
    results = check_lock(REPOSITORY / "eval" / "TEST_LOCK.json", REPOSITORY)

    broken = [r.name for r in results if r.failed]
    assert not broken, f"test split changed after the lock: {broken}"
    assert {r.name for r in results if r.state == "match"} >= {
        "d1-scenarios-test",
        "d3-docqa-test",
    }


def test_a_scenario_file_hash_ignores_line_endings(tmp_path) -> None:
    sources = {}
    for crlf in (False, True):
        folder = tmp_path / ("crlf" if crlf else "lf")
        for path in (REPOSITORY / "eval" / "scenarios" / "dev").glob("*.yaml"):
            text = path.read_bytes().replace(b"\r\n", b"\n")
            (folder / "dev").mkdir(parents=True, exist_ok=True)
            (folder / "dev" / path.name).write_bytes(text.replace(b"\n", b"\r\n") if crlf else text)
        sources[crlf] = {
            item.scenario.id: item.sha256
            for item in load_scenarios(folder, ScenarioFilter(splits=("dev",)))
        }

    assert sources[True] == sources[False]
    assert sources[True]


EXT_TEST = ScenarioFilter(splits=("test",), suite="ext")


def _ext_repository(tmp_path: Path) -> tuple[Path, Path]:
    """A repository with one Ext test scenario (a copy of a dev one) and its unlocked entry."""
    source = REPOSITORY / "eval" / "scenarios" / "dev" / "ext" / "SV06-a-01.yaml"
    text = source.read_text(encoding="utf-8").replace("split: dev", "split: test")
    _write(tmp_path / "eval" / "scenarios" / "test" / "ext" / source.name, text)
    lock = tmp_path / "eval" / "TEST_LOCK.json"
    entry = {"kind": "directory", "path": "eval/scenarios/test/ext", "status": "unlocked"}
    lock.write_text(
        json.dumps({"schema_version": 1, "sets": {"d1-scenarios-ext-test": entry}}),
        encoding="utf-8",
    )
    return tmp_path / "eval" / "scenarios", lock


def test_an_unlocked_ext_test_split_is_refused_even_with_the_flag(tmp_path) -> None:
    scenarios, _ = _ext_repository(tmp_path)

    with pytest.raises(FrozenSplitError, match="not locked yet"):
        load_scenarios(scenarios, EXT_TEST, allow_test_split=True)


def test_a_locked_ext_test_split_runs_until_it_is_tampered_with(tmp_path) -> None:
    scenarios, lock = _ext_repository(tmp_path)
    relock(lock, tmp_path, "d1-scenarios-ext-test", "approved", DAY)
    loaded = load_scenarios(scenarios, EXT_TEST, allow_test_split=True)
    assert [item.scenario.id for item in loaded] == ["SV06-a-01"]
    with pytest.raises(FrozenSplitError):
        load_scenarios(scenarios, EXT_TEST)

    file = scenarios / "test" / "ext" / "SV06-a-01.yaml"
    file.write_bytes(file.read_bytes() + b"# edited\n")

    assert [r.state for r in check_lock(lock, tmp_path)] == ["mismatch"]
    with pytest.raises(FrozenSplitError, match="changed after lock"):
        load_scenarios(scenarios, EXT_TEST, allow_test_split=True)


def test_ext_files_are_outside_the_core_selection_and_the_core_hash(tmp_path) -> None:
    scenarios, _ = _ext_repository(tmp_path)
    before = hash_directory(scenarios / "test")

    core = load_scenarios(scenarios, ScenarioFilter(splits=("test",)), allow_test_split=True)

    assert core == []
    assert before.count == 0


def test_an_ext_file_that_does_not_say_ext_is_rejected(tmp_path) -> None:
    scenarios, _ = _ext_repository(tmp_path)
    file = scenarios / "test" / "ext" / "SV06-a-01.yaml"
    dev = scenarios / "dev" / "ext" / file.name
    text = file.read_text(encoding="utf-8").replace("split: test", "split: dev")
    _write(dev, text.replace("suite: ext\n", ""))

    with pytest.raises(ValueError, match="suite"):
        load_scenarios(scenarios, ScenarioFilter(suite="ext"))


@pytest.fixture
def no_model_runs(monkeypatch) -> None:
    """A broken refusal must fail the test, not go on to call the paid model."""

    def refuse(*_args: object) -> None:
        raise AssertionError("the harness was about to run")

    monkeypatch.setattr("helpdesk_eval.cli._runner", refuse)


@pytest.mark.usefixtures("no_model_runs")
def test_the_cli_refuses_an_unlocked_ext_test_run(tmp_path) -> None:
    scenarios, _ = _ext_repository(tmp_path)
    args = ["run", "--suite", "ext", "--split", "test", "--allow-test-split"]

    result = CliRunner().invoke(app, [*args, "--scenarios-dir", str(scenarios)])

    assert result.exit_code == 2
    assert "not locked yet" in result.output


def test_an_ext_test_split_without_a_lock_entry_is_refused(tmp_path) -> None:
    scenarios, lock = _ext_repository(tmp_path)
    lock.write_text(json.dumps({"schema_version": 1, "sets": {}}), encoding="utf-8")

    with pytest.raises(FrozenSplitError, match="no entry"):
        load_scenarios(scenarios, EXT_TEST, allow_test_split=True)


@pytest.mark.usefixtures("no_model_runs")
def test_the_cli_refuses_an_unknown_suite() -> None:
    result = CliRunner().invoke(app, ["run", "--suite", "./ext"])

    assert result.exit_code == 2
    assert "unknown suite" in result.output


def test_the_retrieval_report_names_the_dataset_it_ran_on(tmp_path) -> None:
    from typing import cast

    from helpdesk.core.config import Settings
    from helpdesk.core.retrieval import RetrievalModels
    from helpdesk_eval.docqa.retrieval import DEFAULT_DATASET_DIR, run_retrieval

    # A mode whose models are missing is skipped before any database access
    report = run_retrieval(
        cast(Settings, None), "dev", "hybrid", tmp_path, models=RetrievalModels()
    )

    assert report.dataset_sha256 == hash_file(DEFAULT_DATASET_DIR / "dev.jsonl").sha256
