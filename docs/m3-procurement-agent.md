# M3 — Procurement agent

The LLM chooses tools and proposes a structured plan. A deterministic validator checks the proposed decision against actual tool evidence, inventory, quote versions, identity, quantities, deadline and lowest feasible cost. It does not read the evaluation datasets or silently replace a model decision with a deterministic answer. Incorrect or incomplete results trigger another model step within limits; failures escalate. No purchase orders are written.

Supported adapters: Ollama local OpenAI-compatible API and Groq OpenAI-compatible API. Choose the exact installed model ID (must support native tool calls). References: https://docs.ollama.com/ and https://console.groq.com/docs/openai.

Local demo (existing M1 DB, same terminal and password):
```powershell
ollama list
$env:LLM_PROVIDER = "ollama"
$env:LLM_MODEL = "<exact model name from ollama list>"
python -m app.procurement.demo
```
For Groq, set LLM_PROVIDER=groq, exact tool-capable LLM_MODEL and GROQ_API_KEY in your shell (never commit it). Both models use the same agent implementation.

The CLI prints the real plan/failure and tool/LLM calls. The default demo request is a development fixture; do not interpret one run as evaluation results. Native tool-call support and actual model quality must be tested. No production authentication in this demo, no MCP yet, no LangGraph or persistent orchestration yet. These belong to later milestones. The max context character budget is a conservative proxy, not exact token counting; reported usage comes from the provider. Tool-level retries are bounded separately and will need explicit trace integration.

## Gemini alternative
Set LLM_PROVIDER=gemini, GEMINI_API_KEY locally, and LLM_MODEL to a tool-capable Gemini model available in your AI Studio project. The same agent uses Google's OpenAI-compatible endpoint. Model permissions and free-tier quotas depend on your project. See https://ai.google.dev/gemini-api/docs/openai. Do not commit API keys. Actual Gemini tool-calling test remains pending.
