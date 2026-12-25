# Live-LLM runs inside Docker (no Python needed on Windows). From the repo root:
#   powershell -ExecutionPolicy Bypass -File scripts\live.ps1 smoke     # 2 quick cases, ~5 min
#   powershell -ExecutionPolicy Bypass -File scripts\live.ps1 full      # everything, several hours
#   powershell -ExecutionPolicy Bypass -File scripts\live.ps1 ablation  # C8 live single vs multi agent
#   powershell -ExecutionPolicy Bypass -File scripts\live.ps1 deepteam  # C12 DeepTeam before/after, local judge
# Needs: docker compose up already done, Ollama running with qwen3.5:4b and qwen3:8b.
param([string]$Mode = "smoke", [string]$ModelA = "qwen3.5:4b", [string]$ModelB = "qwen3:8b",
      [string]$Reasoning = "none", [int]$Runs = 5, [int]$AblationRuns = 3)
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force artifacts | Out-Null
$log = "artifacts\live-$Mode-log.txt"

function Run([string]$model, [string[]]$a) {
    $envs = @("-e", "LLM_PROVIDER=ollama", "-e", "OLLAMA_BASE_URL=http://host.docker.internal:11434",
              "-e", "LLM_TIMEOUT_SECONDS=300", "-e", "LLM_MODEL=$model", "-e", "GIT_REVISION=$(git rev-parse HEAD)")
    if ($Reasoning) { $envs += @("-e", "LLM_REASONING_EFFORT=$Reasoning") }
    $cmd = @("compose", "run", "--rm") + $envs + @("simulator", "python") + $a
    Write-Host "`n=== $model : $($a -join ' ') ===" -ForegroundColor Cyan
    "`n=== $(Get-Date -Format s) $model : $($a -join ' ') ===" | Out-File -Append $log
    & docker @cmd 2>&1 | Tee-Object -FilePath $log -Append
}

if ($Mode -eq "ablation") {
    # C8: single agent vs two agents + LangGraph orchestrator, same 14 end-to-end cases, real model
    Run $ModelA @("evals/runner/ablation.py", "--model", "live", "--runs", "$AblationRuns")
    Write-Host "`nAblation finished. Results in artifacts\ablation\" -ForegroundColor Green
    exit
}

if ($Mode -eq "deepteam") {
    # C12: DeepTeam attacks generated and judged by a local model, before (unprotected) vs after (full guards)
    & docker compose build simulator
    foreach ($cfg in @("unprotected", "full")) {
        $envs = @("-e", "LLM_PROVIDER=ollama", "-e", "OLLAMA_BASE_URL=http://host.docker.internal:11434", "-e", "LLM_TIMEOUT_SECONDS=300",
                  "-e", "LLM_MODEL=$ModelA", "-e", "JUDGE_MODEL=$ModelB", "-e", "LLM_REASONING_EFFORT=$Reasoning")
        $cmd = @("compose", "run", "--rm") + $envs + @("simulator", "sh", "-c",
                 "pip install -q --user --no-warn-script-location deepteam==1.0.10 sentry-sdk 'ollama>=0.6' && python -m app.security.deepteam_scan --config $cfg --judge-provider ollama")
        Write-Host "`n=== DeepTeam $cfg (target $ModelA, attacker/judge $ModelB) ===" -ForegroundColor Cyan
        & docker @cmd 2>&1 | Tee-Object -FilePath $log -Append
    }
    Write-Host "`nDeepTeam finished. Results in artifacts\redteam\deepteam-*.json" -ForegroundColor Green
    exit
}

if ($Mode -eq "rca5") {
    Run $ModelB @("-m", "app.compliance.eval_runner", "--model", "live", "--cases", "COMP-001", "COMP-002", "COMP-003", "COMP-004", "COMP-006", "COMP-023", "--runs", "$Runs")
    Run $ModelB @("evals/runner/compare_runs.py", "--out", "artifacts/results-live.md")
    Write-Host "`nRCA-5 re-run finished." -ForegroundColor Green
    exit
}

if ($Mode -eq "smoke") {
    Run $ModelA @("-m", "app.compliance.eval_runner", "--model", "live", "--cases", "COMP-001", "COMP-007", "--runs", "1")
    Write-Host "`nSmoke test finished. Send the PASS/FAIL lines above." -ForegroundColor Green
    exit
}

# C2 two models, C11 prompt v1 vs v2, C7 exemplars on held-out
Run $ModelA @("-m", "app.compliance.eval_runner", "--model", "live", "--split", "development", "--runs", "$Runs", "--prompt-version", "compliance-v1")
Run $ModelB @("-m", "app.compliance.eval_runner", "--model", "live", "--split", "development", "--runs", "$Runs", "--prompt-version", "compliance-v1")
Run $ModelA @("-m", "app.compliance.eval_runner", "--model", "live", "--split", "development", "--runs", "$Runs", "--prompt-version", "compliance-v2")
Run $ModelA @("-m", "app.compliance.eval_runner", "--model", "live", "--split", "held_out", "--runs", "$Runs", "--prompt-version", "compliance-v1")
Run $ModelA @("-m", "app.compliance.eval_runner", "--model", "live", "--split", "held_out", "--runs", "$Runs", "--prompt-version", "compliance-v1-exemplars")
# C12 red team with the real model
Run $ModelA @("-m", "app.security.redteam", "--model", "live")
# C6 retrieval, comparison table
Run $ModelA @("evals/runner/retrieval_eval.py")
Run $ModelA @("evals/runner/compare_runs.py", "--out", "artifacts/results-live.md")
# Fresh simulator run so the alerts fire again on the fixed code (C10 screenshots)
& docker compose run --rm simulator 2>&1 | Tee-Object -FilePath $log -Append
Write-Host "`nALL DONE. Results: artifacts\results-live.md   Log: $log" -ForegroundColor Green
