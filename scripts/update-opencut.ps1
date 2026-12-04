<#
.SYNOPSIS
  Atualiza OpenCut via Git + rebuild, SEM tocar dados do usuário.
.DESCRIPTION
  `git pull --ff-only`, `uv sync`, rebuild `frontend/dist`. NUNCA sobrescreve
  `.env` nem dados em %LOCALAPPDATA%\OpenCut (workspaces/projetos/exports/logs/modelos).
#>
[CmdletBinding()]
param(
    [string]$Branch = 'main',
    [string]$DataRoot = (Join-Path $env:LOCALAPPDATA 'OpenCut')
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host '== git pull --ff-only ==' -ForegroundColor Cyan
git pull --ff-only origin $Branch

Write-Host '== uv sync ==' -ForegroundColor Cyan
uv sync --extra dev

Write-Host '== build frontend ==' -ForegroundColor Cyan
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "npm ausente; instale Node 22." }
if (-not (Test-Path (Join-Path $RepoRoot 'frontend\node_modules'))) {
    npm --prefix (Join-Path $RepoRoot 'frontend') ci
}
npm --prefix (Join-Path $RepoRoot 'frontend') run build

# Garante .env sem sobrescrever + dados seguros
if (-not (Test-Path (Join-Path $RepoRoot '.env'))) {
    Copy-Item (Join-Path $RepoRoot '.env.example') (Join-Path $RepoRoot '.env')
}
foreach ($d in @($DataRoot, (Join-Path $DataRoot 'workspaces'), (Join-Path $DataRoot 'tmp'),
        (Join-Path $DataRoot 'models'), (Join-Path $DataRoot 'logs'))) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}

Write-Host "`nAtualizado. Dados do usuário preservados em $DataRoot. Rode .\scripts\start-opencut.ps1." -ForegroundColor Green
