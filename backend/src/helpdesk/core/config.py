"""Application settings, read from the environment and ``.env``."""

from pathlib import Path
from typing import Literal, Self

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


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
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
