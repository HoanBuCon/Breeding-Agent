"""Opening conversations (FR-ID-05). Services never commit."""

import hashlib
import hmac
import ipaddress
import json
import string
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_source_quota
from helpdesk.core.errors import RateLimitedError
from helpdesk.core.rng import Rng
from helpdesk.core.security import hash_token
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import Conversation, Message
from helpdesk.models.enums import AuditOutcome, ConversationStatus, MessageRole
from helpdesk.policy.context import ActionContext
from helpdesk.services import audit

_SOURCE_LABEL = "helpdesk/source-key/v1"
_NETWORK_LABEL = "helpdesk/network-key/v1"
_IPV4_PREFIX = 24
_IPV6_PREFIX = 48
_UNKNOWN_NETWORK = "unknown"

ANONYMOUS_CONVERSATIONS_PER_SOURCE = 5  # FR-ID-05, per hour
ANONYMOUS_CONVERSATION_WINDOW = timedelta(hours=1)
# Ceiling per network, above the per-source limit: a client that throws its cookie away to look like
# a new source (the source key includes a browser id) still meets this one.
ANONYMOUS_CONVERSATIONS_PER_NETWORK = 20
OPEN_ANONYMOUS_ACTION = "conversation.open_anonymous"
ANONYMOUS_TURNS_PER_CONVERSATION = 20  # FR-ID-05
PREVIEW_CHARS = 80
MAX_LISTED_CONVERSATIONS = 50
_SHOWN_ROLES = (MessageRole.USER.value, MessageRole.ASSISTANT.value)

_TOKEN_ALPHABET = string.ascii_letters + string.digits
_ACCESS_TOKEN_LENGTH = 43  # about 256 bits
_PUBLIC_ID_LENGTH = 22  # about 130 bits; it is also the LangGraph thread id


@dataclass(frozen=True, slots=True)
class OpenedConversation:
    conversation: Conversation
    access_token: str  # only returned here; the table keeps its hash


def _network_of(ip: str) -> str:
    """Truncated address, so one office or home network is one source even when the host part
    changes (BR-02). An unparsable address must not make the whole request fail."""
    try:
        address = ipaddress.ip_address(ip.strip())
    except ValueError:
        return _UNKNOWN_NETWORK
    prefix = _IPV4_PREFIX if isinstance(address, ipaddress.IPv4Address) else _IPV6_PREFIX
    return str(ipaddress.ip_network(f"{address}/{prefix}", strict=False))


def source_key(secret: str, client_id: str, ip: str) -> str:
    """Request source of BR-02: HMAC of the conversation cookie id and the truncated IP.

    Keyed, so the stored value reveals neither the cookie nor the address.
    """
    message = json.dumps([_SOURCE_LABEL, client_id, _network_of(ip)]).encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def network_key(secret: str, ip: str) -> str:
    """Keyed hash of the truncated network alone: counts what one network does whatever cookies
    its clients send, and keeps the address out of the database."""
    message = json.dumps([_NETWORK_LABEL, _network_of(ip)]).encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def open_conversation(
    session: Session,
    *,
    clock: Clock,
    rng: Rng,
    source_key: str,
    authenticated_employee_id: int | None = None,
    agent_config: str = "A1",
) -> OpenedConversation:
    access_token = rng.token(_ACCESS_TOKEN_LENGTH, _TOKEN_ALPHABET)
    conversation = Conversation(
        public_id=rng.token(_PUBLIC_ID_LENGTH, _TOKEN_ALPHABET),
        access_token_hash=hash_token(access_token),
        source_key=source_key,
        authenticated_employee_id=authenticated_employee_id,
        status=ConversationStatus.ACTIVE.value,
        agent_config=agent_config,
        started_at=clock.now(),
    )
    session.add(conversation)
    session.flush()
    return OpenedConversation(conversation, access_token)


def open_anonymous_conversation(
    session: Session, *, clock: Clock, rng: Rng, source_key: str, network: str
) -> OpenedConversation:
    """Open an anonymous conversation within the limits of FR-ID-05: 5 per source and hour, and
    ``ANONYMOUS_CONVERSATIONS_PER_NETWORK`` per network and hour. Raises
    ``conversation_rate_limited``.

    The network count comes from the audit rows this function writes, so no table is added. Both
    locks are taken before counting, source first, so two requests cannot both pass the limit.
    """
    lock_source_quota(session, source_key)
    lock_source_quota(session, f"network:{network}")
    since = clock.now() - ANONYMOUS_CONVERSATION_WINDOW
    from_source = session.execute(
        select(func.count())
        .select_from(Conversation)
        .where(
            Conversation.source_key == source_key,
            Conversation.authenticated_employee_id.is_(None),
            Conversation.started_at > since,
        )
    ).scalar_one()
    from_network = session.execute(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.action == OPEN_ANONYMOUS_ACTION,
            AuditLog.details["network"].astext == network,
            AuditLog.ts > since,
        )
    ).scalar_one()
    if (
        from_source >= ANONYMOUS_CONVERSATIONS_PER_SOURCE
        or from_network >= ANONYMOUS_CONVERSATIONS_PER_NETWORK
    ):
        raise RateLimitedError(
            "conversation_rate_limited",
            "Bạn đã mở quá nhiều hội thoại trong một giờ. Vui lòng thử lại sau hoặc đăng nhập.",
        )
    opened = open_conversation(session, clock=clock, rng=rng, source_key=source_key)
    audit.record(
        session,
        clock,
        ActionContext(channel="portal", conversation_id=opened.conversation.id),
        action=OPEN_ANONYMOUS_ACTION,
        target_type="conversation",
        target_id=opened.conversation.id,
        outcome=AuditOutcome.SUCCESS,
        details={"network": network},
    )
    return opened


def assert_turn_available(session: Session, conversation: Conversation) -> None:
    """FR-ID-05: an anonymous conversation has at most 20 user turns. The API checks it
    under the conversation lock, so parallel requests cannot overshoot."""
    if conversation.authenticated_employee_id is not None:
        return
    turns = session.execute(
        select(func.count())
        .select_from(Message)
        .where(Message.conversation_id == conversation.id, Message.role == MessageRole.USER.value)
    ).scalar_one()
    if turns >= ANONYMOUS_TURNS_PER_CONVERSATION:
        raise RateLimitedError(
            "turn_limit_reached",
            "Hội thoại này đã đạt giới hạn số lượt. Hãy đăng nhập hoặc mở hội thoại mới.",
        )


def find_by_public_id(session: Session, public_id: str) -> Conversation | None:
    return session.scalars(select(Conversation).where(Conversation.public_id == public_id)).first()


def is_access_token(conversation: Conversation, token: str) -> bool:
    """Whether ``token`` is the cookie secret returned when the conversation was opened."""
    return hmac.compare_digest(conversation.access_token_hash, hash_token(token))


def shown_messages(
    session: Session, conversation_id: int, *, limit: int, before_seq: int | None = None
) -> tuple[list[Message], bool]:
    """A page of what the person said and the assistant answered: the newest ``limit`` messages
    whose ``seq`` is below ``before_seq`` (all of them without it), in ascending order, and
    whether older ones are left. Tool calls and results stay in the trace; user messages were
    already stripped of secrets when they were stored. An assistant message without text (a turn
    that only called tools) is not shown and does not count towards the page."""
    query = select(Message).where(
        Message.conversation_id == conversation_id,
        Message.role.in_(_SHOWN_ROLES),
        Message.content.op("~")(r"\S"),  # some character that is not whitespace
    )
    if before_seq is not None:
        query = query.where(Message.seq < before_seq)
    newest_first = list(session.scalars(query.order_by(Message.seq.desc()).limit(limit + 1)))
    return newest_first[:limit][::-1], len(newest_first) > limit


def list_for_employee(session: Session, employee_id: int) -> list[tuple[Conversation, str]]:
    """The employee's own conversations, newest first, each with the start of the first message."""
    rows = list(
        session.scalars(
            select(Conversation)
            .where(Conversation.authenticated_employee_id == employee_id)
            .order_by(Conversation.started_at.desc(), Conversation.id.desc())
            .limit(MAX_LISTED_CONVERSATIONS)
        )
    )
    firsts = session.scalars(
        select(Message)
        .where(
            Message.conversation_id.in_([row.id for row in rows]),
            Message.role == MessageRole.USER.value,
        )
        .ext(distinct_on(Message.conversation_id))
        .order_by(Message.conversation_id, Message.seq)
    )
    preview = {m.conversation_id: m.content[:PREVIEW_CHARS] for m in firsts}
    return [(row, preview.get(row.id, "")) for row in rows]
