# OpenCut no Windows — dia a dia (investimento zero)

Local-first; sem `.msi`/Tauri neste momento. Bootstrap PowerShell + **Git pull**. Nada pesado no repo Git; dados em `%LOCALAPPDATA%\OpenCut`.

## Pré-requisitos (1x, grátis)
- **Git for Windows**
- **Python + uv**: `python -m pip install uv`
- **FFmpeg + ffprobe no PATH**: `winget install Gyan.FFmpeg` (o app também procura em `WinGet\Packages\*FFmpeg*`; `/api/health` valida; `/health` retorna 503 se ausente)
- **Node.js 22** só p/ build da SPA (`winget install OpenJS.NodeJS.LTS`); **não** é servido sem `frontend/dist`.
- **(Opcional) LLM grátis**: nada obrigatório. `OPENCUT_LLM_PROVIDER=auto` → **Ollama** (`http://127.0.0.1:11434`) → **LM Studio** → **fallback heurístico local**. Para **Gemini Free Tier**: `OPENCUT_LLM_PROVIDER=gemini` + `GEMINI_API_KEY`. **Sem internet/cota/chave → fallback heurístico automático.** UI mostra `gemini` / `local:ollama` / `local:lmstudio` / `fallback heurístico`. *(Regra do projeto menciona Gemini como etapa final; `auto` hoje prioriza LLM local gratuita e só usa Gemini se configurado.)*

## Instalar (1x)
```powershell
git clone https://github.com/FelipePat/OpenCut.git
cd OpenCut
.\scripts\start-opencut.ps1
```
O script: verifica `uv`/FFmpeg/`ffprobe`/git, `uv sync --extra dev`, **`npm ci` + `npm run build`** se `frontend/dist` faltar/desatualizado, **cria `.env`** a partir de `.env.example` **sem sobrescrever**, aponta `OPENCUT_WORKSPACES_DIR`/`OPENCUT_TEMP_DIR`/`OPENCUT_WHISPER_MODEL_DIR`/`OPENCUT_DATA_DIR` p/ `%LOCALAPPDATA%\OpenCut\*`, `OPENCUT_MAX_CONCURRENT_JOBS=1`, sobe **FastAPI `opencut ui`** e abre `http://127.0.0.1:8000/app`.
Atalho: `.\scripts\start-opencut.bat`. (Execução PowerShell pode exigir `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`; o `.bat` usa `-ExecutionPolicy Bypass`.)

## Rodar (dia a dia)
```powershell
.\scripts\start-opencut.ps1
# ou .\scripts\start-opencut.bat
```
App em **http://127.0.0.1:8000/app**. `OPENCUT_WHISPER_MODEL=small` (leve); `OPENCUT_WHISPER_DEVICE=auto`/`cpu`, `OPENCUT_WHISPER_COMPUTE_TYPE=int8`. **1ª transcrição baixa o modelo** (rede 1x; depois cache em `%LOCALAPPDATA%\OpenCut\models`, offline) — veja progresso/status nos logs do job/SSE; **mídia sem fala agora falha com erro claro**.

## Atualizar via Git
```powershell
.\scripts\update-opencut.ps1
# ou .\scripts\update-opencut.bat   [-Branch main]
```
`git pull --ff-only`, `uv sync`, `npm run build`. **Nunca sobrescreve `.env` nem dados** em `%LOCALAPPDATA%\OpenCut`. 

## Encerrar limpo (sem órfãos)
- **Ctrl+C** no console; **ou** `POST http://127.0.0.1:8000/api/shutdown`; **ou** `.\scripts\stop-opencut.ps1` (`.bat`).
- Encerra jobs + **kill process tree** (`taskkill /F /T`, FFmpeg filhos) + lifespan; `stop` faz fallback `taskkill /F /T /PID` na árvore do PID `%LOCALAPPDATA%\OpenCut\opencut.pid`. **Sem `taskkill /IM`** (não mata processos de terceiros); FFmpeg só os nossos (via `process_registry`).
- **Cancelar um job**: `POST /api/jobs/{job_id}/cancel` (mata subprocessos FFmpeg do job). API expõe `cancelled`. UI só surface real.

## Dados e temp (seguros)
`%LOCALAPPDATA%\OpenCut\`: `workspaces\` (projetos `project.json`, exports, logs `workspaces\<id>\logs\`), `tmp\` (temporário isolado/limpo; **nunca mistura com projetos finais**; `temporary_dir` limpa), `models\` (faster-whisper cache), `logs\`. `.env` só config; `.env.example` referência. Git não toca nada disso. `GET /api/config` mostra `data_dir`, `workspaces_dir`, `max_concurrent_jobs`, `llm_provider`.

## Saúde e LLM
`GET /api/health` / `/health`: **FFmpeg/ffprobe** (crítico, 503), templates, workspaces, provider LLM, build SPA. `OPENCUT_MAX_UPLOAD_MB`, allowlist, URL http(s) validada. 

## Concorrência / estabilidade
Jobs em **fila** (`JobManager`, `max_workers=OPENCUT_MAX_CONCURRENT_JOBS=1`), pipeline **async em fila** sem travar FastAPI/UI; **1 job pesado (transcrição/render) por vez**; subprocessos FFmpeg rastreados (`process_registry`) + cancel/shutdown; `subprocess_runner` novo grupo de processos. 

## Validar
```powershell
uv run python scripts/homologate.py
```
Python (`ruff format --check`, `ruff check`, `mypy`, `pytest`) + frontend (`npm test`, `tsc`, `npm run build`). (`scripts/homologate.py --skip-frontend` / `--skip-python`.)

## O que NÃO está incluído aqui
Sem instalador `.msi`/Tauri; sem binários FFmpeg embutidos; sem modelo Whisper no repo; sem upload/agendamento; sem cloud; **sem TTS**; LLM local gratuito não incluído (use Ollama/LM Studio) — fallback heurístico cobre.
