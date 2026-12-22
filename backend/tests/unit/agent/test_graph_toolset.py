from helpdesk.agent.toolset import build_registry

EXPECTED_ORDER = (
    "start_identity_verification",
    "get_verification_status",
    "unlock_account",
    "reset_password",
    "get_my_account_status",
    "search_resources",
    "request_access",
    "list_my_access",
    "search_catalog",
    "request_catalog_item",
    "create_ticket",
    "escalate_to_human",
    "get_my_tickets",
    "reopen_my_ticket",
    "record_self_resolved_incident",
    "record_intake",
    "get_my_profile",
    "lookup_directory",
)


def test_the_catalogue_has_a_stable_order() -> None:
    assert build_registry().names() == EXPECTED_ORDER
    assert build_registry().names() == build_registry().names()


def test_every_tool_names_the_identity_it_needs() -> None:
    registry = build_registry()

    for name in registry.names():
        spec = registry.get(name)
        assert spec is not None
        assert spec.required_identity in ("anon", "otp", "login")
