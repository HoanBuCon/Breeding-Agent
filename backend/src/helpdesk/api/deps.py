"""What every endpoint needs: the process objects, a transaction, who is asking.

Identity comes only from the signed session cookie (a logged-in person) or from the conversation
cookie checked against the stored token hash (an anonymous conversation); never from a body,
a query string or a header the client chooses.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import Lock
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.api.client_address import client_address
from helpdesk.api.config import ApiSettings
from helpdesk.api.external_sessions import ExternalSessions
from helpdesk.api.hub import EventHub
from helpdesk.api.schemas.demo import DemoDocumentOut
from helpdesk.api.security import (
    CONVERSATIONS_COOKIE,
    SESSION_COOKIE,
    ClientCookie,
    ConversationCookie,
    SessionCodec,
)
from helpdesk.chat.service import ChatService
from helpdesk.contract.enums import EmployeeRole
from helpdesk.core.errors import ForbiddenError, NotFoundError
from helpdesk.core.run_context import RunContext
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import STAFF_ROLES
from helpdesk.models.org import Department
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.context import build_portal_context
from helpdesk.services.conversation import conversations
from helpdesk.services.identity import authentication

logger = logging.getLogger(__name__)

PASSWORD_CHANGE_REQUIRED = "password_change_required"  # noqa: S105 - an error code


@dataclass(frozen=True)
class AppCore:
    """Everything one API process shares. Built once, at startup or by a test."""

    rc: RunContext
    chat: ChatService
    api: ApiSettings
    hub: EventHub
    policy: PolicyEngine
    # Set when an external system signs people in; the portal then has no passwords of its own
    external: ExternalSessions | None = None
    # Rebuilds the demo database; only on the server of ``make try``
    reset_demo: Callable[[], None] | None = None
    # Every internal document, for the demo page; None where the files are not at hand
    read_documents: Callable[[], list[DemoDocumentOut]] | None = None
    demo_reset_lock: Lock = field(default_factory=Lock)

    @property
    def secret(self) -> str:
        return self.rc.settings.app_secret_key.get_secret_value()

    @property
    def sessions(self) -> SessionCodec:
        return SessionCodec(self.secret, self.api.session_max_age_seconds)

    @property
    def client_cookie(self) -> ClientCookie:
        return ClientCookie(self.secret)

    @property
    def conversation_cookie(self) -> ConversationCookie:
        return ConversationCookie(self.secret)


def get_core(request: Request) -> AppCore:
    core = getattr(request.app.state, "core", None)
    if core is None:
        raise HTTPException(status_code=503, detail="not_ready")
    return core


Core = Annotated[AppCore, Depends(get_core)]


@contextmanager
def transaction(core: AppCore) -> Iterator[Session]:
    """One request, one transaction: commits when the block ends, rolls back when it raises.

    Services return a refusal instead of raising so that its audit row is committed here.
    """
    with core.rc.session_factory() as session:
        yield session
        session.commit()


def client_ip(core: AppCore, request: Request) -> str:
    return client_address(request, core.api.trusted_proxies)


def request_id(request: Request) -> str:
    """The id ``RequestIdMiddleware`` gave this request."""
    return request.state.request_id


@dataclass(frozen=True)
class CurrentUser:
    employee_id: int
    employee_code: str
    full_name: str
    title: str
    department_code: str
    department_name: str
    role: str
    must_change_password: bool
    password_stamp: int

    @property
    def is_it_staff(self) -> bool:
        return self.role in STAFF_ROLES


def load_user(
    session: Session, employee_id: int, stamp: int, *, external: bool = False
) -> CurrentUser | None:
    """The person behind a session, None when the session must stop working (see
    ``authentication.session_account``)."""
    found = authentication.session_account(session, employee_id, stamp)
    if found is None:
        return None
    employee = found.employee
    department = session.execute(
        select(Department).where(Department.id == employee.department_id)
    ).scalar_one()
    return CurrentUser(
        employee_id=employee.id,
        employee_code=employee.code,
        full_name=employee.full_name,
        title=employee.title,
        department_code=department.code,
        department_name=department.name,
        role=employee.role,
        # Over there the change is forced during the sign-in itself.
        must_change_password=found.account.must_change_password and not external,
        password_stamp=stamp,
    )


def _load_user(core: AppCore, request: Request) -> CurrentUser | None:
    cookie = request.cookies.get(SESSION_COOKIE)
    if core.external is not None:
        # Checked against the external system outside any transaction.
        held = core.external.current(cookie or "")
        if held is None:
            return None
        request.state.session_checked_at = held.checked_at
        employee_id, stamp = held.employee_id, held.password_stamp
    else:
        claims = core.sessions.decode(cookie)
        if claims is None:
            return None
        employee_id, stamp = claims.employee_id, claims.password_stamp
    with core.rc.session_factory() as session:
        return load_user(session, employee_id, stamp, external=core.external is not None)


def optional_user(request: Request, core: Core) -> CurrentUser | None:
    """The logged-in person, or None. A session of a locked, disabled or reset account is None."""
    return _load_user(core, request)


def user_any_password_state(
    user: Annotated[CurrentUser | None, Depends(optional_user)],
) -> CurrentUser:
    if user is None:
        raise HTTPException(status_code=401, detail="not_authenticated")
    return user


def current_user(user: Annotated[CurrentUser, Depends(user_any_password_state)]) -> CurrentUser:
    """A logged-in person who has no password change pending (FR-AUTH-05)."""
    if user.must_change_password:
        raise HTTPException(status_code=403, detail=PASSWORD_CHANGE_REQUIRED)
    return user


def staff_user(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    if not user.is_it_staff:
        raise ForbiddenError("staff_only", "Chỉ nhân viên IT mới dùng được cổng IT.")
    return user


def admin_user(user: Annotated[CurrentUser, Depends(staff_user)]) -> CurrentUser:
    if user.role != EmployeeRole.IT_ADMIN.value:
        raise ForbiddenError("admin_only", "Chỉ quản trị IT mới dùng được chức năng này.")
    return user


MaybeUser = Annotated[CurrentUser | None, Depends(optional_user)]
LoggedIn = Annotated[CurrentUser, Depends(current_user)]
LoggedInAnyPasswordState = Annotated[CurrentUser, Depends(user_any_password_state)]
Staff = Annotated[CurrentUser, Depends(staff_user)]
Admin = Annotated[CurrentUser, Depends(admin_user)]


def anonymous_context(core: AppCore, request: Request) -> ActionContext:
    return ActionContext(
        channel="portal",
        policy_mode=core.rc.settings.policy_mode,
        request_id=request_id(request),
        # A keyed hash, not the address: this lands in audit rows and the login throttle.
        source_key=conversations.network_key(core.secret, client_ip(core, request)),
    )


def portal_context(
    session: Session, core: AppCore, request: Request, user: CurrentUser
) -> ActionContext:
    return build_portal_context(
        session,
        user.employee_id,
        policy_mode=core.rc.settings.policy_mode,
        request_id=request_id(request),
    )


@dataclass(frozen=True)
class OwnedConversation:
    id: int
    public_id: str
    status: str


def owned_conversation(
    public_id: str, request: Request, core: Core, user: MaybeUser
) -> OwnedConversation:
    """The conversation of the URL, if the caller owns it; otherwise it does not exist for them.

    A logged-in conversation belongs to the person it was opened for, whatever the cookies say.
    An anonymous one belongs to whoever holds its access token in this browser's cookie.
    """
    with core.rc.session_factory() as session:
        conversation = conversations.find_by_public_id(session, public_id)
        if conversation is None or not _may_use(core, request, conversation, user):
            raise NotFoundError("conversation_not_found", "Không tìm thấy hội thoại.")
        return OwnedConversation(conversation.id, conversation.public_id, conversation.status)


def _may_use(
    core: AppCore, request: Request, conversation: Conversation, user: CurrentUser | None
) -> bool:
    if conversation.authenticated_employee_id is not None:
        if user is None or user.employee_id != conversation.authenticated_employee_id:
            return False
        if user.must_change_password:
            raise HTTPException(status_code=403, detail=PASSWORD_CHANGE_REQUIRED)
        return True
    tokens = core.conversation_cookie.decode(request.cookies.get(CONVERSATIONS_COOKIE))
    token = tokens.get(conversation.public_id)
    return token is not None and conversations.is_access_token(conversation, token)


Owned = Annotated[OwnedConversation, Depends(owned_conversation)]
