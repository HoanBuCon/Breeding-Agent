import json
import subprocess
import sys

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


def test_uvicorn_and_the_app_write_one_json_format_and_the_access_log_is_off() -> None:
    run = subprocess.run([sys.executable, "-c", _SCRIPT], capture_output=True, check=True)  # noqa: S603

    entries = [json.loads(line) for line in run.stderr.decode("ascii").splitlines()]
    assert run.stdout == b""
    assert [(e["logger"], e["message"]) for e in entries] == [
        ("uvicorn.error", "started"),
        ("helpdesk.x", "Đã chạy"),
    ]
    assert "color_message" not in entries[0]
    assert entries[1]["count"] == 2
