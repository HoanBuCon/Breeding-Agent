"""The result of a tool call that was not run: both services answer such a call the same way."""

from helpdesk.contract.tools import ToolCall, ToolResult
from helpdesk.core.tool_content import result_content, safe_tool_name


def skipped_result(call: ToolCall, reason: str) -> ToolResult:
    return ToolResult(
        call.id, safe_tool_name(call.name), result_content("skipped", {"reason": reason})
    )
