"""Login, logout, password change and the demo shortcuts (FR-AUTH-01..05)."""

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy.orm import Session

from helpdesk.api.deps import (
    AppCore,
    Core,
    CurrentUser,
    LoggedInAnyPasswordState,
    anonymous_context,
    load_user,
    portal_context,
    transaction,
)
from helpdesk.api.errors import error_response
from helpdesk.api.schemas.auth import (
    ChangePasswordRequest,
    DemoAccountOut,
    DemoLoginRequest,
    LoginRequest,
    UserOut,
)
from helpdesk.api.security import SESSION_COOKIE, SessionClaims, set_http_only_cookie
from helpdesk.contract.enums import EmployeeRole
from helpdesk.core.config import TicketDesk
from helpdesk.core.errors import DomainError, UnauthenticatedError
from helpdesk.core.security import demo_phone_token
from helpdesk.policy.context import ActionContext
from helpdesk.seed.demo import demo_accounts
from helpdesk.services.identity import authentication, phone
from helpdesk.services.identity.authentication import LoginResult
from helpdesk.services.people import employee_lifecycle
from helpdesk.services.requests import access_holders, approval_views
from helpdesk.services.state_view import stored_ticket_desk

router = APIRouter(prefix="/auth", tags=["auth"])

_REFUSALS: dict[str, tuple[int, str, str]] = {
    "invalid_credentials": (401, "invalid_credentials", "Sai tên đăng nhập hoặc mật khẩu."),
    "locked": (
        403,
        "account_locked",
        "Tài khoản đang bị khóa. Bạn có thể trò chuyện với IT để được mở khóa.",
    ),
    "disabled": (403, "account_disabled", "Tài khoản đã bị vô hiệu hóa."),
    "denied": (403, "login_denied", "Không đăng nhập được lúc này."),
    "throttled": (
        429,
        "too_many_attempts",
        "Có quá nhiều lần đăng nhập sai từ mạng của bạn. Vui lòng thử lại sau ít phút.",
    ),
}
_PASSWORD_REFUSALS: dict[str, tuple[int, str, str]] = {
    "wrong_current_password": (403, "wrong_current_password", "Mật khẩu hiện tại chưa đúng."),
    "locked": _REFUSALS["locked"],
    "denied": _REFUSALS["denied"],
}


def _require_demo(core: AppCore) -> None:
    if not core.rc.settings.demo_mode:
        raise HTTPException(status_code=404, detail="not_found")


def _require_own_passwords(core: AppCore) -> None:
    """With an external sign-in there is no local password and no quick login (FR-IDP-11)."""
    if core.external is not None:
        raise HTTPException(status_code=404, detail="not_found")


def _set_session_cookie(response: Response, core: AppCore, claims: SessionClaims) -> None:
    set_http_only_cookie(
        response,
        SESSION_COOKIE,
        core.sessions.encode(claims),
        max_age=core.api.session_max_age_seconds,
        secure=core.api.cookie_secure,
    )


def user_out(session: Session, ctx: ActionContext, user: CurrentUser) -> UserOut:
    return UserOut(
        employee_code=user.employee_code,
        full_name=user.full_name,
        title=user.title,
        department_code=user.department_code,
        department_name=user.department_name,
        role=EmployeeRole(user.role),
        is_it_staff=user.is_it_staff,
        must_change_password=user.must_change_password,
        pending_approvals=approval_views.count_pending_for(session, ctx),
        department_pending=approval_views.count_department_pending(session, ctx),
        owns_resources=access_holders.owns_resources(session, ctx),
        can_manage_people=employee_lifecycle.can_manage_people(session, ctx),
        ticket_desk=TicketDesk(stored_ticket_desk(session)),
    )


def _signed_in(
    core: AppCore, request: Request, response: Response, session: Session, result: LoginResult
) -> UserOut | Response:
    """Turn a login result into the answer: the person and the cookie, or the refusal."""
    if result.status != "ok" or result.employee_id is None:
        status, code, message = _REFUSALS[result.status]
        return error_response(status, code, message)
    user = load_user(session, result.employee_id, result.password_stamp)
    if user is None:
        return error_response(*_REFUSALS["invalid_credentials"])
    _set_session_cookie(response, core, SessionClaims(user.employee_id, user.password_stamp))
    return user_out(session, portal_context(session, core, request, user), user)


@router.post("/login", operation_id="auth_login", response_model=UserOut)
def login(body: LoginRequest, request: Request, response: Response, core: Core):
    """User name and password. Five wrong passwords lock the account for 15 minutes."""
    _require_own_passwords(core)
    with transaction(core) as session:
        result = authentication.login(
            session,
            anonymous_context(core, request),
            username=body.username,
            password=body.password,
            policy=core.policy,
            clock=core.rc.clock,
        )
        return _signed_in(core, request, response, session, result)


@router.get(
    "/demo-accounts", operation_id="auth_demo_accounts", response_model=list[DemoAccountOut]
)
def list_demo_accounts(core: Core):
    """The persona accounts with their phone-page tokens. Only in demo mode. A token is listed
    while a device answers to it: onboarding registers one, offboarding deactivates it."""
    _require_demo(core)
    accounts = demo_accounts(core.secret)
    tokens = {a.code: demo_phone_token(core.secret, a.code) for a in accounts}
    with core.rc.session_factory() as session:
        reachable = phone.reachable_tokens(session, list(tokens.values()))
    return [
        DemoAccountOut(
            employee_code=account.code,
            username=account.username,
            full_name=account.full_name,
            role=EmployeeRole(account.role),
            purpose=account.purpose,
            phone_token=tokens[account.code] if tokens[account.code] in reachable else None,
        )
        for account in accounts
    ]


@router.post("/demo-login", operation_id="auth_demo_login", response_model=UserOut)
def demo_login(body: DemoLoginRequest, request: Request, response: Response, core: Core):
    """Login as a persona without a password. Only in demo mode; a locked account stays locked."""
    _require_demo(core)
    _require_own_passwords(core)
    if body.employee_code.strip().upper() not in {a.code for a in demo_accounts(core.secret)}:
        raise HTTPException(status_code=404, detail="not_found")
    with transaction(core) as session:
        result = authentication.login_as_demo(
            session,
            anonymous_context(core, request),
            employee_code=body.employee_code,
            policy=core.policy,
            clock=core.rc.clock,
        )
        return _signed_in(core, request, response, session, result)


@router.post("/demo-reset", operation_id="auth_demo_reset", status_code=204)
def demo_reset(core: Core) -> None:
    """Put the demo database back as it was first built. Everybody's changes are lost. It exists
    only on the server of ``make try``, and there needs no login, like the quick login: whoever
    opens the page can be anybody in it."""
    if core.reset_demo is None:
        raise HTTPException(status_code=404, detail="not_found")
    if not core.demo_reset_lock.acquire(blocking=False):
        raise DomainError("demo_reset_running", "Dữ liệu demo đang được đặt lại. Hãy chờ xong.")
    try:
        core.reset_demo()
    finally:
        core.demo_reset_lock.release()


@router.post("/logout", operation_id="auth_logout", status_code=204)
def logout(request: Request, response: Response, core: Core) -> None:
    """Drops the cookie of this browser. A session of its own is stateless, so a copied cookie
    stays valid until it expires or the password changes; an external sign-in is ended over there
    and its cookie stops working."""
    if core.external is not None:
        core.external.close(request.cookies.get(SESSION_COOKIE, ""))
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", operation_id="auth_me", response_model=UserOut)
def me(request: Request, core: Core, user: LoggedInAnyPasswordState) -> UserOut:
    with transaction(core) as session:
        return user_out(session, portal_context(session, core, request, user), user)


@router.post("/change-password", operation_id="auth_change_password", response_model=UserOut)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    core: Core,
    user: LoggedInAnyPasswordState,
):
    """Set a new password. Required while ``must_change_password`` is set (FR-AUTH-05). The
    session cookie is issued again because the old one dies with the old password."""
    _require_own_passwords(core)
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = authentication.change_own_password(
            session,
            ctx,
            current_password=body.current_password,
            new_password=body.new_password,
            policy=core.policy,
            clock=core.rc.clock,
        )
        if result.status != "ok":
            return error_response(*_PASSWORD_REFUSALS[result.status])
        refreshed = load_user(session, user.employee_id, result.password_stamp)
        if refreshed is None:
            raise UnauthenticatedError("not_authenticated", "Phiên đăng nhập không còn hiệu lực.")
        _set_session_cookie(
            response, core, SessionClaims(refreshed.employee_id, refreshed.password_stamp)
        )
        return user_out(session, ctx, refreshed)
