from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict

from helpdesk.gateway.tools.registry import NoArgs, ToolOutcome, ToolRegistry, ToolSpec


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str


class Loose(BaseModel):
    query: str


def handler(env, args):
    return ToolOutcome("ok")


def spec(name: str = "t", args_model: type[BaseModel] = NoArgs, **kw: Any) -> ToolSpec:
    values = {
        "description": "Mô tả",
        "handler": handler,
        "access": "read",
        "required_identity": "anon",
    }
    return ToolSpec(name=name, args_model=args_model, **{**values, **kw})


def model_with(field: str) -> type[BaseModel]:
    class Dynamic(BaseModel):
        model_config = ConfigDict(extra="forbid")

    return type("Dynamic", (Dynamic,), {"__annotations__": {field: str}})


def test_names_are_unique_and_order_is_kept():
    registry = ToolRegistry([spec("b"), spec("a")])
    registry.register(spec("c"))

    assert registry.names() == ("b", "a", "c")
    assert [s.name for s in registry.schemas()] == ["b", "a", "c"]
    assert len(registry) == 3
    with pytest.raises(ValueError, match="already registered"):
        registry.register(spec("a"))


def test_args_model_must_forbid_extra_fields():
    with pytest.raises(ValueError, match="extra='forbid'"):
        ToolRegistry([spec("loose", Loose)])


def test_identity_parameter_inside_a_nested_model_is_refused():
    class Inner(BaseModel):
        model_config = ConfigDict(extra="forbid")
        employee_id: int

    class Outer(BaseModel):
        model_config = ConfigDict(extra="forbid")
        inner: Inner

    with pytest.raises(ValueError, match="employee_id"):
        ToolRegistry([spec("t", Outer)])


def test_explicit_allow_list_admits_only_the_named_parameter():
    allowed = spec(
        "start_identity_verification",
        model_with("employee_code"),
        allowed_identity_params=frozenset({"employee_code"}),
    )
    ToolRegistry([allowed])

    with pytest.raises(ValueError, match="requester_id"):
        ToolRegistry(
            [
                spec(
                    "other",
                    model_with("requester_id"),
                    allowed_identity_params=frozenset({"employee_code"}),
                )
            ]
        )


def test_only_write_tools_have_a_natural_key():
    with pytest.raises(ValueError, match="natural key"):
        ToolRegistry([spec("t", natural_key=lambda ctx, args: "k")])


def test_identity_parameters_are_refused():
    for field in (
        "employee_id",
        "employee_code",
        "requester",
        "verified_employee",
        "actor_id",
        "user_id",
        "account_id",
        "username",
        "on_behalf_of",
        "claimedEmployee",
    ):
        with pytest.raises(ValueError, match="requester identity"):
            ToolRegistry([spec("t", model_with(field))])
