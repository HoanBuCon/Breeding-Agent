"""Sign-in through the external account system (FR-IDP-08). Both endpoints are pages the browser
itself opens, so they answer with redirects, and a failure comes back to the login page as a
fixed code: nothing from the address is shown or logged."""

import logging
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse

from helpdesk.api.deps import AppCore, Core, anonymous_context, transaction
from helpdesk.api.external_sessions import ExternalSessions, StartedLogin
from helpdesk.api.security import SESSION_COOKIE, set_http_only_cookie
from helpdesk.core.directory import DirectoryError, DirectoryRejectedError
from helpdesk.services.integration import portal_login
from helpdesk.services.integration.identity_operations import IdentityOperations

LOGIN_COOKIE = "hd_login"
_LOGIN_COOKIE_SECONDS = 600
_LOGIN_PAGE = "/login"
_NEXT_PAGE = 303

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/oidc", tags=["auth"], include_in_schema=False)


def _sessions(core: AppCore) -> ExternalSessions:
    if core.external is None:
        raise HTTPException(status_code=404, detail="not_found")
    return core.external


def _refused(reason: str) -> RedirectResponse:
    response = RedirectResponse(
        f"{_LOGIN_PAGE}?{urlencode({'login_error': reason})}", status_code=_NEXT_PAGE
    )
    response.delete_cookie(LOGIN_COOKIE, path="/")
    return response


@router.get("/start")
def start(core: Core, return_to: Annotated[str | None, Query(max_length=2000)] = None) -> Response:
    url, browser_token = _sessions(core).begin(return_to)
    response = RedirectResponse(url, status_code=_NEXT_PAGE)
    set_http_only_cookie(
        response,
        LOGIN_COOKIE,
        browser_token,
        max_age=_LOGIN_COOKIE_SECONDS,
        secure=core.api.cookie_secure,
    )
    return response


@router.get("/callback")
def callback(
    request: Request,
    core: Core,
    state: Annotated[str, Query(max_length=200)] = "",
    code: Annotated[str, Query(max_length=4000)] = "",
) -> Response:
    sessions = _sessions(core)
    started = sessions.take(state, request.cookies.get(LOGIN_COOKIE, ""))
    if started is None:
        return _refused("expired")
    if not code:
        return _refused("cancelled")
    try:
        return _sign_in(request, core, sessions, started, code)
    except DirectoryRejectedError as error:
        logger.warning("sign-in refused", extra={"reason": error.code})
        return _refused("failed")
    except DirectoryError as error:
        logger.warning("sign-in failed", extra={"reason": error.code})
        return _refused("unavailable")


def _sign_in(
    request: Request,
    core: AppCore,
    sessions: ExternalSessions,
    started: StartedLogin,
    code: str,
) -> Response:
    provider = sessions.provider
    # Before anything is read, so the five minutes start no later than the facts.
    checked_at = core.rc.clock.now()
    tokens = provider.redeem(
        code=code,
        code_verifier=started.code_verifier,
        redirect_uri=sessions.redirect_uri,
        nonce=started.nonce,
    )
    identity = provider.identity(tokens.subject)
    holders = (
        provider.holders_of_code(identity.employee_codes[0])
        if len(identity.employee_codes) == 1
        else frozenset()
    )
    operations = IdentityOperations.of(core.rc, core.policy)
    assert operations is not None  # noqa: S101 - external sign-in comes with an adapter
    with transaction(core) as session:
        result = portal_login.sign_in(
            session,
            anonymous_context(core, request),
            subject=tokens.subject,
            identity=identity,
            holders=holders,
            read_at=checked_at,
            operations=operations,
            policy=core.policy,
            clock=core.rc.clock,
        )
    if result.status != "ok" or result.employee_id is None:
        # Otherwise the browser stays signed in over there as the refused account.
        sessions.end_sign_in(tokens.refresh_token)
        return _refused(result.status)
    # Not ended over there: a browser that signs in again keeps one sign-in for both sessions.
    sessions.forget(request.cookies.get(SESSION_COOKIE, ""))
    session_id = sessions.open(
        employee_id=result.employee_id,
        employee_code=result.employee_code,
        password_stamp=result.password_stamp,
        subject=tokens.subject,
        refresh_token=tokens.refresh_token,
        password_set_at=identity.password_set_at,
        checked_at=checked_at,
    )
    response = RedirectResponse(started.return_to, status_code=_NEXT_PAGE)
    response.delete_cookie(LOGIN_COOKIE, path="/")
    set_http_only_cookie(
        response,
        SESSION_COOKIE,
        session_id,
        max_age=core.api.session_max_age_seconds,
        secure=core.api.cookie_secure,
    )
    return response
