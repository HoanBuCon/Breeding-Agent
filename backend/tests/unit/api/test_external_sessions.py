"""Portal sessions over an external sign-in (FR-IDP-08, FR-IDP-09)."""

from datetime import timedelta

import pytest
from fake_sign_in import FakeSignIn

from helpdesk.api.external_sessions import (
    LOGIN_LIFETIME,
    ExternalSessions,
    safe_return_path,
)
from helpdesk.core.clock import FrozenClock
from helpdesk.core.directory import TemporaryDirectoryError
from helpdesk.core.rng import SeededRng

MINUTE = timedelta(minutes=1)


@pytest.fixture
def provider() -> FakeSignIn:
    provider = FakeSignIn()
    provider.add("sub-1", "NV0001")
    return provider


@pytest.fixture
def sessions(provider: FakeSignIn, frozen_clock: FrozenClock) -> ExternalSessions:
    return ExternalSessions(
        provider,
        frozen_clock,
        SeededRng(1),
        public_url="http://portal.test/",
        max_age_seconds=3600,
    )


def signed_in(sessions: ExternalSessions, clock: FrozenClock) -> str:
    return sessions.open(
        employee_id=1,
        employee_code="NV0001",
        password_stamp=0,
        subject="sub-1",
        refresh_token="refresh-1",
        password_set_at=1000,
        checked_at=clock.now(),
    )


@pytest.mark.parametrize(
    ("value", "kept"),
    [
        ("/tickets/TK-1?tab=1", True),
        ("https://evil.example", False),
        ("//evil.example", False),
        ("/\\evil.example", False),
        ("/\t/evil.example", False),
    ],
)
def test_only_a_path_of_the_application_is_returned_to(value: str, kept: bool) -> None:
    assert safe_return_path(value) == (value if kept else "/")


@pytest.mark.parametrize("problem", ["other_browser", "used", "expired"])
def test_an_answer_counts_once_in_the_browser_that_asked_and_in_time(
    sessions: ExternalSessions, frozen_clock: FrozenClock, problem: str
) -> None:
    url, browser = sessions.begin("/tickets")
    state = url.split("state=")[1].split("&")[0]
    if problem == "used":
        assert sessions.take(state, browser) is not None
    if problem == "expired":
        frozen_clock.advance(LOGIN_LIFETIME)

    assert sessions.take(state, "another" if problem == "other_browser" else browser) is None


@pytest.mark.parametrize("change", ["disabled", "sessions_ended", "new_password"])
def test_a_change_over_there_ends_the_session_when_it_is_checked(
    sessions: ExternalSessions, provider: FakeSignIn, frozen_clock: FrozenClock, change: str
) -> None:
    session_id = signed_in(sessions, frozen_clock)
    if change == "disabled":
        provider.disable("sub-1")
    elif change == "sessions_ended":
        provider.sessions_over = True
    else:
        provider.change_password("sub-1")
    frozen_clock.advance(3 * MINUTE)
    assert sessions.current(session_id) is not None

    frozen_clock.advance(MINUTE)

    assert sessions.current(session_id) is None
    assert provider.ended == ["refresh-1"]  # the single sign-on goes with it


def test_a_session_that_cannot_be_checked_is_not_used_past_five_minutes(
    sessions: ExternalSessions, provider: FakeSignIn, frozen_clock: FrozenClock
) -> None:
    session_id = signed_in(sessions, frozen_clock)
    provider.failure = TemporaryDirectoryError("down")

    frozen_clock.advance(4 * MINUTE)
    assert sessions.current(session_id) is not None
    frozen_clock.advance(MINUTE)
    assert sessions.current(session_id) is None

    provider.failure = None
    assert sessions.current(session_id) is None
