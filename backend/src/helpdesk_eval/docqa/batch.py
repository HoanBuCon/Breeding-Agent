"""A batch of D3 runs under one ceiling for agent and judge together."""

from collections.abc import Callable, Sequence
from pathlib import Path

from helpdesk.core.config import DocQaModeName
from helpdesk_eval.common.run_support import CEILING_REACHED
from helpdesk_eval.docqa.dataset import Sample
from helpdesk_eval.docqa.judge import Judge
from helpdesk_eval.docqa.judging import Judging
from helpdesk_eval.docqa.records import DocqaRecord, write_docqa_record
from helpdesk_eval.docqa.runner import DocqaRequest, DocqaRunner


def run_docqa_batch(
    runner: DocqaRunner,
    samples: Sequence[Sample],
    modes: Sequence[DocQaModeName],
    repeats: int,
    *,
    harness_run_id: str,
    base_seed: int,
    budget_usd: float,
    judge: Judge | None = None,
    results_dir: Path | None = None,
    on_record: Callable[[DocqaRecord], None] | None = None,
) -> list[DocqaRecord]:
    """Question by question, repeat by repeat, the modes of one repeat one after the other. Each
    record is written as soon as its answer exists and again once judged. Past the ceiling the
    remaining runs are ``budget_exceeded`` without being started."""
    records: list[DocqaRecord] = []
    judging = Judging(judge) if judge else None
    agent_spent = 0.0
    directory = results_dir / harness_run_id if results_dir else None
    for sample in samples:
        for repeat_index in range(repeats):
            for mode in modes:
                spent = agent_spent + (judging.spent_usd if judging else 0.0)
                request = DocqaRequest(
                    harness_run_id, sample, mode, repeat_index, base_seed, budget_usd - spent
                )
                if request.budget_usd <= 0:
                    record = runner.not_run(request, "budget_exceeded", CEILING_REACHED)
                else:
                    record = runner.run(request)
                agent_spent += record.agent_cost_usd
                if directory:
                    write_docqa_record(directory, record)
                if judging:
                    left = budget_usd - agent_spent - judging.spent_usd
                    record = judging.apply(record, left)
                    if directory:
                        write_docqa_record(directory, record)
                records.append(record)
                if on_record:
                    on_record(record)
    return records
