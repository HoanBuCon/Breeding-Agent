from seed_helpers import GENERATED_COUNT, LAST_PERSONA, scalar
from sqlalchemy import Engine, text

from helpdesk.seed.spec import load_fixtures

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


def test_no_documents_are_seeded(seeded: Engine) -> None:
    assert scalar(seeded, "SELECT count(*) FROM documents") == 0
    assert scalar(seeded, "SELECT count(*) FROM document_chunks") == 0


def test_it_department_has_one_admin_and_two_agents(seeded: Engine) -> None:
    roles = scalar(
        seeded,
        "SELECT string_agg(e.role, ',' ORDER BY e.code) FROM employees e "
        "JOIN departments d ON d.id = e.department_id WHERE d.code = 'IT'",
    )
    assert roles == "it_admin,it_agent,it_agent"


def test_vietnamese_text_survives_the_round_trip(seeded: Engine) -> None:
    assert (
        scalar(seeded, "SELECT full_name FROM employees WHERE code = 'NV0001'") == "Trần Quốc Bảo"
    )
    assert scalar(seeded, "SELECT name FROM departments WHERE code = 'KTPT'") == (
        "Phòng Kỹ thuật và Phát triển sản phẩm"
    )
    with seeded.connect() as conn:
        names = dict(conn.execute(text("SELECT code, full_name FROM employees")).all())
    assert all(names[p.code] == p.name for p in load_fixtures().personas)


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


def test_every_department_has_an_active_head_of_its_own(seeded: Engine) -> None:
    query = (
        "SELECT count(*) FROM departments d JOIN employees e ON e.id = d.head_employee_id "
        "WHERE e.department_id = d.id AND e.employment_status = 'active'"
    )
    assert scalar(seeded, query) == DEPARTMENT_COUNT


def test_only_the_director_has_no_manager(seeded: Engine) -> None:
    assert scalar(
        seeded, "SELECT string_agg(code, ',') FROM employees WHERE manager_id IS NULL"
    ) == ("NV0001")


def test_resource_owners_belong_to_the_resource_department_unless_documented(
    seeded: Engine,
) -> None:
    with seeded.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT r.code, r.department_id, e.department_id, d.code "
                "FROM resources r JOIN employees e ON e.id = r.owner_employee_id "
                "JOIN departments d ON d.id = e.department_id"
            )
        ).all()
    for code, resource_department, owner_department, owner_department_code in rows:
        if resource_department is None:
            assert owner_department_code == "IT", code
        else:
            assert resource_department == owner_department, code
    terminated_owner = scalar(
        seeded,
        "SELECT r.code FROM resources r JOIN employees e ON e.id = r.owner_employee_id "
        "WHERE e.employment_status = 'terminated'",
    )
    assert terminated_owner == "KTPT-REPO"


def test_each_resource_has_its_own_group_and_both_sensitivities_exist(seeded: Engine) -> None:
    assert scalar(seeded, "SELECT count(DISTINCT access_group_id) FROM resources") == RESOURCE_COUNT
    assert scalar(seeded, "SELECT count(DISTINCT sensitivity) FROM resources") == 2


def test_catalogue_covers_every_policy_and_hardware_rules(seeded: Engine) -> None:
    with seeded.connect() as conn:
        policies = set(conn.execute(text("SELECT DISTINCT policy FROM catalog_items")).scalars())
    assert policies == {"allowed", "approval_required", "banned"}
    assert (
        scalar(
            seeded,
            "SELECT count(*) FROM catalog_items WHERE kind = 'hardware' AND limit_group IS NULL",
        )
        == 0
    )
    assert (
        scalar(
            seeded,
            "SELECT count(*) FROM catalog_items WHERE kind = 'hardware' "
            "AND policy = 'approval_required' AND owner_employee_id IS NULL",
        )
        == 0
    )
    assert (
        scalar(
            seeded,
            "SELECT count(DISTINCT limit_group) FROM catalog_items WHERE code LIKE 'HW-MONITOR-%'",
        )
        == 1
    )
