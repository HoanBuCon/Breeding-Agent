"""What must be true of the database before a process works on it: the schema is at the latest
revision (FR-PLT-01) and the combination of systems it was set up for matches the settings
(FR-PLT-03). Read only."""

from collections.abc import Callable

from sqlalchemy import Connection, Engine, select

from helpdesk.core.config import IdentityProvider, Settings
from helpdesk.core.errors import DomainError
from helpdesk.core.table_group import TableGroup
from helpdesk.models.integration import IntegrationState
from helpdesk.models.schema import CORE_TABLES

# Returns what is wrong, or None. The message never holds a secret.
Check = Callable[[Connection, Settings], str | None]

_UPGRADE_HINT = "Chạy: helpdesk-admin upgrade-db"


class NotReadyError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__("not_ready", message)


def revision_problem(connection: Connection, group: TableGroup) -> str | None:
    revision = group.current_revision(connection)
    if revision == group.head_revision():
        return None
    if revision is None:
        return f"CSDL chưa ghi số phiên bản schema. {_UPGRADE_HINT}"
    if group.is_known_revision(revision):
        return f"Schema của CSDL đã cũ (revision {revision}). {_UPGRADE_HINT}"
    return f"CSDL ở revision {revision} mà bản mã này không biết. Cập nhật mã nguồn."


def check_schema_revision(connection: Connection, _settings: Settings) -> str | None:
    return revision_problem(connection, CORE_TABLES)


def check_integration_state(connection: Connection, settings: Settings) -> str | None:
    state = connection.execute(
        select(IntegrationState.ticket_desk, IntegrationState.identity_provider)
    ).one_or_none()
    if state is None:
        return "Bảng integration_state không có dòng trạng thái."
    pairs = (
        (
            "TICKET_DESK",
            state.ticket_desk,
            settings.ticket_desk,
            "phải dùng lệnh helpdesk-admin switch-desk --to "
            f"{settings.ticket_desk} (dừng API và worker trước)",
        ),
        (
            "IDENTITY_PROVIDER",
            state.identity_provider,
            settings.identity_provider,
            "phải dùng lệnh helpdesk-admin switch-identity --to "
            f"{settings.identity_provider} (dừng API và worker trước)",
        ),
    )
    differences = [
        f"CSDL đang dùng {name}={stored} nhưng cấu hình là {configured}. Sửa .env không chuyển "
        f"được dữ liệu: việc chuyển {how}. Chưa chuyển thì chỉ khởi động được với {name}={stored}."
        for name, stored, configured, how in pairs
        if stored != configured
    ]
    return " ".join(differences) or None


def portal_problem(settings: Settings) -> str | None:
    """Why the web portal cannot run with these settings; the worker and the terminal chat can."""
    if settings.identity_provider is IdentityProvider.SIMULATED:
        return None
    if problems := settings.portal_sign_in_problems():
        return (
            f"IDENTITY_PROVIDER={settings.identity_provider}: cổng web chưa cấu hình được đăng "
            f"nhập qua hệ thống đó: {'; '.join(problems)}."
        )
    return None


# In order: a later check may rely on what an earlier one established.
DATABASE_CHECKS: tuple[tuple[str, Check], ...] = (
    ("schema", check_schema_revision),
    ("trạng thái tích hợp", check_integration_state),
)


def require_portal(settings: Settings) -> None:
    """Raise ``NotReadyError`` when the web portal must not start."""
    if problem := portal_problem(settings):
        raise NotReadyError(problem)


def require_ready(engine: Engine, settings: Settings) -> None:
    """Raise ``NotReadyError`` with the first problem. Database errors pass through."""
    with engine.connect() as connection:
        for _name, check in DATABASE_CHECKS:
            problem = check(connection, settings)
            if problem:
                raise NotReadyError(problem)


def require_directory(settings: Settings, has_directory: bool) -> None:
    """Without the adapter, changes would be made on the copy in this database only."""
    if settings.identity_provider is not IdentityProvider.SIMULATED and not has_directory:
        raise NotReadyError(
            f"IDENTITY_PROVIDER={settings.identity_provider}: tiến trình này không được dựng kèm "
            "adapter. Chạy API bằng helpdesk.server:app."
        )
