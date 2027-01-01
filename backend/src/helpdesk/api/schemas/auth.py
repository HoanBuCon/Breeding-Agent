"""Login, the person behind the session and the demo shortcuts."""

from pydantic import BaseModel, Field

from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS, Body
from helpdesk.contract.enums import EmployeeRole
from helpdesk.core.config import TicketDesk


class LoginRequest(Body):
    username: str = Field(min_length=1, max_length=100, pattern=NO_CONTROL_CHARACTERS)
    password: str = Field(min_length=1, max_length=200)


class DemoLoginRequest(Body):
    employee_code: str = Field(min_length=1, max_length=20, pattern=NO_CONTROL_CHARACTERS)


class ChangePasswordRequest(Body):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    employee_code: str
    full_name: str
    title: str
    department_code: str
    department_name: str
    role: EmployeeRole
    is_it_staff: bool
    must_change_password: bool
    pending_approvals: int
    department_pending: int | None = Field(
        description="Waiting access requests of my department that another person decides; null "
        "for someone who heads no department"
    )
    owns_resources: bool = Field(description="Owner of a resource: show who holds access to it")
    can_manage_people: bool = Field(description="HR or a department head: show the people page")
    ticket_desk: TicketDesk = Field(
        description="Where IT works on tickets; unless ``core`` the desk here is read only"
    )


class DemoAccountOut(BaseModel):
    employee_code: str
    username: str
    full_name: str
    role: EmployeeRole
    purpose: str
    phone_token: str | None
