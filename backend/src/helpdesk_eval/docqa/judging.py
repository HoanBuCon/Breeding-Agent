"""Judges D3 records, during a batch or afterwards, so that answers are generated only once.

A record is judged when it is graded and has no verdict yet; a ``judge_error`` is tried again.
The cost of the failed attempts stays on the record.
"""

import logging
from collections.abc import Callable, Sequence
from pathlib import Path

from helpdesk_eval.docqa.judge import Judge, JudgeRequest, require_other_model
from helpdesk_eval.docqa.records import DocqaRecord, read_docqa_records, write_docqa_record

logger = logging.getLogger(__name__)

NO_USAGE = "the judge returned no token usage, so the cost ceiling cannot be enforced"


class JudgeCostUnknown(RuntimeError):
    """A judge call was billed by an unknown amount; no further call is made."""


class Judging:
    """One ceiling over the judge calls of a batch. ``spent_usd`` counts judge calls only."""

    def __init__(self, judge: Judge) -> None:
        self._judge = judge
        self.spent_usd = 0.0
        self.cost_unknown = False

    def apply(self, record: DocqaRecord, remaining_usd: float) -> DocqaRecord:
        """The record with its verdict, or unchanged when it needs none, the ceiling is reached
        or an earlier call had an unknown cost."""
        if not record.graded or record.judged or remaining_usd <= 0 or self.cost_unknown:
            return record
        judgement = self._judge.judge(request_of(record))
        if judgement.cost_usd is None:
            logger.warning(NO_USAGE)
            self.cost_unknown = True
        else:
            self.spent_usd += judgement.cost_usd
        earlier = record.judge_cost_usd
        total = (
            None if earlier is None or judgement.cost_usd is None else earlier + judgement.cost_usd
        )
        return record.model_copy(
            update={"judgement": judgement.model_copy(update={"cost_usd": total})}
        )


def request_of(record: DocqaRecord) -> JudgeRequest:
    return JudgeRequest(
        question=record.question,
        expect="answer" if record.label == "answerable" else "refuse",
        key_points=tuple(record.key_points),
        answer=record.answer,
    )


def judge_run(
    directory: Path,
    judge: Judge,
    budget_usd: float,
    on_record: Callable[[DocqaRecord], None] | None = None,
) -> Sequence[DocqaRecord]:
    """Judges the finished run in ``directory`` and rewrites each record as it goes. Raises
    ``JudgeCostUnknown`` after saving the record whose cost is unknown."""
    records = read_docqa_records(directory)
    for agent_model in {record.metadata.model for record in records}:
        require_other_model(judge.model, agent_model)
    judging = Judging(judge)
    for index, record in enumerate(records):
        judged = judging.apply(record, budget_usd - judging.spent_usd)
        if judged is record:
            continue
        records[index] = judged
        write_docqa_record(directory, judged)
        if on_record is not None:
            on_record(judged)
        if judging.cost_unknown:
            raise JudgeCostUnknown(NO_USAGE)
    return records
