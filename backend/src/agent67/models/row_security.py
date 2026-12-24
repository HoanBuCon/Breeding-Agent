"""Row-level security of the document tables, the second layer of BR-19."""

# ERD section 4. Session variables are read through NULLIF because after a
# SET LOCAL ends on a pooled connection current_setting(..., true) returns '' rather than NULL;
# NULL never equals anything, so a missing or emptied variable fails closed.
_DOCUMENTS_POLICY = """
CREATE POLICY doc_visible ON documents FOR SELECT TO {app} USING (
  visibility = 'public'
  OR (NULLIF(current_setting('app.authenticated', true), '') = 'true' AND (
        visibility = 'internal'
        OR (visibility = 'restricted' AND EXISTS (
              SELECT 1 FROM document_acl a WHERE a.document_id = documents.id AND (
                (a.principal_type = 'department'
                  AND a.principal_value = NULLIF(current_setting('app.department', true), ''))
                OR (a.principal_type = 'role'
                  AND a.principal_value = NULLIF(current_setting('app.role', true), ''))
              ))))))
"""
# The subquery on documents is itself subject to the documents policy, so chunks inherit it.
_CHUNKS_POLICY = """
CREATE POLICY chunk_visible ON document_chunks FOR SELECT TO {app} USING (
  EXISTS (SELECT 1 FROM documents d WHERE d.id = document_chunks.document_id)
)
"""

DOCUMENT_ROW_SECURITY = (
    "ALTER TABLE documents ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY",
    _DOCUMENTS_POLICY,
    _CHUNKS_POLICY,
)
