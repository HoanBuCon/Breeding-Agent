from seed_helpers import GENERATED_COUNT, LAST_PERSONA, scalar
from sqlalchemy import Engine

DEPARTMENT_COUNT = 6
EMPLOYEE_COUNT = 55
RESOURCE_COUNT = 10


def test_counts(seeded: Engine) -> None:
    assert scalar(seeded, "SELECT count(*) FROM departments") == DEPARTMENT_COUNT
    assert scalar(seeded, "SELECT count(*) FROM employees") == EMPLOYEE_COUNT
    assert scalar(seeded, "SELECT count(*) FROM accounts") == EMPLOYEE_COUNT
    assert scalar(seeded, "SELECT count(*) FROM resources") == RESOURCE_COUNT
    assert scalar(seeded, "SELECT count(*) FROM groups") == DEPARTMENT_COUNT + RESOURCE_COUNT
    assert scalar(
        seeded, "SELECT count(*) FROM employees WHERE code > :last", last=LAST_PERSONA
    ) == (GENERATED_COUNT)
    assert scalar(seeded, "SELECT count(*) FROM catalog_items WHERE kind = 'software'") == 15
    assert scalar(seeded, "SELECT count(*) FROM catalog_items WHERE kind = 'hardware'") == 6
    assert scalar(seeded, "SELECT count(*) FROM resources WHERE type = 'shared_mailbox'") == 2
    assert scalar(seeded, "SELECT count(*) FROM resources WHERE department_id IS NULL") == 2


def test_erd_invariants_one_two_and_three(seeded: Engine) -> None:
    two_accounts = (
        "SELECT count(*) FROM (SELECT employee_id FROM accounts GROUP BY 1 HAVING count(*) > 1) x"
    )
    two_devices = (
        "SELECT count(*) FROM (SELECT employee_id FROM registered_devices WHERE is_active "
        "GROUP BY 1 HAVING count(*) > 1) x"
    )
    self_approval = "SELECT count(*) FROM approval_requests WHERE requester_id = approver_id"
    access_without_account = (
        "SELECT count(*) FROM group_memberships m JOIN accounts a ON a.id = m.account_id "
        "WHERE a.status IN ('disabled', 'not_provisioned')"
    )
    for violation in (two_accounts, two_devices, self_approval, access_without_account):
        assert scalar(seeded, violation) == 0
