import pytest
from pydantic import ValidationError

from helpdesk.api.schemas.people import OnboardRequest


def test_a_mobile_number_is_stored_in_one_form():
    for typed, stored in (
        ("0912345678", "+84 912 345 678"),
        ("+84 387 654 321", "+84 387 654 321"),
        ("+84 000 001 0019", "+84 000 001 0019"),  # the form of the demo data
    ):
        assert OnboardRequest(phone_number=typed).phone_number == stored


def test_anything_else_is_refused():
    for typed in ("", "12345", "0212345678", "09123456789", "+1 912 345 678", "0912-345-678"):
        with pytest.raises(ValidationError):
            OnboardRequest(phone_number=typed)
