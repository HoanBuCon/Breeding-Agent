"""The calling side of the internal API. Whatever goes wrong becomes one of the errors of the
contract; nothing that was sent or received appears in an error or a log line. No call is made a
second time: a turn that dies is repaired by the next message (SERVICE_SPLIT section 5)."""

import logging
from collections.abc import Iterator
from typing import Any

import httpx
from pydantic import TypeAdapter, ValidationError

from helpdesk.contract.errors import ServiceUnavailableError, TurnRejectedError
from helpdesk.core.db import LockTimeoutError
from helpdesk.wire import protocol

logger = logging.getLogger(__name__)


def open_http(base_url: str, service_key: str, *, read_timeout: float) -> httpx.Client:
    """A client for the other service. The environment's proxies are ignored: the key must not
    leave the internal network."""
    return httpx.Client(
        base_url=base_url,
        headers={protocol.KEY_HEADER: service_key},
        timeout=httpx.Timeout(read_timeout, connect=protocol.CONNECT_TIMEOUT_SECONDS),
        trust_env=False,
    )


def unavailable() -> ServiceUnavailableError:
    return ServiceUnavailableError("service_unavailable", "Dịch vụ bên kia không trả lời.")


def decode(kind: Any, data: bytes | str) -> Any:
    try:
        return TypeAdapter(kind).validate_json(data)
    except ValidationError:
        # The validation message would repeat the body.
        logger.warning("unreadable answer from the other service")
        raise unavailable() from None


def _encode(body: object) -> bytes:
    return TypeAdapter(type(body)).dump_json(body)


_JSON = {"Content-Type": "application/json"}


class ServiceClient:
    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def call[T](self, method: str, path: str, reply: type[T], body: object = None) -> T:
        response = self._send(method, path, body)
        return decode(reply, response.content)

    def tell(self, path: str, body: object) -> None:
        """A call that answers nothing."""
        self._send("POST", path, body)

    def lines(self, path: str, body: object) -> Iterator[bytes]:
        """The lines of a streamed answer, as they arrive."""
        url = protocol.PREFIX + path
        try:
            with self._http.stream("POST", url, content=_encode(body), headers=_JSON) as response:
                if response.status_code != 200:
                    response.read()
                    self._refuse(response, path)
                yield from _split_lines(response.iter_bytes())
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            self._report(path, type(error).__name__)
            raise unavailable() from None

    def _send(self, method: str, path: str, body: object) -> httpx.Response:
        content = None if body is None else _encode(body)
        try:
            response = self._http.request(
                method, protocol.PREFIX + path, content=content, headers=_JSON
            )
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            self._report(path, type(error).__name__)
            raise unavailable() from None
        if not response.is_success:
            self._refuse(response, path)
        return response

    def _refuse(self, response: httpx.Response, path: str) -> None:
        detail = _detail(response)
        if response.status_code == 409 and detail == protocol.BUSY:
            raise LockTimeoutError("Hội thoại đang được xử lý. Vui lòng đợi.")
        if response.status_code == 403 and detail == protocol.TURN_REJECTED:
            raise TurnRejectedError(detail, "Mã lượt không hợp lệ hoặc đã hết hiệu lực.")
        self._report(path, f"HTTP {response.status_code}")
        raise unavailable()

    def _report(self, path: str, what: str) -> None:
        logger.warning("call to the other service failed", extra={"path": path, "failure": what})


def _split_lines(chunks: Iterator[bytes]) -> Iterator[bytes]:
    """Lines end at a newline byte only. ``iter_lines`` also breaks at characters such as U+2028,
    which an answer may contain."""
    rest = b""
    for chunk in chunks:
        *complete, rest = (rest + chunk).split(b"\n")
        yield from complete
    if rest:
        yield rest


def _detail(response: httpx.Response) -> str | None:
    try:
        return response.json().get("detail")
    except (ValueError, AttributeError):
        return None
