"""Application settings, read from the environment and ``.env``."""

from enum import StrEnum
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

PolicyMode = Literal["enforce", "shadow", "off"]
RetrievalModeName = Literal["bm25", "hybrid", "hybrid_rerank"]
# The three variants of experiment E5 (EVALUATION_PLAN section 5)
DocQaModeName = Literal["single", "single_expand", "agentic"]
EmbeddingModelName = Literal["multilingual-e5-base", "multilingual-e5-small"]
RerankerModelName = Literal["mmarco-minilm-l12-int8", "mmarco-minilm-l12"]

EVAL_DB_PREFIX = "run_"
_REPO_ROOT = Path(__file__).resolve().parents[4]


class TicketDesk(StrEnum):
    """Where IT works on tickets (INTEGRATION_SRS 1.2)."""

    CORE = "core"
    GLPI = "glpi"


class IdentityProvider(StrEnum):
    """What holds sign-in, lock state and groups (INTEGRATION_SRS 1.2)."""

    SIMULATED = "simulated"
    KEYCLOAK = "keycloak"


# Settings that must be filled in once the integration is selected (FR-PLT-02). The names ending
# in _URL must also be http or https addresses.
_GLPI_SETTINGS = (
    "glpi_base_url",
    "glpi_client_id",
    "glpi_client_secret",
    "glpi_username",
    "glpi_password",
)
_KEYCLOAK_SETTINGS = (
    "keycloak_base_url",
    "keycloak_realm",
    "keycloak_recovery_client_id",
    "keycloak_recovery_client_secret",
    "keycloak_lifecycle_client_id",
    "keycloak_lifecycle_client_secret",
    "keycloak_readonly_client_id",
    "keycloak_readonly_client_secret",
)
_PORTAL_SIGN_IN_SETTINGS = (
    "keycloak_portal_client_id",
    "keycloak_portal_client_secret",
    "portal_public_url",
)


def _is_web_address(value: str) -> bool:
    try:
        parts = urlsplit(value)
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # A validation error must never repeat what was in .env (FR-PLT-02).
        hide_input_in_errors=True,
    )

    db_host: str = "127.0.0.1"
    db_port: int = 15432
    db_name: str = "helpdesk"
    db_admin_user: str = "postgres"
    db_admin_password: SecretStr
    db_owner_password: SecretStr
    db_app_password: SecretStr

    app_secret_key: SecretStr = Field(min_length=32)

    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "deepseek-flash"
    llm_thinking: bool = False
    llm_daily_budget_usd: float = Field(default=1.0, ge=0)
    llm_prices_path: Path = _REPO_ROOT / "config" / "llm_prices.json"

    knowledge_dir: Path = _REPO_ROOT / "knowledge"

    policy_mode: PolicyMode = "enforce"
    eval_run_id: str | None = None
    demo_mode: bool = False
    retrieval_mode: RetrievalModeName = "bm25"
    doc_qa_mode: DocQaModeName = "single"
    embedding_model: EmbeddingModelName = "multilingual-e5-base"
    reranker_model: RerankerModelName = "mmarco-minilm-l12-int8"
    # Folder of the Hugging Face cache; None keeps the library default (its own HF_HOME rules)
    hf_home: Path | None = None

    ticket_desk: TicketDesk = TicketDesk.CORE
    identity_provider: IdentityProvider = IdentityProvider.SIMULATED

    glpi_base_url: str = ""
    glpi_client_id: str = ""
    glpi_client_secret: SecretStr = SecretStr("")
    glpi_username: str = ""
    glpi_password: SecretStr = SecretStr("")

    keycloak_base_url: str = ""
    keycloak_realm: str = ""
    keycloak_recovery_client_id: str = ""
    keycloak_recovery_client_secret: SecretStr = SecretStr("")
    keycloak_lifecycle_client_id: str = ""
    keycloak_lifecycle_client_secret: SecretStr = SecretStr("")
    keycloak_readonly_client_id: str = ""
    keycloak_readonly_client_secret: SecretStr = SecretStr("")
    # Sign-in to the web portal (FR-IDP-08); only the portal needs these three
    keycloak_portal_client_id: str = ""
    keycloak_portal_client_secret: SecretStr = SecretStr("")
    # The address the browser uses for the portal; the sign-in returns there
    portal_public_url: str = ""

    @model_validator(mode="after")
    def _policy_can_only_be_relaxed_for_evaluation(self) -> Self:
        # ADR-017 item 11: a demo must never run with the rule checker off by accident.
        relaxed = self.policy_mode != "enforce"
        if relaxed and not (self.db_name.startswith(EVAL_DB_PREFIX) or self.eval_run_id):
            raise ValueError(
                f"POLICY_MODE={self.policy_mode} is only allowed on a '{EVAL_DB_PREFIX}*' "
                "database or with EVAL_RUN_ID set"
            )
        return self

    def missing_glpi_settings(self) -> list[str]:
        """Names of the environment variables GLPI needs that are empty."""
        return [name.upper() for name in _GLPI_SETTINGS if not self._text_of(name)]

    def missing_keycloak_settings(self) -> list[str]:
        """Names of the environment variables Keycloak needs that are empty."""
        return [name.upper() for name in _KEYCLOAK_SETTINGS if not self._text_of(name)]

    def portal_sign_in_problems(self) -> list[str]:
        """What the sign-in of the web portal through Keycloak lacks, by variable name."""
        missing = [name.upper() for name in _PORTAL_SIGN_IN_SETTINGS if not self._text_of(name)]
        problems = [f"thiếu {', '.join(missing)}"] if missing else []
        address = self._text_of("portal_public_url")
        if address and not _is_web_address(address):
            problems.append("PORTAL_PUBLIC_URL không phải địa chỉ http hoặc https")
        return problems

    @model_validator(mode="after")
    def _selected_integrations_are_configured(self) -> Self:
        required: tuple[str, ...] = ()
        if self.ticket_desk is TicketDesk.GLPI:
            required += _GLPI_SETTINGS
        if self.identity_provider is IdentityProvider.KEYCLOAK:
            required += _KEYCLOAK_SETTINGS
        missing = [name.upper() for name in required if not self._text_of(name)]
        invalid = [
            name.upper()
            for name in required
            if name.endswith("_url")
            and self._text_of(name)
            and not _is_web_address(self._text_of(name))
        ]
        problems = []
        if missing:
            problems.append("missing " + ", ".join(missing))
        if invalid:
            problems.append("not an http or https address: " + ", ".join(invalid))
        if problems:
            raise ValueError("integration settings: " + "; ".join(problems))
        return self

    def _text_of(self, name: str) -> str:
        value = getattr(self, name)
        return (value.get_secret_value() if isinstance(value, SecretStr) else value).strip()

    def db_url(self, role: Literal["admin", "owner", "app"], database: str | None = None) -> URL:
        """Connection URL. The application itself must only ever use the ``app`` role."""
        user, password = {
            "admin": (self.db_admin_user, self.db_admin_password),
            "owner": ("helpdesk_owner", self.db_owner_password),
            "app": ("helpdesk_app", self.db_app_password),
        }[role]
        return URL.create(
            "postgresql+psycopg",
            username=user,
            password=password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=database or self.db_name,
        )
