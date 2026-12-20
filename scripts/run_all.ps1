# Runs the whole live evaluation on a Windows laptop (PowerShell), from the repo root:
#   powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1 -ModelA "qwen3:4b" -ModelB "llama3.1:8b"
# Model B on Groq instead of Ollama:
#   ... -ModelB "llama-3.1-8b-instant" -ProviderB groq -DelaySeconds 4
# Needs: Docker Desktop running, Python 3.11+, Ollama running with the models pulled,
# and a local .env (never committed) holding any API keys.
param(
    [Parameter(Mandatory = $true)][string]$ModelA,
    [Parameter(Mandatory = $true)][string]$ModelB,
    [string]$ProviderA = "ollama",
    [string]$ProviderB = "ollama",
    [int]$Runs = 5,
    [double]$DelaySeconds = 0,
    [switch]$SkipDocker
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

function Step($text) { Write-Host "`n=== $text ===" -ForegroundColor Cyan }

# Load .env into this process only (keys are never printed).
if (Test-Path .env) {
    Get-Content .env | Where-Object { $_ -match '^\s*([A-Z0-9_]+)\s*=\s*(.+?)\s*$' } | ForEach-Object {
        $null = $_ -match '^\s*([A-Z0-9_]+)\s*=\s*(.+?)\s*$'
        [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], "Process")
    }
}
$env:DATABASE_URL = "postgresql://procurement@localhost:5433/procurement"
$env:PYTHONUTF8 = "1"

Step "Python environment"
if (-not (Test-Path .venv)) { python -m venv .venv }
& .\.venv\Scripts\Activate.ps1
python -m pip install -q -r requirements-procurement.txt -r requirements-compliance.txt

if (-not $SkipDocker) {
    Step "Starting database, monitoring stack and simulator (docker compose)"
    docker compose up -d --build
    Write-Host "Waiting for the database..."
    for ($i = 0; $i -lt 60; $i++) {
        docker compose exec -T db pg_isready -U procurement -d procurement *> $null
        if ($LASTEXITCODE -eq 0) { break }
        Start-Sleep 2
    }
}

Step "Tests"
python -m pytest -q tests

function Eval($provider, $model, $split, $prompt) {
    $env:LLM_PROVIDER = $provider; $env:LLM_MODEL = $model
    Step "Eval: $provider/$model  split=$split  prompt=$prompt  runs=$Runs"
    python -m app.compliance.eval_runner --model live --split $split --runs $Runs --prompt-version $prompt --delay-seconds $DelaySeconds
}

# C2: two models, same prompt, development split
Eval $ProviderA $ModelA "development" "compliance-v1"
Eval $ProviderB $ModelB "development" "compliance-v1"
# C11: prompt v1 vs v2 on model A
Eval $ProviderA $ModelA "development" "compliance-v2"
# C7: exemplars before/after on the held-out split (final measurement only)
Eval $ProviderA $ModelA "held_out" "compliance-v1"
Eval $ProviderA $ModelA "held_out" "compliance-v1-exemplars"

Step "Red team with the real model (C12)"
$env:LLM_PROVIDER = $ProviderA; $env:LLM_MODEL = $ModelA
python -m app.security.redteam --model live --delay-seconds $DelaySeconds

Step "Retrieval (C6)"
python evals/runner/retrieval_eval.py

Step "Comparison table -> docs/results-live.md"
python evals/runner/compare_runs.py --out docs/results-live.md

Step "Export model outputs for human labelling (C9 judge kappa)"
$dev = Get-ChildItem artifacts/compliance -Directory | Sort-Object Name | Where-Object {
    (Get-Content "$($_.FullName)/metadata.json" | ConvertFrom-Json).split -eq "development" -and
    (Get-Content "$($_.FullName)/metadata.json" | ConvertFrom-Json).model_kind -eq "live" } | Select-Object -First 1
if ($dev) { python evals/runner/judge_agreement.py export "$($dev.FullName)/runs.jsonl" }

Step "Done"
Write-Host "Results table : docs/results-live.md"
Write-Host "Raw artifacts : artifacts/"
Write-Host "Grafana       : http://localhost:3000   Prometheus alerts: http://localhost:9090/alerts"
Write-Host "Next: fill human_label in evals/compliance/human_labels.csv, then run:"
Write-Host "  python evals/runner/judge_agreement.py judge <same runs.jsonl>"
