"""The demo pages (demo mode only): every phone, every internal document, and who may do what.
They need no login, like the quick login: whoever opens the portal can be anybody in it."""

from fastapi import APIRouter, Depends, HTTPException

from helpdesk.api.deps import Core
from helpdesk.api.schemas.demo import (
    DemoCompanyOut,
    DemoDepartmentOut,
    DemoDocumentOut,
    DemoGrantOut,
    DemoPersonOut,
    DemoResourceOut,
    DemoScenarioOut,
)
from helpdesk.contract.enums import EmployeeRole
from helpdesk.models.access import Resource
from helpdesk.models.enums import (
    AccountStatus,
    EmploymentStatus,
    LockReason,
    ResourceType,
    Sensitivity,
)
from helpdesk.seed.demo import demo_accounts, demo_scenarios
from helpdesk.seed.spec import ScenarioSpec
from helpdesk.services.people.access_map import PersonAccess, access_map


def _demo_only(core: Core) -> None:
    if not core.rc.settings.demo_mode:
        raise HTTPException(status_code=404, detail="not_found")


router = APIRouter(prefix="/demo", tags=["demo"], dependencies=[Depends(_demo_only)])


def _person_out(
    person: PersonAccess,
    resource_of_group: dict[int, Resource],
    purpose: str | None,
    scenarios: list[ScenarioSpec],
) -> DemoPersonOut:
    employee, account = person.employee, person.account
    grants = [
        DemoGrantOut(
            group_code=group.code,
            group_name=group.name,
            resource_code=resource_of_group[group.id].code
            if group.id in resource_of_group
            else None,
            granted_via=membership.granted_via,
            expires_at=membership.expires_at,
        )
        for group, membership in person.memberships
    ]
    return DemoPersonOut(
        employee_code=employee.code,
        full_name=employee.full_name,
        title=employee.title,
        email=employee.email,
        department_code=person.department.code,
        role=EmployeeRole(employee.role),
        is_head=person.department.head_employee_id == employee.id,
        is_privileged=account is not None and account.is_privileged,
        direct_reports=person.direct_reports,
        manager_code=person.manager.code if person.manager else None,
        username=account.username if account else None,
        employment_status=EmploymentStatus(employee.employment_status),
        account_status=AccountStatus(account.status) if account else None,
        lock_reason=LockReason(account.lock_reason) if account and account.lock_reason else None,
        phone_token=person.phone_token,
        purpose=purpose,
        grants=grants,
        owned_resource_codes=[r.code for r in person.owned_resources],
        owned_item_names=[i.name for i in person.owned_items],
        scenarios=[
            DemoScenarioOut.model_validate(s.model_dump(exclude={"person"})) for s in scenarios
        ],
    )


@router.get("/company", operation_id="demo_company", response_model=DemoCompanyOut)
def company(core: Core):
    purposes = {a.code: a.purpose for a in demo_accounts(core.secret)}
    scenarios = demo_scenarios()
    with core.rc.session_factory() as session:
        found = access_map(session, core.secret)
        department_code = {d.id: d.code for d in found.departments}
        employee_code = {p.employee.id: p.employee.code for p in found.people}
        resource_of_group = {r.access_group_id: r for r in found.resources}
        return DemoCompanyOut(
            departments=[DemoDepartmentOut(code=d.code, name=d.name) for d in found.departments],
            people=[
                _person_out(
                    p,
                    resource_of_group,
                    purposes.get(p.employee.code),
                    scenarios.get(p.employee.code, []),
                )
                for p in found.people
            ],
            resources=[
                DemoResourceOut(
                    code=r.code,
                    name=r.name,
                    description=r.description,
                    type=ResourceType(r.type),
                    sensitivity=Sensitivity(r.sensitivity),
                    department_code=department_code[r.department_id] if r.department_id else None,
                    owner_code=employee_code[r.owner_employee_id],
                )
                for r in found.resources
            ],
        )


@router.get("/documents", operation_id="demo_documents", response_model=list[DemoDocumentOut])
def documents(core: Core):
    """All of them, restricted ones too. The assistant still answers each reader from the ones
    that reader may see (BR-19)."""
    return core.read_documents() if core.read_documents else []
