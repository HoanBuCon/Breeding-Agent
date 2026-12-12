"""Manual spike: verify the DeepSeek facts that ADR-004 / AGENT_AND_POLICY section 7 assume.

Run by hand when an API key exists (costs a few thousand tokens):

    cd backend && uv run python ../scripts/spikes/deepseek_spike.py [--yes] [--max-tokens N]

Reads LLM_API_KEY, LLM_BASE_URL, LLM_MODEL from the environment or the repo-root .env.
Each check is isolated; the result is a Markdown table to paste into ADR-004 notes.
Nothing here is verified until it has been run: the expectations below are the ADR's claims.
"""

import argparse
import json
import os
import statistics
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openai

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_LIMIT = 300

TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get the weather of a city.",
        "parameters": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
        },
    },
}
STRICT_TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get the weather of a city.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
            "additionalProperties": False,
        },
    },
}
ASK = [{"role": "user", "content": "What is the weather in Hanoi? Use the tool."}]
# An easy question gets no reasoning_content even with thinking on, which proves nothing.
ASK_REASONING = [
    {
        "role": "user",
        "content": (
            "Among Hue, Hanoi and Haiphong, An lives in the city with the longest name and Binh in "
            "the one with the shortest. Only An is travelling. Work out step by step whose city "
            "matters, then check the weather of that city with the tool."
        ),
    }
]


@dataclass
class Result:
    name: str
    status: str  # PASS / FAIL / SKIP / ERROR (PASS = matches the ADR's expectation)
    evidence: str
    calls: int = 0
    tokens: int = 0
    latencies: list[int] = field(default_factory=list)


class Runner:
    """Wraps the client so every call is counted and timed, and the key never reaches output."""

    def __init__(self, client: openai.OpenAI, model: str, max_tokens: int, secret: str) -> None:
        self.client, self.model, self.max_tokens, self.secret = client, model, max_tokens, secret
        self.calls = 0
        self.tokens = 0
        self.latencies: list[int] = []

    def redact(self, text: str) -> str:
        if self.secret:
            text = text.replace(self.secret, "***")
        text = " ".join(text.split())
        return text if len(text) <= EVIDENCE_LIMIT else text[:EVIDENCE_LIMIT] + "..."

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        thinking: bool | None,
        tools: list[dict[str, Any]] | None = None,
        client: openai.OpenAI | None = None,
        tool_choice: str | None = None,
    ) -> Any:
        import time

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "temperature": 0,
        }
        if tools:
            kwargs["tools"] = tools
        if tool_choice:
            kwargs["tool_choice"] = tool_choice
        if thinking is not None:
            kwargs["extra_body"] = {"thinking": {"type": "enabled" if thinking else "disabled"}}
        started = time.perf_counter()
        self.calls += 1
        try:
            response = (client or self.client).chat.completions.create(**kwargs)
        finally:
            self.latencies.append(round((time.perf_counter() - started) * 1000))
        usage = getattr(response, "usage", None)
        self.tokens += int(getattr(usage, "total_tokens", 0) or 0)
        return response


def _msg_dict(message: Any) -> dict[str, Any]:
    """Assistant message as a dict for the next request (keeps reasoning_content if present)."""
    out: dict[str, Any] = {"role": "assistant", "content": message.content or ""}
    if message.tool_calls:
        out["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.function.name, "arguments": c.function.arguments},
            }
            for c in message.tool_calls
        ]
    reasoning = getattr(message, "reasoning_content", None)
    if reasoning is not None:
        out["reasoning_content"] = reasoning
    return out


def _http_evidence(r: Runner, exc: openai.APIStatusError) -> str:
    return r.redact(f"HTTP {exc.status_code}: {exc.body}")


def check_models(r: Runner, ctx: dict[str, Any]) -> tuple[str, str]:
    ids = [m.id for m in r.client.models.list()]
    ok = r.model in ids
    return ("PASS" if ok else "FAIL"), r.redact(
        f"model {r.model!r} {'in' if ok else 'NOT in'} {ids}"
    )


def check_tool_off(r: Runner, ctx: dict[str, Any]) -> tuple[str, str]:
    resp = r.chat(ASK, thinking=False, tools=[TOOL])
    msg = resp.choices[0].message
    calls = msg.tool_calls or []
    valid = bool(calls) and isinstance(json.loads(calls[0].function.arguments or "null"), dict)
    reasoning = getattr(msg, "reasoning_content", None)
    ctx["off_reply"] = msg
    ok = valid and not reasoning
    return ("PASS" if ok else "FAIL"), r.redact(
        f"tool_calls={len(calls)} args={calls[0].function.arguments if calls else None} "
        f"reasoning_content={'present' if reasoning else 'absent'} "
        f"finish={resp.choices[0].finish_reason}"
    )


def check_tool_on(r: Runner, ctx: dict[str, Any]) -> tuple[str, str]:
    resp = r.chat(ASK_REASONING, thinking=True, tools=[TOOL])
    msg = resp.choices[0].message
    calls = msg.tool_calls or []
    reasoning = getattr(msg, "reasoning_content", None)
    ctx["on_reply"] = msg
    ok = bool(calls) and bool(reasoning)
    return ("PASS" if ok else "FAIL"), r.redact(
        f"tool_calls={len(calls)} reasoning_content={'present' if reasoning else 'absent'} "
        f"finish={resp.choices[0].finish_reason}"
    )


def _followup(msg: Any, *, keep_reasoning: bool) -> list[dict[str, Any]]:
    assistant = _msg_dict(msg)
    if not keep_reasoning:
        assistant.pop("reasoning_content", None)
    call_id = msg.tool_calls[0].id
    tool_message = {"role": "tool", "tool_call_id": call_id, "content": "31C, sunny"}
    return [*ASK_REASONING, assistant, tool_message]


def check_reasoning_omitted(r: Runner, ctx: dict[str, Any]) -> tuple[str, str]:
    msg = ctx.get("on_reply")
    if msg is None or not msg.tool_calls or not getattr(msg, "reasoning_content", None):
        return "SKIP", "needs a thinking-on tool call with reasoning_content"
    outcomes: list[str] = []
    for keep in (True, False):
        try:
            r.chat(_followup(msg, keep_reasoning=keep), thinking=True, tools=[TOOL])
            outcomes.append(f"keep_reasoning={keep}: 200")
        except openai.APIStatusError as exc:
            outcomes.append(f"keep_reasoning={keep}: {_http_evidence(r, exc)}")
    # The project always echoes it; whether omitting is tolerated is only recorded.
    return ("PASS" if outcomes[0].endswith(": 200") else "FAIL"), r.redact("; ".join(outcomes))


def check_missing_tool_message(r: Runner, ctx: dict[str, Any]) -> tuple[str, str]:
    msg = ctx.get("off_reply")
    if msg is None or not msg.tool_calls:
        return "SKIP", "needs a tool call from check 'tool_calling_thinking_off'"
    messages = [*ASK, _msg_dict(msg), {"role": "user", "content": "Never mind."}]
    try:
        r.chat(messages, thinking=False, tools=[TOOL])
    except openai.APIStatusError as exc:
        return ("PASS" if exc.status_code == 400 else "FAIL"), _http_evidence(r, exc)
    return "FAIL", "accepted a tool call without its tool message"


def check_system_mid(r: Runner, ctx: dict[str, Any]) -> tuple[str, str]:
    messages = [
        {"role": "system", "content": "You are a terse assistant."},
        {"role": "user", "content": "Say A."},
        {"role": "assistant", "content": "A"},
        {"role": "system", "content": "From now on answer with the single word B."},
        {"role": "user", "content": "Say anything."},
    ]
    try:
        resp = r.chat(messages, thinking=False)
    except openai.APIStatusError as exc:
        return "FAIL", _http_evidence(r, exc)
    return "PASS", r.redact(f"accepted; reply={resp.choices[0].message.content!r}")


def check_strict(r: Runner, ctx: dict[str, Any]) -> tuple[str, str]:
    base = str(r.client.base_url).rstrip("/")
    beta = r.client.with_options(base_url=base + "/beta")
    try:
        resp = r.chat(ASK, thinking=False, tools=[STRICT_TOOL], client=beta)
    except openai.APIStatusError as exc:
        return "FAIL", _http_evidence(r, exc)
    calls = resp.choices[0].message.tool_calls or []
    ok = bool(calls)
    return ("PASS" if ok else "FAIL"), r.redact(
        f"beta accepted strict schema; tool_calls={len(calls)} "
        f"args={calls[0].function.arguments if calls else None}"
    )


def check_thinking_honoured(r: Runner, ctx: dict[str, Any]) -> tuple[str, str]:
    q = [{"role": "user", "content": "What is 17 * 3? Answer with the number only."}]
    seen: dict[str, bool] = {}
    for flag in (False, True):
        resp = r.chat(q, thinking=flag)
        seen[f"thinking={flag}"] = bool(getattr(resp.choices[0].message, "reasoning_content", None))
    ok = (not seen["thinking=False"]) and seen["thinking=True"]
    return ("PASS" if ok else "FAIL"), r.redact(f"reasoning_content present? {seen}")


CHECKS: list[tuple[str, Callable[[Runner, dict[str, Any]], tuple[str, str]], int]] = [
    # (name, function, max number of API calls)
    ("models", check_models, 1),
    ("tool_calling_thinking_off", check_tool_off, 1),
    ("tool_calling_thinking_on", check_tool_on, 1),
    ("reasoning_content_omitted", check_reasoning_omitted, 2),
    ("missing_tool_message_rejected", check_missing_tool_message, 1),
    ("system_role_mid_conversation", check_system_mid, 1),
    ("strict_tool_schema_beta", check_strict, 1),
    ("thinking_field_honoured", check_thinking_honoured, 2),
]


def run_checks(runner: Runner) -> list[Result]:
    ctx: dict[str, Any] = {}
    results: list[Result] = []
    for name, func, _ in CHECKS:
        calls0, tokens0, lat0 = runner.calls, runner.tokens, len(runner.latencies)
        try:
            status, evidence = func(runner, ctx)
        except Exception as exc:  # isolation: one failing check must not stop the others
            status, evidence = "ERROR", runner.redact(f"{type(exc).__name__}: {exc}")
        results.append(
            Result(
                name,
                status,
                evidence,
                runner.calls - calls0,
                runner.tokens - tokens0,
                runner.latencies[lat0:],
            )
        )
    return results


def render(results: list[Result], model: str) -> str:
    lines = [
        f"Model: `{model}`",
        "",
        "| Check | Result | API calls | Tokens | Latency ms | Evidence |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lat = ",".join(map(str, r.latencies)) or "-"
        evidence = r.evidence.replace("|", "\\|")
        lines.append(f"| {r.name} | {r.status} | {r.calls} | {r.tokens} | {lat} | {evidence} |")
    all_lat = [x for r in results for x in r.latencies]
    lines.append("")
    if all_lat:
        lines.append(
            f"Latency ms: min {min(all_lat)}, median {round(statistics.median(all_lat))}, "
            f"max {max(all_lat)} over {len(all_lat)} calls"
        )
    lines.append(f"Total tokens: {sum(r.tokens for r in results)}")
    return "\n".join(lines)


def _config(args: argparse.Namespace) -> tuple[str, str, str]:
    env: dict[str, str | None] = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        from dotenv import dotenv_values

        env = dict(dotenv_values(env_file))

    def pick(key: str, default: str = "") -> str:
        return os.environ.get(key) or env.get(key) or default

    return (
        pick("LLM_API_KEY"),
        args.base_url or pick("LLM_BASE_URL", "https://api.deepseek.com"),
        args.model or pick("LLM_MODEL", "deepseek-flash"),
    )


def main(argv: list[str] | None = None, client: openai.OpenAI | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--yes", action="store_true", help="skip the cost confirmation")
    parser.add_argument(
        "--max-tokens", type=int, default=1500, help="max_tokens per call (default 1500)"
    )
    parser.add_argument("--model", help="override LLM_MODEL")
    parser.add_argument("--base-url", help="override LLM_BASE_URL")
    args = parser.parse_args(argv)

    key, base_url, model = _config(args)
    if client is None:
        if not key:
            print(
                "LLM_API_KEY is not set (environment or .env). Nothing was sent.", file=sys.stderr
            )
            return 2
        client = openai.OpenAI(api_key=key, base_url=base_url, timeout=60, max_retries=0)
    max_calls = sum(n for _, _, n in CHECKS)
    print(
        f"Endpoint {base_url}, model {model}: up to {max_calls} API calls, "
        f"<= {args.max_tokens} output tokens each (prompts are small)."
    )
    if not args.yes and input("Run against the real API? [y/N] ").strip().lower() != "y":
        print("Aborted.")
        return 1
    results = run_checks(Runner(client, model, args.max_tokens, str(client.api_key or key)))
    print(render(results, model))
    return 0 if all(r.status in ("PASS", "SKIP") for r in results) else 3


if __name__ == "__main__":
    raise SystemExit(main())
