"""Local demo only: load a synthetic request and run the real LLM agent."""
import argparse
import asyncio
import json
from datetime import date
from app.procurement.agent import ProcurementAgent, AgentResult
from app.procurement.llm import ChatModel, ModelError
from app.procurement.privacy import redact_sensitive
from app.procurement.tools import AuthContext, ProcurementTools
from app.shared.contracts import PurchaseRequest

async def run_mcp(model, context, request, conversation, as_of):
    from app.procurement.mcp_client import connect_procurement
    try:
        async with connect_procurement(context) as tools:
            return await asyncio.to_thread(
                ProcurementAgent(model, tools).run, request, conversation, as_of)
    except Exception:
        return AgentResult(status="escalated", reason_code="MCP_UNAVAILABLE",
                           reason_detail="MCP session failed; verify the service and dependencies.")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--org",default="tech-demo")
    parser.add_argument("--user",default="tech-employee")
    parser.add_argument("--request-id",default="req-stock")
    parser.add_argument("--as-of",default="2026-12-18")
    parser.add_argument("--direct", action="store_true", help="Legacy direct-tool baseline")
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
        raise SystemExit(redact_sensitive(str(exc)))
    conversation=[{"role":"user","content":request.notes}]
    as_of=date.fromisoformat(args.as_of)
    if args.direct:
        result=ProcurementAgent(model,tools).run(request,conversation,as_of)
    else:
        result=asyncio.run(run_mcp(model,tools.context,request,conversation,as_of))
    print(json.dumps(
        redact_sensitive(result.model_dump(mode="json")),
        indent=2,
        ensure_ascii=False,
    ))
    if result.status=="escalated":
        raise SystemExit(2)

if __name__=="__main__":
    main()
