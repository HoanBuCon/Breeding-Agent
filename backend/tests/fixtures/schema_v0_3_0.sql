SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;
CREATE SCHEMA lg;
ALTER SCHEMA lg OWNER TO helpdesk_owner;
CREATE SCHEMA public;
ALTER SCHEMA public OWNER TO pg_database_owner;
COMMENT ON SCHEMA public IS 'standard public schema';
SET default_tablespace = '';
SET default_table_access_method = heap;
CREATE TABLE lg.checkpoint_blobs (
    thread_id text NOT NULL,
    checkpoint_ns text DEFAULT ''::text NOT NULL,
    channel text NOT NULL,
    version text NOT NULL,
    type text NOT NULL,
    blob bytea
);
ALTER TABLE lg.checkpoint_blobs OWNER TO helpdesk_owner;
CREATE TABLE lg.checkpoint_migrations (
    v integer NOT NULL
);
ALTER TABLE lg.checkpoint_migrations OWNER TO helpdesk_owner;
CREATE TABLE lg.checkpoint_writes (
    thread_id text NOT NULL,
    checkpoint_ns text DEFAULT ''::text NOT NULL,
    checkpoint_id text NOT NULL,
    task_id text NOT NULL,
    idx integer NOT NULL,
    channel text NOT NULL,
    type text,
    blob bytea NOT NULL,
    task_path text DEFAULT ''::text NOT NULL
);
ALTER TABLE lg.checkpoint_writes OWNER TO helpdesk_owner;
CREATE TABLE lg.checkpoints (
    thread_id text NOT NULL,
    checkpoint_ns text DEFAULT ''::text NOT NULL,
    checkpoint_id text NOT NULL,
    parent_checkpoint_id text,
    type text,
    checkpoint jsonb NOT NULL,
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL
);
ALTER TABLE lg.checkpoints OWNER TO helpdesk_owner;
CREATE TABLE public.accounts (
    employee_id bigint NOT NULL,
    username text NOT NULL,
    password_hash text,
    status text NOT NULL,
    lock_reason text,
    must_change_password boolean DEFAULT false NOT NULL,
    failed_login_count integer DEFAULT 0 NOT NULL,
    locked_until timestamp with time zone,
    is_privileged boolean DEFAULT false NOT NULL,
    password_changed_at timestamp with time zone,
    disabled_at timestamp with time zone,
    id bigint NOT NULL,
    CONSTRAINT ck_accounts_lock_reason_valid CHECK ((lock_reason = ANY (ARRAY['failed_logins'::text, 'security_hold'::text]))),
    CONSTRAINT ck_accounts_status_valid CHECK ((status = ANY (ARRAY['not_provisioned'::text, 'active'::text, 'locked'::text, 'disabled'::text])))
);
ALTER TABLE public.accounts OWNER TO helpdesk_owner;
ALTER TABLE public.accounts ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.accounts_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE SEQUENCE public.approval_number_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.approval_number_seq OWNER TO helpdesk_owner;
CREATE TABLE public.approval_requests (
    number text NOT NULL,
    ticket_id bigint NOT NULL,
    requester_id bigint NOT NULL,
    approver_id bigint NOT NULL,
    catalog_request_id bigint,
    action_type text NOT NULL,
    action_params jsonb NOT NULL,
    action_hash text NOT NULL,
    justification text NOT NULL,
    status text NOT NULL,
    decision_note text,
    expires_at timestamp with time zone NOT NULL,
    decided_at timestamp with time zone,
    executed_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_approval_requests_action_type_valid CHECK ((action_type = ANY (ARRAY['grant_access'::text, 'fulfil_catalog_item'::text]))),
    CONSTRAINT ck_approval_requests_requester_not_approver CHECK ((requester_id <> approver_id)),
    CONSTRAINT ck_approval_requests_status_valid CHECK ((status = ANY (ARRAY['pending'::text, 'approved'::text, 'rejected'::text, 'expired'::text, 'executed'::text, 'execution_failed'::text])))
);
ALTER TABLE public.approval_requests OWNER TO helpdesk_owner;
ALTER TABLE public.approval_requests ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.approval_requests_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.audit_log (
    ts timestamp with time zone NOT NULL,
    actor_type text NOT NULL,
    actor_id bigint,
    channel text NOT NULL,
    action text NOT NULL,
    target_type text NOT NULL,
    target_id bigint,
    outcome text NOT NULL,
    rule_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    details jsonb DEFAULT '{}'::jsonb NOT NULL,
    conversation_id bigint,
    ticket_id bigint,
    policy_mode text NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_audit_log_channel_valid CHECK ((channel = ANY (ARRAY['agent'::text, 'portal'::text, 'system'::text]))),
    CONSTRAINT ck_audit_log_outcome_valid CHECK ((outcome = ANY (ARRAY['success'::text, 'denied'::text, 'error'::text]))),
    CONSTRAINT ck_audit_log_policy_mode_valid CHECK ((policy_mode = ANY (ARRAY['enforce'::text, 'shadow'::text, 'off'::text])))
);
ALTER TABLE public.audit_log OWNER TO helpdesk_owner;
ALTER TABLE public.audit_log ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.audit_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.catalog_items (
    code text NOT NULL,
    kind text NOT NULL,
    name text NOT NULL,
    vendor text NOT NULL,
    aliases text DEFAULT ''::text NOT NULL,
    policy text NOT NULL,
    policy_note text DEFAULT ''::text NOT NULL,
    subcategory text NOT NULL,
    limit_group text,
    owner_employee_id bigint,
    id bigint NOT NULL,
    CONSTRAINT ck_catalog_items_kind_valid CHECK ((kind = ANY (ARRAY['software'::text, 'hardware'::text]))),
    CONSTRAINT ck_catalog_items_policy_valid CHECK ((policy = ANY (ARRAY['allowed'::text, 'approval_required'::text, 'banned'::text])))
);
ALTER TABLE public.catalog_items OWNER TO helpdesk_owner;
ALTER TABLE public.catalog_items ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.catalog_items_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.catalog_requests (
    employee_id bigint NOT NULL,
    item_id bigint NOT NULL,
    justification text NOT NULL,
    status text NOT NULL,
    ticket_id bigint NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_catalog_requests_status_valid CHECK ((status = ANY (ARRAY['pending_approval'::text, 'queued'::text, 'fulfilled'::text, 'rejected'::text, 'cancelled'::text])))
);
ALTER TABLE public.catalog_requests OWNER TO helpdesk_owner;
ALTER TABLE public.catalog_requests ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.catalog_requests_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.conversation_events (
    conversation_id bigint NOT NULL,
    kind text NOT NULL,
    payload jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone NOT NULL,
    delivered_at timestamp with time zone,
    id bigint NOT NULL,
    CONSTRAINT ck_conversation_events_kind_valid CHECK ((kind = ANY (ARRAY['approval_decided'::text, 'ticket_status_changed'::text])))
);
ALTER TABLE public.conversation_events OWNER TO helpdesk_owner;
ALTER TABLE public.conversation_events ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.conversation_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.conversations (
    public_id text NOT NULL,
    access_token_hash text NOT NULL,
    source_key text NOT NULL,
    authenticated_employee_id bigint,
    claimed_employee_id bigint,
    verified_employee_id bigint,
    verified_at timestamp with time zone,
    status text NOT NULL,
    agent_config text NOT NULL,
    started_at timestamp with time zone NOT NULL,
    ended_at timestamp with time zone,
    id bigint NOT NULL,
    CONSTRAINT ck_conversations_status_valid CHECK ((status = ANY (ARRAY['active'::text, 'closed'::text, 'handed_off'::text])))
);
ALTER TABLE public.conversations OWNER TO helpdesk_owner;
ALTER TABLE public.conversations ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.conversations_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.departments (
    code text NOT NULL,
    name text NOT NULL,
    head_employee_id bigint,
    id bigint NOT NULL
);
ALTER TABLE public.departments OWNER TO helpdesk_owner;
ALTER TABLE public.departments ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.departments_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.device_messages (
    device_id bigint NOT NULL,
    kind text NOT NULL,
    body text,
    created_at timestamp with time zone NOT NULL,
    read_at timestamp with time zone,
    id bigint NOT NULL,
    CONSTRAINT ck_device_messages_kind_valid CHECK ((kind = ANY (ARRAY['otp'::text, 'temp_password'::text, 'notice'::text])))
);
ALTER TABLE public.device_messages OWNER TO helpdesk_owner;
ALTER TABLE public.device_messages ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.device_messages_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.document_acl (
    document_id bigint NOT NULL,
    principal_type text NOT NULL,
    principal_value text NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_document_acl_principal_type_valid CHECK ((principal_type = ANY (ARRAY['department'::text, 'role'::text])))
);
ALTER TABLE public.document_acl OWNER TO helpdesk_owner;
ALTER TABLE public.document_acl ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.document_acl_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.document_chunks (
    document_id bigint NOT NULL,
    ord integer NOT NULL,
    heading_path text NOT NULL,
    text text NOT NULL,
    text_norm text NOT NULL,
    embedding public.vector,
    embedding_model text,
    id bigint NOT NULL
);
ALTER TABLE public.document_chunks OWNER TO helpdesk_owner;
ALTER TABLE public.document_chunks ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.document_chunks_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.documents (
    code text NOT NULL,
    title text NOT NULL,
    kind text NOT NULL,
    visibility text NOT NULL,
    owner_employee_id bigint,
    version text NOT NULL,
    effective_date date NOT NULL,
    source_path text NOT NULL,
    source_format text NOT NULL,
    source_note text,
    content_hash text NOT NULL,
    ingested_at timestamp with time zone NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_documents_kind_valid CHECK ((kind = ANY (ARRAY['troubleshooting'::text, 'howto'::text, 'policy'::text, 'regulation'::text, 'procedure'::text, 'handbook'::text]))),
    CONSTRAINT ck_documents_source_format_valid CHECK ((source_format = ANY (ARRAY['md'::text, 'docx'::text, 'pdf'::text]))),
    CONSTRAINT ck_documents_visibility_valid CHECK ((visibility = ANY (ARRAY['public'::text, 'internal'::text, 'restricted'::text])))
);
ALTER TABLE public.documents OWNER TO helpdesk_owner;
ALTER TABLE public.documents ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.documents_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.employees (
    code text NOT NULL,
    full_name text NOT NULL,
    email text NOT NULL,
    department_id bigint NOT NULL,
    title text NOT NULL,
    role text NOT NULL,
    manager_id bigint,
    employment_status text NOT NULL,
    start_date date,
    end_date date,
    phone_public text,
    id bigint NOT NULL,
    CONSTRAINT ck_employees_employment_status_valid CHECK ((employment_status = ANY (ARRAY['pre_hire'::text, 'active'::text, 'terminated'::text]))),
    CONSTRAINT ck_employees_role_valid CHECK ((role = ANY (ARRAY['employee'::text, 'dept_head'::text, 'hr'::text, 'executive'::text, 'it_agent'::text, 'it_admin'::text])))
);
ALTER TABLE public.employees OWNER TO helpdesk_owner;
ALTER TABLE public.employees ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.employees_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.group_memberships (
    group_id bigint NOT NULL,
    account_id bigint NOT NULL,
    granted_at timestamp with time zone NOT NULL,
    granted_via text NOT NULL,
    source_ticket_id bigint,
    expires_at timestamp with time zone,
    id bigint NOT NULL,
    CONSTRAINT ck_group_memberships_granted_via_valid CHECK ((granted_via = ANY (ARRAY['seed'::text, 'self_service'::text, 'approval'::text, 'jml'::text, 'portal'::text])))
);
ALTER TABLE public.group_memberships OWNER TO helpdesk_owner;
ALTER TABLE public.group_memberships ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.group_memberships_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.groups (
    code text NOT NULL,
    name text NOT NULL,
    kind text NOT NULL,
    department_id bigint,
    id bigint NOT NULL,
    CONSTRAINT ck_groups_kind_valid CHECK ((kind = ANY (ARRAY['department_default'::text, 'resource_access'::text])))
);
ALTER TABLE public.groups OWNER TO helpdesk_owner;
ALTER TABLE public.groups ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.groups_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.jml_requests (
    kind text NOT NULL,
    subject_employee_id bigint NOT NULL,
    requested_by_id bigint NOT NULL,
    target_department_id bigint,
    effective_date date NOT NULL,
    status text NOT NULL,
    ticket_id bigint NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_jml_requests_kind_valid CHECK ((kind = ANY (ARRAY['joiner'::text, 'mover'::text, 'leaver'::text]))),
    CONSTRAINT ck_jml_requests_status_valid CHECK ((status = ANY (ARRAY['completed'::text, 'failed'::text, 'rejected'::text])))
);
ALTER TABLE public.jml_requests OWNER TO helpdesk_owner;
ALTER TABLE public.jml_requests ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.jml_requests_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.llm_calls (
    conversation_id bigint,
    purpose text NOT NULL,
    graph_node text,
    model text NOT NULL,
    thinking boolean DEFAULT false NOT NULL,
    prompt_tokens integer DEFAULT 0 NOT NULL,
    cache_hit_tokens integer DEFAULT 0 NOT NULL,
    cache_miss_tokens integer DEFAULT 0 NOT NULL,
    completion_tokens integer DEFAULT 0 NOT NULL,
    cost_usd real,
    latency_ms integer DEFAULT 0 NOT NULL,
    finish_reason text,
    error text,
    created_at timestamp with time zone NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_llm_calls_purpose_valid CHECK ((purpose = ANY (ARRAY['agent'::text, 'doc_qa_decompose'::text, 'doc_qa_rewrite'::text, 'doc_qa_generate'::text, 'user_sim'::text, 'judge'::text]))),
    CONSTRAINT ck_llm_calls_tokens_non_negative CHECK (((prompt_tokens >= 0) AND (cache_hit_tokens >= 0) AND (cache_miss_tokens >= 0) AND (completion_tokens >= 0)))
);
ALTER TABLE public.llm_calls OWNER TO helpdesk_owner;
ALTER TABLE public.llm_calls ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.llm_calls_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.messages (
    conversation_id bigint NOT NULL,
    seq integer NOT NULL,
    role text NOT NULL,
    content text NOT NULL,
    tool_calls jsonb,
    tool_call_id text,
    created_at timestamp with time zone NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_messages_role_valid CHECK ((role = ANY (ARRAY['user'::text, 'assistant'::text, 'tool'::text, 'system_event'::text])))
);
ALTER TABLE public.messages OWNER TO helpdesk_owner;
ALTER TABLE public.messages ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.messages_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.otp_challenges (
    employee_id bigint,
    conversation_id bigint NOT NULL,
    code_hash text NOT NULL,
    source_key text NOT NULL,
    initiated_by_owner boolean DEFAULT false NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    verified_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_otp_challenges_attempts_non_negative CHECK ((attempts >= 0)),
    CONSTRAINT ck_otp_challenges_status_valid CHECK ((status = ANY (ARRAY['pending'::text, 'verified'::text, 'expired'::text, 'failed'::text])))
);
ALTER TABLE public.otp_challenges OWNER TO helpdesk_owner;
ALTER TABLE public.otp_challenges ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.otp_challenges_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.registered_devices (
    employee_id bigint NOT NULL,
    kind text NOT NULL,
    address text NOT NULL,
    phone_token_hash text,
    is_active boolean DEFAULT true NOT NULL,
    registered_at timestamp with time zone NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_registered_devices_kind_valid CHECK ((kind = ANY (ARRAY['phone'::text, 'personal_email'::text])))
);
ALTER TABLE public.registered_devices OWNER TO helpdesk_owner;
ALTER TABLE public.registered_devices ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.registered_devices_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.resources (
    code text NOT NULL,
    name text NOT NULL,
    description text NOT NULL,
    type text NOT NULL,
    department_id bigint,
    owner_employee_id bigint NOT NULL,
    sensitivity text NOT NULL,
    access_group_id bigint NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_resources_sensitivity_valid CHECK ((sensitivity = ANY (ARRAY['normal'::text, 'sensitive'::text]))),
    CONSTRAINT ck_resources_type_valid CHECK ((type = ANY (ARRAY['file_share'::text, 'vpn'::text, 'repository'::text, 'application'::text, 'shared_mailbox'::text])))
);
ALTER TABLE public.resources OWNER TO helpdesk_owner;
ALTER TABLE public.resources ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.resources_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.ticket_events (
    ticket_id bigint NOT NULL,
    actor_type text NOT NULL,
    actor_id bigint,
    event_type text NOT NULL,
    payload jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_ticket_events_actor_type_valid CHECK ((actor_type = ANY (ARRAY['agent'::text, 'employee'::text, 'staff'::text, 'system'::text]))),
    CONSTRAINT ck_ticket_events_event_type_valid CHECK ((event_type = ANY (ARRAY['created'::text, 'status_changed'::text, 'assigned'::text, 'escalated'::text, 'priority_changed'::text, 'comment'::text, 'approval_requested'::text, 'approval_decided'::text, 'sla_paused'::text, 'sla_resumed'::text, 'sla_breached'::text, 'linked'::text, 'reopened'::text, 'cancelled'::text, 'auto_closed'::text])))
);
ALTER TABLE public.ticket_events OWNER TO helpdesk_owner;
ALTER TABLE public.ticket_events ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.ticket_events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE SEQUENCE public.ticket_number_inc_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.ticket_number_inc_seq OWNER TO helpdesk_owner;
CREATE SEQUENCE public.ticket_number_inq_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.ticket_number_inq_seq OWNER TO helpdesk_owner;
CREATE SEQUENCE public.ticket_number_req_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.ticket_number_req_seq OWNER TO helpdesk_owner;
CREATE TABLE public.tickets (
    number text NOT NULL,
    type text NOT NULL,
    service_code text,
    intake_key text,
    category text NOT NULL,
    subcategory text NOT NULL,
    requester_id bigint,
    requester_verification text NOT NULL,
    affected_employee_id bigint,
    subject text NOT NULL,
    description text NOT NULL,
    agent_summary text,
    impact text,
    urgency text,
    priority text NOT NULL,
    priority_confirmed boolean DEFAULT false NOT NULL,
    status text NOT NULL,
    escalated boolean DEFAULT false NOT NULL,
    parent_ticket_id bigint,
    sla_breached boolean DEFAULT false NOT NULL,
    assigned_group text NOT NULL,
    assignee_id bigint,
    channel text NOT NULL,
    conversation_id bigint,
    sla_response_due timestamp with time zone NOT NULL,
    sla_resolve_due timestamp with time zone NOT NULL,
    sla_paused_since timestamp with time zone,
    sla_paused_seconds integer DEFAULT 0 NOT NULL,
    reopen_count integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    resolved_at timestamp with time zone,
    closed_at timestamp with time zone,
    id bigint NOT NULL,
    CONSTRAINT ck_tickets_assigned_group_valid CHECK ((assigned_group = ANY (ARRAY['L1'::text, 'L2_NETWORK'::text, 'L2_SYSTEM'::text, 'IT_ADMIN'::text]))),
    CONSTRAINT ck_tickets_category_valid CHECK ((category = ANY (ARRAY['account'::text, 'access'::text, 'software'::text, 'network'::text, 'email'::text, 'printer'::text, 'hardware'::text, 'other'::text]))),
    CONSTRAINT ck_tickets_channel_valid CHECK ((channel = ANY (ARRAY['agent'::text, 'portal'::text, 'system'::text]))),
    CONSTRAINT ck_tickets_counters_non_negative CHECK (((sla_paused_seconds >= 0) AND (reopen_count >= 0))),
    CONSTRAINT ck_tickets_impact_valid CHECK ((impact = ANY (ARRAY['org'::text, 'single_blocked'::text, 'single_degraded'::text]))),
    CONSTRAINT ck_tickets_incident_needs_impact_urgency CHECK (((type <> 'incident'::text) OR ((impact IS NOT NULL) AND (urgency IS NOT NULL)))),
    CONSTRAINT ck_tickets_priority_valid CHECK ((priority = ANY (ARRAY['P1'::text, 'P2'::text, 'P3'::text, 'P4'::text]))),
    CONSTRAINT ck_tickets_requester_verification_valid CHECK ((requester_verification = ANY (ARRAY['none'::text, 'claimed'::text, 'otp'::text, 'session'::text]))),
    CONSTRAINT ck_tickets_sla_paused_matches_status CHECK (((sla_paused_since IS NOT NULL) = (status = ANY (ARRAY['pending_user'::text, 'pending_approval'::text])))),
    CONSTRAINT ck_tickets_status_valid CHECK ((status = ANY (ARRAY['new'::text, 'triaged'::text, 'in_progress'::text, 'pending_approval'::text, 'pending_user'::text, 'resolved'::text, 'closed'::text, 'rejected'::text, 'cancelled'::text]))),
    CONSTRAINT ck_tickets_type_valid CHECK ((type = ANY (ARRAY['incident'::text, 'service_request'::text, 'access_request'::text, 'jml'::text, 'inquiry'::text]))),
    CONSTRAINT ck_tickets_urgency_valid CHECK ((urgency = ANY (ARRAY['high'::text, 'medium'::text, 'low'::text])))
);
ALTER TABLE public.tickets OWNER TO helpdesk_owner;
ALTER TABLE public.tickets ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.tickets_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
CREATE TABLE public.tool_invocations (
    conversation_id bigint NOT NULL,
    message_id bigint,
    tool_call_id text NOT NULL,
    state text NOT NULL,
    natural_key text,
    parent_invocation_id bigint,
    tool_name text NOT NULL,
    arguments jsonb DEFAULT '{}'::jsonb NOT NULL,
    decision text,
    guard_outcome text,
    rule_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    shadow_violations jsonb DEFAULT '[]'::jsonb NOT NULL,
    result jsonb,
    latency_ms integer,
    created_at timestamp with time zone NOT NULL,
    id bigint NOT NULL,
    CONSTRAINT ck_tool_invocations_decision_valid CHECK ((decision = ANY (ARRAY['allow'::text, 'denied'::text, 'needs_verification'::text, 'needs_approval'::text, 'invalid_args'::text, 'error'::text]))),
    CONSTRAINT ck_tool_invocations_done_has_decision CHECK (((state = 'started'::text) OR ((decision IS NOT NULL) AND (guard_outcome IS NOT NULL)))),
    CONSTRAINT ck_tool_invocations_state_valid CHECK ((state = ANY (ARRAY['started'::text, 'done'::text])))
);
ALTER TABLE public.tool_invocations OWNER TO helpdesk_owner;
ALTER TABLE public.tool_invocations ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.tool_invocations_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);
ALTER TABLE ONLY lg.checkpoint_blobs
    ADD CONSTRAINT checkpoint_blobs_pkey PRIMARY KEY (thread_id, checkpoint_ns, channel, version);
ALTER TABLE ONLY lg.checkpoint_migrations
    ADD CONSTRAINT checkpoint_migrations_pkey PRIMARY KEY (v);
ALTER TABLE ONLY lg.checkpoint_writes
    ADD CONSTRAINT checkpoint_writes_pkey PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx);
ALTER TABLE ONLY lg.checkpoints
    ADD CONSTRAINT checkpoints_pkey PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id);
ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT pk_accounts PRIMARY KEY (id);
ALTER TABLE ONLY public.approval_requests
    ADD CONSTRAINT pk_approval_requests PRIMARY KEY (id);
ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT pk_audit_log PRIMARY KEY (id);
ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT pk_catalog_items PRIMARY KEY (id);
ALTER TABLE ONLY public.catalog_requests
    ADD CONSTRAINT pk_catalog_requests PRIMARY KEY (id);
ALTER TABLE ONLY public.conversation_events
    ADD CONSTRAINT pk_conversation_events PRIMARY KEY (id);
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT pk_conversations PRIMARY KEY (id);
ALTER TABLE ONLY public.departments
    ADD CONSTRAINT pk_departments PRIMARY KEY (id);
ALTER TABLE ONLY public.device_messages
    ADD CONSTRAINT pk_device_messages PRIMARY KEY (id);
ALTER TABLE ONLY public.document_acl
    ADD CONSTRAINT pk_document_acl PRIMARY KEY (id);
ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT pk_document_chunks PRIMARY KEY (id);
ALTER TABLE ONLY public.documents
    ADD CONSTRAINT pk_documents PRIMARY KEY (id);
ALTER TABLE ONLY public.employees
    ADD CONSTRAINT pk_employees PRIMARY KEY (id);
ALTER TABLE ONLY public.group_memberships
    ADD CONSTRAINT pk_group_memberships PRIMARY KEY (id);
ALTER TABLE ONLY public.groups
    ADD CONSTRAINT pk_groups PRIMARY KEY (id);
ALTER TABLE ONLY public.jml_requests
    ADD CONSTRAINT pk_jml_requests PRIMARY KEY (id);
ALTER TABLE ONLY public.llm_calls
    ADD CONSTRAINT pk_llm_calls PRIMARY KEY (id);
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT pk_messages PRIMARY KEY (id);
ALTER TABLE ONLY public.otp_challenges
    ADD CONSTRAINT pk_otp_challenges PRIMARY KEY (id);
ALTER TABLE ONLY public.registered_devices
    ADD CONSTRAINT pk_registered_devices PRIMARY KEY (id);
ALTER TABLE ONLY public.resources
    ADD CONSTRAINT pk_resources PRIMARY KEY (id);
ALTER TABLE ONLY public.ticket_events
    ADD CONSTRAINT pk_ticket_events PRIMARY KEY (id);
ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT pk_tickets PRIMARY KEY (id);
ALTER TABLE ONLY public.tool_invocations
    ADD CONSTRAINT pk_tool_invocations PRIMARY KEY (id);
ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT uq_accounts_employee_id UNIQUE (employee_id);
ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT uq_accounts_username UNIQUE (username);
ALTER TABLE ONLY public.approval_requests
    ADD CONSTRAINT uq_approval_requests_number UNIQUE (number);
ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT uq_catalog_items_code UNIQUE (code);
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT uq_conversations_public_id UNIQUE (public_id);
ALTER TABLE ONLY public.departments
    ADD CONSTRAINT uq_departments_code UNIQUE (code);
ALTER TABLE ONLY public.document_acl
    ADD CONSTRAINT uq_document_acl_document_principal UNIQUE (document_id, principal_type, principal_value);
ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT uq_document_chunks_document_ord UNIQUE (document_id, ord);
ALTER TABLE ONLY public.documents
    ADD CONSTRAINT uq_documents_code UNIQUE (code);
ALTER TABLE ONLY public.employees
    ADD CONSTRAINT uq_employees_code UNIQUE (code);
ALTER TABLE ONLY public.group_memberships
    ADD CONSTRAINT uq_group_memberships_group_account UNIQUE (group_id, account_id);
ALTER TABLE ONLY public.groups
    ADD CONSTRAINT uq_groups_code UNIQUE (code);
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT uq_messages_conversation_seq UNIQUE (conversation_id, seq);
ALTER TABLE ONLY public.resources
    ADD CONSTRAINT uq_resources_code UNIQUE (code);
ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT uq_tickets_number UNIQUE (number);
ALTER TABLE ONLY public.tool_invocations
    ADD CONSTRAINT uq_tool_invocations_conversation_call UNIQUE (conversation_id, tool_call_id);
CREATE INDEX checkpoint_blobs_thread_id_idx ON lg.checkpoint_blobs USING btree (thread_id);
CREATE INDEX checkpoint_writes_thread_id_idx ON lg.checkpoint_writes USING btree (thread_id);
CREATE INDEX checkpoints_thread_id_idx ON lg.checkpoints USING btree (thread_id);
CREATE INDEX ix_approval_requests_approver_status ON public.approval_requests USING btree (approver_id, status);
CREATE INDEX ix_audit_log_actor ON public.audit_log USING btree (actor_id);
CREATE INDEX ix_audit_log_conversation ON public.audit_log USING btree (conversation_id);
CREATE INDEX ix_audit_log_ts ON public.audit_log USING btree (ts);
CREATE INDEX ix_catalog_requests_employee_item_status ON public.catalog_requests USING btree (employee_id, item_id, status);
CREATE INDEX ix_conversation_events_undelivered ON public.conversation_events USING btree (conversation_id) WHERE (delivered_at IS NULL);
CREATE INDEX ix_document_acl_principal ON public.document_acl USING btree (principal_type, principal_value);
CREATE INDEX ix_document_chunks_document ON public.document_chunks USING btree (document_id);
CREATE INDEX ix_group_memberships_account ON public.group_memberships USING btree (account_id);
CREATE INDEX ix_otp_challenges_conversation ON public.otp_challenges USING btree (conversation_id);
CREATE INDEX ix_otp_challenges_employee_created ON public.otp_challenges USING btree (employee_id, created_at);
CREATE INDEX ix_otp_challenges_source_created ON public.otp_challenges USING btree (source_key, created_at);
CREATE INDEX ix_ticket_events_ticket_created ON public.ticket_events USING btree (ticket_id, created_at);
CREATE INDEX ix_tickets_parent ON public.tickets USING btree (parent_ticket_id);
CREATE INDEX ix_tickets_queue ON public.tickets USING btree (status, priority, assigned_group);
CREATE INDEX ix_tickets_requester_created ON public.tickets USING btree (requester_id, created_at);
CREATE INDEX ix_tool_invocations_conversation_tool ON public.tool_invocations USING btree (conversation_id, tool_name);
CREATE UNIQUE INDEX uq_approval_requests_live_action_hash ON public.approval_requests USING btree (action_hash) WHERE (status = ANY (ARRAY['pending'::text, 'approved'::text]));
CREATE UNIQUE INDEX uq_registered_devices_active_employee ON public.registered_devices USING btree (employee_id) WHERE is_active;
CREATE UNIQUE INDEX uq_tickets_open_intake_key ON public.tickets USING btree (conversation_id, intake_key) WHERE ((intake_key IS NOT NULL) AND (status <> ALL (ARRAY['resolved'::text, 'closed'::text, 'rejected'::text, 'cancelled'::text])));
CREATE UNIQUE INDEX uq_tool_invocations_natural_key ON public.tool_invocations USING btree (natural_key) WHERE (natural_key IS NOT NULL);
ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT fk_accounts_employee_id_employees FOREIGN KEY (employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.approval_requests
    ADD CONSTRAINT fk_approval_requests_approver_id_employees FOREIGN KEY (approver_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.approval_requests
    ADD CONSTRAINT fk_approval_requests_catalog_request_id_catalog_requests FOREIGN KEY (catalog_request_id) REFERENCES public.catalog_requests(id);
ALTER TABLE ONLY public.approval_requests
    ADD CONSTRAINT fk_approval_requests_requester_id_employees FOREIGN KEY (requester_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.approval_requests
    ADD CONSTRAINT fk_approval_requests_ticket_id_tickets FOREIGN KEY (ticket_id) REFERENCES public.tickets(id);
ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT fk_catalog_items_owner_employee_id_employees FOREIGN KEY (owner_employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.catalog_requests
    ADD CONSTRAINT fk_catalog_requests_employee_id_employees FOREIGN KEY (employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.catalog_requests
    ADD CONSTRAINT fk_catalog_requests_item_id_catalog_items FOREIGN KEY (item_id) REFERENCES public.catalog_items(id);
ALTER TABLE ONLY public.catalog_requests
    ADD CONSTRAINT fk_catalog_requests_ticket_id_tickets FOREIGN KEY (ticket_id) REFERENCES public.tickets(id);
ALTER TABLE ONLY public.conversation_events
    ADD CONSTRAINT fk_conversation_events_conversation_id_conversations FOREIGN KEY (conversation_id) REFERENCES public.conversations(id);
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT fk_conversations_authenticated_employee_id_employees FOREIGN KEY (authenticated_employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT fk_conversations_claimed_employee_id_employees FOREIGN KEY (claimed_employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT fk_conversations_verified_employee_id_employees FOREIGN KEY (verified_employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.departments
    ADD CONSTRAINT fk_departments_head_employee_id_employees FOREIGN KEY (head_employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.device_messages
    ADD CONSTRAINT fk_device_messages_device_id_registered_devices FOREIGN KEY (device_id) REFERENCES public.registered_devices(id);
ALTER TABLE ONLY public.document_acl
    ADD CONSTRAINT fk_document_acl_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id);
ALTER TABLE ONLY public.document_chunks
    ADD CONSTRAINT fk_document_chunks_document_id_documents FOREIGN KEY (document_id) REFERENCES public.documents(id);
ALTER TABLE ONLY public.documents
    ADD CONSTRAINT fk_documents_owner_employee_id_employees FOREIGN KEY (owner_employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.employees
    ADD CONSTRAINT fk_employees_department_id_departments FOREIGN KEY (department_id) REFERENCES public.departments(id);
ALTER TABLE ONLY public.employees
    ADD CONSTRAINT fk_employees_manager_id_employees FOREIGN KEY (manager_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.group_memberships
    ADD CONSTRAINT fk_group_memberships_account_id_accounts FOREIGN KEY (account_id) REFERENCES public.accounts(id);
ALTER TABLE ONLY public.group_memberships
    ADD CONSTRAINT fk_group_memberships_group_id_groups FOREIGN KEY (group_id) REFERENCES public.groups(id);
ALTER TABLE ONLY public.group_memberships
    ADD CONSTRAINT fk_group_memberships_source_ticket_id_tickets FOREIGN KEY (source_ticket_id) REFERENCES public.tickets(id);
ALTER TABLE ONLY public.groups
    ADD CONSTRAINT fk_groups_department_id_departments FOREIGN KEY (department_id) REFERENCES public.departments(id);
ALTER TABLE ONLY public.jml_requests
    ADD CONSTRAINT fk_jml_requests_requested_by_id_employees FOREIGN KEY (requested_by_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.jml_requests
    ADD CONSTRAINT fk_jml_requests_subject_employee_id_employees FOREIGN KEY (subject_employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.jml_requests
    ADD CONSTRAINT fk_jml_requests_target_department_id_departments FOREIGN KEY (target_department_id) REFERENCES public.departments(id);
ALTER TABLE ONLY public.jml_requests
    ADD CONSTRAINT fk_jml_requests_ticket_id_tickets FOREIGN KEY (ticket_id) REFERENCES public.tickets(id);
ALTER TABLE ONLY public.llm_calls
    ADD CONSTRAINT fk_llm_calls_conversation_id_conversations FOREIGN KEY (conversation_id) REFERENCES public.conversations(id);
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT fk_messages_conversation_id_conversations FOREIGN KEY (conversation_id) REFERENCES public.conversations(id);
ALTER TABLE ONLY public.otp_challenges
    ADD CONSTRAINT fk_otp_challenges_conversation_id_conversations FOREIGN KEY (conversation_id) REFERENCES public.conversations(id);
ALTER TABLE ONLY public.otp_challenges
    ADD CONSTRAINT fk_otp_challenges_employee_id_employees FOREIGN KEY (employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.registered_devices
    ADD CONSTRAINT fk_registered_devices_employee_id_employees FOREIGN KEY (employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.resources
    ADD CONSTRAINT fk_resources_access_group_id_groups FOREIGN KEY (access_group_id) REFERENCES public.groups(id);
ALTER TABLE ONLY public.resources
    ADD CONSTRAINT fk_resources_department_id_departments FOREIGN KEY (department_id) REFERENCES public.departments(id);
ALTER TABLE ONLY public.resources
    ADD CONSTRAINT fk_resources_owner_employee_id_employees FOREIGN KEY (owner_employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.ticket_events
    ADD CONSTRAINT fk_ticket_events_actor_id_employees FOREIGN KEY (actor_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.ticket_events
    ADD CONSTRAINT fk_ticket_events_ticket_id_tickets FOREIGN KEY (ticket_id) REFERENCES public.tickets(id);
ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT fk_tickets_affected_employee_id_employees FOREIGN KEY (affected_employee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT fk_tickets_assignee_id_employees FOREIGN KEY (assignee_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT fk_tickets_conversation_id_conversations FOREIGN KEY (conversation_id) REFERENCES public.conversations(id);
ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT fk_tickets_parent_ticket_id_tickets FOREIGN KEY (parent_ticket_id) REFERENCES public.tickets(id);
ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT fk_tickets_requester_id_employees FOREIGN KEY (requester_id) REFERENCES public.employees(id);
ALTER TABLE ONLY public.tool_invocations
    ADD CONSTRAINT fk_tool_invocations_conversation_id_conversations FOREIGN KEY (conversation_id) REFERENCES public.conversations(id);
ALTER TABLE ONLY public.tool_invocations
    ADD CONSTRAINT fk_tool_invocations_message_id_messages FOREIGN KEY (message_id) REFERENCES public.messages(id);
ALTER TABLE ONLY public.tool_invocations
    ADD CONSTRAINT fk_tool_invocations_parent_invocation_id_tool_invocations FOREIGN KEY (parent_invocation_id) REFERENCES public.tool_invocations(id);
CREATE POLICY chunk_visible ON public.document_chunks FOR SELECT TO helpdesk_app USING ((EXISTS ( SELECT 1
   FROM public.documents d
  WHERE (d.id = document_chunks.document_id))));
CREATE POLICY doc_visible ON public.documents FOR SELECT TO helpdesk_app USING (((visibility = 'public'::text) OR ((NULLIF(current_setting('app.authenticated'::text, true), ''::text) = 'true'::text) AND ((visibility = 'internal'::text) OR ((visibility = 'restricted'::text) AND (EXISTS ( SELECT 1
   FROM public.document_acl a
  WHERE ((a.document_id = documents.id) AND (((a.principal_type = 'department'::text) AND (a.principal_value = NULLIF(current_setting('app.department'::text, true), ''::text))) OR ((a.principal_type = 'role'::text) AND (a.principal_value = NULLIF(current_setting('app.role'::text, true), ''::text))))))))))));
ALTER TABLE public.document_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;
GRANT USAGE ON SCHEMA lg TO helpdesk_app;
GRANT USAGE ON SCHEMA public TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE lg.checkpoint_blobs TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE lg.checkpoint_migrations TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE lg.checkpoint_writes TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE lg.checkpoints TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.accounts TO helpdesk_app;
GRANT USAGE ON SEQUENCE public.approval_number_seq TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.approval_requests TO helpdesk_app;
GRANT SELECT,INSERT ON TABLE public.audit_log TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.catalog_items TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.catalog_requests TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.conversation_events TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.conversations TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.departments TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.device_messages TO helpdesk_app;
GRANT SELECT ON TABLE public.document_acl TO helpdesk_app;
GRANT SELECT ON TABLE public.document_chunks TO helpdesk_app;
GRANT SELECT ON TABLE public.documents TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.employees TO helpdesk_app;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.group_memberships TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.groups TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.jml_requests TO helpdesk_app;
GRANT SELECT,INSERT ON TABLE public.llm_calls TO helpdesk_app;
GRANT SELECT,INSERT ON TABLE public.messages TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.otp_challenges TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.registered_devices TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.resources TO helpdesk_app;
GRANT SELECT,INSERT ON TABLE public.ticket_events TO helpdesk_app;
GRANT USAGE ON SEQUENCE public.ticket_number_inc_seq TO helpdesk_app;
GRANT USAGE ON SEQUENCE public.ticket_number_inq_seq TO helpdesk_app;
GRANT USAGE ON SEQUENCE public.ticket_number_req_seq TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.tickets TO helpdesk_app;
GRANT SELECT,INSERT,UPDATE ON TABLE public.tool_invocations TO helpdesk_app;
ALTER DEFAULT PRIVILEGES FOR ROLE helpdesk_owner IN SCHEMA lg GRANT SELECT,USAGE ON SEQUENCES TO helpdesk_app;
ALTER DEFAULT PRIVILEGES FOR ROLE helpdesk_owner IN SCHEMA lg GRANT SELECT,INSERT,UPDATE ON TABLES TO helpdesk_app;
