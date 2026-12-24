"""JSON log lines carrying the conversation and request ids of the current context."""

import codecs
import json
import logging
import sys
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

conversation_id_var: ContextVar[str | None] = ContextVar("conversation_id", default=None)
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_STANDARD_ATTRS = frozenset(logging.makeLogRecord({}).__dict__) | {
    "message",
    "asctime",
    "color_message",  # uvicorn: its message again, with terminal colours
}


def error_facts(exc: Exception) -> dict[str, str]:
    """What is safe to log: exception text can carry argument values, code locations cannot."""
    frames = traceback.extract_tb(exc.__traceback__)
    location = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(frames))
    return {"error_type": type(exc).__name__, "error_location": location}


def _writes_utf8(stream: TextIO) -> bool:
    # A redirected stderr on Windows is in the ANSI code page, which cannot hold Vietnamese.
    encoding = getattr(stream, "encoding", None)
    return encoding is not None and codecs.lookup(encoding).name == "utf-8"


class JsonFormatter(logging.Formatter):
    def __init__(self, *, ascii_only: bool = True) -> None:
        super().__init__()
        self._ascii_only = ascii_only

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            # The record carries its own creation time; this is not a use of the app clock.
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "conversation_id": conversation_id_var.get(),
            "request_id": request_id_var.get(),
        }
        entry.update(
            {k: v for k, v in record.__dict__.items() if k not in _STANDARD_ATTRS}  # extra=
        )
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str, ensure_ascii=self._ascii_only)


def configure_logging(level: int | str = logging.INFO) -> None:
    """Send every record of the process to stderr as JSON, uvicorn's included.

    uvicorn's access log is switched off: it prints the raw path and query string, which hold
    the token of a phone page and what people search for. ``RequestIdMiddleware`` logs each
    request by its route instead.
    """
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter(ascii_only=not _writes_utf8(sys.stderr)))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error"):
        server = logging.getLogger(name)
        server.handlers.clear()
        server.propagate = True
    logging.getLogger("uvicorn.access").disabled = True
    # One line per call to the model; ``llm_calls`` already records them.
    for name in ("httpx", "httpx2"):  # the LLM client logs under the second name
        logging.getLogger(name).setLevel(logging.WARNING)
    # Two lines every time the schema revision is read.
    logging.getLogger("alembic.runtime.migration").setLevel(logging.WARNING)
