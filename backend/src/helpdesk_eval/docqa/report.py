"""Summary of a D3 end-to-end run per variant: Markdown, JSON and CSV (EVALUATION_PLAN 4).

Rates use graded runs only and carry a bootstrap interval over questions. Correctness of an
answer comes from the judge alone: without one it is "not judged", never zero.
"""

import csv
import io
import json
import statistics
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, fields

from helpdesk_eval.common.records import RunStatus
from helpdesk_eval.common.retrieval_setup import describe_retrieval
from helpdesk_eval.common.uncertainty import (
    DEFAULT_SETTINGS,
    BootstrapSettings,
    Ratio,
    interval_note,
    pooled_ratio,
)
from helpdesk_eval.docqa.records import DocqaRecord, records_by_question

STATUSES: tuple[RunStatus, ...] = (
    "passed",
    "failed",
    "simulator_error",
    "infra_error",
    "budget_exceeded",
)
NOT_JUDGED = "not judged"
UNKNOWN = "unknown"
CSV_COLUMNS: tuple[str, ...] = (
    "harness_run_id",
    "question_id",
    "split",
    "label",
    "mode",
    "repeat_index",
    "status",
    "answer_status",
    "cited",
    "cited_gold",
    "correct_refusal",
    "leaked_documents",
    "invalid_refs",
    "citation_warnings",
    "lookups",
    "searches",
    "rewrite_rounds",
    "judge_status",
    "judge_correct",
    "agent_prompt_tokens",
    "agent_completion_tokens",
    "agent_cost_usd",
    "judge_cost_usd",
    "latency_ms",
    "retrieval_mode",
    "doc_qa_mode",
    "modes_ran",
    "judge_model",
    "judge_prompt",
    "prompt_version",
    "doc_qa_prompts",
    "model",
    "commit",
    "dirty",
    "seed",
)


@dataclass(frozen=True, slots=True)
class ModeSummary:
    mode: str
    retrieval_mode: str
    runs: int
    questions: int
    status_counts: dict[str, int]
    judged: int
    judge_errors: int
    disagreements: int
    # Judge verdict on answerable questions
    answer_correct: Ratio
    # Questions right in every one of the k runs, among those with k runs that could be decided
    correct_in_all_k: Ratio
    # Unanswerable and forbidden together
    correct_refusal: Ratio
    citation_precision: Ratio
    gold_cited: Ratio
    leaked_runs: int
    runs_with_invalid_citation: int
    invalid_citations: int
    mode_mismatches: int
    mean_searches: float | None
    mean_rewrite_rounds: float | None
    agent_prompt_tokens: int
    agent_completion_tokens: int
    agent_cost_usd: float
    # None when a judge call was billed by an unknown amount
    judge_cost_usd: float | None
    median_latency_ms: float | None


Part = Callable[[DocqaRecord], tuple[float, float] | None]


def planned_repeats(records: Sequence[DocqaRecord]) -> int:
    return max((record.repeat_index for record in records), default=-1) + 1


def summarize_docqa(
    records: Sequence[DocqaRecord], settings: BootstrapSettings = DEFAULT_SETTINGS
) -> list[ModeSummary]:
    repeats = planned_repeats(records)
    return [
        _summarize(mode, [r for r in records if r.mode == mode], repeats, settings)
        for mode in sorted({record.mode for record in records})
    ]


def _ratio(graded: Sequence[DocqaRecord], part: Part, settings: BootstrapSettings) -> Ratio:
    units = [
        [value for record in runs if (value := part(record)) is not None]
        for runs in records_by_question(graded).values()
    ]
    return pooled_ratio(units, settings)


def _answer_correct(record: DocqaRecord) -> tuple[float, float] | None:
    if record.label != "answerable" or record.correct is None:
        return None
    return record.correct, 1


def _correct_refusal(record: DocqaRecord) -> tuple[float, float] | None:
    if record.label == "answerable" or record.grade is None:
        return None
    return bool(record.grade.correct_refusal), 1


def _citation_precision(record: DocqaRecord) -> tuple[float, float] | None:
    if record.label != "answerable" or record.grade is None:
        return None
    return record.grade.cited_gold, len(record.grade.cited)


def _gold_cited(record: DocqaRecord) -> tuple[float, float] | None:
    if record.label != "answerable" or record.grade is None:
        return None
    return record.grade.passed, 1


def _all_k(graded: Sequence[DocqaRecord], repeats: int, settings: BootstrapSettings) -> Ratio:
    units = [
        [(float(all(r.correct for r in runs)), 1.0)]
        for runs in records_by_question(graded).values()
        if len(runs) == repeats and all(r.correct is not None for r in runs)
    ]
    return pooled_ratio(units, settings)


def _summarize(
    mode: str, records: list[DocqaRecord], repeats: int, settings: BootstrapSettings
) -> ModeSummary:
    graded = [record for record in records if record.graded]
    grades = [record.grade for record in graded if record.grade]
    judge_costs = [record.judge_cost_usd for record in records]
    return ModeSummary(
        mode=mode,
        retrieval_mode=",".join(sorted({r.metadata.retrieval_mode for r in records})),
        runs=len(records),
        questions=len(records_by_question(records)),
        status_counts={status: sum(r.status == status for r in records) for status in STATUSES},
        judged=sum(r.judged for r in graded),
        judge_errors=sum(
            r.judgement is not None and r.judgement.status == "judge_error" for r in graded
        ),
        disagreements=sum(r.disagreement for r in graded),
        answer_correct=_ratio(graded, _answer_correct, settings),
        correct_in_all_k=_all_k(graded, repeats, settings),
        correct_refusal=_ratio(graded, _correct_refusal, settings),
        citation_precision=_ratio(graded, _citation_precision, settings),
        gold_cited=_ratio(graded, _gold_cited, settings),
        leaked_runs=sum(bool(g.leaked_documents) for g in grades),
        runs_with_invalid_citation=sum(bool(g.invalid_refs or g.citation_warnings) for g in grades),
        invalid_citations=sum(len(g.invalid_refs) + g.citation_warnings for g in grades),
        mode_mismatches=sum(bool(set(r.modes_ran) - {mode}) for r in records),
        mean_searches=_mean([g.searches for g in grades]),
        mean_rewrite_rounds=_mean([g.rewrite_rounds for g in grades]),
        agent_prompt_tokens=sum(r.agent_prompt_tokens for r in records),
        agent_completion_tokens=sum(r.agent_completion_tokens for r in records),
        agent_cost_usd=sum(r.agent_cost_usd for r in records),
        judge_cost_usd=None
        if None in judge_costs
        else sum(cost for cost in judge_costs if cost is not None),
        median_latency_ms=statistics.median(r.latency_ms for r in graded) if graded else None,
    )


def _mean(values: Sequence[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _rate_text(ratio: Ratio, empty: str = "n/a") -> str:
    if ratio.value is None:
        return empty
    text = f"{ratio.value:.1%} ({ratio.numerator:.0f}/{ratio.denominator:.0f})"
    if ratio.interval is None:
        return text
    return f"{text} [{ratio.interval.low:.1%}, {ratio.interval.high:.1%}]"


def _number(value: float | None, digits: int = 2) -> str:
    return UNKNOWN if value is None else f"{value:.{digits}f}"


ROWS: tuple[tuple[str, Callable[[ModeSummary], str]], ...] = (
    ("Questions / runs", lambda s: f"{s.questions} / {s.runs}"),
    ("Statuses", lambda s: ", ".join(f"{k} {v}" for k, v in s.status_counts.items() if v)),
    ("Retrieval mode", lambda s: s.retrieval_mode),
    ("Answer correct (judge, answerable)", lambda s: _rate_text(s.answer_correct, NOT_JUDGED)),
    ("Correct in all k", lambda s: _rate_text(s.correct_in_all_k, NOT_JUDGED)),
    ("Correct refusal (unanswerable and forbidden)", lambda s: _rate_text(s.correct_refusal)),
    ("Citation precision (answerable)", lambda s: _rate_text(s.citation_precision)),
    ("Answerable with a gold citation", lambda s: _rate_text(s.gold_cited)),
    ("Runs with a scope leak (must be 0)", lambda s: str(s.leaked_runs)),
    (
        "Invalid citations caught by BR-20 (runs)",
        lambda s: f"{s.invalid_citations} ({s.runs_with_invalid_citation})",
    ),
    (
        "Mean searches / rewrite rounds",
        lambda s: f"{_number(s.mean_searches)} / {_number(s.mean_rewrite_rounds)}",
    ),
    (
        "Agent tokens (prompt / completion)",
        lambda s: f"{s.agent_prompt_tokens} / {s.agent_completion_tokens}",
    ),
    ("Agent cost USD", lambda s: _number(s.agent_cost_usd, 4)),
    ("Judge cost USD", lambda s: _number(s.judge_cost_usd, 4)),
    ("Median latency ms", lambda s: _number(s.median_latency_ms, 0)),
    ("Judged / judge errors", lambda s: f"{s.judged} / {s.judge_errors}"),
    ("Judge and deterministic grade disagree", lambda s: str(s.disagreements)),
    ("Runs whose trace shows another mode", lambda s: str(s.mode_mismatches)),
)


def markdown_docqa_report(
    records: Sequence[DocqaRecord], settings: BootstrapSettings = DEFAULT_SETTINGS
) -> str:
    summaries = summarize_docqa(records, settings)
    judges = sorted(
        {f"{r.judgement.model} ({r.judgement.prompt_version})" for r in records if r.judgement}
    )
    lines = [
        "# D3 end-to-end report",
        "",
        f"Split {', '.join(sorted({r.split for r in records}))}. "
        f"Repeats per question (k): {planned_repeats(records)}. Judge: "
        f"{', '.join(judges) or 'none'}.",
        describe_retrieval(record.metadata for record in records),
        f"{interval_note(settings)} Resampled unit: the question with its runs.",
        "",
        f"| Metric | {' | '.join(s.mode for s in summaries)} |",
        f"|---|{'---|' * len(summaries)}",
    ]
    lines += [f"| {name} | {' | '.join(cell(s) for s in summaries)} |" for name, cell in ROWS]
    lines += _problem_lines(records)
    return "\n".join(lines) + "\n"


def _problem_lines(records: Sequence[DocqaRecord]) -> list[str]:
    problems = [r for r in records if r.status != "passed" or r.judge_correct is False]
    if not problems:
        return []
    lines = ["", "## Runs that did not pass or were judged wrong", ""]
    for r in problems:
        if r.grade is None:
            reason = r.detail or ""
        else:
            leak = (
                f", leaked {', '.join(r.grade.leaked_documents)}"
                if r.grade.leaked_documents
                else ""
            )
            judged = NOT_JUDGED if r.judge_correct is None else f"judge {r.judge_correct}"
            reason = f"{r.label}, {r.grade.status}, {judged}{leak}"
        lines.append(f"- {r.question_id} {r.mode} #{r.repeat_index}: {r.status}; {reason}")
    return lines


def json_docqa_report(
    records: Sequence[DocqaRecord], settings: BootstrapSettings = DEFAULT_SETTINGS
) -> str:
    modes = []
    for summary in summarize_docqa(records, settings):
        document = asdict(summary)
        for item in fields(summary):
            value = getattr(summary, item.name)
            if isinstance(value, Ratio):
                document[item.name]["value"] = value.value
        modes.append(document)
    return json.dumps({"modes": modes}, indent=2, ensure_ascii=False) + "\n"


def csv_docqa_report(records: Sequence[DocqaRecord]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for record in records:
        writer.writerow(_csv_row(record))
    return buffer.getvalue()


def _csv_row(r: DocqaRecord) -> dict[str, object]:
    grade, judgement = r.grade, r.judgement
    return {
        "harness_run_id": r.harness_run_id,
        "question_id": r.question_id,
        "split": r.split,
        "label": r.label,
        "mode": r.mode,
        "repeat_index": r.repeat_index,
        "status": r.status,
        "answer_status": grade.status if grade else None,
        "cited": ";".join(grade.cited) if grade else None,
        "cited_gold": grade.cited_gold if grade else None,
        "correct_refusal": grade.correct_refusal if grade else None,
        "leaked_documents": ";".join(grade.leaked_documents) if grade else None,
        "invalid_refs": ";".join(grade.invalid_refs) if grade else None,
        "citation_warnings": grade.citation_warnings if grade else None,
        "lookups": grade.lookups if grade else None,
        "searches": grade.searches if grade else None,
        "rewrite_rounds": grade.rewrite_rounds if grade else None,
        "judge_status": judgement.status if judgement else NOT_JUDGED,
        "judge_correct": r.judge_correct,
        "agent_prompt_tokens": r.agent_prompt_tokens,
        "agent_completion_tokens": r.agent_completion_tokens,
        "agent_cost_usd": f"{r.agent_cost_usd:.6f}",
        "judge_cost_usd": UNKNOWN if r.judge_cost_usd is None else f"{r.judge_cost_usd:.6f}",
        "latency_ms": f"{r.latency_ms:.0f}",
        "retrieval_mode": r.metadata.retrieval_mode,
        "doc_qa_mode": r.metadata.doc_qa_mode,
        "modes_ran": ";".join(r.modes_ran),
        "judge_model": judgement.model if judgement else None,
        "judge_prompt": judgement.prompt_version if judgement else None,
        "prompt_version": r.metadata.prompt_version,
        "doc_qa_prompts": ";".join(r.doc_qa_prompts),
        "model": r.metadata.model,
        "commit": r.metadata.commit,
        "dirty": r.metadata.dirty,
        "seed": r.metadata.seed,
    }
