-- Procurement-owned PostgreSQL schema. Run before compliance-owned migrations.
BEGIN;
CREATE TABLE IF NOT EXISTS organizations (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sector TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    organization_id TEXT NOT NULL REFERENCES organizations(id),
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (organization_id, id)
);
CREATE TABLE IF NOT EXISTS inventory (
    organization_id TEXT NOT NULL,
    id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    quantity_available INTEGER NOT NULL CHECK (quantity_available >= 0),
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, product_id),
    UNIQUE (organization_id, id, product_id),
    FOREIGN KEY (organization_id, product_id) REFERENCES products(organization_id, id)
);
CREATE TABLE IF NOT EXISTS suppliers (
    organization_id TEXT NOT NULL REFERENCES organizations(id),
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (organization_id, id)
);
CREATE TABLE IF NOT EXISTS supplier_offers (
    organization_id TEXT NOT NULL,
    id TEXT NOT NULL,
    supplier_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    quantity_available INTEGER NOT NULL CHECK (quantity_available >= 0),
    unit_price_minor BIGINT NOT NULL CHECK (unit_price_minor >= 0),
    currency TEXT NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    delivery_date DATE NOT NULL,
    version TEXT NOT NULL,
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, id, product_id),
    FOREIGN KEY (organization_id, supplier_id) REFERENCES suppliers(organization_id, id),
    FOREIGN KEY (organization_id, product_id) REFERENCES products(organization_id, id)
);
CREATE INDEX IF NOT EXISTS idx_offers_product ON supplier_offers(organization_id, product_id, delivery_date);
-- user_id is owned by the compliance branch; add its tenant-scoped FK at integration.
CREATE TABLE IF NOT EXISTS purchase_requests (
    organization_id TEXT NOT NULL,
    id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    deadline DATE NOT NULL,
    max_budget_minor BIGINT NOT NULL CHECK (max_budget_minor >= 0),
    currency TEXT NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, id, product_id),
    FOREIGN KEY (organization_id, product_id) REFERENCES products(organization_id, id)
);
CREATE INDEX IF NOT EXISTS idx_requests_user ON purchase_requests(organization_id, user_id, created_at DESC);
-- The order service must enforce an approved immutable plan in the same transaction.
-- These tables alone do NOT grant permission to create an order.
CREATE TABLE IF NOT EXISTS purchase_orders (
    organization_id TEXT NOT NULL,
    id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    approval_id TEXT NOT NULL,
    plan_digest TEXT NOT NULL CHECK (plan_digest ~ '^[0-9a-f]{64}$'),
    idempotency_key TEXT NOT NULL,
    total_minor BIGINT NOT NULL CHECK (total_minor >= 0),
    currency TEXT NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, idempotency_key),
    UNIQUE (organization_id, request_id),
    UNIQUE (organization_id, approval_id),
    UNIQUE (organization_id, id, product_id),
    FOREIGN KEY (organization_id, request_id, product_id)
        REFERENCES purchase_requests(organization_id, id, product_id)
);
CREATE TABLE IF NOT EXISTS purchase_order_lines (
    organization_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    line_no INTEGER NOT NULL CHECK (line_no > 0),
    product_id TEXT NOT NULL,
    inventory_id TEXT,
    offer_id TEXT,
    offer_version TEXT,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_minor BIGINT NOT NULL CHECK (unit_price_minor >= 0),
    delivery_date DATE NOT NULL,
    PRIMARY KEY (organization_id, order_id, line_no),
    CHECK ((inventory_id IS NOT NULL AND offer_id IS NULL AND offer_version IS NULL AND unit_price_minor = 0)
        OR (inventory_id IS NULL AND offer_id IS NOT NULL AND offer_version IS NOT NULL)),
    FOREIGN KEY (organization_id, order_id, product_id) REFERENCES purchase_orders(organization_id, id, product_id),
    FOREIGN KEY (organization_id, inventory_id, product_id) REFERENCES inventory(organization_id, id, product_id),
    FOREIGN KEY (organization_id, offer_id, product_id) REFERENCES supplier_offers(organization_id, id, product_id)
);
COMMIT;
