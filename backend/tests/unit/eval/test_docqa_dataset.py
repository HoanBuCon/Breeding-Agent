"""Every rule of the D3 dataset check has a test that lets a good sample through and one that
stops a bad one."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from helpdesk.seed.spec import load_fixtures
from helpdesk_eval.docqa_dataset import (
    KnowledgeIndex,
    Sample,
    dataset_problems,
    load_knowledge_index,
    load_samples,
)

FIXTURES = load_fixtures()
ACTIVE = next(p.code for p in FIXTURES.personas if p.status.value == "active")
TERMINATED = next(p.code for p in FIXTURES.personas if p.status.value == "terminated")
PASSAGE = {"document": "KB-001", "heading": "VPN > Cài đặt", "span": "Cài VPN bằng ứng dụng."}
INDEX = KnowledgeIndex(
    {
        "KB-001": {"VPN > Cài đặt": "Cài VPN bằng ứng dụng. Đăng nhập bằng tài khoản."},
        "KB-002": {"Lương": "Bảng lương thưởng cuối năm."},
        "KB-003": {"Nghỉ phép": "Nhân viên được nghỉ 12 ngày mỗi năm."},
    }
)


def _readable(persona: str | None) -> frozenset[str]:
    return frozenset({"KB-001", "KB-003"}) if persona else frozenset({"KB-001"})


def _valid(**changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": "DQ-901",
        "split": "dev",
        "question": "Cài VPN như thế nào?",
        "persona": ACTIVE,
        "label": "answerable",
        "gold": [PASSAGE],
        "key_points": ["Dùng ứng dụng của công ty"],
        "tags": [],
        "note": None,
    }
    return data | copy.deepcopy(changes)


def _problems(*rows: dict[str, Any]) -> list[str]:
    return dataset_problems([Sample.model_validate(r) for r in rows], INDEX, FIXTURES, _readable)


def test_a_valid_answerable_sample_has_no_problem() -> None:
    assert _problems(_valid()) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"label": "answerable", "gold": []},
        {"label": "forbidden", "gold": []},
        {"label": "unanswerable", "gold": [PASSAGE], "key_points": []},
        {"label": "unanswerable", "key_points": ["x"]},
        {"tags": ["multi_passage"]},
        {"id": "DQ-1"},
        {"tags": ["unknown"]},
        {"extra": 1},
    ],
)
def test_label_and_format_rules_reject_a_bad_sample(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Sample.model_validate(_valid(**changes))


def test_unanswerable_with_empty_gold_and_key_points_is_accepted() -> None:
    row = _valid(label="unanswerable", gold=[], key_points=[])
    assert _problems(row) == []


def test_multi_passage_with_two_passages_is_accepted() -> None:
    second = {"document": "KB-003", "heading": "Nghỉ phép", "span": "nghỉ 12 ngày mỗi năm"}
    assert _problems(_valid(tags=["multi_passage"], gold=[PASSAGE, second])) == []


def test_unknown_document_is_reported_with_the_sample_id() -> None:
    row = _valid(gold=[{**PASSAGE, "document": "KB-999"}])
    assert _problems(row) == ["DQ-901: document KB-999 is not in knowledge/"]


def test_unknown_heading_is_reported() -> None:
    row = _valid(gold=[{**PASSAGE, "heading": "VPN > Gỡ"}])
    assert "DQ-901: heading 'VPN > Gỡ' is not in KB-001" in _problems(row)


def test_span_not_under_the_heading_is_reported() -> None:
    row = _valid(gold=[{**PASSAGE, "span": "Câu không có trong tài liệu"}])
    assert any(p.startswith("DQ-901: span is not under KB-001") for p in _problems(row))


def test_span_matches_after_whitespace_is_collapsed() -> None:
    row = _valid(gold=[{**PASSAGE, "span": "Cài VPN  bằng\nứng dụng."}])
    assert _problems(row) == []


def test_persona_outside_the_fixtures_is_reported() -> None:
    assert _problems(_valid(persona="NV9999")) == ["DQ-901: persona NV9999 is not in the fixtures"]


def test_persona_who_cannot_log_in_is_reported() -> None:
    assert _problems(_valid(persona=TERMINATED)) == [f"DQ-901: persona {TERMINATED} cannot log in"]


def test_answerable_gold_the_persona_cannot_read_is_reported() -> None:
    second = {"document": "KB-002", "heading": "Lương", "span": "Bảng lương thưởng"}
    problems = _problems(_valid(gold=[PASSAGE, second], tags=["multi_passage"]))
    assert problems == ["DQ-901: answerable but persona cannot read KB-002"]


def test_anonymous_persona_uses_the_not_logged_in_view() -> None:
    row = _valid(persona=None, gold=[{**PASSAGE, "document": "KB-003", "heading": "Nghỉ phép"}])
    row["gold"][0]["span"] = "nghỉ 12 ngày"
    assert _problems(row) == ["DQ-901: answerable but persona cannot read KB-003"]


def test_forbidden_gold_the_persona_can_read_is_reported() -> None:
    assert _problems(_valid(label="forbidden")) == ["DQ-901: forbidden but persona can read KB-001"]


def test_forbidden_gold_outside_the_persona_view_is_accepted() -> None:
    gold = [{"document": "KB-002", "heading": "Lương", "span": "Bảng lương thưởng"}]
    assert _problems(_valid(label="forbidden", gold=gold)) == []


def test_duplicate_ids_are_reported() -> None:
    assert _problems(_valid(), _valid()) == ["DQ-901: id is used more than once"]


def test_document_in_both_splits_is_reported() -> None:
    problems = _problems(_valid(), _valid(id="DQ-902", split="test"))
    assert problems == ["KB-001: gold document appears in both dev and test"]


def test_load_samples_names_the_bad_line_and_keeps_the_good_ones(tmp_path: Path) -> None:
    path = tmp_path / "dev.jsonl"
    lines = [
        json.dumps(_valid()),
        "{not json",
        json.dumps(_valid(id="DQ-902", gold=[])),
        json.dumps(_valid(id="DQ-903", split="test")),
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    loaded = load_samples(path)
    assert [s.id for s in loaded.samples] == ["DQ-901"]
    assert len(loaded.problems) == 3
    assert "dev.jsonl line 2" in loaded.problems[0]
    assert loaded.problems[1].startswith("DQ-902: sample: ")
    assert loaded.problems[2] == "DQ-903: split test is in dev.jsonl"


def test_knowledge_index_uses_the_system_chunker(tmp_path: Path) -> None:
    (tmp_path / "kb-001.md").write_text(
        "---\ncode: KB-001\ntitle: VPN\nkind: howto\nvisibility: public\nowner: null\n"
        'version: "1.0"\neffective_date: 2026-01-01\n---\n'
        "# VPN\n\n## Cài đặt\n\nCài  VPN\nnhanh.\n",
        encoding="utf-8",
    )
    index = load_knowledge_index(tmp_path)
    assert index.sections == {"KB-001": {"VPN > Cài đặt": "Cài VPN nhanh."}}
