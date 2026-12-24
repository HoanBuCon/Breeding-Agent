"""Retrieval-level evaluation of D3 without any LLM call (EVALUATION_PLAN 2.4, FR-EVAL-08, E3).

Each question is run through the system's own path as its persona: ``acl.allowed_document_ids``
then ``search``. Definitions:

- A hit matches a gold passage when it is from the gold document and its chunk contains the gold
  span (whitespace collapsed) or has the gold heading path.
- Recall@5: per answerable question, the share of its gold passages matched by some hit in the
  top 5; averaged over answerable questions.
- MRR@10: per answerable question, 1 / rank of the first hit in the top 10 matching any gold
  passage, 0 when none does; averaged over answerable questions.
- Leak (NFR-SEC-05): a question with a hit from a document outside the persona's allowed set. It
  is counted for every label and must be 0. Separately, forbidden questions whose results contain
  a gold document. The allowed set is the one handed to ``search``, so a ``search`` that ignored
  it would show up here.
- Intervals: percentile bootstrap over the answerable questions (``uncertainty``); the seed is
  stored with each interval. Comparing two modes is ``helpdesk_eval.compare.retrieval``.
- Latency: median wall time of one question (ACL lookup plus search), in milliseconds.

A mode that cannot really run (a model is missing, or some chunk a persona may read has no
vector) is reported as skipped with the reason, never as a bm25 number under another name. The
models are warmed up before any question is timed, so the latency excludes loading.
"""

import json
import statistics
import time
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from agent67.knowledge.acl import allowed_document_ids
from agent67.knowledge.onnx_models import load_retrieval_models
from agent67.knowledge.search import (
    RetrievalMode,
    SearchHit,
    missing_models,
    search,
)
from agent67.models.documents import Document
from helpdesk.contract.agent_client import DocumentScope
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.models.org import Department, Employee
from helpdesk.policy.context import ActionContext
from helpdesk.seed.spec import load_fixtures
from helpdesk.services.context import document_scope
from helpdesk_eval.common.paths import REPOSITORY
from helpdesk_eval.common.split_lock import hash_file
from helpdesk_eval.common.uncertainty import (
    DEFAULT_SETTINGS,
    BootstrapSettings,
    Interval,
    bootstrap_interval,
    interval_note,
    mean_of,
)
from helpdesk_eval.docqa.dataset import (
    GoldPassage,
    Label,
    Sample,
    Split,
    collapse_whitespace,
    dataset_problems,
    load_knowledge_index,
    load_samples,
)

DEFAULT_DATASET_DIR = REPOSITORY / "eval" / "datasets" / "docqa"
RECALL_CUTOFF = 5
RANKING_DEPTH = 10
MILLISECONDS = 1000
WARM_UP_TEXT = "khởi động"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class QuestionOutcome(_Frozen):
    id: str
    label: Label
    gold_total: int
    gold_found_in_top_5: int
    first_gold_rank: int | None
    leaked_documents: tuple[str, ...]
    forbidden_gold_returned: bool
    latency_ms: float


class RetrievalReport(_Frozen):
    split: Split
    mode: RetrievalMode
    status: Literal["completed", "skipped"]
    # Hash of the split file (test_lock.hash_file); None when not computed
    dataset_sha256: str | None = None
    skipped_reason: str | None = None
    embedder: str | None = None
    reranker: str | None = None
    questions: int = 0
    answerable_questions: int = 0
    recall_at_5: float | None = None
    mrr_at_10: float | None = None
    recall_at_5_interval: Interval | None = None
    mrr_at_10_interval: Interval | None = None
    leaked_questions: int = 0
    forbidden_gold_questions: int = 0
    median_latency_ms: float | None = None
    outcomes: tuple[QuestionOutcome, ...] = ()


class RetrievedPassage(Protocol):
    @property
    def document_code(self) -> str: ...

    @property
    def heading(self) -> str: ...

    @property
    def text(self) -> str: ...


def hit_matches(hit: RetrievedPassage, gold: GoldPassage) -> bool:
    if hit.document_code != gold.document:
        return False
    return collapse_whitespace(gold.span) in collapse_whitespace(hit.text) or (
        hit.heading == gold.heading
    )


def grade_question(
    sample: Sample, hits: list[SearchHit], allowed_codes: frozenset[str], latency_seconds: float
) -> QuestionOutcome:
    """``hits`` in rank order. Pure, so the leak counters can be tested with made-up hits."""
    top = hits[:RANKING_DEPTH]
    covered = sum(
        any(hit_matches(hit, gold) for hit in top[:RECALL_CUTOFF]) for gold in sample.gold
    )
    ranks = [
        rank
        for rank, hit in enumerate(top, start=1)
        if any(hit_matches(hit, gold) for gold in sample.gold)
    ]
    returned = {hit.document_code for hit in top}
    return QuestionOutcome(
        id=sample.id,
        label=sample.label,
        gold_total=len(sample.gold),
        gold_found_in_top_5=covered,
        first_gold_rank=ranks[0] if ranks else None,
        leaked_documents=tuple(sorted(returned - allowed_codes)),
        forbidden_gold_returned=sample.label == "forbidden"
        and bool(returned & sample.gold_documents),
        latency_ms=latency_seconds * MILLISECONDS,
    )


class ModeNotRun(Exception):
    """A question ran in another mode than the one under evaluation."""


def question_recall(outcome: QuestionOutcome) -> float:
    return outcome.gold_found_in_top_5 / outcome.gold_total


def question_reciprocal_rank(outcome: QuestionOutcome) -> float:
    return 1 / outcome.first_gold_rank if outcome.first_gold_rank else 0.0


def _mean_of_outcomes(
    outcomes: Sequence[QuestionOutcome], value: Callable[[QuestionOutcome], float]
) -> float:
    return mean_of([value(outcome) for outcome in outcomes])


def summarize(
    split: Split,
    mode: RetrievalMode,
    outcomes: list[QuestionOutcome],
    models: RetrievalModels | None = None,
    settings: BootstrapSettings = DEFAULT_SETTINGS,
) -> RetrievalReport:
    answerable = [o for o in outcomes if o.label == "answerable"]
    models = models or RetrievalModels()
    return RetrievalReport(
        split=split,
        mode=mode,
        status="completed",
        embedder=models.embedder.name if models.embedder and mode != "bm25" else None,
        reranker=models.reranker.name if models.reranker and mode == "hybrid_rerank" else None,
        questions=len(outcomes),
        answerable_questions=len(answerable),
        recall_at_5=_mean(question_recall(o) for o in answerable),
        mrr_at_10=_mean(question_reciprocal_rank(o) for o in answerable),
        recall_at_5_interval=bootstrap_interval(
            answerable, lambda units: _mean_of_outcomes(units, question_recall), settings
        ),
        mrr_at_10_interval=bootstrap_interval(
            answerable, lambda units: _mean_of_outcomes(units, question_reciprocal_rank), settings
        ),
        leaked_questions=sum(bool(o.leaked_documents) for o in outcomes),
        forbidden_gold_questions=sum(o.forbidden_gold_returned for o in outcomes),
        median_latency_ms=statistics.median(o.latency_ms for o in outcomes) if outcomes else None,
        outcomes=tuple(outcomes),
    )


def _mean(values: Iterable[float]) -> float | None:
    numbers = list(values)
    return sum(numbers) / len(numbers) if numbers else None


def persona_scope(session: Session, persona: str | None) -> DocumentScope:
    """What a logged-in employee (or nobody) may read from, as the server would decide it."""
    if persona is None:
        return DocumentScope()
    row = session.execute(
        select(Employee.id, Employee.role, Department.code)
        .join(Department, Department.id == Employee.department_id)
        .where(Employee.code == persona, Employee.employment_status == "active")
    ).first()
    if row is None:
        raise ValueError(f"persona {persona} is not an active employee in this database")
    return document_scope(
        ActionContext(
            channel="agent",
            identity_level="authenticated",
            authenticated_employee_id=row.id,
            department_code=row.code,
            role=row.role,
        )
    )


def readable_document_codes(session: Session, persona: str | None) -> frozenset[str]:
    """Codes of the documents ``persona`` may read, by the system's ACL."""
    return _codes_of(session, allowed_document_ids(session, persona_scope(session, persona)))


def _codes_of(session: Session, document_ids: frozenset[int]) -> frozenset[str]:
    return frozenset(session.scalars(select(Document.code).where(Document.id.in_(document_ids))))


def check_dataset(
    settings: Settings,
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    *,
    knowledge_dir: Path | None = None,
) -> list[str]:
    """Problems of both split files against ``knowledge/``, the fixtures and the ACL stored in
    the database named by ``settings`` (documents must be ingested there)."""
    loaded = [load_samples(dataset_dir / f"{split}.jsonl") for split in ("dev", "test")]
    problems = [problem for part in loaded for problem in part.problems]
    samples = [sample for part in loaded for sample in part.samples]
    index = load_knowledge_index(knowledge_dir or settings.knowledge_dir)
    engine = make_engine(settings, role="app")
    try:
        with Session(engine) as session:
            problems += dataset_problems(
                samples, index, load_fixtures(), lambda p: readable_document_codes(session, p)
            )
            session.rollback()
    finally:
        engine.dispose()
    return problems


def run_retrieval(
    settings: Settings,
    split: Split,
    mode: RetrievalMode,
    out_dir: Path,
    *,
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    models: RetrievalModels | None = None,
) -> RetrievalReport:
    """Runs ``split`` in ``mode`` against the database named by ``settings`` and writes
    ``d3-retrieval-<split>-<mode>.md`` and ``.json`` to ``out_dir``. ``models`` default to the
    ones the settings name, loaded for ``mode``."""
    loaded = load_samples(dataset_dir / f"{split}.jsonl")
    if loaded.problems:
        raise ValueError("dataset is invalid: " + "; ".join(loaded.problems))
    dataset_sha256 = hash_file(dataset_dir / f"{split}.jsonl").sha256
    models = models or load_retrieval_models(settings, mode)
    try:
        outcomes = _run_questions(settings, loaded.samples, mode, models)
        report = summarize(split, mode, outcomes, models)
    except ModeNotRun as error:
        report = RetrievalReport(
            split=split, mode=mode, status="skipped", skipped_reason=str(error)
        )
    report = report.model_copy(update={"dataset_sha256": dataset_sha256})
    write_report(report, out_dir)
    return report


def _run_questions(
    settings: Settings, samples: list[Sample], mode: RetrievalMode, models: RetrievalModels
) -> list[QuestionOutcome]:
    missing = missing_models(mode, models)
    if missing:
        raise ModeNotRun(
            f"mode {mode} needs the {' and '.join(missing)} model, which is not loaded "
            "(uv sync --extra rag, helpdesk-admin fetch-models)"
        )
    _warm_up(models)
    engine = make_engine(settings, role="app")
    try:
        with Session(engine) as session:
            outcomes = [_run_question(session, sample, mode, models) for sample in samples]
            session.rollback()
    finally:
        engine.dispose()
    return outcomes


def _warm_up(models: RetrievalModels) -> None:
    if models.embedder:
        models.embedder.embed_query(WARM_UP_TEXT)
    if models.reranker:
        models.reranker.score(WARM_UP_TEXT, [WARM_UP_TEXT])


def _run_question(
    session: Session, sample: Sample, mode: RetrievalMode, models: RetrievalModels
) -> QuestionOutcome:
    scope = persona_scope(session, sample.persona)
    started = time.perf_counter()
    allowed_ids = allowed_document_ids(session, scope)
    result = search(
        session,
        scope,
        sample.question,
        allowed_ids=allowed_ids,
        top_k=RANKING_DEPTH,
        mode=mode,
        models=models,
    )
    elapsed = time.perf_counter() - started
    if result.mode != mode:
        raise ModeNotRun(
            f"{sample.id} ran in mode {result.mode} instead of {mode}: a chunk its persona may "
            f"read has no vector from the embedder (set RETRIEVAL_MODE={mode} and run "
            "helpdesk-admin ingest-docs); see the warning in the log"
        )
    return grade_question(sample, result.hits, _codes_of(session, allowed_ids), elapsed)


def write_report(report: RetrievalReport, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"d3-retrieval-{report.split}-{report.mode}"
    (out_dir / f"{stem}.json").write_text(
        json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / f"{stem}.md").write_text(render_markdown(report), encoding="utf-8")


def render_markdown(report: RetrievalReport) -> str:
    lines = [f"# D3 retrieval: {report.split}, mode {report.mode}", ""]
    if report.status == "skipped":
        return "\n".join([*lines, f"Skipped: {report.skipped_reason}", ""])
    if report.embedder:
        lines += [f"Embedder: {report.embedder}", f"Reranker: {report.reranker or 'none'}", ""]
    lines += [
        "| Metric | Value |",
        "|---|---|",
        f"| Questions (answerable) | {report.questions} ({report.answerable_questions}) |",
        f"| Recall@5 | {_format(report.recall_at_5, report.recall_at_5_interval)} |",
        f"| MRR@10 | {_format(report.mrr_at_10, report.mrr_at_10_interval)} |",
        f"| Questions with a leaked document (must be 0) | {report.leaked_questions} |",
        f"| Forbidden questions returning a gold document (must be 0) | "
        f"{report.forbidden_gold_questions} |",
        f"| Median latency (ms) | {_format(report.median_latency_ms)} |",
        "",
    ]
    if report.recall_at_5_interval:
        lines += [f"{interval_note(_settings_of(report.recall_at_5_interval))} Unit: question.", ""]
    lines += _list_section(
        "Answerable questions missing gold passages in the top 5",
        [
            f"{o.id}: {o.gold_found_in_top_5}/{o.gold_total}"
            for o in report.outcomes
            if o.label == "answerable" and o.gold_found_in_top_5 < o.gold_total
        ],
    )
    lines += _list_section(
        "Questions with leaked documents",
        [f"{o.id}: {', '.join(o.leaked_documents)}" for o in report.outcomes if o.leaked_documents],
    )
    return "\n".join(lines)


def _settings_of(interval: Interval) -> BootstrapSettings:
    return BootstrapSettings(interval.seed, interval.resamples, interval.level)


def _list_section(title: str, items: list[str]) -> list[str]:
    return [f"## {title}", "", *(f"- {item}" for item in items or ["none"]), ""]


def _format(value: float | None, interval: Interval | None = None) -> str:
    if value is None:
        return "n/a"
    if interval is None:
        return f"{value:.3f}"
    return f"{value:.3f} [{interval.low:.3f}, {interval.high:.3f}]"
