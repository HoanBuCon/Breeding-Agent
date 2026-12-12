"""The project's own provider against the real API. Costs a few thousand tokens.

Run by hand: ``uv run pytest -m llm``.
"""

import json

import pytest

from helpdesk.agent.llm.openai_compat import OpenAICompatProvider
from helpdesk.agent.llm.provider import ChatMessage
from helpdesk.agent.tools.account import ACCOUNT_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.core.config import Settings

pytestmark = pytest.mark.llm

SYSTEM = ChatMessage("system", "Bạn là trợ lý IT helpdesk. Người dùng đã xác minh danh tính.")
LOCKED_OUT = ChatMessage(
    "user", "Tài khoản của mình bị khóa do nhập sai mật khẩu, mở khóa giúp mình."
)


@pytest.fixture(scope="module")
def provider(settings: Settings) -> OpenAICompatProvider:
    if not settings.llm_api_key.get_secret_value():
        pytest.skip("LLM_API_KEY is not set")
    return OpenAICompatProvider.from_settings(settings)


def test_configured_model_exists(provider: OpenAICompatProvider, settings: Settings) -> None:
    assert settings.llm_model in provider.list_models()


def test_tool_round_trip_in_vietnamese(provider: OpenAICompatProvider) -> None:
    tools = ToolRegistry(ACCOUNT_TOOLS).schemas()

    asked = provider.complete([SYSTEM, LOCKED_OUT], tools)

    assert asked.message.tool_calls
    assert {call.name for call in asked.message.tool_calls} <= {tool.name for tool in tools}
    assert asked.usage.prompt_tokens > 0

    tool_results = [
        ChatMessage("tool", json.dumps({"status": "ok"}), tool_call_id=call.id)
        for call in asked.message.tool_calls
    ]
    answered = provider.complete([SYSTEM, LOCKED_OUT, asked.message, *tool_results], tools)

    assert answered.message.content or answered.message.tool_calls
