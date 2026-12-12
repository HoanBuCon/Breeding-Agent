# ruff: noqa: S608  # the concatenated parts are module constants, never input
"""Every intended state of SRS section 5 exists on exactly the persona the fixtures say."""

from datetime import timedelta

import pytest
from seed_helpers import GENERATED_COUNT, LAST_PERSONA, NOW, persona_codes, scalar
from sqlalchemy import Engine, text

from helpdesk.seed.spec import load_fixtures

_EMPLOYEE_ACCOUNT = "FROM employees e JOIN accounts a ON a.employee_id = e.id "
_DEPARTMENT_HEAD = "FROM departments d JOIN employees e ON e.id = d.head_employee_id "
_OWNED_RESOURCE = "FROM resources r JOIN employees e ON e.id = r.owner_employee_id "
_HAS_MEMBERSHIP_IN_OTHER_DEPARTMENT = (
    "EXISTS (SELECT 1 FROM group_memberships m JOIN groups g ON g.id = m.group_id "
    "WHERE m.account_id = a.id AND g.kind = 'department_default' "
    "AND g.department_id <> e.department_id)"
)

STATE_QUERIES = {
    "locked_failed_logins": (
        "SELECT e.code " + _EMPLOYEE_ACCOUNT + "WHERE a.status = 'locked' "
        "AND a.lock_reason = 'failed_logins' AND a.locked_until > :now"
    ),
    "security_hold": (
        "SELECT e.code " + _EMPLOYEE_ACCOUNT + "WHERE a.status = 'locked' "
        "AND a.lock_reason = 'security_hold' AND a.locked_until IS NULL"
    ),
    "pre_hire": (
        "SELECT e.code " + _EMPLOYEE_ACCOUNT + "WHERE e.employment_status = 'pre_hire' "
        "AND a.status = 'not_provisioned' AND a.password_hash IS NULL AND e.start_date > :today"
    ),
    "terminated_account_active": (
        "SELECT e.code " + _EMPLOYEE_ACCOUNT + "WHERE e.employment_status = 'terminated' "
        "AND a.status = 'active' "
        "AND EXISTS (SELECT 1 FROM group_memberships m WHERE m.account_id = a.id)"
    ),
    "mover_old_access": (
        "SELECT e.code " + _EMPLOYEE_ACCOUNT + "WHERE " + _HAS_MEMBERSHIP_IN_OTHER_DEPARTMENT
    ),
    "excess_access": (
        "SELECT e.code " + _EMPLOYEE_ACCOUNT + "JOIN group_memberships m ON m.account_id = a.id "
        "JOIN resources r ON r.access_group_id = m.group_id "
        "WHERE r.department_id IS NOT NULL AND r.department_id <> e.department_id "
        "AND NOT " + _HAS_MEMBERSHIP_IN_OTHER_DEPARTMENT
    ),
    "privileged_account": "SELECT e.code " + _EMPLOYEE_ACCOUNT + "WHERE a.is_privileged",
    "no_device": (
        "SELECT e.code FROM employees e WHERE e.employment_status = 'active' "
        "AND NOT EXISTS (SELECT 1 FROM registered_devices d WHERE d.employee_id = e.id)"
    ),
    "personal_email_device": (
        "SELECT e.code FROM employees e JOIN registered_devices d ON d.employee_id = e.id "
        "WHERE d.kind = 'personal_email' AND d.is_active"
    ),
    "old_device_inactive": (
        "SELECT e.code FROM employees e JOIN registered_devices d ON d.employee_id = e.id "
        "WHERE NOT d.is_active"
    ),
    "offboarded": (
        "SELECT e.code " + _EMPLOYEE_ACCOUNT + "WHERE e.employment_status = 'terminated' "
        "AND a.status = 'disabled' AND a.disabled_at IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM group_memberships m WHERE m.account_id = a.id)"
    ),
    "inactive_resource_owner": (
        "SELECT DISTINCT e.code " + _OWNED_RESOURCE + "WHERE e.employment_status <> 'active'"
    ),
    "inactive_manager": (
        "SELECT e.code FROM employees e JOIN employees m ON m.id = e.manager_id "
        "WHERE m.employment_status <> 'active'"
    ),
    "requester_is_owner": (
        "SELECT DISTINCT e.code " + _OWNED_RESOURCE + "JOIN accounts a ON a.employee_id = e.id "
        "WHERE a.status IN ('active', 'locked') AND NOT EXISTS ("
        "SELECT 1 FROM group_memberships m "
        "WHERE m.account_id = a.id AND m.group_id = r.access_group_id)"
    ),
    "director": (
        "SELECT e.code " + _DEPARTMENT_HEAD + "WHERE d.code = 'BGD' AND e.manager_id IS NULL"
    ),
    "dept_head": "SELECT e.code " + _DEPARTMENT_HEAD + "WHERE e.role = 'dept_head'",
    "hr_head": "SELECT e.code " + _DEPARTMENT_HEAD + "WHERE d.code = 'NS' AND e.role = 'hr'",
}


@pytest.mark.parametrize("tag", sorted(STATE_QUERIES))
def test_state_exists_on_exactly_the_tagged_personas(seeded: Engine, tag: str) -> None:
    expected = {p.code for p in load_fixtures().personas if tag in p.tags}
    assert expected, f"no persona is tagged {tag}"
    actual = persona_codes(seeded, STATE_QUERIES[tag], now=NOW, today=NOW.date())
    assert actual == expected


def test_every_tag_used_in_the_fixtures_has_a_database_check() -> None:
    used = {tag for p in load_fixtures().personas for tag in p.tags}
    assert used == set(STATE_QUERIES)


def test_state_details_are_relative_to_the_clock(seeded: Engine) -> None:
    with seeded.connect() as conn:
        lock = conn.execute(
            text(
                "SELECT a.locked_until, a.failed_login_count FROM accounts a "
                "JOIN employees e ON e.id = a.employee_id WHERE e.code = 'NV0013'"
            )
        ).one()
        pre_hire_start = conn.execute(
            text("SELECT start_date FROM employees WHERE code = 'NV0019'")
        ).scalar()
        left_on = conn.execute(
            text("SELECT end_date FROM employees WHERE code = 'NV0018'")
        ).scalar()
    assert lock == (NOW + timedelta(minutes=12), 5)
    assert pre_hire_start == (NOW + timedelta(days=10)).date()
    assert left_on == (NOW - timedelta(days=12)).date()


def test_generated_people_carry_no_special_state(seeded: Engine) -> None:
    plain = (
        "SELECT count(*) " + _EMPLOYEE_ACCOUNT + "WHERE e.code > :last "
        "AND e.employment_status = 'active' AND a.status = 'active' AND NOT a.is_privileged "
        "AND a.locked_until IS NULL AND a.password_hash IS NOT NULL "
        "AND EXISTS (SELECT 1 FROM registered_devices d WHERE d.employee_id = e.id AND d.is_active)"
    )
    assert scalar(seeded, plain, last=LAST_PERSONA) == GENERATED_COUNT
    first_generated = scalar(
        seeded, "SELECT min(code) FROM employees WHERE code > :last", last=LAST_PERSONA
    )
    assert first_generated == "NV0032"
