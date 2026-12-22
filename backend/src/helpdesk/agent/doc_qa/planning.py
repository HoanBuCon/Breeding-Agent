"""The two LLM steps of the agentic mode that plan searches: ``decompose`` and ``rewrite``.

Neither is ever shown passage text. An unusable reply never fails the turn: it gives None and the
subgraph goes on with what it has. A failing provider raises ``LLMError`` as everywhere else.
"""

import logging
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, ValidationError

from helpdesk.agent.llm.provider import ChatMessage, ChatOptions, ChatProvider
from helpdesk.agent.prompts import load_prompt_file
from helpdesk.agent.spotlight import strip_markers

logger = logging.getLogger(__name__)

MAX_IDEAS = 3
MAX_QUERY_CHARS = 300


@dataclass(frozen=True, slots=True)
class Idea:
    """One thing the question asks for, and the query first used to find it."""

    text: str
    query: str


class _IdeaReply(BaseModel):
    model_config = ConfigDict(extra="ignore")

    idea: str
    query: str


class _DecomposeReply(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ideas: list[_IdeaReply]


class _QueryReply(BaseModel):
    model_config = ConfigDict(extra="ignore")

    idea: int  # 1-based, as listed in the request
    query: str


class _RewriteReply(BaseModel):
    model_config = ConfigDict(extra="ignore")

    queries: list[_QueryReply]


def decompose(provider: ChatProvider, question: str) -> tuple[list[Idea] | None, int]:
    """(1 to ``MAX_IDEAS`` ideas or None, prompt tokens used)."""
    content, tokens = _ask(
        provider, "doc_qa_decompose.v1.md", f"Câu hỏi: {strip_markers(question)}"
    )
    try:
        reply = _DecomposeReply.model_validate_json(content)
    except ValidationError:
        reply = _DecomposeReply(ideas=[])
    ideas = [
        Idea(item.idea.strip(), item.query.strip()[:MAX_QUERY_CHARS])
        for item in reply.ideas
        if item.idea.strip() and item.query.strip()
    ]
    if not ideas:
        logger.warning("doc_qa decompose reply was not usable: searching the whole question")
        return None, tokens
    return ideas[:MAX_IDEAS], tokens


def rewrite(
    provider: ChatProvider,
    question: str,
    missing: dict[int, tuple[Idea, list[str]]],
) -> tuple[dict[int, str] | None, int]:
    """New queries for the ideas without evidence. ``missing`` maps an idea's position to the idea
    and the queries already tried; the result is keyed the same way."""
    listed = "\n".join(
        f"{number + 1}. Ý: {strip_markers(idea.text)}\n"
        f"   Truy vấn đã thử: {' | '.join(strip_markers(query) for query in tried)}"
        for number, (idea, tried) in sorted(missing.items())
    )
    request = f"Câu hỏi: {strip_markers(question)}\n\nCác ý chưa có tài liệu:\n{listed}"
    content, tokens = _ask(provider, "doc_qa_rewrite.v1.md", request)
    try:
        reply = _RewriteReply.model_validate_json(content)
    except ValidationError:
        reply = _RewriteReply(queries=[])
    queries: dict[int, str] = {}
    for item in reply.queries:
        number, query = item.idea - 1, item.query.strip()[:MAX_QUERY_CHARS]
        if number in missing and query:
            queries.setdefault(number, query)
    if not queries:
        logger.warning("doc_qa rewrite reply was not usable: no further search")
        return None, tokens
    return queries, tokens


def _ask(provider: ChatProvider, prompt_file: str, request: str) -> tuple[str, int]:
    messages = [
        ChatMessage("system", load_prompt_file(prompt_file)),
        ChatMessage("user", request),
    ]
    result = provider.complete(messages, options=ChatOptions(json_output=True))
    return result.message.content, result.usage.prompt_tokens
