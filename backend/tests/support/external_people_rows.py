"""``External`` over the company with HR and a new hire: joiner, mover, leaver and the
administrator's unlock, called through the portal endpoints as the web server does."""

from types import SimpleNamespace
from typing import Any

from access_rows import AccessWorld
from external_rows import External
from fake_directory import Stored
from people_rows import ALICE_GROUPS, PeopleWorld, build_people_world, groups_of
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from helpdesk.api.routers import desk as desk_router
from helpdesk.api.routers import people as people_router
from helpdesk.api.schemas.desk import ChangeStatusRequest, UnlockRequest
from helpdesk.api.schemas.people import OnboardRequest, TransferRequest
from helpdesk.models.catalog import JmlRequest
from helpdesk.models.enums import TicketStatus
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.org import Account, Department, Employee

NEWCOMER_USERNAME = "nv0302"
NEWCOMER_PHONE = "0900000302"


class ExternalPeople(External):
    people: PeopleWorld

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        for employee, codes in ((self.alice, ALICE_GROUPS), (self.people.hr, [])):
            account = self.account(employee)
            self.directory.accounts[account.username] = Stored(
                groups=set(codes), employee_code=employee.code
            )

    def build_world(self, owner: Session) -> AccessWorld:
        self.people = build_people_world(owner)
        return self.people.access

    @property
    def newcomer(self) -> Employee:
        return self.people.newcomer

    @property
    def new_remote(self) -> Stored:
        return self.directory.accounts[NEWCOMER_USERNAME]

    def employee(self, employee: Employee) -> Employee:
        self.owner.expire_all()
        return self.owner.get_one(Employee, employee.id)

    def department_of(self, employee: Employee) -> str:
        current = self.employee(employee)
        return self.owner.get_one(Department, current.department_id).code

    def held(self, employee: Employee | None = None) -> list[str]:
        codes = groups_of(self.owner, employee or self.alice)
        self.owner.rollback()
        return codes

    def make_privileged(self, employee: Employee, *, over_there: bool = True) -> None:
        stored = self.directory.accounts.get(self.username_of(employee))
        if stored and over_there:
            stored.privileged = True
        self.owner.execute(
            update(Account).where(Account.employee_id == employee.id).values(is_privileged=True)
        )
        self.owner.commit()

    def lock_here(self, reason: str, employee: Employee | None = None) -> None:
        wanted = (employee or self.alice).id
        self.owner.execute(
            update(Account)
            .where(Account.employee_id == wanted)
            .values(status="locked", lock_reason=reason)
        )
        self.owner.commit()

    def cases(self) -> list[str]:
        return [row.kind for row in self.rows(JmlRequest)]

    def operations_of(self, kind: str) -> list[ExternalOperation]:
        return [row for row in self.rows(ExternalOperation) if row.kind == kind]

    def _web(self, employee: Employee) -> tuple[Any, Any, Any]:
        core: Any = SimpleNamespace(rc=self.rc, policy=self.policy, secret="s" * 32)
        request: Any = SimpleNamespace(state=SimpleNamespace(request_id="req-4"))
        user: Any = SimpleNamespace(employee_id=employee.id)
        return request, core, user

    def onboard(self, *, by: Employee | None = None, phone: str | None = None) -> Any:
        request, core, user = self._web(by or self.people.hr)
        body = OnboardRequest(phone_number=phone) if phone else None
        return people_router.onboard(self.newcomer.code, request, core, user, body)

    def transfer(self, department: str = "KD", *, by: Employee | None = None) -> Any:
        request, core, user = self._web(by or self.people.hr)
        body = TransferRequest(department_code=department)
        return people_router.transfer(self.alice.code, body, request, core, user)

    def offboard(self, *, by: Employee | None = None) -> Any:
        request, core, user = self._web(by or self.people.hr)
        return people_router.offboard(self.alice.code, request, core, user)

    def admin_unlock(self, *, reset: bool = False, by: Employee | None = None) -> Any:
        request, core, user = self._web(by or self.people.carol)
        body = UnlockRequest(verification_note="Gọi số nội bộ", reset_password=reset)
        return desk_router.unlock_account(self.alice.code, body, request, core, user)

    def resolve(self, ticket_number: str, *, by: Employee | None = None) -> Any:
        request, core, user = self._web(by or self.people.carol)
        body = ChangeStatusRequest(status=TicketStatus.RESOLVED, note="Đã làm tay")
        return desk_router.change_status(ticket_number, body, request, core, user)

    def username_of(self, employee: Employee) -> str:
        return self.owner.scalars(
            select(Account.username).where(Account.employee_id == employee.id)
        ).one()
