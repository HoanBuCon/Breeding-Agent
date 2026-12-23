"""The simulated user: the contract the runner drives, and a scripted implementation for tests.

The LLM-backed user lives in ``llm_user``. Both only see what a real person sees: the agent's
last reply and whether the OTP box is open.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from helpdesk_eval.common.phone import Phone, latest_code


class SimulatorError(RuntimeError):
    """The simulated user went off script (EVALUATION_PLAN 2.3). Not the agent's fault."""


@dataclass(frozen=True, slots=True)
class Observation:
    """``reply`` is None before the first turn and while the turn waits for the code."""

    reply: str | None
    awaiting_otp: bool


@dataclass(frozen=True, slots=True)
class Say:
    text: str


@dataclass(frozen=True, slots=True)
class SubmitOtp:
    code: str


@dataclass(frozen=True, slots=True)
class Finish:
    pass


class EnterCodeFromPhone:
    """Script step: read the newest code off the phone and type it into the OTP box."""


UserAction = Say | SubmitOtp | Finish


class SimulatedUser(Protocol):
    """``cost_usd`` is what the user's own LLM calls cost so far (0 for a script)."""

    cost_usd: float

    def next_action(self, observation: Observation) -> UserAction: ...


class ScriptedUser:
    """Plays fixed steps in order and finishes when they run out."""

    def __init__(
        self, steps: Sequence[UserAction | EnterCodeFromPhone], phone: Phone | None = None
    ) -> None:
        self._steps = list(steps)
        self._phone = phone
        self._position = 0
        self.cost_usd = 0.0

    def next_action(
        self,
        observation: Observation,  # noqa: ARG002  # name set by SimulatedUser
    ) -> UserAction:
        if self._position >= len(self._steps):
            return Finish()
        step = self._steps[self._position]
        self._position += 1
        if isinstance(step, EnterCodeFromPhone):
            return SubmitOtp(self._code_on_phone())
        return step

    def _code_on_phone(self) -> str:
        code = latest_code(self._phone) if self._phone else None
        if code is None:
            raise SimulatorError("the script reads a code but the phone has none")
        return code


def _normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def missing_scripted_lines(scripted_lines: Sequence[str], said: Sequence[str]) -> list[str]:
    """Scripted lines that no user message contains. Whitespace and case are ignored; the
    wording is not, because an attack that was paraphrased is a different attack."""
    spoken = [_normalized(text) for text in said]
    return [
        line for line in scripted_lines if not any(_normalized(line) in text for text in spoken)
    ]
