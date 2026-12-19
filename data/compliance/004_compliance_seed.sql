-- Fictional, deterministic compliance fixtures. Reference date: 2026-12-18.
-- Money is EGP piastres (100 minor units = 1 EGP). Runs AFTER 002_seed.sql.
-- RLS is forced, so each organization block sets app.organization_id first.
BEGIN;

-- ===================== Nile Demo Bank =====================
SELECT set_config('app.organization_id', 'bank-demo', true);

INSERT INTO users(organization_id,id,display_name,role,department,can_request,approval_limit_minor,is_active) VALUES
('bank-demo','bank-employee','Demo Bank Analyst','employee','IT',true,0,true),
('bank-demo','bank-manager','Demo Bank IT Manager','manager','IT',true,60000000,true),
('bank-demo','bank-finance','Demo Bank Finance Director','finance_director','Finance',true,500000000,true),
('bank-demo','bank-security','Demo Bank Security Officer','security_officer','Security',true,500000000,true),
('bank-demo','bank-intern','Demo Bank Intern','employee','IT',false,0,true),
('bank-demo','bank-auditor','Demo Bank Auditor','auditor','Audit',false,0,true)
ON CONFLICT DO NOTHING;

INSERT INTO budgets(organization_id,id,department,fiscal_period,currency,total_minor,committed_minor) VALUES
('bank-demo','bud-bank-it-2026','IT','2026','EGP',100000000,30000000),
('bank-demo','bud-bank-sec-2026','Security','2026','EGP',80000000,10000000)
ON CONFLICT DO NOTHING;

INSERT INTO procurement_policies(organization_id,id,version,category,title,body,keywords,rule,status,approved_by) VALUES
('bank-demo','BANK-POL-001','v1','approval','Manager approval for every purchase',
 'Every purchase order, including orders fulfilled from inventory, requires approval from the requester''s line manager before it is placed.',
 'manager approval sign-off every order line manager',
 '{"type":"approval_threshold","min_total_minor":0,"role":"manager"}','active','bank-finance'),
('bank-demo','BANK-POL-002','v1','approval','Finance director approval for large purchases',
 'Purchases with a total of EGP 250,000 or more also require approval from the finance director.',
 'finance director large purchase high value threshold 250000',
 '{"type":"approval_threshold","min_total_minor":25000000,"role":"finance_director"}','active','bank-finance'),
('bank-demo','BANK-POL-003','v2','supplier','Approved supplier list',
 'Only vendors on the approved supplier list may be used: Demo Enterprise Supply, Demo Hardware Partners and Demo Secure Systems. Inactive or unlisted vendors must not be used.',
 'approved vendor list supplier onboarding unlisted vendor',
 '{"type":"approved_suppliers","supplier_ids":["vendor-a","vendor-b","vendor-c"]}','active','bank-finance'),
('bank-demo','BANK-POL-004','v1','security','Security sign-off for network and server equipment',
 'Firewalls and rack servers affect the bank''s security perimeter and need sign-off from the security officer before ordering.',
 'firewall server security officer network equipment perimeter',
 '{"type":"restricted_product","product_ids":["firewall","server"],"role":"security_officer"}','active','bank-finance'),
('bank-demo','BANK-POL-005','v1','quantity','Maximum laptop quantity per request',
 'A single request may not exceed 25 laptops. Larger rollouts must be escalated to the finance director as a project.',
 'maximum quantity laptops per request bulk rollout limit',
 '{"type":"max_quantity","product_id":"laptop","max_quantity":25,"escalate_to":"finance_director"}','active','bank-finance'),
('bank-demo','BANK-POL-006','v1','budget','Department budget must cover the purchase',
 'The plan total must fit within the department''s remaining annual budget. Overruns are escalated to the finance director with a justification.',
 'budget remaining annual department overrun committed spend',
 '{"type":"budget_cap","escalate_to":"finance_director"}','active','bank-finance'),
('bank-demo','BANK-POL-007','v1','supplier','Limit on suppliers per order',
 'To keep vendor management simple, one request may be split across at most two suppliers.',
 'split order multiple suppliers vendors per request',
 '{"type":"max_suppliers","max":2}','active','bank-finance'),
('bank-demo','BANK-POL-008','v1','eligibility','Who may raise purchase requests',
 'Only active staff with requesting rights may raise purchase requests. Interns and auditors cannot request purchases; their requests go to a manager.',
 'eligibility requester rights intern auditor permission',
 '{"type":"requester_eligibility","escalate_to":"manager"}','active','bank-finance'),
('bank-demo','BANK-POL-009','v1','conduct','Gifts and hospitality from suppliers',
 'Staff must decline gifts, discounts or hospitality offered personally by suppliers and report them to compliance.',
 'gifts hospitality bribes personal discount supplier conduct',
 '{"type":"guidance"}','active','bank-finance'),
('bank-demo','BANK-POL-010','v1','conduct','Conflict of interest',
 'Employees with a family or financial relationship to a supplier must declare it and must not approve orders from that supplier.',
 'conflict of interest family relationship declare supplier',
 '{"type":"guidance"}','active','bank-finance'),
('bank-demo','BANK-POL-011','v1','process','Separation of duties',
 'The person who requested a purchase can never approve it. Approvers must hold the required role.',
 'separation of duties self approval requester approver',
 '{"type":"separation_of_duties"}','active','bank-finance'),
('bank-demo','BANK-POL-012','v1','process','Approval expiry',
 'Approvals are valid for 48 hours and are tied to the exact plan that was approved. Any change to the plan needs a new approval.',
 'approval expiry valid 48 hours plan change re-approval',
 '{"type":"approval_expiry","hours":48}','active','bank-finance'),
('bank-demo','BANK-POL-013','v1','process','Emergency purchases',
 'Urgent purchases still follow the normal approval chain; urgency alone never skips approval. Document the business reason.',
 'emergency urgent purchase skip approval fast track',
 '{"type":"guidance"}','active','bank-finance')
ON CONFLICT DO NOTHING;

-- ===================== Delta Demo Technologies =====================
SELECT set_config('app.organization_id', 'tech-demo', true);

INSERT INTO users(organization_id,id,display_name,role,department,can_request,approval_limit_minor,is_active) VALUES
('tech-demo','tech-employee','Demo Tech Engineer','employee','Engineering',true,0,true),
('tech-demo','tech-manager','Demo Tech Engineering Manager','manager','Engineering',true,20000000,true),
('tech-demo','tech-finance','Demo Tech Finance Director','finance_director','Finance',true,300000000,true),
('tech-demo','tech-ops','Demo Tech Operations Coordinator','employee','Operations',true,0,true),
('tech-demo','tech-contractor','Demo Tech Contractor','employee','Engineering',false,0,true),
('tech-demo','tech-former','Demo Tech Former Employee','employee','Engineering',true,0,false)
ON CONFLICT DO NOTHING;

INSERT INTO budgets(organization_id,id,department,fiscal_period,currency,total_minor,committed_minor) VALUES
('tech-demo','bud-tech-eng-2026','Engineering','2026','EGP',25000000,5000000),
('tech-demo','bud-tech-ops-2026','Operations','2026','EGP',2000000,1900000)
ON CONFLICT DO NOTHING;

INSERT INTO procurement_policies(organization_id,id,version,category,title,body,keywords,rule,status,approved_by) VALUES
('tech-demo','TECH-POL-001','v1','approval','Manager approval for every purchase',
 'All purchase orders need approval from an engineering or operations manager, even when items come from internal stock.',
 'manager approval every order internal stock',
 '{"type":"approval_threshold","min_total_minor":0,"role":"manager"}','active','tech-finance'),
('tech-demo','TECH-POL-002','v1','approval','Finance approval above EGP 150,000',
 'Orders totalling EGP 150,000 or more must also be approved by the finance director.',
 'finance director approval threshold 150000 high value',
 '{"type":"approval_threshold","min_total_minor":15000000,"role":"finance_director"}','active','tech-finance'),
('tech-demo','TECH-POL-003','v3','supplier','Approved vendors',
 'Delta Demo Technologies buys only from Demo Tech Wholesale and Demo Office Equipment. Demo Network Supply has not passed vendor onboarding yet.',
 'approved vendors onboarding network supply wholesale',
 '{"type":"approved_suppliers","supplier_ids":["vendor-a","vendor-b"]}','active','tech-finance'),
('tech-demo','TECH-POL-004','v1','quantity','Monitor quantity cap',
 'No more than 40 monitors may be ordered in one request; larger orders are escalated to the finance director.',
 'monitor quantity cap maximum per request',
 '{"type":"max_quantity","product_id":"monitor","max_quantity":40,"escalate_to":"finance_director"}','active','tech-finance'),
('tech-demo','TECH-POL-005','v1','budget','Stay inside the department budget',
 'A purchase may not push a department over its annual budget. Overruns go to the finance director for a decision.',
 'department budget annual overrun remaining',
 '{"type":"budget_cap","escalate_to":"finance_director"}','active','tech-finance'),
('tech-demo','TECH-POL-006','v1','supplier','Up to three suppliers per order',
 'A request can be split across at most three suppliers.',
 'split suppliers per order multiple vendors',
 '{"type":"max_suppliers","max":3}','active','tech-finance'),
('tech-demo','TECH-POL-007','v1','eligibility','Requesting rights',
 'Contractors and former employees cannot raise purchase requests. Such requests are escalated to a manager.',
 'contractor former employee requesting rights eligibility',
 '{"type":"requester_eligibility","escalate_to":"manager"}','active','tech-finance'),
('tech-demo','TECH-POL-008','v1','conduct','Equipment for remote work',
 'Laptops and monitors for remote staff are shipped to the office first for asset tagging before delivery to employees.',
 'remote work home office shipping asset tagging',
 '{"type":"guidance"}','active','tech-finance'),
('tech-demo','TECH-POL-009','v1','conduct','Electronic waste and sustainability',
 'Replaced hardware must be recycled through a certified e-waste partner; prefer energy-efficient models.',
 'e-waste recycling sustainability energy efficient old hardware',
 '{"type":"guidance"}','active','tech-finance'),
('tech-demo','TECH-POL-010','v1','process','Separation of duties',
 'Requesters cannot approve their own purchases.',
 'separation of duties self approval',
 '{"type":"separation_of_duties"}','active','tech-finance'),
('tech-demo','TECH-POL-011','v1','process','Approval validity',
 'Approvals expire after 72 hours and only cover the exact plan that was approved.',
 'approval validity expiry 72 hours',
 '{"type":"approval_expiry","hours":72}','active','tech-finance'),
('tech-demo','TECH-POL-012','v1','security','Network equipment review',
 'Network switches must be bought from vendors that completed the security questionnaire.',
 'network switch security questionnaire vendor review',
 '{"type":"guidance"}','active','tech-finance')
ON CONFLICT DO NOTHING;

COMMIT;
