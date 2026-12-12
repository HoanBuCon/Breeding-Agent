import json
from collections.abc import Callable
from typing import Any

import httpx2
import openai
import pytest

from helpdesk.agent.llm.openai_compat import OpenAICompatProvider
from helpdesk.agent.llm.provider import ChatMessage, ChatOptions, LLMError, ToolCall, ToolSchema

SECRET = "sk-test-secret-123"
Handler = Callable[[httpx2.Request], httpx2.Response]


def completion(message: dict[str, Any], usage: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": "x",
        "object": "chat.completion",
        "created": 0,
        "model": "m-served",
        "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", **message}}
        ],
        "usage": usage or {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


def make(handler: Handler, **kw: Any) -> tuple[OpenAICompatProvider, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def wrapped(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    client = openai.OpenAI(
        api_key=SECRET,
        base_url="https://llm.test/v1",
        http_client=httpx2.Client(transport=httpx2.MockTransport(wrapped)),
        max_retries=3,  # the provider must override this
    )
    return OpenAICompatProvider(model="m", client=client, **kw), seen


def ok(message: dict[str, Any] | None = None, usage: dict[str, Any] | None = None) -> Handler:
    return lambda _r: httpx2.Response(200, json=completion(message or {"content": "hi"}, usage))


def body(request: httpx2.Request) -> dict[str, Any]:
    return json.loads(request.content)


USER = ChatMessage("user", "hello")


def test_sends_expected_json_with_thinking_disabled_by_default() -> None:
    provider, seen = make(ok())
    tool = ToolSchema("lookup", "find", {"type": "object", "properties": {}})
    provider.complete(
        [ChatMessage("system", "s"), USER], [tool], ChatOptions(0.2, 50, "auto", True)
    )
    sent = body(seen[0])
    assert sent == {
        "model": "m",
        "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "hello"}],
        "temperature": 0.2,
        "max_tokens": 50,
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "lookup",
                    "description": "find",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ],
        "tool_choice": "auto",
        "response_format": {"type": "json_object"},
        "thinking": {"type": "disabled"},
    }
    assert seen[0].url.path.endswith("/chat/completions")


def test_thinking_enabled_and_field_can_be_omitted() -> None:
    provider, seen = make(ok(), thinking=True)
    provider.complete([USER])
    assert body(seen[0])["thinking"] == {"type": "enabled"}
    provider, seen = make(ok(), send_thinking_field=False)
    provider.complete([USER])
    assert "thinking" not in body(seen[0])


def test_no_tools_means_no_tool_choice() -> None:
    provider, seen = make(ok())
    provider.complete([USER], options=ChatOptions(tool_choice="required"))
    assert "tool_choice" not in body(seen[0])


def test_required_tool_choice_with_thinking_raises_before_any_request() -> None:
    provider, seen = make(ok(), thinking=True)
    with pytest.raises(ValueError, match="required"):
        provider.complete([USER], [ToolSchema("t", "d", {})], ChatOptions(tool_choice="required"))
    assert seen == []


def test_assistant_tool_calls_and_tool_results_are_mapped() -> None:
    provider, seen = make(ok())
    history = [
        USER,
        ChatMessage(
            "assistant", "", (ToolCall("c1", "lookup", '{"q": "x"'),), reasoning_content="r"
        ),
        ChatMessage("tool", "result", tool_call_id="c1"),
    ]
    provider.complete(history)
    msgs = body(seen[0])["messages"]
    assert msgs[1] == {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "lookup", "arguments": '{"q": "x"'},
            }
        ],
    }  # malformed arguments are forwarded verbatim; reasoning_content dropped when thinking is off
    assert msgs[2] == {"role": "tool", "tool_call_id": "c1", "content": "result"}


def test_reasoning_content_is_sent_back_when_thinking_is_on() -> None:
    provider, seen = make(ok(), thinking=True)
    history = [USER, ChatMessage("assistant", "a", reasoning_content="thoughts")]
    provider.complete(history)
    assert body(seen[0])["messages"][1]["reasoning_content"] == "thoughts"


def test_parses_text_tool_calls_reasoning_and_deepseek_cache_usage() -> None:
    message = {
        "content": None,
        "reasoning_content": "hmm",
        "tool_calls": [
            {"id": "a", "type": "function", "function": {"name": "t", "arguments": "{bad"}},
            {"id": "b", "type": "function", "function": {"name": "u", "arguments": "{}"}},
        ],
    }
    usage = {
        "prompt_tokens": 100,
        "completion_tokens": 7,
        "total_tokens": 107,
        "prompt_cache_hit_tokens": 80,
        "prompt_cache_miss_tokens": 20,
    }
    provider, _ = make(ok(message, usage))
    result = provider.complete([USER])
    assert result.message.content == ""
    assert result.message.reasoning_content == "hmm"
    assert result.message.tool_calls == (ToolCall("a", "t", "{bad"), ToolCall("b", "u", "{}"))
    assert (result.usage.prompt_tokens, result.usage.completion_tokens) == (100, 7)
    assert (result.usage.cache_hit_tokens, result.usage.cache_miss_tokens) == (80, 20)
    assert result.model == "m-served"
    assert result.finish_reason == "stop"
    assert result.latency_ms >= 0


def test_missing_cache_fields_default_to_zero_and_miss_is_derived_from_hit() -> None:
    provider, _ = make(ok())
    usage = provider.complete([USER]).usage
    assert (usage.cache_hit_tokens, usage.cache_miss_tokens) == (0, 0)
    only_hit = {
        "prompt_tokens": 50,
        "completion_tokens": 1,
        "total_tokens": 51,
        "prompt_cache_hit_tokens": 30,
    }
    provider, _ = make(ok(usage=only_hit))
    usage = provider.complete([USER]).usage
    assert (usage.cache_hit_tokens, usage.cache_miss_tokens) == (30, 20)


@pytest.mark.parametrize(
    ("status", "retryable"),
    [
        (429, True),
        (500, True),
        (503, True),
        (408, True),
        (400, False),
        (401, False),
        (402, False),
        (403, False),
        (404, False),
        (422, False),
    ],
)
def test_http_status_mapping_without_leaking_content(status: int, retryable: bool) -> None:
    leak = "echo of the user's secret message"
    provider, seen = make(lambda _r: httpx2.Response(status, json={"error": {"message": leak}}))
    with pytest.raises(LLMError) as info:
        provider.complete([ChatMessage("user", leak)])
    err = info.value
    assert (err.retryable, err.status_code) == (retryable, status)
    assert len(seen) == 1  # max_retries=0
    text = repr(err) + str(err) + "".join(map(str, err.args))
    assert leak not in text
    assert SECRET not in text
    assert err.__cause__ is None


def test_timeout_and_connection_errors_are_retryable() -> None:
    def timeout(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    def refused(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no route", request=request)

    for handler in (timeout, refused):
        provider, seen = make(handler)
        with pytest.raises(LLMError) as info:
            provider.complete([USER])
        assert info.value.retryable
        assert info.value.status_code is None
        assert len(seen) == 1


def test_empty_choices_is_a_retryable_error() -> None:
    provider, _ = make(lambda _r: httpx2.Response(200, json={**completion({}), "choices": []}))
    with pytest.raises(LLMError) as info:
        provider.complete([USER])
    assert info.value.retryable


def test_empty_api_key_fails_at_construction_without_a_client() -> None:
    with pytest.raises(ValueError, match="API key"):
        OpenAICompatProvider(model="m", api_key="  ")


def test_list_models_and_its_errors() -> None:
    data = {
        "object": "list",
        "data": [
            {"id": "a", "object": "model", "created": 0, "owned_by": "x"},
            {"id": "b", "object": "model", "created": 0, "owned_by": "x"},
        ],
    }
    provider, seen = make(lambda _r: httpx2.Response(200, json=data))
    assert provider.list_models() == ["a", "b"]
    assert seen[0].url.path.endswith("/models")
    provider, _ = make(lambda _r: httpx2.Response(401, json={}))
    with pytest.raises(LLMError) as info:
        provider.list_models()
    assert not info.value.retryable


def test_authorization_header_is_sent() -> None:
    provider, seen = make(ok())
    provider.complete([USER])
    assert seen[0].headers["authorization"] == f"Bearer {SECRET}"


def _settings(**kw: Any) -> Any:
    from helpdesk.core.config import Settings

    base: dict[str, Any] = {
        "db_admin_password": "x",
        "db_owner_password": "x",
        "db_app_password": "x",
        "app_secret_key": "k" * 32,
        "_env_file": None,
    }
    return Settings(**{**base, **kw})


def test_from_settings_reads_model_thinking_and_key() -> None:
    provider = OpenAICompatProvider.from_settings(
        _settings(llm_api_key="sk-abc", llm_model="mm", llm_thinking=True)
    )
    assert (provider.model, provider.thinking) == ("mm", True)


def test_from_settings_without_key_fails_clearly() -> None:
    with pytest.raises(ValueError, match="LLM_API_KEY"):
        OpenAICompatProvider.from_settings(_settings())
