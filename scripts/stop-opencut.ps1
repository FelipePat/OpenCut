<#
.SYNOPSIS
  Encerra OpenCut limpo, sem deixar processos órfãos (Python/Uvicorn/FFmpeg).
.DESCRIPTION
  1) POST /api/shutdown (encerra jobs + kill process tree + lifespan).
  2) Fallback: taskkill /F /T na árvore do PID registrado + uvicorn/opencut.
#>
[CmdletBinding()]
param([int]$Port = 8000, [string]$DataRoot = (Join-Path $env:LOCALAPPDATA 'OpenCut'))

$ErrorActionPreference = 'SilentlyContinue'

# 1) encerramento limpo via API
try {
    Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$Port/api/shutdown" -TimeoutSec 3 | Out-Null
    Write-Host 'Solicitado POST /api/shutdown.'
} catch { }

Start-Sleep -Milliseconds 600

# 2) fallback: matar árvore de processos
$pidFile = Join-Path $DataRoot 'opencut.pid'
if (Test-Path $pidFile) {
    $procId = (Get-Content $pidFile -Raw).Trim()
    if ($procId) { taskkill /F /T /PID $procId 2>$null | Out-Null }
    Remove-Item $pidFile -Force
}

# 3) fallback adicional: processos conhecidos (não é repo; apenas runtime local)
# Não usamos taskkill /IM (mataria processos de terceiros). Matamos só a nossa árvore
# via /api/shutdown (process_registry.kill_all só os nossos subprocessos) + PID registrado.
# FFmpeg filhos são mortos via taskkill /T /PID acima / process_registry.

Write-Host 'OpenCut encerrado.'
