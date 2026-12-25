"""What more than one router uses, and the shape of an error."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

IdentityLevelName = Literal["anonymous", "verified", "authenticated"]
UiActionName = Literal["otp_input"]
# Where a change stands. ``pending``: recorded, not confirmed yet. ``failed``: an IT admin has the
# ticket. ``manual``: an IT admin has to make it by hand (privileged account).
OperationStatus = Literal["done", "pending", "failed", "manual"]
# NUL makes PostgreSQL reject the value; the others are never typed in a one-line field.
NO_CONTROL_CHARACTERS = r"^[^\x00-\x1f\x7f]*$"
AGENT_SUMMARY_LABEL = "AI tóm tắt, chưa kiểm chứng"


class Body(BaseModel):
    """Requests are strict: an unknown field is an error, not something silently ignored."""

    model_config = ConfigDict(extra="forbid")


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class Health(BaseModel):
    status: Literal["ok"]
    demo_mode: bool
    # An external system signs people in: no password form and no password change here
    external_sign_in: bool
    # The database is the one to try things on, and can be put back as it was
    demo_reset: bool
