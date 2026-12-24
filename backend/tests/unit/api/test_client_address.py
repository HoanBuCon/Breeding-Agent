"""Which address the limits per source are counted against."""

from ipaddress import ip_network

import pytest
from fastapi import Request

from helpdesk.api.client_address import UNDECLARED_FORWARDER, client_address

PROXIES = [ip_network("127.0.0.1"), ip_network("10.0.0.0/8")]


def request_from(peer: str, *forwarded: str) -> Request:
    headers = [(b"x-forwarded-for", value.encode()) for value in forwarded]
    return Request({"type": "http", "client": (peer, 1), "headers": headers})


def test_without_the_header_it_is_the_peer() -> None:
    assert client_address(request_from("203.0.113.7"), PROXIES) == "203.0.113.7"


@pytest.mark.parametrize("peer", ["203.0.113.7", "127.0.0.1"])
def test_the_header_of_an_undeclared_peer_opens_no_new_source(peer: str) -> None:
    assert client_address(request_from(peer, "198.51.100.1"), []) == UNDECLARED_FORWARDER


@pytest.mark.parametrize(
    ("forwarded", "client"),
    [
        # what the client wrote stands left of what the proxies appended
        (("1.2.3.4, 198.51.100.1, 10.0.0.5",), "198.51.100.1"),
        (("1.2.3.4", "198.51.100.1"), "198.51.100.1"),
        (("10.0.0.9, 10.0.0.5",), "10.0.0.9"),
    ],
)
def test_behind_declared_proxies_the_header_is_read_from_the_right(
    forwarded: tuple[str, ...], client: str
) -> None:
    assert client_address(request_from("127.0.0.1", *forwarded), PROXIES) == client
