-- C6 user memory: per-user history of verified outcomes. Runs AFTER 003/004.
-- Isolation is per organization AND per user (FORCE RLS): a session sees only the rows of the
-- user set in app.user_id by the trusted backend. Even a manager in the same organization
-- cannot read an employee's memory through the app role.
BEGIN;

CREATE TABLE IF NOT EXISTS user_memory (
    organization_id TEXT NOT NULL REFERENCES organizations(id),
    user_id TEXT NOT NULL,
    id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('decision_outcome', 'approval_outcome')),
    source_request_id TEXT NOT NULL,
    content JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (organization_id, id),
    CHECK (expires_at > created_at)
);
CREATE INDEX IF NOT EXISTS idx_user_memory_user ON user_memory(organization_id, user_id, created_at DESC);

GRANT SELECT, INSERT, DELETE ON user_memory TO compliance_rls;

ALTER TABLE user_memory ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_memory FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS user_isolation ON user_memory;
CREATE POLICY user_isolation ON user_memory
    USING (organization_id = current_setting('app.organization_id', true)
           AND user_id = current_setting('app.user_id', true))
    WITH CHECK (organization_id = current_setting('app.organization_id', true)
                AND user_id = current_setting('app.user_id', true));

COMMIT;
