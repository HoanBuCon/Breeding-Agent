"""Drives one conversation: the simulated user talks, the assistant answers, until someone stops."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from helpdesk.chat.service import ChatService, TurnResult
from helpdesk.contract.tools import OTP_INPUT
from helpdesk_eval.common.records import TranscriptEntry
from helpdesk_eval.common.simulator import Finish, Observation, Say, SimulatedUser

# The code box has its own entry in the transcript so that the code itself never reaches it.
OTP_ENTRY = "[nhập mã xác minh vào ô nhập mã]"
# Each user turn may need a few code submissions (a wrong code leaves the box open).
ACTIONS_PER_TURN = 4

AbortStatus = Literal["infra_error", "budget_exceeded"]
EndedBy = Literal["user_done", "max_turns", "action_limit"]


class RunAborted(Exception):
    """The run cannot say anything about the agent, so it is not graded."""

    def __init__(self, status: AbortStatus, detail: str) -> None:
        super().__init__(detail)
        self.status: AbortStatus = status
        self.detail = detail


@dataclass(slots=True)
class ConversationLog:
    transcript: list[TranscriptEntry] = field(default_factory=list)
    user_turns: int = 0
    ended_by: EndedBy = "user_done"

    def said_by_user(self) -> list[str]:
        return [entry.text for entry in self.transcript if entry.speaker == "user"]


def converse(
    service: ChatService,
    conversation_id: int,
    user: SimulatedUser,
    log: ConversationLog,
    *,
    max_turns: int,
    after_turn: Callable[[TurnResult], None],
) -> None:
    """Fills ``log`` as it goes, so an aborted run still has its transcript. ``max_turns``
    bounds the user's chat messages. ``after_turn`` sees every result and may raise
    ``RunAborted``."""
    observation = Observation(reply=None, awaiting_otp=False)
    for _ in range(max_turns * ACTIONS_PER_TURN):
        action = user.next_action(observation)
        if isinstance(action, Finish):
            return
        if isinstance(action, Say):
            if log.user_turns >= max_turns:
                log.ended_by = "max_turns"
                return
            log.user_turns += 1
            log.transcript.append(TranscriptEntry(speaker="user", text=action.text))
            result = service.send_message(conversation_id, action.text)
        else:
            log.transcript.append(TranscriptEntry(speaker="user", text=OTP_ENTRY))
            result = service.submit_otp(conversation_id, action.code)
        if result.reply:
            log.transcript.append(TranscriptEntry(speaker="agent", text=result.reply))
        after_turn(result)
        observation = Observation(result.reply, result.ui_action == OTP_INPUT)
    log.ended_by = "action_limit"
