"""Enumerated column values of the Agent 67 tables; the CHECK constraints are derived from them."""

from enum import StrEnum


class DocumentKind(StrEnum):
    TROUBLESHOOTING = "troubleshooting"
    HOWTO = "howto"
    POLICY = "policy"
    REGULATION = "regulation"
    PROCEDURE = "procedure"
    HANDBOOK = "handbook"


class Visibility(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    RESTRICTED = "restricted"


class SourceFormat(StrEnum):
    MD = "md"
    DOCX = "docx"
    PDF = "pdf"


class PrincipalType(StrEnum):
    DEPARTMENT = "department"
    ROLE = "role"


class LlmPurpose(StrEnum):
    AGENT = "agent"
    DOC_QA_DECOMPOSE = "doc_qa_decompose"
    DOC_QA_REWRITE = "doc_qa_rewrite"
    DOC_QA_GENERATE = "doc_qa_generate"
    USER_SIM = "user_sim"
    JUDGE = "judge"
