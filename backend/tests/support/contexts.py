"""The readers of the knowledge base in the document tests."""

from helpdesk.policy.context import ActionContext

ANONYMOUS = ActionContext(channel="agent", conversation_id=1)
ACCOUNTANT = ActionContext(
    channel="agent",
    conversation_id=1,
    identity_level="authenticated",
    authenticated_employee_id=1,
    department_code="KT",
    role="employee",
)
HR_STAFF = ACCOUNTANT.model_copy(
    update={"authenticated_employee_id": 2, "department_code": "NS", "role": "hr"}
)
