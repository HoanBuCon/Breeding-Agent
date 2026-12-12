"""The spike script is run by hand later; here it only has to run against a stub endpoint."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import httpx2
import openai
import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "spikes" / "deepseek_spike.py"
SECRET = "sk-spike-secret"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("deepseek_spike", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stub_client(handler: Any) -> openai.OpenAI:
    return openai.OpenAI(
        api_key=SECRET,
        base_url="https://stub.test",
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
        max_retries=0,
    )


def handler(request: httpx2.Request) -> httpx2.Response:
    if request.url.path.endswith("/models"):
        return httpx2.Response(
            200,
            json={
                "object": "list",
                "data": [{"id": "m", "object": "model", "created": 0, "owned_by": "x"}],
            },
        )
    sent = json.loads(request.content)
    if "/beta/" in request.url.path:
        return httpx2.Response(400, json={"error": {"message": f"nope {SECRET}"}})
    if len(sent["messages"]) == 3 and "reasoning_content" not in sent["messages"][1]:
        return httpx2.Response(400, json={"error": {"message": "reasoning_content required"}})
    message: dict[str, Any] = {"role": "assistant", "content": "ok"}
    if "tools" in sent and len(sent["messages"]) == 1:
        message["tool_calls"] = [
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "get_weather", "arguments": '{"city":"Hanoi"}'},
            }
        ]
        if sent["thinking"]["type"] == "enabled":
            message["reasoning_content"] = "thinking..."
    body = {
        "id": "x",
        "object": "chat.completion",
        "created": 0,
        "model": "m",
        "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
    }
    return httpx2.Response(200, json=body)


def test_runs_all_checks_against_a_stub_and_isolates_failures(
    capsys: pytest.CaptureFixture[str],
) -> None:
    spike = load()
    code = spike.main(["--yes", "--model", "m"], client=stub_client(handler))
    out = capsys.readouterr().out
    assert code == 3  # strict-schema check fails on the stub
    for name, _, _ in spike.CHECKS:
        assert f"| {name} |" in out
    assert "| tool_calling_thinking_on | PASS |" in out
    assert "| reasoning_content_omitted | PASS |" in out
    assert "| strict_tool_schema_beta | FAIL |" in out
    assert "Total tokens:" in out
    assert SECRET not in out


def test_one_raising_check_does_not_stop_the_others() -> None:
    spike = load()

    def boom(_r: Any, _c: Any) -> tuple[str, str]:
        raise RuntimeError(f"boom {SECRET}")

    spike.CHECKS[0] = ("models", boom, 1)
    runner = spike.Runner(stub_client(handler), "m", 50, SECRET)
    results = spike.run_checks(runner)
    assert results[0].status == "ERROR"
    assert SECRET not in results[0].evidence
    assert len(results) == len(spike.CHECKS)
    assert any(r.status == "PASS" for r in results[1:])


def test_missing_key_exits_without_calling(monkeypatch: pytest.MonkeyPatch) -> None:
    spike = load()
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(spike, "ROOT", Path("/nonexistent"))
    assert spike.main(["--yes"]) == 2


def test_help_works() -> None:
    spike = load()
    with pytest.raises(SystemExit) as info:
        spike.main(["--help"])
    assert info.value.code == 0
