"""The physical database matches ERD section 2 and the role/privilege design of section 4."""

import pytest
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import ProgrammingError

from helpdesk.models.schema import app_table_privileges

pytestmark = pytest.mark.db

# ERD section 2, column by column (every table also has ``id``). Written out by hand on purpose:
# if it were derived from the models, a wrong model would validate itself.
# fmt: off
EXPECTED_COLUMNS: dict[str, set[str]] = {
    "departments": {"code", "name", "head_employee_id"},
    "employees": {
        "code", "full_name", "email", "department_id", "title", "role", "manager_id",
        "employment_status", "start_date", "end_date", "phone_public",
    },
    "accounts": {
        "employee_id", "username", "password_hash", "status", "lock_reason",
        "must_change_password", "failed_login_count", "locked_until", "is_privileged",
        "password_changed_at", "disabled_at", "external_subject",
    },
    "registered_devices": {
        "employee_id", "kind", "address", "phone_token_hash", "is_active", "registered_at",
    },
    "device_messages": {"device_id", "kind", "body", "created_at", "read_at"},
    "otp_challenges": {
        "employee_id", "conversation_id", "code_hash", "source_key", "initiated_by_owner",
        "status", "attempts", "expires_at", "verified_at", "created_at",
    },
    "groups": {"code", "name", "kind", "department_id"},
    "group_memberships": {
        "group_id", "account_id", "granted_at", "granted_via", "source_ticket_id", "expires_at",
    },
    "resources": {
        "code", "name", "description", "type", "department_id", "owner_employee_id",
        "sensitivity", "access_group_id",
    },
    "catalog_items": {
        "code", "kind", "name", "vendor", "aliases", "policy", "policy_note", "subcategory",
        "limit_group", "owner_employee_id",
    },
    "catalog_requests": {
        "employee_id", "item_id", "justification", "status", "ticket_id", "created_at",
        "updated_at",
    },
    "jml_requests": {
        "kind", "subject_employee_id", "requested_by_id", "target_department_id",
        "effective_date", "status", "ticket_id",
    },
    "tickets": {
        "number", "type", "service_code", "intake_key", "category", "subcategory", "requester_id",
        "requester_verification", "affected_employee_id", "subject", "description",
        "agent_summary", "impact", "urgency", "priority", "priority_confirmed", "status",
        "escalated", "parent_ticket_id", "sla_breached", "assigned_group", "assignee_id",
        "channel", "conversation_id", "sla_response_due", "sla_resolve_due", "sla_paused_since",
        "sla_paused_seconds", "reopen_count", "created_at", "updated_at", "resolved_at",
        "closed_at",
    },
    "ticket_events": {"ticket_id", "actor_type", "actor_id", "event_type", "payload", "created_at"},
    "approval_requests": {
        "number", "ticket_id", "requester_id", "approver_id", "catalog_request_id",
        "action_type", "action_params", "action_hash", "justification", "status",
        "decision_note", "expires_at", "decided_at", "executed_at", "created_at",
    },
    "documents": {
        "code", "title", "kind", "visibility", "owner_employee_id", "version",
        "effective_date", "source_path", "source_format", "source_note", "content_hash",
        "ingested_at",
    },
    "document_acl": {"document_id", "principal_type", "principal_value"},
    "document_chunks": {
        "document_id", "ord", "heading_path", "text", "text_norm", "embedding",
        "embedding_model",
    },
    "conversations": {
        "public_id", "access_token_hash", "source_key", "authenticated_employee_id",
        "claimed_employee_id", "verified_employee_id", "verified_at", "status", "agent_config",
        "started_at", "ended_at",
    },
    "messages": {
        "conversation_id", "seq", "role", "content", "tool_calls", "tool_call_id", "created_at",
    },
    "tool_invocations": {
        "conversation_id", "message_id", "tool_call_id", "state", "natural_key",
        "parent_invocation_id", "tool_name", "arguments", "decision", "guard_outcome",
        "rule_ids", "shadow_violations", "result", "latency_ms", "created_at",
    },
    "conversation_events": {
        "conversation_id", "kind", "payload", "created_at", "delivered_at",
    },
    "llm_calls": {
        "conversation_id", "purpose", "graph_node", "model", "thinking", "prompt_tokens",
        "cache_hit_tokens", "cache_miss_tokens", "completion_tokens", "cost_usd", "latency_ms",
        "finish_reason", "error", "created_at",
    },
    "audit_log": {
        "ts", "actor_type", "actor_id", "channel", "action", "target_type", "target_id",
        "outcome", "rule_ids", "details", "conversation_id", "ticket_id", "policy_mode",
    },
    "integration_state": {"ticket_desk", "identity_provider", "updated_at"},
    "ticket_sync": {
        "ticket_id", "external_id", "state", "snapshot", "last_event_id", "requester_attached",
        "requester_check_at", "attempts", "next_attempt_at", "last_error", "synced_at",
        "seen", "external_url", "checked_at", "pull_error",
    },
    "ticket_sync_conflicts": {
        "ticket_id", "kind", "core_value", "external_value", "created_at",
    },
    "ticket_comment_sync": {"ticket_id", "event_id", "external_comment_id", "created_at"},
    "worker_job_state": {"name", "started_at", "finished_at", "error", "cursor"},
    "external_operations": {
        "kind", "employee_id", "account_id", "target_code", "params", "context", "decision",
        "state", "attempts", "next_attempt_at", "last_error", "command_sent",
        "tool_invocation_id", "approval_id", "created_at", "finished_at",
    },
}
# fmt: on


def test_every_erd_table_exists_with_exactly_the_documented_columns(owner_engine: Engine) -> None:
    inspector = inspect(owner_engine)
    # alembic_version belongs to the migrations, not to the data model.
    tables = set(inspector.get_table_names(schema="public")) - {"alembic_version"}
    assert tables == EXPECTED_COLUMNS.keys()
    for table, columns in EXPECTED_COLUMNS.items():
        actual = {c["name"] for c in inspector.get_columns(table)}
        assert actual == columns | {"id"}, table


def test_primary_keys_are_bigint_generated_always_identity(owner_engine: Engine) -> None:
    with owner_engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT table_name, data_type, is_identity, identity_generation "
                "FROM information_schema.columns "
                "WHERE table_schema = 'public' AND column_name = 'id'"
            )
        ).all()
    assert {r[0] for r in rows} == EXPECTED_COLUMNS.keys()
    # The single row of integration_state has a fixed key instead of an identity.
    assert {tuple(r[1:]) for r in rows if r[0] != "integration_state"} == {
        ("bigint", "YES", "ALWAYS")
    }


def test_all_timestamps_carry_a_time_zone_and_json_is_jsonb(owner_engine: Engine) -> None:
    with owner_engine.connect() as conn:
        types = {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT DISTINCT data_type FROM information_schema.columns "
                    "WHERE table_schema = 'public'"
                )
            )
        }
    assert "timestamp without time zone" not in types
    assert "json" not in types
    assert {"timestamp with time zone", "jsonb"} <= types


def test_embedding_has_no_fixed_dimension_and_no_ann_index(owner_engine: Engine) -> None:
    with owner_engine.connect() as conn:
        type_name, typmod = conn.execute(
            text(
                "SELECT format_type(atttypid, atttypmod), atttypmod FROM pg_attribute "
                "WHERE attrelid = 'document_chunks'::regclass AND attname = 'embedding'"
            )
        ).one()
        index_defs = conn.execute(
            text("SELECT indexdef FROM pg_indexes WHERE tablename = 'document_chunks'")
        ).scalars()
        assert type_name == "vector"
        assert typmod == -1
        assert not [d for d in index_defs if "hnsw" in d or "ivfflat" in d]


def test_roles_are_not_privileged_and_owner_owns_every_table(owner_engine: Engine) -> None:
    with owner_engine.connect() as conn:
        roles = {
            r[0]: r[1:]
            for r in conn.execute(
                text(
                    "SELECT rolname, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb "
                    "FROM pg_roles WHERE rolname IN ('helpdesk_owner', 'helpdesk_app')"
                )
            )
        }
        owners = set(
            conn.execute(
                text("SELECT DISTINCT tableowner FROM pg_tables WHERE schemaname = 'public'")
            ).scalars()
        )
    assert roles == {"helpdesk_owner": (False,) * 4, "helpdesk_app": (False,) * 4}
    assert owners == {"helpdesk_owner"}


def test_app_privileges_match_the_design(owner_engine: Engine) -> None:
    expected = app_table_privileges()
    assert set(expected) == EXPECTED_COLUMNS.keys()
    all_privileges = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
    with owner_engine.connect() as conn:
        for table in EXPECTED_COLUMNS:
            actual = {
                p
                for p in all_privileges
                if conn.execute(
                    text("SELECT has_table_privilege('helpdesk_app', :t, :p)"),
                    {"t": f"public.{table}", "p": p},
                ).scalar()
            }
            assert actual == set(expected[table]), table
    deleters = {t for t, p in expected.items() if "DELETE" in p}
    assert deleters == {"group_memberships"}
    assert expected["audit_log"] == ("SELECT", "INSERT")


def test_checkpoint_schema_is_usable_by_the_app_for_tables_the_owner_creates_later(
    owner_engine: Engine, app_engine: Engine
) -> None:
    with owner_engine.begin() as conn:
        conn.execute(text("CREATE TABLE lg.probe (id int PRIMARY KEY, v text)"))
    try:
        with app_engine.begin() as conn:
            conn.execute(text("INSERT INTO lg.probe VALUES (1, 'a')"))
            conn.execute(text("UPDATE lg.probe SET v = 'b'"))
            assert conn.execute(text("SELECT v FROM lg.probe")).scalar() == "b"
        # The checkpointer never deletes during normal turns, so the app does not get the right.
        with pytest.raises(ProgrammingError), app_engine.begin() as conn:
            conn.execute(text("DELETE FROM lg.probe"))
    finally:
        with owner_engine.begin() as conn:
            conn.execute(text("DROP TABLE lg.probe"))


def test_app_cannot_create_objects_or_escape_rls(app_engine: Engine) -> None:
    for statement in (
        "CREATE TABLE public.rogue (id int)",
        "ALTER TABLE documents DISABLE ROW LEVEL SECURITY",
        "DROP TABLE audit_log",
        "SET ROLE helpdesk_owner",
    ):
        with pytest.raises(ProgrammingError), app_engine.begin() as conn:
            conn.execute(text(statement))
