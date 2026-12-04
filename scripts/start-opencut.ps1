<#
.SYNOPSIS
  OpenCut — start local no Windows (investimento zero, sem instalador complexo).
.DESCRIPTION
  Verifica pré-requisitos (uv, FFmpeg/ffprobe, Node/npm só p/ build da SPA),
  sincroniza deps (uv), garante `.env`, builda `frontend/dist` se necessário,
  usa diretórios seguros em %LOCALAPPDATA%\OpenCut, sobe FastAPI e abre o navegador.
  Atualização via Git nunca sobrescreve dados do usuário.
.EXAMPLE
  .\scripts\start-opencut.ps1
  .\scripts\start-opencut.ps1 -Port 8001 -NoBrowser
  .\scripts\start-opencut.ps1 -DataRoot "D:\OpenCutData"
#>
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$NoBrowser,
    [switch]$SkipInstall,
    [string]$DataRoot = (Join-Path $env:LOCALAPPDATA 'OpenCut')
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Require-Cmd([string]$name, [string]$hint) {
    if (-not (Get-Command $name -ErrorAction SilentlyContinue)) {
        throw "Pré-requisito ausente: '$name'. $hint"
    }
}

# --- Pré-requisitos essenciais -------------------------------------------------
Require-Cmd 'uv' 'Instale uv: `python -m pip install uv` ou https://docs.astral.sh/uv/'
Require-Cmd 'ffmpeg' 'Instale FFmpeg no PATH: `winget install Gyan.FFmpeg` (ffmpeg/ffprobe).'
Require-Cmd 'ffprobe' 'FFprobe vem com FFmpeg; garanta que está no PATH.'
Require-Cmd 'git' 'Instale Git for Windows.'

# --- Frontend (build da SPA se faltar/desatualizado) ---------------------------
$Dist = Join-Path $RepoRoot 'frontend\dist'
$IndexHtml = Join-Path $Dist 'index.html'
$FrontendSrc = Join-Path $RepoRoot 'frontend\src'
$NeedBuild = $true
if (Test-Path $IndexHtml) {
    $lastSrc = (Get-ChildItem $FrontendSrc -Recurse -File -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime
    $distTime = (Get-Item $IndexHtml).LastWriteTime
    $pkgTime = (Get-Item (Join-Path $RepoRoot 'frontend\package.json')).LastWriteTime
    if ($lastSrc -le $distTime -and $pkgTime -le $distTime) { $NeedBuild = $false }
}

if ($NeedBuild) {
    Require-Cmd 'node' 'Instale Node.js 22 (winget install OpenJS.NodeJS.LTS).'
    Require-Cmd 'npm' 'Node inclui npm.'
    Write-Host '== Building frontend (frontend/dist) ==' -ForegroundColor Cyan
    if (-not (Test-Path (Join-Path $RepoRoot 'frontend\node_modules'))) {
        npm --prefix (Join-Path $RepoRoot 'frontend') ci
    }
    npm --prefix (Join-Path $RepoRoot 'frontend') run build
}

# --- .env (sem sobrescrever) ---------------------------------------------------
$EnvFile = Join-Path $RepoRoot '.env'
$EnvExample = Join-Path $RepoRoot '.env.example'
if (-not (Test-Path $EnvFile)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "Criado .env a partir de .env.example (não sobrescreve; edite chaves como GEMINI_API_KEY)."
}

# --- Diretórios seguros de dados do usuário (não no repo Git) ------------------
$Workspaces = Join-Path $DataRoot 'workspaces'
$Temp = Join-Path $DataRoot 'tmp'
$Models = Join-Path $DataRoot 'models'
$Logs = Join-Path $DataRoot 'logs'
foreach ($d in @($DataRoot, $Workspaces, $Temp, $Models, $Logs)) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}

$env:OPENCUT_DATA_DIR = $DataRoot
$env:OPENCUT_WORKSPACES_DIR = $Workspaces          # vence .env (pydantic-settings)
$env:OPENCUT_TEMP_DIR = $Temp
$env:OPENCUT_WHISPER_MODEL_DIR = $Models
$env:OPENCUT_TEMPLATES_DIR = Join-Path $RepoRoot 'templates'
$env:OPENCUT_MAX_CONCURRENT_JOBS = '1'             # 1 job pesado por vez
if (-not $env:OPENCUT_LLM_PROVIDER) { $env:OPENCUT_LLM_PROVIDER = 'auto' }  # gemini|ollama|lmstudio|auto

# --- Dependências --------------------------------------------------------------
if (-not $SkipInstall) {
    Write-Host '== uv sync ==' -ForegroundColor Cyan
    uv sync --extra dev
}

# --- FFmpeg/ffprobe + saúde ----------------------------------------------------
Write-Host '== Verificando FFmpeg/ffprobe ==' -ForegroundColor Cyan
ffmpeg -version | Select-Object -First 1
ffprobe -version | Select-Object -First 1
Write-Host '( /api/health revalida FFmpeg/ffprobe; 503 se ausente )'

# --- PID para stop-opencut.ps1 -------------------------------------------------
Set-Content -Path (Join-Path $DataRoot 'opencut.pid') -Value $PID

$Url = "http://127.0.0.1:$Port/app"
Write-Host "`nOpenCut: $Url" -ForegroundColor Green
Write-Host 'Encerrar: Ctrl+C ou `scripts\stop-opencut.ps1` (ou POST /api/shutdown). Sem órfãos.' -ForegroundColor DarkGray

if (-not $NoBrowser) {
    Start-Job -ScriptBlock { param($u) Start-Sleep -Milliseconds 800; Start-Process $u } -ArgumentList $Url | Out-Null
}

# `opencut ui` abre navegador também; aqui confiamos no encerramento limpo do CLI.
uv run opencut ui --port $Port
