"""The readers of the knowledge base in the document tests."""

from helpdesk.contract.agent_client import DocumentScope

ANONYMOUS = DocumentScope()
ACCOUNTANT = DocumentScope(logged_in=True, department_code="KT", role="employee")
HR_STAFF = DocumentScope(logged_in=True, department_code="NS", role="hr")
