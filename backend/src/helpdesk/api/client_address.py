"""Which network address a request comes from, for the limits counted per source.

``X-Forwarded-For`` can be written by any client, so it is read only when the peer is a proxy the
operator declared in ``API_TRUSTED_PROXIES``. A request that carries it from anywhere else counts
as one shared source: the peer address may already have been replaced by what the header says
(uvicorn does that for loopback peers unless started with ``--no-proxy-headers``).
"""

import ipaddress
import logging
from collections.abc import Sequence
from functools import cache

from fastapi import Request

logger = logging.getLogger(__name__)

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
# Not an address on purpose: every request counted under it shares one source.
UNDECLARED_FORWARDER = "undeclared-forwarder"


def _is_among(address: str, networks: Sequence[Network]) -> bool:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(parsed in network for network in networks)


@cache
def _warn_undeclared_forwarder() -> None:
    logger.warning(
        "X-Forwarded-For from a peer outside API_TRUSTED_PROXIES: such requests share one "
        "source. Behind a reverse proxy, declare it and start uvicorn with --no-proxy-headers"
    )


def client_address(request: Request, trusted_proxies: Sequence[Network]) -> str:
    """Each proxy appends the address it was reached from, so the header is read from the right
    and the first address that is not a declared proxy is the client."""
    peer = request.client.host if request.client else "unknown"
    header = ",".join(request.headers.getlist("x-forwarded-for"))
    if not header:
        return peer
    if not _is_among(peer, trusted_proxies):
        _warn_undeclared_forwarder()
        return UNDECLARED_FORWARDER
    hop = peer
    for hop in (entry.strip() for entry in reversed(header.split(","))):
        if not _is_among(hop, trusted_proxies):
            break
    return hop
