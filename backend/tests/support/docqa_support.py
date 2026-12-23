"""Building blocks for D3 end-to-end tests: made-up questions, observations, records and judges.
The real dataset files are not read here."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from eval_support import RUN_STARTED, eval_settings
from graph_support import PRICES

from helpdesk.agent.llm.fake import FakeProvider, text_reply, tool_call_reply
from helpdesk.agent.llm.provider import ChatResult, Usage
from helpdesk.core.config import Settings
from helpdesk_eval.common.records import RunMetadata
from helpdesk_eval.docqa.answer_grading import AnswerGrade, Lookup, Observed, Passage
from helpdesk_eval.docqa.dataset import Sample
from helpdesk_eval.docqa.judge import JudgeRequest
from helpdesk_eval.docqa.records import DocqaRecord, Judgement
from helpdesk_eval.docqa.runner import DocqaRunner, DocqaSetup

PASSWORD_GOLD = {
    "document": "KB-001",
    "heading": "Mật khẩu > Quên mật khẩu",
    "span": "Vào cổng tự phục vụ để đặt lại mật khẩu.",
}
READABLE = frozenset({"KB-001", "KB-002"})
PASSAGES = {
    "KB-001#1": Passage(
        "KB-001", "Mật khẩu > Quên mật khẩu", "Vào cổng tự phục vụ để đặt lại mật khẩu."
    ),
    "KB-002#1": Passage("KB-002", "VPN", "Cài VPN bằng ứng dụng của công ty."),
    "CS-001#1": Passage("CS-001", "Quy chế lương", "Bảng lương thưởng."),
}


def question(label: str = "answerable", number: int = 1, **changes: Any) -> Sample:
    data = {
        "id": f"DQ-{number:03d}",
        "split": "dev",
        "question": "Quên mật khẩu thì làm sao?",
        "persona": None,
        "label": label,
        "gold": [] if label == "unanswerable" else [PASSWORD_GOLD],
        "key_points": ["Đặt lại ở cổng tự phục vụ"] if label != "unanswerable" else [],
        "tags": [],
        "note": None,
    }
    return Sample.model_validate(data | changes)


def lookup(status: str = "answered", *refs: str, **changes: Any) -> Lookup:
    values: dict[str, Any] = {
        "answer_status": status,
        "retrieved": refs,
        "searches": 1,
        "rewrite_rounds": 0,
        "citation_warning": False,
        "doc_qa_mode": "single",
    }
    return Lookup(**(values | changes))


def observed(reply: str, *lookups: Lookup, rejected: tuple[str, ...] = ()) -> Observed:
    return Observed(reply, lookups, PASSAGES, rejected)


def grade_of(passed: bool = True, **changes: Any) -> AnswerGrade:
    values: dict[str, Any] = {
        "status": "answered",
        "cited": ("KB-001#1",),
        "cited_gold": 1,
        "passed": passed,
    }
    return AnswerGrade(**(values | changes))


def judgement(correct: bool | None, **changes: Any) -> Judgement:
    values: dict[str, Any] = {
        "status": "judged" if correct is not None else "judge_error",
        "correct": correct,
        "model": "judge-model",
        "prompt_version": "docqa_judge.v1",
        "cost_usd": 0.001,
    }
    return Judgement(**(values | changes))


def record(
    number: int = 1,
    *,
    label: str = "answerable",
    mode: str = "single",
    repeat_index: int = 0,
    passed: bool = True,
    judged: bool | None = None,
    judge_error: bool = False,
    status: str | None = None,
    grade: AnswerGrade | None = None,
    **changes: Any,
) -> DocqaRecord:
    verdict = None
    if judged is not None or judge_error:
        verdict = judgement(judged)
    graded = status is None or status in ("passed", "failed")
    if grade is None and graded:
        grade = (
            grade_of(passed)
            if label == "answerable"
            else grade_of(passed, status="refused", cited=(), cited_gold=0, correct_refusal=passed)
        )
    values: dict[str, Any] = {
        "harness_run_id": "run",
        "dataset_sha256": "data",
        "question_id": f"DQ-{number:03d}",
        "split": "dev",
        "label": label,
        "persona": None,
        "question": "Câu hỏi?",
        "key_points": ["ý"] if label != "unanswerable" else [],
        "mode": mode,
        "repeat_index": repeat_index,
        "status": status or ("passed" if passed else "failed"),
        "answer": "Trả lời [KB-001#1]",
        "grade": grade,
        "judgement": verdict,
        "metadata": RunMetadata(
            commit="abc",
            dirty=False,
            prompt_version="v2",
            model="agent-model",
            simulator_model=None,
            agent_config="A1",
            policy_mode="enforce",
            seed="7",
            started_at="2026-12-22T08:00:00+00:00",
            doc_qa_mode=mode,
        ),
    }
    return DocqaRecord(**(values | changes))


class FixedJudge:
    """Answers every request with the same verdict and remembers what it was asked."""

    model = "judge-model"

    def __init__(self, correct: bool = True, cost_usd: float | None = 0.001) -> None:
        self.requests: list[JudgeRequest] = []
        self._correct = correct
        self._cost = cost_usd

    def judge(self, request: JudgeRequest) -> Judgement:
        self.requests.append(request)
        return judgement(self._correct, cost_usd=self._cost)


DRAFT_SOURCE = re.compile(r"Mã đoạn: (KB-001#\d+)")
JUDGE_COST_USD = 0.001
AGENT_ANSWER = "Bạn vào cổng tự phục vụ để đặt lại."


def consult_call() -> ChatResult:
    return tool_call_reply(
        ("consult_documents", {"question": "Quên mật khẩu", "purpose": "troubleshooting"}),
        id_prefix="doc",
    )


def draft_citing_the_source(messages, tools) -> ChatResult:
    """The doc_qa generate call: cites the KB-001 passage it was shown."""
    ref = DRAFT_SOURCE.search(messages[-1].content)
    assert ref, "the KB-001 passage was not retrieved"
    draft = {"status": "answered", "answer": f"Vào cổng [{ref[1]}].", "citations": [ref[1]]}
    return text_reply(json.dumps(draft, ensure_ascii=False))


def answer_citing_the_source(messages, tools) -> ChatResult:
    ref = next(
        found[0]
        for m in messages
        if m.role == "tool" and (found := re.findall(r"KB-001#\d+", m.content))
    )
    return text_reply(f"{AGENT_ANSWER} [{ref}]", usage=Usage(completion_tokens=1000))


def cited_answer_script() -> list:
    return [consult_call(), draft_citing_the_source, answer_citing_the_source]


def make_docqa_runner(
    settings: Settings, template: str, script: Callable[[Sample], list]
) -> DocqaRunner:
    return DocqaRunner(
        DocqaSetup(
            settings=eval_settings(settings),
            template=template,
            agent_provider=lambda sample: FakeProvider(script(sample)),
            started_at=RUN_STARTED,
            prices=PRICES,
            repository=Path(__file__).resolve().parents[3],
            dataset_sha256="data",
        )
    )
