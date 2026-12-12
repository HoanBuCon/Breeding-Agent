"""``ChatProvider`` over an OpenAI-compatible Chat Completions API (ADR-004)."""

import time
from collections.abc import Sequence
from typing import Any

import openai

from helpdesk.agent.llm.provider import (
    ChatMessage,
    ChatOptions,
    ChatResult,
    LLMError,
    ToolCall,
    ToolSchema,
    Usage,
)
from helpdesk.core.config import Settings

DEFAULT_TIMEOUT_S = 60.0


def _thinking_extra_body(enabled: bool) -> dict[str, Any]:
    # DeepSeek-specific and UNVERIFIED (ADR-004, to be checked by scripts/spikes/deepseek_spike.py).
    # Kept in one place so a different syntax is a one-line change.
    return {"thinking": {"type": "enabled" if enabled else "disabled"}}


def map_error(exc: openai.OpenAIError) -> LLMError:
    """SDK error -> ``LLMError``. Text never includes the response body or request content."""
    if isinstance(exc, openai.APIStatusError):
        status = exc.status_code
        retryable = status in (408, 429) or status >= 500
        return LLMError(f"LLM API returned HTTP {status}", retryable=retryable, status_code=status)
    if isinstance(exc, openai.APITimeoutError):
        return LLMError("LLM API request timed out", retryable=True)
    if isinstance(exc, openai.APIConnectionError):
        return LLMError("LLM API connection failed", retryable=True)
    status = getattr(exc, "status_code", None)
    return LLMError(f"LLM API error ({type(exc).__name__})", retryable=False, status_code=status)


class OpenAICompatProvider:
    def __init__(
        self,
        *,
        model: str,
        api_key: str = "",
        base_url: str | None = None,
        thinking: bool = False,
        send_thinking_field: bool = True,
        timeout: float = DEFAULT_TIMEOUT_S,
        client: openai.OpenAI | None = None,
    ) -> None:
        """``client`` is for tests. ``send_thinking_field=False`` omits the DeepSeek-only
        ``thinking`` field for providers that do not know it."""
        if not model:
            raise ValueError("LLM model name is empty")
        if client is None:
            if not api_key.strip():
                raise ValueError("LLM API key is empty: set LLM_API_KEY in .env")
            # max_retries=0: retries belong to the graph's node retry policy (ADR-016).
            client = openai.OpenAI(
                api_key=api_key, base_url=base_url, timeout=timeout, max_retries=0
            )
        else:
            client = client.with_options(max_retries=0, timeout=timeout)
        self._client = client
        self.model = model
        self.thinking = thinking
        self._send_thinking_field = send_thinking_field

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        timeout: float = DEFAULT_TIMEOUT_S,
        client: openai.OpenAI | None = None,
    ) -> "OpenAICompatProvider":
        return cls(
            model=settings.llm_model,
            api_key=settings.llm_api_key.get_secret_value(),
            base_url=settings.llm_base_url,
            thinking=settings.llm_thinking,
            timeout=timeout,
            client=client,
        )

    def _message(self, m: ChatMessage) -> dict[str, Any]:
        if m.role == "tool":
            return {"role": "tool", "tool_call_id": m.tool_call_id or "", "content": m.content}
        out: dict[str, Any] = {"role": m.role, "content": m.content}
        if m.role == "assistant":
            if m.tool_calls:
                out["tool_calls"] = [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.name, "arguments": c.arguments},
                    }
                    for c in m.tool_calls
                ]
            if self.thinking and m.reasoning_content is not None:
                out["reasoning_content"] = m.reasoning_content
        return out

    def build_request(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSchema] = (),
        options: ChatOptions | None = None,
    ) -> dict[str, Any]:
        """Keyword arguments for ``chat.completions.create`` (separate so tests can inspect it)."""
        opts = options or ChatOptions()
        if self.thinking and opts.tool_choice == "required":
            raise ValueError("tool_choice='required' is rejected by the API when thinking is on")
        request: dict[str, Any] = {
            "model": self.model,
            "messages": [self._message(m) for m in messages],
            "temperature": opts.temperature,
        }
        if opts.max_tokens is not None:
            request["max_tokens"] = opts.max_tokens
        if tools:
            request["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
            request["tool_choice"] = opts.tool_choice
        if opts.json_output:
            request["response_format"] = {"type": "json_object"}
        if self._send_thinking_field:
            request["extra_body"] = _thinking_extra_body(self.thinking)
        return request

    @staticmethod
    def _usage(raw: Any) -> Usage:
        if raw is None:
            return Usage()
        prompt = int(raw.prompt_tokens or 0)
        hit = getattr(raw, "prompt_cache_hit_tokens", None)  # DeepSeek extension
        miss = getattr(raw, "prompt_cache_miss_tokens", None)
        if hit is None:  # OpenAI-style fallback
            details = getattr(raw, "prompt_tokens_details", None)
            cached = getattr(details, "cached_tokens", None)
            if cached is not None:
                hit, miss = cached, prompt - cached
        if hit is not None and miss is None:
            miss = max(prompt - int(hit), 0)
        return Usage(
            prompt_tokens=prompt,
            completion_tokens=int(raw.completion_tokens or 0),
            cache_hit_tokens=int(hit or 0),
            cache_miss_tokens=int(miss or 0),
        )

    def complete(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSchema] = (),
        options: ChatOptions | None = None,
    ) -> ChatResult:
        request = self.build_request(messages, tools, options)
        started = time.perf_counter()  # elapsed time, not wall-clock time
        try:
            response = self._client.chat.completions.create(**request)
        except openai.OpenAIError as exc:
            raise map_error(exc) from None
        latency_ms = round((time.perf_counter() - started) * 1000)
        if not response.choices:
            raise LLMError("LLM API returned no choices", retryable=True)
        choice = response.choices[0]
        msg = choice.message
        calls = tuple(
            ToolCall(c.id, c.function.name, c.function.arguments)
            for c in (msg.tool_calls or [])
            if c.type == "function"
        )
        reasoning = getattr(msg, "reasoning_content", None)
        return ChatResult(
            message=ChatMessage(
                "assistant",
                msg.content or "",
                calls,
                reasoning_content=reasoning if isinstance(reasoning, str) else None,
            ),
            model=response.model or self.model,
            usage=self._usage(response.usage),
            finish_reason=choice.finish_reason,
            latency_ms=latency_ms,
        )

    def list_models(self) -> list[str]:
        """Model ids the endpoint offers, for the startup check (ADR-004 item 4)."""
        try:
            return [m.id for m in self._client.models.list()]
        except openai.OpenAIError as exc:
            raise map_error(exc) from None
