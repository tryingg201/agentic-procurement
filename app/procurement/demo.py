"""Local demo only: load a synthetic request and run the real LLM agent."""
import argparse
from datetime import date
from app.procurement.agent import ProcurementAgent
from app.procurement.llm import ChatModel, ModelError
from app.procurement.tools import AuthContext, ProcurementTools
from app.shared.contracts import PurchaseRequest

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--org",default="tech-demo")
    parser.add_argument("--user",default="tech-employee")
    parser.add_argument("--request-id",default="req-stock")
    parser.add_argument("--as-of",default="2026-12-18")
    args=parser.parse_args()
    tools=ProcurementTools(AuthContext(organization_id=args.org,user_id=args.user))
    rows=tools._query_once("""SELECT id AS request_id, organization_id, user_id, product_id,quantity,
                    deadline,max_budget_minor,currency,notes FROM purchase_requests
                    WHERE organization_id=%s AND user_id=%s AND id=%s""",
                    (args.org,args.user,args.request_id))
    if not rows:
        raise SystemExit("Demo request not found in this scope.")
    request=PurchaseRequest.model_validate(rows[0])
    try:
        model=ChatModel()
    except ModelError as exc:
        raise SystemExit(str(exc))
    result=ProcurementAgent(model,tools).run(request,[{"role":"user","content":request.notes}],date.fromisoformat(args.as_of))
    print(result.model_dump_json(indent=2))
    if result.status=="escalated":
        raise SystemExit(2)

if __name__=="__main__":
    main()
