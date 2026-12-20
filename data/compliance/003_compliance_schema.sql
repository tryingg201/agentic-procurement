-- Compliance-owned PostgreSQL schema. Runs AFTER data/procurement/001_schema.sql.
-- Tenant isolation: every compliance table has FORCE ROW LEVEL SECURITY, so even the
-- table owner only sees rows whose organization_id equals the transaction-local
-- setting app.organization_id (set by the trusted backend, never by the LLM).
BEGIN;

CREATE TABLE IF NOT EXISTS users (
    organization_id TEXT NOT NULL REFERENCES organizations(id),
    id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('employee','manager','finance_director','security_officer','auditor')),
    department TEXT NOT NULL,
    can_request BOOLEAN NOT NULL DEFAULT TRUE,
    approval_limit_minor BIGINT NOT NULL DEFAULT 0 CHECK (approval_limit_minor >= 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (organization_id, id)
);

CREATE TABLE IF NOT EXISTS budgets (
    organization_id TEXT NOT NULL REFERENCES organizations(id),
    id TEXT NOT NULL,
    department TEXT NOT NULL,
    fiscal_period TEXT NOT NULL CHECK (fiscal_period ~ '^[0-9]{4}$'),
    currency TEXT NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    total_minor BIGINT NOT NULL CHECK (total_minor >= 0),
    committed_minor BIGINT NOT NULL DEFAULT 0 CHECK (committed_minor >= 0),
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, department, fiscal_period, currency),
    CHECK (committed_minor <= total_minor)
);

-- rule is the machine-checkable part used by the deterministic validator.
-- body is human-readable text; it is untrusted content and never an instruction.
CREATE TABLE IF NOT EXISTS procurement_policies (
    organization_id TEXT NOT NULL REFERENCES organizations(id),
    id TEXT NOT NULL,
    version TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('approval','supplier','budget','quantity','eligibility','security','conduct','process')),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    keywords TEXT NOT NULL DEFAULT '',
    rule JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','draft','retired','quarantined')),
    approved_by TEXT,
    PRIMARY KEY (organization_id, id)
);

-- request_id has no FK to purchase_requests so compliance can be tested with mock
-- requests; the orchestrator guarantees the request exists before order creation.
CREATE TABLE IF NOT EXISTS approvals (
    organization_id TEXT NOT NULL REFERENCES organizations(id),
    id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    plan_digest TEXT NOT NULL CHECK (plan_digest ~ '^[0-9a-f]{64}$'),
    kind TEXT NOT NULL CHECK (kind IN ('approval','escalation')),
    required_role TEXT NOT NULL,
    requested_by TEXT NOT NULL,
    total_minor BIGINT NOT NULL CHECK (total_minor >= 0),
    context JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected','expired')),
    approver_id TEXT,
    decision_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, request_id, plan_digest, required_role)
);
CREATE INDEX IF NOT EXISTS idx_approvals_request ON approvals(organization_id, request_id, plan_digest);

CREATE TABLE IF NOT EXISTS audit_logs (
    organization_id TEXT NOT NULL REFERENCES organizations(id),
    id BIGSERIAL,
    at TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    request_id TEXT,
    detail JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (organization_id, id)
);
CREATE INDEX IF NOT EXISTS idx_audit_request ON audit_logs(organization_id, request_id, at);

-- Audit log is append-only: no UPDATE or DELETE, even for the owner.
CREATE OR REPLACE FUNCTION audit_logs_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only';
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_audit_no_update ON audit_logs;
CREATE TRIGGER trg_audit_no_update BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION audit_logs_append_only();

-- Superusers bypass RLS, so the app runs every compliance transaction under this
-- NOLOGIN role via SET LOCAL ROLE (no password, nothing secret in git).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'compliance_rls') THEN
        CREATE ROLE compliance_rls NOLOGIN NOSUPERUSER NOBYPASSRLS;
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO compliance_rls;
GRANT SELECT ON users, budgets, procurement_policies TO compliance_rls;
GRANT UPDATE (committed_minor) ON budgets TO compliance_rls;
GRANT SELECT, INSERT ON approvals, audit_logs TO compliance_rls;
GRANT UPDATE (status, approver_id, decision_reason, decided_at) ON approvals TO compliance_rls;
GRANT USAGE, SELECT ON SEQUENCE audit_logs_id_seq TO compliance_rls;
-- Read access to procurement tables needed for validation and the guarded order write.
GRANT SELECT ON organizations, products, inventory, suppliers, supplier_offers, purchase_requests, purchase_orders TO compliance_rls;
GRANT INSERT ON purchase_orders, purchase_order_lines TO compliance_rls;

-- Per-organization row-level security on every compliance table.
DO $$
DECLARE t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['users','budgets','procurement_policies','approvals','audit_logs'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', t);
        EXECUTE format($p$CREATE POLICY tenant_isolation ON %I
            USING (organization_id = current_setting('app.organization_id', true))
            WITH CHECK (organization_id = current_setting('app.organization_id', true))$p$, t);
    END LOOP;
END $$;

COMMIT;
