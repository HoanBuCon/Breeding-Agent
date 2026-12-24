"""Settings of the web layer, read from the environment and ``.env`` with the prefix ``API_``."""

from ipaddress import IPv4Network, IPv6Network
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[4]


class ApiSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT / ".env", env_file_encoding="utf-8", env_prefix="API_", extra="ignore"
    )

    # The Vite dev server; also the only origins that may send state-changing requests.
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Reverse proxies in front of the API, as addresses or networks; a JSON list. Only from
    # these is X-Forwarded-For believed.
    trusted_proxies: list[IPv4Network | IPv6Network] = []
    # Off for plain-http localhost; on behind HTTPS.
    cookie_secure: bool = False
    session_max_age_seconds: int = 8 * 3600
    # An event stream ends after this long and the browser reconnects with Last-Event-ID, so
    # a dead connection never holds a worker for long.
    sse_max_seconds: float = 300.0
    sse_poll_seconds: float = 1.0
    # How long a request waits for the conversation lock before answering ``conversation_busy``.
    conversation_lock_timeout_seconds: float = 3.0
