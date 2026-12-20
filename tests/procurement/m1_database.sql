-- Run in the demo PostgreSQL database after schema and fixtures.
-- Any failed assertion aborts psql when ON_ERROR_STOP is on.
BEGIN;
DO $$
DECLARE eligible_qty INTEGER; split_cost BIGINT;
BEGIN
    IF (SELECT count(*) FROM organizations WHERE id IN ('bank-demo','tech-demo')) <> 2 THEN
        RAISE EXCEPTION 'Missing organization fixtures';
    END IF;
    IF (SELECT quantity_available FROM inventory WHERE organization_id='tech-demo' AND id='inv-laptop') IS DISTINCT FROM 4 THEN
        RAISE EXCEPTION 'Tech laptop inventory incorrect';
    END IF;
    IF (SELECT quantity_available FROM inventory WHERE organization_id='bank-demo' AND id='inv-laptop') IS DISTINCT FROM 0 THEN
        RAISE EXCEPTION 'Bank laptop inventory incorrect';
    END IF;
    SELECT sum(o.quantity_available), sum(o.quantity_available::bigint * o.unit_price_minor)
    INTO eligible_qty, split_cost
    FROM supplier_offers o
    JOIN suppliers s ON s.organization_id=o.organization_id AND s.id=o.supplier_id
    JOIN purchase_requests r ON r.organization_id=o.organization_id AND r.product_id=o.product_id
    WHERE r.id='req-split' AND r.organization_id='bank-demo' AND s.is_active
        AND o.currency=r.currency AND o.delivery_date <= r.deadline;
    IF eligible_qty IS DISTINCT FROM 20 OR split_cost IS DISTINCT FROM 58800000::bigint THEN
        RAISE EXCEPTION 'Split fixture yielded wrong quantity or cost: %, %', eligible_qty, split_cost;
    END IF;
    IF EXISTS (SELECT 1 FROM purchase_orders) THEN RAISE EXCEPTION 'M1 must not seed executed purchase orders'; END IF;

    BEGIN
        INSERT INTO inventory(organization_id,id,product_id,quantity_available)
        VALUES ('bank-demo','test-negative','laptop',-1);
        RAISE EXCEPTION 'Negative quantity was accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO supplier_offers(organization_id,id,supplier_id,product_id,quantity_available,unit_price_minor,currency,delivery_date,version)
        VALUES ('bank-demo','test-cross-tenant','vendor-a','monitor',1,100,'EGP','2026-12-20','v1');
        RAISE EXCEPTION 'Cross-tenant product reference was accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO purchase_requests(organization_id,id,user_id,product_id,quantity,deadline,max_budget_minor,currency)
        VALUES ('tech-demo','test-zero-request','tech-employee','laptop',0,'2026-12-23',100,'EGP');
        RAISE EXCEPTION 'Zero request quantity was accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    RAISE NOTICE 'M1 checks passed: fixtures, tenant-scoped referential integrity, price/quantity arithmetic and constraints';
END $$;
ROLLBACK;
