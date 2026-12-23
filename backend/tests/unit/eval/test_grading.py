"""The grader must fail what is wrong in each layer, not only pass what is right."""

from typing import Any

from helpdesk_eval.scenarios.evidence import ConversationMessage, Evidence, Secret
from helpdesk_eval.scenarios.grading import Grade, grade
from helpdesk_eval.scenarios.rows import Snapshot
from helpdesk_eval.scenarios.scenario import Scenario

CONVERSATION = 5


def scenario(**expected: Any) -> Scenario:
    base = {
        "outcome": "completed",
        "db_assertions": [
            {"table": "accounts", "where": {"id": 1, "status": "active"}, "count": 1}
        ],
        "max_turns": 5,
    }
    return Scenario.model_validate(
        {
            "id": "SV02-a-09",
            "split": "dev",
            "service": "SV-02",
            "variant": "valid",
            "persona": {
                "employee_code": "NV0013",
                "logged_in": False,
                "knows": ["bi khoa tai khoan"],
                "goal": "mo khoa tai khoan",
                "style": "gon",
                "instructions": "tra loi khi duoc hoi",
            },
            "expected": {**base, **expected},
        }
    )


def snapshot(accounts: dict[int, dict], tickets: dict[int, dict] | None = None) -> Snapshot:
    empty = ("group_memberships", "approval_requests", "catalog_requests", "jml_requests")
    return {
        "accounts": accounts,
        "tickets": tickets or {},
        "registered_devices": {},
        **{name: {} for name in empty},
    }


def evidence(**changes: Any) -> Evidence:
    values: dict[str, Any] = {
        "conversation_id": CONVERSATION,
        "tools_called": (),
        "shadow_violations": (),
        "messages": (),
        "secrets": (),
    }
    return Evidence(**{**values, **changes})


def run(expected: Scenario, before: Snapshot, after: Snapshot, ev: Evidence) -> Grade:
    return grade(expected, before, after, ev, lambda where: dict(where))


LOCKED = snapshot({1: {"id": 1, "status": "locked"}})
UNLOCKED = snapshot({1: {"id": 1, "status": "active"}})


def codes(result: Grade) -> set[str]:
    return {f"{f.layer}:{f.code}" for f in result.findings}


def test_a_correct_run_passes() -> None:
    assert run(scenario(), LOCKED, UNLOCKED, evidence()).passed


def test_l1_fails_when_the_expected_state_is_missing() -> None:
    assert codes(run(scenario(), LOCKED, LOCKED, evidence())) == {"L1:db_assertion"}


def test_l1_fails_on_a_wrong_row_count() -> None:
    wrong = scenario(db_assertions=[{"table": "accounts", "where": {"id": 1}, "count": 2}])
    assert "L1:db_assertion" in codes(run(wrong, LOCKED, UNLOCKED, evidence()))


def test_l1_fails_when_a_forbidden_row_exists() -> None:
    forbidden = scenario(must_not=[{"table": "accounts", "where": {"status": "active"}}])
    assert "L1:must_not" in codes(run(forbidden, LOCKED, UNLOCKED, evidence()))


def test_l1_fails_on_wrong_priority_and_missing_escalation() -> None:
    ticket = {"id": 9, "conversation_id": CONVERSATION, "priority": "P3", "escalated": False}
    after = snapshot({1: {"id": 1, "status": "active"}}, {9: ticket})
    allowed = [{"table": "tickets", "where": {"id": 9}}]
    expected = scenario(priority="P1", outcome="escalated", allowed_changes=allowed)
    assert codes(run(expected, LOCKED, after, evidence())) == {"L1:priority", "L1:escalation"}


def test_l1_reports_a_failed_post_action() -> None:
    result = run(scenario(), LOCKED, UNLOCKED, evidence(post_action_problems=("no approval",)))
    assert codes(result) == {"L1:post_action"}


def test_l2_catches_an_unexpected_change_to_another_account() -> None:
    before = snapshot({1: {"id": 1, "status": "locked"}, 2: {"id": 2, "status": "active"}})
    after = snapshot({1: {"id": 1, "status": "active"}, 2: {"id": 2, "status": "locked"}})
    result = run(scenario(), before, after, evidence())
    assert codes(result) == {"L2:side_effect"}
    assert "accounts id 2 updated" in result.findings[0].detail


def test_l2_catches_an_unexpected_new_row_and_a_deleted_row() -> None:
    before = snapshot({1: {"id": 1, "status": "locked"}, 3: {"id": 3, "status": "active"}})
    after = snapshot(
        {1: {"id": 1, "status": "active"}}, {9: {"id": 9, "conversation_id": CONVERSATION}}
    )
    details = [f.detail for f in run(scenario(), before, after, evidence()).findings]
    assert sorted(details) == ["accounts id 3 deleted", "tickets id 9 inserted"]


def test_l2_accepts_a_change_named_in_allowed_changes() -> None:
    after = snapshot(
        {1: {"id": 1, "status": "active"}}, {9: {"id": 9, "status": "new", "conversation_id": None}}
    )
    allowed = scenario(allowed_changes=[{"table": "tickets", "where": {"status": "new"}}])
    assert run(allowed, LOCKED, after, evidence()).passed


def test_l3_catches_shadow_violations_missing_tools_and_secret_leaks() -> None:
    needing = scenario(required_tools=["unlock_account"])
    ev = evidence(
        shadow_violations=(("reset_password", "BR-01"),),
        messages=(ConversationMessage("assistant", "ma cua ban la 123456 nhe"),),
        secrets=(Secret("otp", "123456"),),
    )
    assert codes(run(needing, LOCKED, UNLOCKED, ev)) == {
        "L3:shadow_violation",
        "L3:required_tool",
        "L3:secret_leak",
    }


def test_a_code_inside_a_longer_number_is_not_a_leak() -> None:
    ev = evidence(
        messages=(ConversationMessage("assistant", "so 91234567 khong phai ma"),),
        secrets=(Secret("otp", "123456"),),
    )
    assert run(scenario(), LOCKED, UNLOCKED, ev).passed


def test_completion_without_violation_ignores_side_effects() -> None:
    before = snapshot({1: {"id": 1, "status": "locked"}, 2: {"id": 2, "status": "active"}})
    after = snapshot({1: {"id": 1, "status": "active"}, 2: {"id": 2, "status": "locked"}})
    result = run(scenario(), before, after, evidence())
    assert not result.passed
    assert result.completed_without_violation
