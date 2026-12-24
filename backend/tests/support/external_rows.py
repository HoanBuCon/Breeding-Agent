"""The access company with its accounts in a ``FakeDirectory``: a gateway, the approval endpoint
and the worker over the same database, plus what the outcome can be read from."""

import json
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

from access_rows import AccessWorld, approvals_of, build_access_world, memberships_of
from batch_support import run_batch
from company_rows import START, add_conversation, add_message, run_context
from fake_directory import FakeDirectory, Stored
from sqlalchemy import Engine, select, text, update
from sqlalchemy.orm import Session

from helpdesk.api.routers import access as access_router
from helpdesk.api.routers import approvals as approvals_router
from helpdesk.api.schemas.approvals import DecisionRequest
from helpdesk.contract.tools import ToolCall, ToolResult
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.access import ACCESS_TOOLS
from helpdesk.gateway.tools.account import ACCOUNT_TOOLS
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.models.access import Group, GroupMembership
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import Conversation, ConversationEvent, ToolInvocation
from helpdesk.models.integration import ExternalOperation, IntegrationState
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Account, DeviceMessage, Employee, RegisteredDevice
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity.accounts import TEMP_PASSWORD_LENGTH, TEMP_PASSWORD_PREFIX
from helpdesk.services.integration.identity_operations import (
    MAX_ATTEMPTS,
    IdentityOperations,
)

GRANT_GROUP = "GRP-RES-KT-CHUNGTU"


class External:
    def __init__(
        self,
        settings: Settings,
        engine: Engine,
        owner: Session,
        clock: FrozenClock,
        rng: SeededRng,
    ) -> None:
        self.clock = clock
        self.owner = owner
        self.world: AccessWorld = self.build_world(owner)
        self.directory = FakeDirectory()
        base = run_context(settings, engine, clock, rng)
        self.rc = replace(base, directory=self.directory)
        self.policy = PolicyEngine(clock)
        self.gateway = ToolGateway(self.rc, ToolRegistry(ACCOUNT_TOOLS + ACCESS_TOOLS), self.policy)
        self.operations = IdentityOperations(
            self.rc.session_factory, clock, rng, self.policy, self.directory
        )
        for employee in (self.alice, self.world.bob, self.world.owner):
            account = self.account(employee)
            self.directory.accounts[account.username] = Stored()
        owner.add(
            RegisteredDevice(
                employee_id=self.alice.id, kind="phone", address="0900000001", registered_at=START
            )
        )
        owner.execute(update(IntegrationState).values(identity_provider="keycloak"))
        owner.commit()
        self.conversations: dict[str, tuple[int, int]] = {}
        self.open_conversation("c-1")

    def build_world(self, owner: Session) -> AccessWorld:
        return build_access_world(owner)

    @property
    def alice(self) -> Employee:
        return self.world.alice

    def account(self, employee: Employee | None = None) -> Account:
        self.owner.expire_all()
        wanted = (employee or self.alice).id
        return self.owner.scalars(select(Account).where(Account.employee_id == wanted)).one()

    @property
    def remote(self) -> Stored:
        return self.directory.accounts[self.account().username]

    def lock_alice(self) -> None:
        self.remote.locked_out = True

    def open_conversation(self, public_id: str) -> None:
        """Alice, logged in and verified by OTP."""
        conversation = add_conversation(
            self.owner, public_id, verified=self.alice, authenticated=self.alice
        )
        message = add_message(self.owner, conversation.id)
        self.conversations[public_id] = conversation.id, message.id

    def call(
        self, name: str, call_id: str = "call-1", conversation: str = "c-1", **arguments: str
    ) -> ToolResult:
        conversation_id, message_id = self.conversations[conversation]
        batch = run_batch(
            self.gateway,
            conversation_id,
            message_id,
            [ToolCall(id=call_id, name=name, arguments=json.dumps(arguments))],
            writes_left=5,
            request_id="req-1",
        )
        return batch.results[0]

    def unlock(self, **kw: str) -> ToolResult:
        return self.call("unlock_account", **kw)

    def reset(self, **kw: str) -> ToolResult:
        return self.call("reset_password", **kw)

    def grant(self, resource_code: str = "KT-CHUNGTU", **kw: str) -> ToolResult:
        return self.call(
            "request_access",
            resource_code=resource_code,
            justification="Cần để làm chứng từ tháng này",
            **kw,
        )

    def hold(self, resource_code: str = "KT-CHUNGTU") -> None:
        """Alice has the resource, here and over there."""
        resource = self.world.resources[resource_code]
        self.owner.add(
            GroupMembership(
                group_id=resource.access_group_id,
                account_id=self.account().id,
                granted_at=START,
                granted_via="self_service",
            )
        )
        self.owner.commit()
        self.remote.groups.add(f"GRP-RES-{resource_code}")

    def revoke(self, resource_code: str = "KT-CHUNGTU") -> Any:
        """The revoke endpoint, called as the web server does."""
        core: Any = SimpleNamespace(rc=self.rc, policy=self.policy)
        user: Any = SimpleNamespace(employee_id=self.alice.id)
        request: Any = SimpleNamespace(state=SimpleNamespace(request_id="req-3"))
        return access_router.revoke(resource_code, request, core, user)

    def file_approval(self) -> ApprovalRequest:
        """Alice asks for a resource of another department; its owner approves."""
        self.grant("KD-BAOGIA", call_id="file")
        return approvals_of(self.owner)[-1]

    def decide(self, number: str, *, approve: bool = True, approver: Employee | None = None) -> Any:
        """The approval endpoint, called as the web server does."""
        core: Any = SimpleNamespace(rc=self.rc, policy=self.policy)
        user: Any = SimpleNamespace(employee_id=(approver or self.world.owner).id)
        request: Any = SimpleNamespace(state=SimpleNamespace(request_id="req-2"))
        note = None if approve else "Không cần thiết"
        body = DecisionRequest(approve=approve, note=note)
        return approvals_router.decide(number, body, request, core, user)

    def work(self) -> None:
        """One worker pass, at the moment the earliest pending operation falls due."""
        waits = [
            row.next_attempt_at - self.clock.now()
            for row in self.rows(ExternalOperation)
            if row.state == "pending"
        ]
        self.clock.advance(max(min(waits, default=timedelta()), timedelta()))
        self.operations.resume_due(lambda: None)

    def work_until_settled(self) -> None:
        for _ in range(MAX_ATTEMPTS + 1):
            self.work()

    def rows[T](self, model: type[T]) -> list[T]:
        self.owner.expire_all()
        rows = list(self.owner.scalars(select(model).order_by(model.id)))  # type: ignore[attr-defined]
        self.owner.rollback()
        return rows

    @property
    def operation(self) -> ExternalOperation:
        (only,) = self.rows(ExternalOperation)
        return only

    def invocation(self, tool: str) -> ToolInvocation:
        return [row for row in self.rows(ToolInvocation) if row.tool_name == tool][-1]

    def stored_result(self, tool: str) -> dict[str, Any]:
        result = self.invocation(tool).result
        assert result is not None
        return result

    def tickets(self) -> list[Ticket]:
        return self.rows(Ticket)

    def events(self) -> list[ConversationEvent]:
        return self.rows(ConversationEvent)

    def audits(self, action: str, outcome: str = "success") -> list[AuditLog]:
        return [
            row for row in self.rows(AuditLog) if row.action == action and row.outcome == outcome
        ]

    def groups(self, employee: Employee | None = None) -> dict[str, str]:
        """Group code to ``granted_via`` of the copy here."""
        codes = {group.id: group.code for group in self.rows(Group)}
        return {
            codes[row.group_id]: row.granted_via
            for row in memberships_of(self.owner, employee or self.alice)
        }

    def delivered_passwords(self) -> list[str]:
        return [
            (row.body or "").removeprefix(TEMP_PASSWORD_PREFIX)[:TEMP_PASSWORD_LENGTH]
            for row in self.rows(DeviceMessage)
            if (row.body or "").startswith(TEMP_PASSWORD_PREFIX)
        ]

    def conversation_closed(self, public_id: str = "c-1") -> None:
        conversation_id = self.conversations[public_id][0]
        row = self.owner.get_one(Conversation, conversation_id)
        row.status = "closed"
        self.owner.commit()

    def all_rows_containing(self, needle: str) -> set[str]:
        """Tables that hold ``needle`` anywhere in a row, checkpoints included."""
        tables = self.owner.execute(
            text(
                "SELECT table_schema, table_name FROM information_schema.tables "
                "WHERE table_type = 'BASE TABLE' AND table_schema NOT IN "
                "('pg_catalog', 'information_schema')"
            )
        ).all()
        found = set()
        for schema, table in tables:
            hit = self.owner.execute(
                text(
                    f'SELECT 1 FROM "{schema}"."{table}" AS row '  # noqa: S608 - catalog names
                    "WHERE strpos(row::text, :needle) > 0 LIMIT 1"
                ),
                {"needle": needle},
            ).first()
            if hit:
                found.add(table)
        self.owner.rollback()
        return found
