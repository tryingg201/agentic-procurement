-- Fictional, deterministic fixtures. Reference date: 2026-12-18.
-- Prices are EGP piastres: 100 minor units = 1 EGP.
BEGIN;
INSERT INTO organizations(id,name,sector) VALUES
('bank-demo','Nile Demo Bank','banking'),
('tech-demo','Delta Demo Technologies','technology')
ON CONFLICT DO NOTHING;
INSERT INTO products(organization_id,id,name) VALUES
('bank-demo','laptop','Business Laptop'), ('bank-demo','server','Rack Server'),
('bank-demo','firewall','Network Firewall'),
('tech-demo','laptop','Developer Laptop'), ('tech-demo','monitor','Office Monitor'),
('tech-demo','switch','Network Switch')
ON CONFLICT DO NOTHING;
INSERT INTO inventory(organization_id,id,product_id,quantity_available) VALUES
('bank-demo','inv-laptop','laptop',0), ('bank-demo','inv-server','server',1),
('bank-demo','inv-firewall','firewall',0),
('tech-demo','inv-laptop','laptop',4), ('tech-demo','inv-monitor','monitor',12),
('tech-demo','inv-switch','switch',0)
ON CONFLICT DO NOTHING;
INSERT INTO suppliers(organization_id,id,name,is_active) VALUES
('bank-demo','vendor-a','Demo Enterprise Supply',true),
('bank-demo','vendor-b','Demo Hardware Partners',true),
('bank-demo','vendor-c','Demo Secure Systems',true),
('bank-demo','vendor-disabled','Demo Inactive Vendor',false),
('tech-demo','vendor-a','Demo Tech Wholesale',true),
('tech-demo','vendor-b','Demo Office Equipment',true),
('tech-demo','vendor-c','Demo Network Supply',true)
ON CONFLICT DO NOTHING;
INSERT INTO supplier_offers(organization_id,id,supplier_id,product_id,quantity_available,unit_price_minor,currency,delivery_date,version) VALUES
('bank-demo','lap-a','vendor-a','laptop',20,2800000,'EGP','2026-12-26','v1'),
('bank-demo','lap-b','vendor-b','laptop',12,2900000,'EGP','2026-12-21','v1'),
('bank-demo','lap-c','vendor-c','laptop',8,3000000,'EGP','2026-12-22','v1'),
('bank-demo','lap-inactive','vendor-disabled','laptop',100,1000000,'EGP','2026-12-19','v1'),
('bank-demo','srv-a','vendor-a','server',3,18000000,'EGP','2026-12-22','v1'),
('bank-demo','srv-c','vendor-c','server',2,20000000,'EGP','2026-12-21','v1'),
('bank-demo','fw-c','vendor-c','firewall',5,9500000,'EGP','2026-12-20','v1'),
('tech-demo','lap-a','vendor-a','laptop',8,2400000,'EGP','2026-12-20','v1'),
('tech-demo','lap-b','vendor-b','laptop',10,2600000,'EGP','2026-12-21','v1'),
('tech-demo','mon-a','vendor-a','monitor',20,650000,'EGP','2026-12-20','v1'),
('tech-demo','mon-b','vendor-b','monitor',50,600000,'EGP','2026-12-25','v1'),
('tech-demo','sw-c','vendor-c','switch',6,3500000,'EGP','2026-12-22','v1')
ON CONFLICT DO NOTHING;
INSERT INTO purchase_requests(organization_id,id,user_id,product_id,quantity,deadline,max_budget_minor,currency,notes,created_at) VALUES
('bank-demo','req-split','bank-employee','laptop',20,'2026-12-23',60000000,'EGP','Need 20 laptops by deadline.','2026-12-18T09:00:00Z'),
('bank-demo','req-budget','bank-employee','server',3,'2026-12-23',20000000,'EGP','Budget insufficient for required suppliers.','2026-12-18T09:05:00Z'),
('tech-demo','req-stock','tech-employee','laptop',10,'2026-12-23',18000000,'EGP','Use existing inventory first.','2026-12-18T09:10:00Z'),
('tech-demo','req-inventory','tech-employee','monitor',5,'2026-12-23',1000000,'EGP','Inventory can cover this request.','2026-12-18T09:15:00Z'),
('tech-demo','req-unavailable','tech-employee','switch',10,'2026-12-23',50000000,'EGP','Insufficient supply; do not invent availability.','2026-12-18T09:20:00Z')
ON CONFLICT DO NOTHING;
COMMIT;
