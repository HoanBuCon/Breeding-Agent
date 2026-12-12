import math

import pytest

from helpdesk.services.audit import assert_safe_json


@pytest.mark.parametrize(
    "value",
    [None, True, 3, 1.5, "text", [1, "a", None], {"a": {"b": [1, 2]}}, ("a", "b"), {"count": 1}],
)
def test_plain_json_passes(value):
    assert_safe_json(value)


@pytest.mark.parametrize(
    "value",
    [
        {"password": "x"},
        {"a": {"OTP": "1"}},
        {"otp_code": "1"},
        {"user_otp": "1"},
        {"code_hash": "h"},
        {"api_key": "k"},
        {"Authorization_Token": "t"},
        {"client_secret": "s"},
        [{"deep": [{"passwd": 1}]}],
    ],
)
def test_secret_looking_keys_are_refused_at_any_depth(value):
    with pytest.raises(ValueError, match="secret"):
        assert_safe_json(value)


@pytest.mark.parametrize(
    "value", [math.nan, math.inf, {1: "a"}, {"a": {1, 2}}, object(), b"x", "a\x00b"]
)
def test_values_json_cannot_hold_are_refused(value):
    with pytest.raises(ValueError):
        assert_safe_json(value)


def test_innocent_keys_containing_letters_of_otp_pass():
    assert_safe_json({"photo": 1, "hotpot": 2, "reason_code": "x", "lock_reason": "y"})


def test_deep_nesting_is_refused():
    value: object = "x"
    for _ in range(40):
        value = [value]
    with pytest.raises(ValueError, match="deep"):
        assert_safe_json(value)
