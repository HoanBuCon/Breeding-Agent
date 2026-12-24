"""Tables and columns of the public schema as release 0.3.0 created them. A fixed record:
it must not follow the models."""

V030_COLUMNS: dict[str, str] = {
    "accounts": (
        "disabled_at employee_id failed_login_count id is_privileged lock_reason locked_until "
        "must_change_password password_changed_at password_hash status username"
    ),
    "approval_requests": (
        "action_hash action_params action_type approver_id catalog_request_id created_at "
        "decided_at decision_note executed_at expires_at id justification number requester_id "
        "status ticket_id"
    ),
    "audit_log": (
        "action actor_id actor_type channel conversation_id details id outcome policy_mode "
        "rule_ids target_id target_type ticket_id ts"
    ),
    "catalog_items": (
        "aliases code id kind limit_group name owner_employee_id policy policy_note subcategory "
        "vendor"
    ),
    "catalog_requests": (
        "created_at employee_id id item_id justification status ticket_id updated_at"
    ),
    "conversation_events": "conversation_id created_at delivered_at id kind payload",
    "conversations": (
        "access_token_hash agent_config authenticated_employee_id claimed_employee_id ended_at id "
        "public_id source_key started_at status verified_at verified_employee_id"
    ),
    "departments": "code head_employee_id id name",
    "device_messages": "body created_at device_id id kind read_at",
    "document_acl": "document_id id principal_type principal_value",
    "document_chunks": "document_id embedding embedding_model heading_path id ord text text_norm",
    "documents": (
        "code content_hash effective_date id ingested_at kind owner_employee_id source_format "
        "source_note source_path title version visibility"
    ),
    "employees": (
        "code department_id email employment_status end_date full_name id manager_id phone_public "
        "role start_date title"
    ),
    "group_memberships": (
        "account_id expires_at granted_at granted_via group_id id source_ticket_id"
    ),
    "groups": "code department_id id kind name",
    "jml_requests": (
        "effective_date id kind requested_by_id status subject_employee_id target_department_id "
        "ticket_id"
    ),
    "llm_calls": (
        "cache_hit_tokens cache_miss_tokens completion_tokens conversation_id cost_usd created_at "
        "error finish_reason graph_node id latency_ms model prompt_tokens purpose thinking"
    ),
    "messages": "content conversation_id created_at id role seq tool_call_id tool_calls",
    "otp_challenges": (
        "attempts code_hash conversation_id created_at employee_id expires_at id "
        "initiated_by_owner source_key status verified_at"
    ),
    "registered_devices": "address employee_id id is_active kind phone_token_hash registered_at",
    "resources": (
        "access_group_id code department_id description id name owner_employee_id sensitivity type"
    ),
    "ticket_events": "actor_id actor_type created_at event_type id payload ticket_id",
    "tickets": (
        "affected_employee_id agent_summary assigned_group assignee_id category channel closed_at "
        "conversation_id created_at description escalated id impact intake_key number "
        "parent_ticket_id priority priority_confirmed reopen_count requester_id "
        "requester_verification resolved_at service_code sla_breached sla_paused_seconds "
        "sla_paused_since sla_resolve_due sla_response_due status subcategory subject type "
        "updated_at urgency"
    ),
    "tool_invocations": (
        "arguments conversation_id created_at decision guard_outcome id latency_ms message_id "
        "natural_key parent_invocation_id result rule_ids shadow_violations state tool_call_id "
        "tool_name"
    ),
}
