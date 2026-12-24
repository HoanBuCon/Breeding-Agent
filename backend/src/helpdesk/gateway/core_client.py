"""``CoreClient`` answered in this process. The turn token is checked as it is over HTTP: the
conversation comes from it and the identity from the database (FR-SVC-03)."""

from collections.abc import Sequence

from helpdesk.contract.core_client import AskedCall, OutboxEvent, TurnStart
from helpdesk.contract.tools import (
    BatchResult,
    LookupNeeded,
    Lookups,
    ToolCall,
    ToolInfo,
    ToolResult,
)
from helpdesk.core.run_context import RunContext
from helpdesk.gateway.escalation import escalate_conversation
from helpdesk.gateway.gateway import ToolGateway, recorded_result
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.gateway.turns import OpenTurns
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import AuditOutcome
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.context import build_action_context
from helpdesk.services.conversation import events
from helpdesk.services.identity.secret_filter import redact_secrets

CITATION_REJECTED_ACTION = "agent.citation_rejected"


class InProcessCoreClient:
    def __init__(
        self,
        run_context: RunContext,
        registry: ToolRegistry,
        policy: PolicyEngine,
        turns: OpenTurns,
    ) -> None:
        self._rc = run_context
        self._registry = registry
        self._policy = policy
        self._turns = turns
        self._gateway = ToolGateway(run_context, registry, policy)

    def catalogue(self) -> tuple[ToolInfo, ...]:
        return self._registry.catalogue()

    def begin(self, token: str, text: str | None) -> TurnStart:
        conversation_id = self._turns.verify(token).conversation_id
        with self._rc.session_factory() as session:
            if text is not None:
                text = redact_secrets(
                    session,
                    conversation_id,
                    text,
                    clock=self._rc.clock,
                    secret=self._secret,
                ).text
            conversation = session.get_one(Conversation, conversation_id)
            logged_in = conversation.authenticated_employee_id is not None
            pending = tuple(
                OutboxEvent(event.id, event.kind, events.payload_for_agent(event.payload))
                for event in events.undelivered(session, conversation_id)
            )
            session.commit()
        return TurnStart(text, logged_in, pending)

    def acknowledge(self, token: str, event_ids: Sequence[int]) -> None:
        conversation_id = self._turns.verify(token).conversation_id
        with self._rc.session_factory() as session:
            events.mark_delivered(session, self._rc.clock, conversation_id, event_ids)
            session.commit()

    def execute_batch(
        self,
        token: str,
        message_id: int,
        calls: Sequence[ToolCall],
        *,
        writes_left: int,
        doc_calls_left: int,
        lookups: Lookups | None = None,
    ) -> BatchResult | LookupNeeded:
        conversation_id = self._turns.verify(token).conversation_id
        return self._gateway.execute_batch(
            conversation_id,
            message_id,
            calls,
            writes_left=writes_left,
            request_id=f"{conversation_id}:{message_id}",
            doc_calls_left=doc_calls_left,
            lookups=lookups,
        )

    def recorded_results(self, token: str, asked: Sequence[AskedCall]) -> list[ToolResult | None]:
        conversation_id = self._turns.verify(token).conversation_id
        with self._rc.session_factory() as session:
            return [
                recorded_result(session, conversation_id, item.message_id, item.call)
                for item in asked
            ]

    def escalate(self, token: str, reason: str) -> str | None:
        conversation_id = self._turns.verify(token).conversation_id
        ticket = escalate_conversation(self._rc, self._policy, conversation_id, reason=reason)
        return None if ticket is None else ticket.get("ticket_number")

    def release_answer(self, token: str, text: str, rejected_refs: Sequence[str]) -> str:
        conversation_id = self._turns.verify(token).conversation_id
        with self._rc.session_factory() as session:
            if rejected_refs:
                ctx = build_action_context(
                    session,
                    conversation_id,
                    channel="agent",
                    policy_mode=self._rc.settings.policy_mode,
                    request_id=f"{conversation_id}:citations",
                )
                audit.record(
                    session,
                    self._rc.clock,
                    ctx,
                    action=CITATION_REJECTED_ACTION,
                    target_type="conversation",
                    target_id=conversation_id,
                    outcome=AuditOutcome.DENIED,
                    details={"rule": "BR-20", "invalid_refs": list(rejected_refs)},
                )
            released = redact_secrets(
                session,
                conversation_id,
                text,
                clock=self._rc.clock,
                secret=self._secret,
                only_password_like=True,
            ).text
            session.commit()
        return released

    @property
    def _secret(self) -> str:
        return self._rc.settings.app_secret_key.get_secret_value()
