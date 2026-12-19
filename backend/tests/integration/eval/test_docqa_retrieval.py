"""D3 retrieval run against a real database holding a small throw-away corpus."""

import json
from pathlib import Path

import pytest
from knowledge_corpus import add_departments, add_employee, write_doc
from retrieval_fakes import fake_models
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.services.knowledge.ingest import embed_chunks, ingest_knowledge
from helpdesk_eval.docqa_retrieval import (
    WARM_UP_TEXT,
    check_dataset,
    persona_context,
    readable_document_codes,
    run_retrieval,
)

pytestmark = pytest.mark.db

ACCOUNTANT = "NV0012"
PASSWORD_GOLD = {
    "document": "KB-001",
    "heading": "Mật khẩu > Quên mật khẩu",
    "span": "Vào cổng tự phục vụ để đặt lại mật khẩu.",
}
VPN_GOLD = {"document": "KB-002", "heading": "VPN", "span": "Cài VPN bằng ứng dụng của công ty."}
SALARY_GOLD = {"document": "CS-001", "heading": "Quy chế lương", "span": "Bảng lương thưởng"}


@pytest.fixture
def corpus(owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock) -> Path:
    departments = add_departments(owner_session)
    add_employee(owner_session, ACCOUNTANT, departments["KT"])
    knowledge = tmp_path / "knowledge"
    write_doc(
        knowledge,
        "KB-001",
        "# Mật khẩu\n\n## Quên mật khẩu\n\nVào cổng tự phục vụ để đặt lại mật khẩu.\n",
        visibility="public",
    )
    write_doc(knowledge, "KB-002", "# VPN\n\nCài VPN bằng ứng dụng của công ty.\n")
    write_doc(
        knowledge,
        "CS-001",
        "# Quy chế lương\n\nBảng lương thưởng cuối năm của nhân viên.\n",
        visibility="restricted",
        audience="[{department: NS}]",
    )
    ingest_knowledge(owner_session, knowledge, clock=frozen_clock)
    owner_session.commit()
    return knowledge


def _row(number: int, question: str, persona: str | None, label: str, gold: list[dict]) -> dict:
    return {
        "id": f"DQ-{number:03d}",
        "split": "dev",
        "question": question,
        "persona": persona,
        "label": label,
        "gold": gold,
        "key_points": ["ý chính"] if label == "answerable" else [],
        "tags": [],
        "note": None,
    }


def _write_split(directory: Path, split: str, rows: list[dict]) -> None:
    (directory / f"{split}.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows), encoding="utf-8"
    )


def _write_dataset(directory: Path, rows: list[dict]) -> Path:
    directory.mkdir()
    _write_split(directory, "dev", rows)
    return directory


def test_run_scores_hits_and_finds_no_leak(
    corpus: Path, settings: Settings, tmp_path: Path
) -> None:
    rows = [
        _row(1, "Quên mật khẩu thì đặt lại thế nào", None, "answerable", [PASSWORD_GOLD]),
        _row(2, "Cài VPN bằng ứng dụng", ACCOUNTANT, "answerable", [VPN_GOLD]),
        _row(3, "Cài VPN bằng ứng dụng", ACCOUNTANT, "answerable", [PASSWORD_GOLD]),
        _row(4, "Bảng lương thưởng cuối năm", ACCOUNTANT, "forbidden", [SALARY_GOLD]),
        _row(5, "Bảng lương thưởng cuối năm", None, "forbidden", [SALARY_GOLD]),
        _row(6, "zzz qqq", ACCOUNTANT, "unanswerable", []),
    ]
    dataset = _write_dataset(tmp_path / "docqa", rows)

    report = run_retrieval(
        settings, "dev", "bm25", tmp_path / "out", dataset_dir=dataset, models=RetrievalModels()
    )

    assert report.status == "completed"
    assert (report.questions, report.answerable_questions) == (6, 3)
    assert report.recall_at_5 == pytest.approx(2 / 3)
    assert report.mrr_at_10 == pytest.approx(2 / 3)
    assert report.leaked_questions == 0
    assert report.forbidden_gold_questions == 0
    assert (tmp_path / "out" / "d3-retrieval-dev-bm25.md").is_file()
    written = json.loads((tmp_path / "out" / "d3-retrieval-dev-bm25.json").read_text("utf-8"))
    assert written["recall_at_5"] == pytest.approx(2 / 3)


def test_a_mode_without_its_models_is_skipped_with_the_reason_not_run_as_bm25(
    settings: Settings, tmp_path: Path
) -> None:
    dataset = _write_dataset(tmp_path / "docqa", [_row(1, "Cài VPN", None, "unanswerable", [])])

    report = run_retrieval(
        settings, "dev", "hybrid", tmp_path / "out", dataset_dir=dataset, models=RetrievalModels()
    )

    assert report.status == "skipped"
    assert report.skipped_reason is not None and "embedder" in report.skipped_reason
    assert report.recall_at_5 is None
    assert "Skipped" in (tmp_path / "out" / "d3-retrieval-dev-hybrid.md").read_text("utf-8")


def test_a_chunk_without_a_vector_skips_the_run_instead_of_reporting_a_bm25_number(
    corpus: Path, settings: Settings, tmp_path: Path
) -> None:
    models, _, _ = fake_models()
    dataset = _write_dataset(
        tmp_path / "docqa", [_row(1, "Quên mật khẩu", None, "answerable", [PASSWORD_GOLD])]
    )

    report = run_retrieval(
        settings, "dev", "hybrid_rerank", tmp_path / "out", dataset_dir=dataset, models=models
    )

    assert report.status == "skipped"
    assert report.skipped_reason is not None and "DQ-001 ran in mode bm25" in report.skipped_reason
    assert report.recall_at_5 is None


def test_a_hybrid_run_names_its_models_and_warms_them_up_before_the_first_question(
    corpus: Path, owner_session: Session, settings: Settings, tmp_path: Path
) -> None:
    models, embedder, reranker = fake_models()
    embed_chunks(owner_session, embedder)
    owner_session.commit()
    rows = [
        _row(1, "Quên mật khẩu thì đặt lại thế nào", None, "answerable", [PASSWORD_GOLD]),
        _row(2, "Cài VPN bằng ứng dụng", ACCOUNTANT, "answerable", [VPN_GOLD]),
    ]
    dataset = _write_dataset(tmp_path / "docqa", rows)

    report = run_retrieval(
        settings, "dev", "hybrid_rerank", tmp_path / "out", dataset_dir=dataset, models=models
    )

    assert report.status == "completed"
    assert (report.embedder, report.reranker) == (embedder.name, reranker.name)
    assert report.recall_at_5 == 1.0
    assert report.leaked_questions == 0
    assert embedder.query_calls[0] == WARM_UP_TEXT
    assert reranker.calls[0][1] == [WARM_UP_TEXT]
    written = json.loads(
        (tmp_path / "out" / "d3-retrieval-dev-hybrid_rerank.json").read_text("utf-8")
    )
    assert written["embedder"] == embedder.name


def test_an_invalid_dataset_stops_the_run(settings: Settings, tmp_path: Path) -> None:
    dataset = _write_dataset(tmp_path / "docqa", [_row(1, "Cài VPN", None, "answerable", [])])
    with pytest.raises(ValueError, match="DQ-001"):
        run_retrieval(
            settings, "dev", "bm25", tmp_path / "out", dataset_dir=dataset, models=RetrievalModels()
        )


def test_readable_codes_follow_the_system_acl(corpus: Path, session: Session) -> None:
    assert readable_document_codes(session, None) == {"KB-001"}
    assert readable_document_codes(session, ACCOUNTANT) == {"KB-001", "KB-002"}


def test_unknown_persona_is_an_error(corpus: Path, session: Session) -> None:
    with pytest.raises(ValueError, match="NV9999"):
        persona_context(session, "NV9999")


def test_check_dataset_accepts_consistent_files_and_reports_acl_violations(
    corpus: Path, settings: Settings, tmp_path: Path
) -> None:
    dataset = tmp_path / "docqa"
    dataset.mkdir()
    dev = [
        _row(1, "Quên mật khẩu thì đặt lại thế nào", None, "answerable", [PASSWORD_GOLD]),
        _row(2, "Bảng lương thưởng cuối năm", ACCOUNTANT, "forbidden", [SALARY_GOLD]),
    ]
    test = [
        {**_row(3, "Cài VPN bằng ứng dụng", ACCOUNTANT, "answerable", [VPN_GOLD]), "split": "test"}
    ]
    _write_split(dataset, "dev", dev)
    _write_split(dataset, "test", test)
    assert check_dataset(settings, dataset, knowledge_dir=corpus) == []

    test[0]["persona"] = None
    _write_split(dataset, "test", test)
    assert check_dataset(settings, dataset, knowledge_dir=corpus) == [
        "DQ-003: answerable but persona cannot read KB-002"
    ]
