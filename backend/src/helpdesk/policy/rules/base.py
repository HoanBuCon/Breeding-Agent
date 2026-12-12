"""What a rule looks like."""

from dataclasses import dataclass
from typing import Literal, Protocol

from helpdesk.core.clock import Clock
from helpdesk.policy.context import Action, ActionContext, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.state import StateView

RuleKind = Literal["guard", "routing", "invariant"]


@dataclass(frozen=True, slots=True)
class RuleInput:
    action: Action
    ctx: ActionContext
    state: StateView
    clock: Clock


class Rule(Protocol):
    @property
    def id(self) -> str: ...  # "BR-01"

    @property
    def kind(self) -> RuleKind: ...

    @property
    def channels(self) -> frozenset[Channel]: ...

    def applies_to(self, action: Action) -> bool: ...

    def evaluate(self, inp: RuleInput) -> Decision | None:
        """None means "no opinion". Must not write anything or read the wall clock."""
        ...
