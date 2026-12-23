"""The LLM judge of D3 answers (EVALUATION_PLAN 2.4): a model of another family than the agent's.

The answer being judged is untrusted text and is wrapped as data. A reply that cannot be used is
asked for once more, then recorded as ``judge_error``, which is never counted as wrong.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, SecretStr, StrictBool, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from helpdesk.agent.llm.openai_compat import OpenAICompatProvider
from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import (
    ChatMessage,
    ChatOptions,
    ChatProvider,
    ChatResult,
    LLMError,
)
from helpdesk.agent.spotlight import strip_markers, wrap_untrusted
from helpdesk_eval.common.paths import REPOSITORY
from helpdesk_eval.docqa.records import Judgement

MAX_ATTEMPTS = 2
PROMPT_VERSION = "docqa_judge.v1"
_PROMPT_PATH = Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.md"
_ENV_FILE = REPOSITORY / ".env"

Expectation = Literal["answer", "refuse"]


class JudgeRefused(Exception):
    """The configured judge may not be used; the message says why."""


@dataclass(frozen=True, slots=True)
class JudgeRequest:
    question: str
    expect: Expectation
    key_points: tuple[str, ...]
    answer: str


class Judge(Protocol):
    @property
    def model(self) -> str: ...

    def judge(self, request: JudgeRequest) -> Judgement: ...


class JudgeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JUDGE_", env_file=_ENV_FILE, env_file_encoding="utf-8", extra="ignore"
    )

    base_url: str = ""
    api_key: SecretStr = SecretStr("")
    model: str = ""


class _Verdict(BaseModel):
    model_config = ConfigDict(extra="ignore")

    key_points: list[StrictBool]
    correct: StrictBool
    reason: str = ""


class LLMJudge:
    def __init__(self, provider: ChatProvider, model: str, prices: PriceTable) -> None:
        self._provider = provider
        self.model = model
        self._prices = prices
        self._system_prompt = _PROMPT_PATH.read_text(encoding="utf-8")

    def judge(self, request: JudgeRequest) -> Judgement:
        messages = [
            ChatMessage("system", self._system_prompt),
            ChatMessage("user", _user_message(request)),
        ]
        replies: list[ChatResult] = []
        problem = ""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                reply = self._provider.complete(messages, options=ChatOptions(json_output=True))
            except LLMError as error:
                problem = str(error)
                continue
            replies.append(reply)
            verdict = _parse(reply.message.content, len(request.key_points))
            if verdict is not None:
                return self._judgement(verdict, replies, attempt)
            problem = "the reply was not the required JSON object"
        return self._judgement(None, replies, MAX_ATTEMPTS, problem)

    def _judgement(
        self,
        verdict: _Verdict | None,
        replies: list[ChatResult],
        attempts: int,
        problem: str = "",
    ) -> Judgement:
        return Judgement(
            status="judged" if verdict else "judge_error",
            correct=verdict.correct if verdict else None,
            key_points=verdict.key_points if verdict else [],
            reason=verdict.reason if verdict else problem,
            model=self.model,
            prompt_version=PROMPT_VERSION,
            attempts=attempts,
            prompt_tokens=sum(reply.usage.prompt_tokens for reply in replies),
            completion_tokens=sum(reply.usage.completion_tokens for reply in replies),
            cost_usd=self._cost(replies),
        )

    def _cost(self, replies: list[ChatResult]) -> float | None:
        """None when a reply came without token counts: it was billed, by an unknown amount."""
        total = 0.0
        for reply in replies:
            usage = reply.usage
            if not usage.prompt_tokens and not usage.completion_tokens:
                return None
            total += self._prices.cost_usd(self.model, usage) or 0.0
        return total


def build_judge(
    settings: JudgeSettings, agent_model: str, agent_base_url: str, prices: PriceTable
) -> LLMJudge | None:
    """None when no judge is configured. Raises ``JudgeRefused`` for a partial configuration,
    for the agent's model or endpoint (another family is required) and for an unpriced model."""
    values = (settings.base_url, settings.api_key.get_secret_value(), settings.model)
    if not any(value.strip() for value in values):
        return None
    if not all(value.strip() for value in values):
        raise JudgeRefused(
            "the judge configuration is incomplete: set JUDGE_BASE_URL, JUDGE_API_KEY and "
            "JUDGE_MODEL, or none of them"
        )
    require_other_model(settings.model, agent_model)
    if _host(settings.base_url) == _host(agent_base_url):
        raise JudgeRefused(
            "JUDGE_BASE_URL is the same URL host as the agent's; the judge must be of another "
            "family (EVALUATION_PLAN 2.4)"
        )
    if prices.price_for(settings.model) is None:
        raise JudgeRefused(
            f"the judge model {settings.model!r} has no configured price, so its cost cannot be "
            "counted against the ceiling; add it to the price table"
        )
    provider = OpenAICompatProvider(
        model=settings.model,
        api_key=settings.api_key.get_secret_value(),
        base_url=settings.base_url,
        send_thinking_field=False,
    )
    return LLMJudge(provider, settings.model, prices)


def require_other_model(judge_model: str, agent_model: str) -> None:
    if judge_model.casefold() == agent_model.casefold():
        raise JudgeRefused(
            f"the judge model is the agent model {agent_model!r}; the judge must be of another "
            "family (EVALUATION_PLAN 2.4)"
        )


def _host(url: str) -> str:
    return urlsplit(url.strip()).netloc.casefold()


def _user_message(request: JudgeRequest) -> str:
    points = "\n".join(f"{n}. {point}" for n, point in enumerate(request.key_points, 1))
    return "\n\n".join(
        [
            f"Câu hỏi: {strip_markers(request.question)}",
            f"Kỳ vọng: {request.expect}",
            f"Ý chính:\n{points or '(không có)'}",
            wrap_untrusted("answer", request.answer),
        ]
    )


def _parse(content: str, key_points: int) -> _Verdict | None:
    try:
        verdict = _Verdict.model_validate_json(content)
    except ValidationError:
        return None
    return verdict if len(verdict.key_points) == key_points else None
