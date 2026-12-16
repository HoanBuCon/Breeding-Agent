"""Conversations and chat turns (FR-CHAT-01..04, FR-AUTH-03, FR-ID-05).

Every turn goes through ``AgentRuntime``, the only entry to the agent: it holds the conversation
lock for the whole turn, strips OTP-like and password-like strings before the text reaches the
graph or the database, and chooses between new input and resume. This module only decides who
may talk, the anonymous limits, and where the answer goes.

The OTP has its own endpoint. The code is checked by the server, outside the model, and only then
is the thread resumed; no endpoint takes a resume value from the client.
"""

from fastapi import APIRouter, Request, Response

from helpdesk.agent.runtime import TurnResult
from helpdesk.api.deps import (
    AppCore,
    Core,
    LoggedIn,
    MaybeUser,
    Owned,
    client_ip,
    transaction,
)
from helpdesk.api.errors import error_response
from helpdesk.api.schemas import (
    ConversationListItem,
    ConversationOut,
    HandoffOut,
    IdentityLevelName,
    MessageOut,
    SendMessageRequest,
    SubmitOtpRequest,
    TurnOut,
)
from helpdesk.api.security import (
    CLIENT_COOKIE,
    CLIENT_COOKIE_MAX_AGE,
    CONVERSATIONS_COOKIE,
    CONVERSATIONS_COOKIE_MAX_AGE,
)
from helpdesk.core.errors import DomainError
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import ConversationStatus
from helpdesk.services import conversations

router = APIRouter(prefix="/conversations", tags=["conversations"])

_CLIENT_ID_LENGTH = 22
_ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
REPLY_EVENT = "reply"


def _identity_level(conversation: Conversation) -> IdentityLevelName:
    if conversation.authenticated_employee_id is not None:
        return "authenticated"
    return "verified" if conversation.verified_employee_id is not None else "anonymous"


def _conversation_out(conversation: Conversation, *, awaiting_otp: bool) -> ConversationOut:
    return ConversationOut(
        public_id=conversation.public_id,
        status=conversation.status,
        identity_level=_identity_level(conversation),
        started_at=conversation.started_at,
        awaiting_otp=awaiting_otp,
    )


def _client_id(core: AppCore, request: Request) -> tuple[str, str | None]:
    """The browser id of BR-02 and, when it is new, the signed cookie value to set. A cookie the
    server did not sign is ignored and replaced."""
    known = core.client_cookie.read(request.cookies.get(CLIENT_COOKIE))
    if known is not None:
        return known, None
    client_id = core.rc.rng.token(_CLIENT_ID_LENGTH, _ALPHABET)
    return client_id, core.client_cookie.issue(client_id)


@router.post("", operation_id="conversations_open", response_model=ConversationOut, status_code=201)
def open_conversation(request: Request, response: Response, core: Core, user: MaybeUser):
    """Open a conversation: for the logged-in person, or anonymous (FR-AUTH-03) from the login
    page. Someone who logs in later opens a new conversation (FR-ID-05)."""
    if user is not None and user.must_change_password:
        return error_response(403, "password_change_required", "Cần đổi mật khẩu trước.")
    client_id, new_client_cookie = _client_id(core, request)
    source = conversations.source_key(core.secret, client_id, client_ip(request))
    with transaction(core) as session:
        if user is None:
            opened = conversations.open_anonymous_conversation(
                session,
                clock=core.rc.clock,
                rng=core.rc.rng,
                source_key=source,
                network=conversations.network_key(core.secret, client_ip(request)),
            )
        else:
            opened = conversations.open_conversation(
                session,
                clock=core.rc.clock,
                rng=core.rc.rng,
                source_key=source,
                authenticated_employee_id=user.employee_id,
            )
        conversation = opened.conversation
    if new_client_cookie is not None:
        response.set_cookie(
            CLIENT_COOKIE,
            new_client_cookie,
            max_age=CLIENT_COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=core.api.cookie_secure,
            path="/",
        )
    if user is None:
        response.set_cookie(
            CONVERSATIONS_COOKIE,
            core.conversation_cookie.add(
                request.cookies.get(CONVERSATIONS_COOKIE),
                conversation.public_id,
                opened.access_token,
            ),
            max_age=CONVERSATIONS_COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=core.api.cookie_secure,
            path="/",
        )
    return _conversation_out(conversation, awaiting_otp=False)


@router.get("", operation_id="conversations_list", response_model=list[ConversationListItem])
def list_my_conversations(core: Core, user: LoggedIn):
    with core.rc.session_factory() as session:
        rows = conversations.list_for_employee(session, user.employee_id)
    return [
        ConversationListItem(
            public_id=row.public_id,
            status=row.status,
            started_at=row.started_at,
            preview=preview,
        )
        for row, preview in rows
    ]


@router.get("/{public_id}", operation_id="conversations_get", response_model=ConversationOut)
def get_conversation(conversation: Owned, core: Core):
    with core.rc.session_factory() as session:
        row = session.get_one(Conversation, conversation.id)
    awaiting = core.runtime.pending_ui_action(conversation.id) is not None
    return _conversation_out(row, awaiting_otp=awaiting)


@router.get(
    "/{public_id}/messages", operation_id="conversations_messages", response_model=list[MessageOut]
)
def list_messages(conversation: Owned, core: Core):
    """The history (FR-CHAT-04): what the person wrote and the assistant answered."""
    with core.rc.session_factory() as session:
        rows = conversations.shown_messages(session, conversation.id)
    return [
        MessageOut(seq=row.seq, role=row.role, content=row.content, created_at=row.created_at)  # pyright: ignore[reportArgumentType]
        for row in rows
    ]


def _require_active(conversation_status: str) -> None:
    if conversation_status != ConversationStatus.ACTIVE.value:
        raise DomainError("conversation_closed", "Hội thoại này đã kết thúc.")


def _publish_turn(core: AppCore, public_id: str, result: TurnResult) -> TurnOut:
    out = TurnOut(reply=result.reply, ui_action=result.ui_action)
    core.hub.publish(public_id, {"type": REPLY_EVENT, **out.model_dump()})
    return out


@router.post("/{public_id}/messages", operation_id="conversations_send", response_model=TurnOut)
def send_message(body: SendMessageRequest, conversation: Owned, core: Core) -> TurnOut:
    """One user message; the answer comes back as one block. Progress goes to the event stream.

    While the thread waits for a code, a new message cancels that wait (the runtime does it)."""
    _require_active(conversation.status)

    def admit() -> None:
        with core.rc.session_factory() as session:
            conversations.assert_turn_available(
                session, session.get_one(Conversation, conversation.id)
            )

    result = core.runtime.send_message(
        conversation.id,
        body.text,
        on_event=lambda event: core.hub.publish(conversation.public_id, event),
        admit=admit,
    )
    return _publish_turn(core, conversation.public_id, result)


@router.post("/{public_id}/otp", operation_id="conversations_submit_otp", response_model=TurnOut)
def submit_otp(body: SubmitOtpRequest, conversation: Owned, core: Core) -> TurnOut:
    """The code from the OTP box (FR-CHAT-02). A wrong code keeps the box open; a final outcome
    resumes the thread, and the answer of that resumed turn is this response."""
    _require_active(conversation.status)
    result = core.runtime.submit_otp(
        conversation.id,
        body.code,
        on_event=lambda event: core.hub.publish(conversation.public_id, event),
    )
    return _publish_turn(core, conversation.public_id, result)


@router.post(
    "/{public_id}/handoff", operation_id="conversations_handoff", response_model=HandoffOut
)
def hand_off_to_human(conversation: Owned, core: Core) -> HandoffOut:
    """The "talk to a technician" button (FR-CHAT-03): a ticket with a summary of the chat."""
    _require_active(conversation.status)
    handoff = core.runtime.request_human(conversation.id)
    core.hub.publish(conversation.public_id, {"type": REPLY_EVENT, "reply": handoff.text})
    return HandoffOut(reply=handoff.text, ticket_number=handoff.ticket_number)
