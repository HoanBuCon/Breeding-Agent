"""What must be true of the database before a process works on it: the schema is at the latest
revision (FR-PLT-01) and the combination of systems it was set up for matches the settings
(FR-PLT-03). Read only."""

from collections.abc import Callable

from sqlalchemy import Connection, Engine, select

from helpdesk.core.config import Settings
from helpdesk.core.errors import DomainError
from helpdesk.models.integration import IntegrationState
from helpdesk.models.upgrade import current_revision, head_revision, is_known_revision

# Returns what is wrong, or None. The message never holds a secret.
Check = Callable[[Connection, Settings], str | None]

_UPGRADE_HINT = "Chạy: helpdesk-admin upgrade-db"


class NotReadyError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__("not_ready", message)


def check_schema_revision(connection: Connection, _settings: Settings) -> str | None:
    revision = current_revision(connection)
    if revision == head_revision():
        return None
    if revision is None:
        return f"CSDL chưa ghi số phiên bản schema. {_UPGRADE_HINT}"
    if is_known_revision(revision):
        return f"Schema của CSDL đã cũ (revision {revision}). {_UPGRADE_HINT}"
    return f"CSDL ở revision {revision} mà bản mã này không biết. Cập nhật mã nguồn."


def check_integration_state(connection: Connection, settings: Settings) -> str | None:
    state = connection.execute(
        select(IntegrationState.ticket_desk, IntegrationState.identity_provider)
    ).one_or_none()
    if state is None:
        return "Bảng integration_state không có dòng trạng thái."
    pairs = (
        ("TICKET_DESK", "switch-desk", state.ticket_desk, settings.ticket_desk),
        ("IDENTITY_PROVIDER", "switch-identity", state.identity_provider,
         settings.identity_provider),
    )  # fmt: skip
    differences = [
        f"CSDL đang dùng {name}={stored} nhưng cấu hình là {configured}. Sửa .env không chuyển "
        f"được dữ liệu: việc chuyển phải dùng lệnh {command}, bản này chưa có lệnh đó, nên chỉ "
        f"khởi động được với {name}={stored}."
        for name, command, stored, configured in pairs
        if stored != configured
    ]
    return " ".join(differences) or None


# In order: a later check may rely on what an earlier one established.
DATABASE_CHECKS: tuple[tuple[str, Check], ...] = (
    ("schema", check_schema_revision),
    ("trạng thái tích hợp", check_integration_state),
)


def require_ready(engine: Engine, settings: Settings) -> None:
    """Raise ``NotReadyError`` with the first problem. Database errors pass through."""
    with engine.connect() as connection:
        for _name, check in DATABASE_CHECKS:
            problem = check(connection, settings)
            if problem:
                raise NotReadyError(problem)
