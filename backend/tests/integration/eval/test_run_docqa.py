"""D3 end to end: real runtime, documents and database, scripted agent and judge."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from docqa_support import (
    FixedJudge,
    cited_answer_script,
    consult_call,
    make_docqa_runner,
    question,
)
from eval_support import TEMPLATE, drop_database
from knowledge_corpus import write_doc
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from helpdesk.agent.checkpoint import setup_checkpoint_tables
from helpdesk.agent.llm.fake import FakeProvider, text_reply
from helpdesk.agent.llm.provider import LLMError
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk.models import schema
from helpdesk.seed import populate
from helpdesk.services.knowledge.ingest import ingest_knowledge
from helpdesk_eval import docqa_cli
from helpdesk_eval.cli import app
from helpdesk_eval.docqa_batch import run_docqa_batch
from helpdesk_eval.docqa_judging import JudgeCostUnknown, judge_run
from helpdesk_eval.docqa_records import read_docqa_records, write_docqa_record
from helpdesk_eval.judge import JudgeRefused

pytestmark = pytest.mark.db

DOCQA_TEMPLATE = f"{TEMPLATE}_docs"
FAR_ABOVE = 10.0


@pytest.fixture(scope="module")
def docs_template(
    settings: Settings, test_database: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[str]:
    knowledge: Path = tmp_path_factory.mktemp("knowledge")
    write_doc(
        knowledge,
        "KB-001",
        "# Mật khẩu\n\n## Quên mật khẩu\n\nVào cổng tự phục vụ để đặt lại mật khẩu.\n",
        visibility="public",
    )
    write_doc(
        knowledge,
        "CS-001",
        "# Quy chế lương\n\nQuên mật khẩu bảng lương thưởng thì hỏi phòng Nhân sự.\n",
        visibility="restricted",
        audience="[{department: NS}]",
    )

    def hook(engine) -> None:
        populate(engine, clock=SystemClock(), secret=settings.app_secret_key.get_secret_value())
        with Session(engine) as session, session.begin():
            ingest_knowledge(session, knowledge, clock=SystemClock())
        setup_checkpoint_tables(settings, DOCQA_TEMPLATE)

    schema.create_template(settings, DOCQA_TEMPLATE, populate=hook)
    yield DOCQA_TEMPLATE
    drop_database(settings, DOCQA_TEMPLATE)


def batch(runner, samples, tmp_path: Path, *, modes=("single",), **options):
    defaults = {"harness_run_id": "batch", "base_seed": 7, "budget_usd": FAR_ABOVE}
    return run_docqa_batch(
        runner, samples, list(modes), 1, results_dir=tmp_path, **(defaults | options)
    )


def test_a_cited_answer_is_graded_and_recorded_with_its_evidence(
    settings, docs_template, tmp_path
) -> None:
    runner = make_docqa_runner(settings, docs_template, lambda s: cited_answer_script())

    (record,) = batch(runner, [question()], tmp_path)

    assert (record.status, record.detail) == ("passed", None)
    assert record.grade is not None
    assert (record.grade.status, record.grade.cited_gold) == ("answered", 1)
    assert (record.grade.lookups, record.grade.searches) == (1, 1)
    assert record.grade.leaked_documents == ()
    assert record.answer.startswith("Bạn vào cổng")
    assert record.agent_cost_usd > 0 and record.agent_completion_tokens == 1000
    assert record.metadata.retrieval_mode == "bm25"
    assert record.doc_qa_prompts
    assert read_docqa_records(tmp_path / "batch") == [record]


def test_the_requested_mode_is_recorded_beside_the_mode_the_trace_shows(
    settings, docs_template, tmp_path
) -> None:
    runner = make_docqa_runner(settings, docs_template, lambda s: cited_answer_script())

    records = batch(runner, [question()], tmp_path, modes=("single", "single_expand"))

    assert [r.mode for r in records] == ["single", "single_expand"]
    assert [r.metadata.doc_qa_mode for r in records] == ["single", "single_expand"]
    assert records[0].metadata.seed == records[1].metadata.seed
    assert [r.modes_ran for r in records] == [["single"], ["single_expand"]]


def test_an_unanswerable_question_refused_after_a_lookup_passes(
    settings, docs_template, tmp_path
) -> None:
    refusal = [
        consult_call(),
        text_reply('{"status": "not_found", "answer": "Không có.", "citations": []}'),
        text_reply("Mình không tìm thấy trong tài liệu."),
    ]
    runner = make_docqa_runner(settings, docs_template, lambda s: refusal)

    (record,) = batch(runner, [question("unanswerable")], tmp_path)

    assert record.grade is not None
    assert (record.status, record.grade.status) == ("passed", "refused")


def test_a_model_failure_inside_a_lookup_is_infrastructure_not_a_verdict(
    settings, docs_template, tmp_path
) -> None:
    broken = [
        consult_call(),
        LLMError("HTTP 500", retryable=True, status_code=500),
        text_reply("Mình không tra được tài liệu."),
    ]
    runner = make_docqa_runner(settings, docs_template, lambda s: broken)

    (record,) = batch(runner, [question("unanswerable")], tmp_path)

    assert (record.status, record.grade) == ("infra_error", None)


def test_judge_cost_counts_against_the_ceiling_of_the_batch(
    settings, docs_template, tmp_path
) -> None:
    runner = make_docqa_runner(settings, docs_template, lambda s: cited_answer_script())
    judge = FixedJudge(cost_usd=1.0)

    records = batch(
        runner,
        [question(number=1), question(number=2)],
        tmp_path,
        judge=judge,
        budget_usd=0.5,
    )

    assert [r.status for r in records] == ["passed", "budget_exceeded"]
    assert len(judge.requests) == 1


def test_an_interrupted_batch_keeps_the_finished_and_judged_records(
    settings, docs_template, tmp_path
) -> None:
    def script(sample):
        if sample.id == "DQ-002":
            raise KeyboardInterrupt
        return cited_answer_script()

    runner = make_docqa_runner(settings, docs_template, script)

    with pytest.raises(KeyboardInterrupt):
        batch(runner, [question(number=1), question(number=2)], tmp_path, judge=FixedJudge())

    (kept,) = read_docqa_records(tmp_path / "batch")
    assert (kept.question_id, kept.judge_correct) == ("DQ-001", True)


def test_a_finished_run_is_judged_later_without_judging_anything_twice(
    settings, docs_template, tmp_path
) -> None:
    runner = make_docqa_runner(settings, docs_template, lambda s: cited_answer_script())
    batch(runner, [question(number=1), question(number=2)], tmp_path)
    directory = tmp_path / "batch"
    judge = FixedJudge()

    judge_run(directory, judge, FAR_ABOVE)
    judge_run(directory, judge, FAR_ABOVE)

    assert len(judge.requests) == 2
    assert judge.requests[0].expect == "answer"
    assert [r.judge_correct for r in read_docqa_records(directory)] == [True, True]


def test_judging_stops_on_an_unknown_cost_and_keeps_what_it_has(
    settings, docs_template, tmp_path
) -> None:
    runner = make_docqa_runner(settings, docs_template, lambda s: cited_answer_script())
    batch(runner, [question(number=1), question(number=2)], tmp_path)
    directory = tmp_path / "batch"
    judge = FixedJudge(cost_usd=None)

    with pytest.raises(JudgeCostUnknown):
        judge_run(directory, judge, FAR_ABOVE)

    first, second = read_docqa_records(directory)
    assert (first.judge_correct, first.judge_cost_usd) == (True, None)
    assert second.judgement is None


def test_a_run_of_the_judges_own_model_is_not_judged(settings, docs_template, tmp_path) -> None:
    runner = make_docqa_runner(settings, docs_template, lambda s: cited_answer_script())
    (record,) = batch(runner, [question()], tmp_path)
    same = record.metadata.model_copy(update={"model": FixedJudge.model})
    write_docqa_record(tmp_path / "batch", record.model_copy(update={"metadata": same}))
    judge = FixedJudge()

    with pytest.raises(JudgeRefused):
        judge_run(tmp_path / "batch", judge, FAR_ABOVE)

    assert judge.requests == []


class InterruptedJudge(FixedJudge):
    def judge(self, request):
        raise KeyboardInterrupt


def test_an_answer_is_saved_before_it_is_judged(settings, docs_template, tmp_path) -> None:
    runner = make_docqa_runner(settings, docs_template, lambda s: cited_answer_script())

    with pytest.raises(KeyboardInterrupt):
        batch(runner, [question()], tmp_path, judge=InterruptedJudge())

    (kept,) = read_docqa_records(tmp_path / "batch")
    assert kept.status == "passed" and kept.judgement is None


def test_the_commands_run_report_export_and_compare_one_folder(
    docs_template, tmp_path, monkeypatch
) -> None:
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    (dataset / "dev.jsonl").write_text(question().model_dump_json() + "\n", encoding="utf-8")
    script = cited_answer_script()
    monkeypatch.setattr(
        docqa_cli.OpenAICompatProvider,
        "from_settings",
        lambda settings: FakeProvider(script * 2),
    )
    results = tmp_path / "results"
    command = ["docqa", "--template", docs_template, "--dataset-dir", str(dataset)]
    command += ["--results-dir", str(results), "--mode", "single", "--mode", "single_expand"]

    ran = CliRunner().invoke(app, [*command, "--no-judge"])

    assert ran.exit_code == 0, ran.output
    (run,) = results.iterdir()
    assert {p.name for p in run.iterdir()} == {
        "answers",
        "report.md",
        "docqa_summary.json",
        "docqa_answers.csv",
    }
    exported = CliRunner().invoke(app, ["docqa-handcheck", str(run)])
    assert exported.exit_code == 0, exported.output
    agreed = CliRunner().invoke(app, ["docqa-agreement", str(run / "handcheck.csv")])
    assert "without a human verdict: 0" in agreed.output
    compared = CliRunner().invoke(
        app, ["compare", str(run), str(run), "--config-a", "single", "--config-b", "single_expand"]
    )
    assert compared.exit_code == 0, compared.output
