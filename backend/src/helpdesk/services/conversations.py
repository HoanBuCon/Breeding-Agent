"""Opening conversations (FR-ID-05). Services never commit."""

import hashlib
import hmac
import ipaddress
import json
import string
from dataclasses import dataclass

from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.rng import Rng
from helpdesk.core.security import hash_token
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import ConversationStatus

_SOURCE_LABEL = "helpdesk/source-key/v1"
_IPV4_PREFIX = 24
_IPV6_PREFIX = 48
_UNKNOWN_NETWORK = "unknown"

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
    prefix = _IPV4_PREFIX if address.version == 4 else _IPV6_PREFIX
    return str(ipaddress.ip_network(f"{address}/{prefix}", strict=False))


def source_key(secret: str, client_id: str, ip: str) -> str:
    """Request source of BR-02: HMAC of the conversation cookie id and the truncated IP.

    Keyed, so the stored value reveals neither the cookie nor the address.
    """
    message = json.dumps([_SOURCE_LABEL, client_id, _network_of(ip)]).encode()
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
