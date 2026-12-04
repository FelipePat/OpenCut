<#
.SYNOPSIS
  Constrói OpenCut.exe (PyInstaller one-file) na pasta raiz. Custo zero; rede 1x.
.DESCRIPTION
  Não embute FFmpeg/Whisper; não embute `.env`/secrets; bundle `.env.example`, frontend/dist, templates, docs.
  Requer Node 22 p/ `npm run build`. PyInstaller via `uv tool run pyinstaller` (ou `uv run pyinstaller`).
#>
[CmdletBinding()] param()
$ErrorActionPreference='Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

if(-not (Get-Command node -ErrorAction SilentlyContinue)){ throw "Node 22 ausente." }
if(-not (Get-Command npm -ErrorAction SilentlyContinue)){ throw "npm ausente." }
if(-not (Get-Command uv -ErrorAction SilentlyContinue)){ throw "uv ausente." }

Write-Host '== Build frontend ==' -ForegroundColor Cyan
if(-not (Test-Path frontend\node_modules)){ npm --prefix frontend ci }
npm --prefix frontend run build

Write-Host '== Build OpenCut.exe ==' -ForegroundColor Cyan
# PyInstaller no ambiente do PROJETO (.venv com uvicorn/fastapi/faster-whisper...) + `--with pyinstaller`.
uv sync --extra dev
uv run --with pyinstaller pyinstaller OpenCut.spec --distpath . --workpath build --noconfirm

if(-not (Test-Path (Join-Path $RepoRoot 'OpenCut.exe'))){ throw "OpenCut.exe não gerado." }
Write-Host "`nOpenCut.exe criado em $RepoRoot\OpenCut.exe" -ForegroundColor Green
Write-Host 'Rode: .\OpenCut.exe   |   logs: .\OpenCut.exe logs   |   stop: .\OpenCut.exe stop'
Write-Host 'Pré-req runtime: FFmpeg+ffprobe no PATH; 1ª transcrição baixa faster-whisper small; .env sem secrets em %LOCALAPPDATA%\OpenCut.'
