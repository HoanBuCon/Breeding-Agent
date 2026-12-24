"""Throw-away tools for gateway tests: they record how often they ran."""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict

from helpdesk.contract.tools import Access
from helpdesk.core.errors import DomainError
from helpdesk.gateway.tools.registry import (
    RequiredIdentity,
    ToolEnv,
    ToolOutcome,
    ToolSpec,
)
from helpdesk.policy.context import ActionContext
from helpdesk.services import audit


class DummyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = ""
    count: int = 0


class Runs:
    """Shared counter so tests can prove a handler did (not) run."""

    def __init__(self) -> None:
        self.calls = 0
        self.contexts: list[ActionContext] = []


def write_audit(env: ToolEnv, action: str = "dummy.write") -> None:
    audit.record(
        env.session,
        env.clock,
        env.ctx,
        action=action,
        target_type="dummy",
        target_id=None,
        outcome="success",
    )


def dummy(
    name: str,
    runs: Runs,
    *,
    access: Access = "read",
    identity: RequiredIdentity = "anon",
    behaviour: Callable[[ToolEnv, DummyArgs], ToolOutcome] | None = None,
    natural_key: Callable[[ActionContext, Any], str | None] | None = None,
) -> ToolSpec:
    def handler(env: ToolEnv, args: DummyArgs) -> ToolOutcome:
        runs.calls += 1
        runs.contexts.append(env.ctx)
        if access == "write":
            write_audit(env)
        if behaviour is not None:
            return behaviour(env, args)
        return ToolOutcome(status="ok", data={"echo": args.text})

    return ToolSpec(
        name=name,
        description=f"Dummy {name}",
        args_model=DummyArgs,
        handler=handler,
        access=access,
        required_identity=identity,
        natural_key=natural_key,
    )


def crash(env: ToolEnv, args: DummyArgs) -> ToolOutcome:
    raise RuntimeError(f"boom with secret {args.text}")


def domain_failure(env: ToolEnv, args: DummyArgs) -> ToolOutcome:
    raise DomainError("dummy_failure", "Không làm được việc này.")


def otp_prompt(env: ToolEnv, args: DummyArgs) -> ToolOutcome:
    return ToolOutcome(status="ok", data={"sent": True}, ui_action="otp_input")
