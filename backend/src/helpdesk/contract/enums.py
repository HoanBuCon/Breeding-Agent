"""Values both services read."""

from enum import StrEnum


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"
    SYSTEM_EVENT = "system_event"


class EmployeeRole(StrEnum):
    EMPLOYEE = "employee"
    DEPT_HEAD = "dept_head"
    HR = "hr"
    EXECUTIVE = "executive"
    IT_AGENT = "it_agent"
    IT_ADMIN = "it_admin"
