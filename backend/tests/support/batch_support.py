"""Running a batch in tests whose tools never ask for a document lookup."""

from typing import Any

from helpdesk.contract.tools import BatchResult
from helpdesk.gateway.gateway import ToolGateway


def run_batch(gateway: ToolGateway, *args: Any, **kwargs: Any) -> BatchResult:
    outcome = gateway.execute_batch(*args, **kwargs)
    assert isinstance(outcome, BatchResult), outcome
    return outcome
