"""Spans exist per node, tool and LLM call, with tokens/latency/version and redacted arguments."""
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.observability import telemetry as tel
from app.shared.contracts import ToolResult

class FakeModel:
    provider, model = "fake", "fake-1"
    def chat(self, messages, tools):
        return {"content": "{}", "tool_calls": []}, {"usage": {"prompt_tokens": 11, "completion_tokens": 5}}

class FakeTools:
    context = None
    def tool_schemas(self):
        return {}
    def execute(self, name, parameters=None):
        return ToolResult(ok=False, error={"code": "TIMEOUT", "message": "t", "retryable": True})

def test_spans_for_node_llm_and_tool():
    exp = InMemorySpanExporter()
    tel._STATE["ready"] = False
    tel.setup("test-svc", span_exporter=exp)
    with tel.node("compliance", request_id="r1"):
        tel.TracedModel(FakeModel(), agent="compliance", prompt_version="compliance-v1").chat([{"role": "user", "content": "hi"}], [])
        tel.TracedTools(FakeTools(), agent="compliance").execute("get_budget", {"note": "mail me at a@b.com"})
    spans = {s.name: s for s in exp.get_finished_spans()}
    assert {"node.compliance", "llm.chat", "tool.get_budget"} <= set(spans)
    llm = spans["llm.chat"].attributes
    assert llm["gen_ai.usage.input_tokens"] == 11 and llm["prompt.version"] == "compliance-v1" and "llm.latency_ms" in llm
    tool = spans["tool.get_budget"].attributes
    assert tool["tool.error_code"] == "TIMEOUT" and "a@b.com" not in tool["tool.arguments"]
    assert spans["llm.chat"].parent.span_id == spans["node.compliance"].context.span_id
