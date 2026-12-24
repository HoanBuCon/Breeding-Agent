"""Application settings, read from the environment and ``.env``."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

from helpdesk.core.errors import MissingSettingsError

PolicyMode = Literal["enforce", "shadow", "off"]
RetrievalModeName = Literal["bm25", "hybrid", "hybrid_rerank"]
# The three variants of experiment E5 (EVALUATION_PLAN section 5)
DocQaModeName = Literal["single", "single_expand", "agentic"]
EmbeddingModelName = Literal["multilingual-e5-base", "multilingual-e5-small"]
RerankerModelName = Literal["mmarco-minilm-l12-int8", "mmarco-minilm-l12"]

EVAL_DB_PREFIX = "run_"
_REPO_ROOT = Path(__file__).resolve().parents[4]


MIN_KEY_CHARS = 32


class DatabaseSide(StrEnum):
    """Whose tables a connection is for (ADR-022). The two share one database unless
    ``AGENT_DB_NAME`` names another."""

    CORE = "core"
    AGENT = "agent"


@dataclass(frozen=True, slots=True)
class DatabaseRoles:
    owner: str
    app: str


CORE_ROLES = DatabaseRoles("helpdesk_owner", "helpdesk_app")
AGENT_ROLES = DatabaseRoles("agent67_owner", "agent67_app")
DatabaseRole = Literal["admin", "owner", "app"]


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


def is_web_address(value: str) -> bool:
    try:
        parts = urlsplit(value)
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        return False


class AgentSettings(BaseSettings):
    """What Agent 67 may know: nothing here belongs to Core alone. Core's ``Settings`` builds on
    it, so that one process can run both."""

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
    # The superuser and owner passwords are for administration commands only.
    db_admin_password: SecretStr = SecretStr("")
    db_owner_password: SecretStr = SecretStr("")
    db_app_password: SecretStr = SecretStr("")
    # Empty: the Agent 67 tables are in DB_NAME, under Core's roles.
    agent_db_name: str = ""
    agent_db_owner_password: SecretStr = SecretStr("")
    agent_db_app_password: SecretStr = SecretStr("")

    # What the two services show each other over HTTP (SERVICE_SPLIT section 5)
    internal_api_key: SecretStr = SecretStr("")
    core_base_url: str = ""

    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "deepseek-flash"
    llm_thinking: bool = False
    llm_daily_budget_usd: float = Field(default=1.0, ge=0)
    # Input tokens one conversation may use, checked before a turn starts (ADR-017 item 10);
    # like the daily budget, 0 allows no model call at all.
    llm_conversation_token_budget: int = Field(default=600_000, ge=0)
    llm_prices_path: Path = _REPO_ROOT / "config" / "llm_prices.json"

    knowledge_dir: Path = _REPO_ROOT / "knowledge"

    retrieval_mode: RetrievalModeName = "bm25"
    doc_qa_mode: DocQaModeName = "single"
    embedding_model: EmbeddingModelName = "multilingual-e5-base"
    reranker_model: RerankerModelName = "mmarco-minilm-l12-int8"
    # Folder of the Hugging Face cache; None keeps the library default (its own HF_HOME rules)
    hf_home: Path | None = None

    @model_validator(mode="after")
    def _the_service_key_is_long_enough(self) -> Self:
        key = self.internal_api_key.get_secret_value()
        if key and len(key) < MIN_KEY_CHARS:
            raise ValueError(f"INTERNAL_API_KEY needs at least {MIN_KEY_CHARS} characters")
        return self

    @model_validator(mode="after")
    def _the_two_databases_differ(self) -> Self:
        if self.agent_db_name and self.agent_db_name == self.db_name:
            raise ValueError("AGENT_DB_NAME must differ from DB_NAME, or be empty")
        return self

    def without_core_database(self) -> Self:
        """A copy that holds no password of Core's database, for the Agent 67 process."""
        if not self.agent_db_name:
            return self
        names = ("db_admin_password", "db_owner_password", "db_app_password")
        return self.model_copy(update={name: SecretStr("") for name in names})

    def database_name(self, side: DatabaseSide = DatabaseSide.CORE) -> str:
        return self.agent_db_name if self._is_apart(side) else self.db_name

    def database_roles(self, side: DatabaseSide = DatabaseSide.CORE) -> DatabaseRoles:
        return AGENT_ROLES if self._is_apart(side) else CORE_ROLES

    def missing_database_passwords(
        self, roles: tuple[DatabaseRole, ...], side: DatabaseSide = DatabaseSide.CORE
    ) -> list[str]:
        """Names of the environment variables these connections need that are empty."""
        credentials = (self._credential(role, side) for role in roles)
        return [variable for _, variable, password in credentials if not password]

    def db_url(
        self,
        role: DatabaseRole,
        database: str | None = None,
        *,
        side: DatabaseSide = DatabaseSide.CORE,
    ) -> URL:
        """Connection URL. The application itself must only ever use the ``app`` role."""
        user, variable, password = self._credential(role, side)
        if not password:
            raise MissingSettingsError([variable])
        return URL.create(
            "postgresql+psycopg",
            username=user,
            password=password,
            host=self.db_host,
            port=self.db_port,
            database=database or self.database_name(side),
        )

    def _is_apart(self, side: DatabaseSide) -> bool:
        return side is DatabaseSide.AGENT and bool(self.agent_db_name)

    def _credential(self, role: DatabaseRole, side: DatabaseSide) -> tuple[str, str, str]:
        """Role name, the variable that holds its password, and the password."""
        if role == "admin":
            name, user = "db_admin_password", self.db_admin_user
        else:
            prefix = "agent_db" if self._is_apart(side) else "db"
            name = f"{prefix}_{role}_password"
            roles = self.database_roles(side)
            user = roles.owner if role == "owner" else roles.app
        return user, name.upper(), getattr(self, name).get_secret_value()


class Settings(AgentSettings):
    """Core's settings; in one process they also serve Agent 67."""

    app_secret_key: SecretStr = Field(min_length=MIN_KEY_CHARS)

    # Empty: Agent 67 runs in this process. Otherwise Core calls it there over HTTP.
    agent_base_url: str = ""

    policy_mode: PolicyMode = "enforce"
    eval_run_id: str | None = None
    demo_mode: bool = False

    ticket_desk: TicketDesk = TicketDesk.CORE
    identity_provider: IdentityProvider = IdentityProvider.SIMULATED

    glpi_base_url: str = ""
    # What a browser opens for a ticket link; empty when it can use GLPI_BASE_URL
    glpi_public_url: str = ""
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
    def _the_application_password_is_given(self) -> Self:
        if not self.db_app_password.get_secret_value():
            raise ValueError("missing DB_APP_PASSWORD")
        return self

    @model_validator(mode="after")
    def _a_remote_assistant_is_configured(self) -> Self:
        if not self.agent_base_url:
            return self
        if not is_web_address(self.agent_base_url):
            raise ValueError("AGENT_BASE_URL is not an http or https address")
        if not self.internal_api_key.get_secret_value():
            raise ValueError("AGENT_BASE_URL needs INTERNAL_API_KEY")
        return self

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
        if address and not is_web_address(address):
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
            and not is_web_address(self._text_of(name))
        ]
        public = self.glpi_public_url.strip()
        if self.ticket_desk is TicketDesk.GLPI and public and not is_web_address(public):
            invalid.append("GLPI_PUBLIC_URL")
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
