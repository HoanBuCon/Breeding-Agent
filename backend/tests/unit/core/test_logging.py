import json
import os
import subprocess
import sys

import pytest

# In a process of its own: ``configure_logging`` replaces the handlers pytest relies on.
_SCRIPT = """
import logging, logging.config
from uvicorn.config import LOGGING_CONFIG
from helpdesk.core.logging import configure_logging

logging.config.dictConfig(LOGGING_CONFIG)
configure_logging()
logging.getLogger("uvicorn.error").info("started", extra={"color_message": "x"})
logging.getLogger("uvicorn.access").info("GET /api/phone/secret-token")
logging.getLogger("httpx").info("HTTP Request")
logging.getLogger("httpx2").info("HTTP Request")
logging.getLogger("helpdesk.x").info("Đã chạy", extra={"count": 2})
"""


def _run(stream_encoding: str) -> subprocess.CompletedProcess[bytes]:
    env = {**os.environ, "PYTHONIOENCODING": stream_encoding}
    command = [sys.executable, "-c", _SCRIPT]
    return subprocess.run(command, capture_output=True, check=True, env=env)  # noqa: S603


@pytest.mark.parametrize(
    ("stream_encoding", "written"),
    [("utf-8", "Đã chạy".encode()), ("cp1252", rb"\u0110\u00e3 ch\u1ea1y")],
)
def test_vietnamese_is_written_as_is_only_to_a_utf8_stream(
    stream_encoding: str, written: bytes
) -> None:
    assert written in _run(stream_encoding).stderr


def test_uvicorn_and_the_app_write_one_json_format_and_the_access_log_is_off() -> None:
    run = _run("utf-8")

    entries = [json.loads(line) for line in run.stderr.decode().splitlines()]
    assert run.stdout == b""
    assert [(e["logger"], e["message"]) for e in entries] == [
        ("uvicorn.error", "started"),
        ("helpdesk.x", "Đã chạy"),
    ]
    assert "color_message" not in entries[0]
    assert entries[1]["count"] == 2
