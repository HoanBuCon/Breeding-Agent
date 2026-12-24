import math

import pytest

from helpdesk.services.audit import assert_safe_json


def test_plain_json_passes():
    for value in (None, True, 3, 1.5, "text", [1, "a", None], {"a": {"b": [1, 2]}}, ("a", "b")):
        assert_safe_json(value)
    assert_safe_json({"photo": 1, "hotpot": 2, "reason_code": "x", "lock_reason": "y"})


def test_secret_looking_keys_are_refused_at_any_depth():
    keys = ("password", "OTP", "otp_code", "user_otp", "code_hash", "api_key")
    for key in (*keys, "Authorization_Token", "client_secret", "passwd"):
        with pytest.raises(ValueError, match="secret"):
            assert_safe_json([{"deep": [{key: "x"}]}])


def test_values_json_cannot_hold_are_refused():
    deep: object = "x"
    for _ in range(40):
        deep = [deep]
    for value in (math.nan, math.inf, {1: "a"}, {"a": {1, 2}}, object(), b"x", "a\x00b", deep):
        with pytest.raises(ValueError):
            assert_safe_json(value)
