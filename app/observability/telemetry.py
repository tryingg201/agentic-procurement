"""OpenTelemetry for the agents: a span per node, tool call and LLM call; metrics; redacted logs.

Pinned to opentelemetry-sdk 1.46.x (see requirements-compliance.txt).
Enabled when OTEL_EXPORTER_OTLP_ENDPOINT is set (e.g. http://otel-collector:4318);
otherwise everything is a no-op, so agents and tests run without a collector.

Wrappers keep agent code unchanged:
    model = TracedModel(ChatModel(), agent="procurement", prompt_version="procurement-v1")
    tools = TracedTools(ProcurementTools(ctx), agent="procurement")
    with node("procurement", request_id=req.request_id): agent.run(...)
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from contextlib import contextmanager

from opentelemetry import metrics, trace
from opentelemetry.trace import Status, StatusCode

from app.security.guards import redact

_STATE = {"ready": False, "logger": None}
SERVICE_VERSION = os.getenv("SERVICE_VERSION") or "dev"


def _git_rev():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def setup(service_name: str = "procurement-agents", *, span_exporter=None, metric_reader=None, log_exporter=None):
    """Configure providers once. Exporter arguments are for tests (in-memory)."""
    if _STATE["ready"]:
        return
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint and span_exporter is None:
        _STATE["ready"] = True
        return
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
    try:
        from opentelemetry.logs import set_logger_provider
    except ImportError:  # older SDKs
        from opentelemetry._logs import set_logger_provider
    from opentelemetry.sdk.logs import LoggerProvider
    from opentelemetry.sdk.logs.export import BatchLogRecordProcessor, SimpleLogRecordProcessor

    resource = Resource.create({"service.name": service_name, "service.version": SERVICE_VERSION,
                                "deployment.environment": os.getenv("DEPLOY_ENV", "local"), "vcs.revision": _git_rev()})
    tp = TracerProvider(resource=resource)
    lp = LoggerProvider(resource=resource)
    if span_exporter is not None:
        tp.add_span_processor(SimpleSpanProcessor(span_exporter))
        readers = [metric_reader] if metric_reader is not None else []
        if log_exporter is not None:
            lp.add_log_record_processor(SimpleLogRecordProcessor(log_exporter))
    else:
        from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        readers = [PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=5000)]
        lp.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    trace.set_tracer_provider(tp)
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=readers))
    set_logger_provider(lp)
    _STATE["logger"] = lp.get_logger("agents")
    _STATE["providers"] = (tp, lp)
    _STATE["ready"] = True
    _make_instruments()


def shutdown():
    for p in _STATE.get("providers", ()):
        try:
            p.force_flush()
        except Exception:
            pass
    try:
        metrics.get_meter_provider().force_flush()
    except Exception:
        pass


tracer = trace.get_tracer("procurement.agents")
_I = {}


def _make_instruments():
    m = metrics.get_meter("procurement.agents")
    _I.update(
        sessions=m.create_counter("agent_sessions_total", description="Completed sessions by outcome"),
        session_ms=m.create_histogram("agent_session_duration_ms", unit="ms", description="Session wall time"),
        tool_calls=m.create_counter("agent_tool_calls_total", description="Tool calls by tool/ok/error"),
        tool_ms=m.create_histogram("agent_tool_latency_ms", unit="ms", description="Tool latency"),
        llm_calls=m.create_counter("agent_llm_calls_total", description="LLM calls by model/ok"),
        llm_ms=m.create_histogram("agent_llm_latency_ms", unit="ms", description="LLM latency"),
        tokens=m.create_counter("agent_llm_tokens_total", description="LLM tokens by model/type"),
        guard=m.create_counter("agent_guard_blocks_total", description="Guard blocks and quarantines by label"),
        escalations=m.create_counter("agent_escalations_total", description="Escalations to humans by reason"),
        approvals=m.create_counter("agent_approval_decisions_total", description="Human approval decisions"),
        drift=m.create_gauge("agent_drift_psi", description="Population stability index vs. reference window"),
    )


def _inst(name):
    if not _I:
        _make_instruments()
    return _I[name]


def log(event: str, severity: str = "INFO", **attrs):
    """Structured log record to Loki (via OTLP). Text is PII/secret-redacted."""
    lg = _STATE.get("logger")
    if lg is None:
        return
    try:
        from opentelemetry.logs import LogRecord, SeverityNumber
    except ImportError:
        from opentelemetry._logs import LogRecord, SeverityNumber
    clean = {k: (redact(v) if isinstance(v, str) else v) for k, v in attrs.items() if v is not None}
    clean = {k: (v if isinstance(v, (str, int, float, bool)) else json.dumps(v, default=str)) for k, v in clean.items()}
    lg.emit(LogRecord(body=redact(event), severity_text=severity,
                      severity_number=getattr(SeverityNumber, severity, SeverityNumber.INFO),
                      attributes={"event": event, **clean}))


@contextmanager
def node(name: str, **attrs):
    """Span for one orchestration node (procurement, compliance, approval, order...)."""
    with tracer.start_as_current_span(f"node.{name}") as span:
        span.set_attribute("agent.node", name)
        for k, v in attrs.items():
            if v is not None:
                span.set_attribute(k, v if isinstance(v, (str, int, float, bool)) else str(v))
        try:
            yield span
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
            raise


def trace_id_hex(span=None) -> str:
    ctx = (span or trace.get_current_span()).get_span_context()
    return format(ctx.trace_id, "032x") if ctx and ctx.trace_id else ""


def record_session(outcome: str, duration_ms: float, **labels):
    _inst("sessions").add(1, {"outcome": outcome, **labels})
    _inst("session_ms").record(duration_ms, {"outcome": outcome})


def record_guard(labels, source: str):
    for l in labels or ["unknown"]:
        _inst("guard").add(1, {"label": l, "source": source})


def record_escalation(reason: str, agent: str):
    _inst("escalations").add(1, {"reason": reason, "agent": agent})


def record_approval(decision: str, role: str):
    _inst("approvals").add(1, {"decision": decision, "role": role})


def record_drift(feature: str, psi: float):
    _inst("drift").set(psi, {"feature": feature})


class TracedModel:
    """Span per LLM call with model, prompt version, tokens and latency."""

    def __init__(self, delegate, *, agent: str, prompt_version: str):
        self.delegate, self.agent, self.prompt_version = delegate, agent, prompt_version
        self.provider = getattr(delegate, "provider", "unknown")
        self.model = getattr(delegate, "model", "unknown")

    def chat(self, messages, tools):
        with tracer.start_as_current_span("llm.chat") as span:
            span.set_attributes({"gen_ai.system": self.provider, "gen_ai.request.model": self.model, "gen_ai.operation.name": "chat",
                                 "agent.name": self.agent, "prompt.version": self.prompt_version, "llm.messages": len(messages)})
            t0 = time.monotonic()
            try:
                message, telemetry = self.delegate.chat(messages, tools)
            except Exception as exc:
                ms = (time.monotonic() - t0) * 1000
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
                _inst("llm_calls").add(1, {"model": self.model, "agent": self.agent, "ok": "false"})
                _inst("llm_ms").record(ms, {"model": self.model, "agent": self.agent})
                raise
            ms = (time.monotonic() - t0) * 1000
            usage = (telemetry or {}).get("usage") or {}
            inp, out = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
            span.set_attributes({"gen_ai.usage.input_tokens": inp, "gen_ai.usage.output_tokens": out,
                                 "llm.latency_ms": round(ms, 1), "llm.tool_calls": len(message.get("tool_calls") or [])})
            _inst("llm_calls").add(1, {"model": self.model, "agent": self.agent, "ok": "true"})
            _inst("llm_ms").record(ms, {"model": self.model, "agent": self.agent})
            _inst("tokens").add(inp, {"model": self.model, "type": "input"})
            _inst("tokens").add(out, {"model": self.model, "type": "output"})
            return message, telemetry


class TracedTools:
    """Span per tool call; arguments are redacted before they become span attributes."""

    def __init__(self, delegate, *, agent: str):
        self.delegate, self.agent = delegate, agent
        self.context = delegate.context

    def __getattr__(self, item):
        return getattr(self.delegate, item)

    def tool_schemas(self):
        return self.delegate.tool_schemas()

    def execute(self, name, parameters=None):
        with tracer.start_as_current_span(f"tool.{name}") as span:
            span.set_attributes({"tool.name": name, "agent.name": self.agent,
                                 "tool.arguments": redact(json.dumps(parameters or {}, default=str))[:500]})
            t0 = time.monotonic()
            result = self.delegate.execute(name, parameters)
            ms = (time.monotonic() - t0) * 1000
            code = result.error.code if result.error else "OK"
            span.set_attributes({"tool.ok": result.ok, "tool.error_code": code, "tool.latency_ms": round(ms, 1)})
            if not result.ok:
                span.set_status(Status(StatusCode.ERROR, code))
            _inst("tool_calls").add(1, {"tool": name, "agent": self.agent, "ok": str(result.ok).lower(), "error_code": code})
            _inst("tool_ms").record(ms, {"tool": name, "agent": self.agent})
            return result
