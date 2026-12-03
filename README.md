# OpenCut

Pipeline local-first para gerar cortes de vídeo focados no YouTube (Shorts 9:16 e 16:9), com curadoria viral gratuita (Ollama/LM Studio local, free-tier opcional ou heurística), transcrição local, legendas karaokê, jump cuts e auto-crop.

## Status

**v1 concluída — Fases 1 a 7 implementadas, com interface web local. Fases 1, 2 e 3 da v2 (downloader resiliente, pré-score local e compilação de vídeo longo) também implementadas. A v3.0 adiciona a camada de providers LLM free-first (Ollama/LM Studio, free-tier opcional e fallback heurístico). A v3.1 adiciona source radar, in-point no pico visual, densidade de ganchos e QC técnico/compliance.** O blueprint da v1 está em [`PLAN.md`](PLAN.md).

Validação atual: suíte completa com `pytest`, `ruff check`/`ruff format` limpos e `mypy` sem erros.

> Ao retomar o desenvolvimento, leia também [`HANDOFF.md`](HANDOFF.md): ele resume o que já foi feito, o que falta e as regras do projeto em formato de prompt.

## Stack

- Python 3.11+ (ambiente de desenvolvimento validado em 3.12)
- `uv` + `pyproject.toml` + `uv.lock`
- `Typer` + `Rich` (CLI)
- `Pydantic v2` (contratos e `project.json`)
- `yt-dlp` + `FFmpeg`/`ffprobe` (mídia)
- `faster-whisper` (transcrição local com timestamps por palavra)
- `httpx` + providers LLM free-first (Ollama/LM Studio local; Gemini/Groq/OpenRouter opcionais)
- `mediapipe` + `opencv-python` (auto-crop single-speaker)

## Setup rápido

```powershell
# 1) Instalar uv (se necessário)
python -m pip install uv

# 2) Criar ambiente e instalar dependências (inclui dev: pytest, ruff, mypy)
uv sync --extra dev

# 3) Configurar ambiente
Copy-Item .env.example .env
# Nenhuma chave é obrigatória: analyze roda com Ollama local ou heurística

# 4) Verificar CLI
uv run opencut --help
```

FFmpeg e ffprobe precisam estar no `PATH`. No Windows com Winget, o renderer e o downloader também procuram automaticamente em `AppData/Local/Microsoft/WinGet/Packages/*FFmpeg*/`.

### Curadoria 100% grátis (v3.0)

O `analyze` não exige nenhuma chave paga. Há três rotas:

| Rota | Como ativar | Observações |
|---|---|---|
| Local (recomendado) | `OPENCUT_LLM_PROVIDER=ollama` | `ollama pull qwen2.5:3b`; modelo configurável em `OPENCUT_LLM_MODEL` |
| Free-tier | `OPENCUT_LLM_PROVIDER=gemini\|groq\|openrouter` | Use a chave gratuita do provedor; há limite de tokens |
| Sem LLM | `OPENCUT_LLM_PROVIDER=none` | Heurística conservadora: 1–3 cortes limpos, sem sobreposição |

O modo padrão `auto` só detecta o que roda **sem chave**: Ollama (`localhost:11434`) → LM Studio (`localhost:1234`) → heurística. Gemini/Groq/OpenRouter nunca são escolhidos sozinhos, mesmo que a chave esteja no `.env`.

```powershell
# Local (padrão leve, ~2 GB de RAM)
ollama pull qwen2.5:3b
$env:OPENCUT_LLM_PROVIDER="ollama"
uv run opencut analyze --project <id> --force

# Sem LLM (offline, conservador)
$env:OPENCUT_LLM_PROVIDER="none"
uv run opencut analyze --project <id> --force

# Gemini free tier (explícito)
$env:OPENCUT_LLM_PROVIDER="gemini"
$env:GEMINI_API_KEY="..."
```

Modelos Ollama por RAM: 4 GB → `qwen2.5:1.5b`; 8 GB → `qwen2.5:3b` (padrão); 16 GB+ → `qwen2.5:7b`. O prompt é limitado por `OPENCUT_LLM_MAX_PROMPT_CHARS` (padrão 120k) e o timeout por `OPENCUT_LLM_TIMEOUT_S` (padrão 120s, adequado a CPU).

### Seleção e QC (v3.1)

Três melhorias entram antes/depois da curadoria, todas locais e sem dependência paga:

- **Source radar** (`analysis/source_radar.json`): pontua licença, duração, recência, canal, unicidade e metadata da fonte. Não bloqueia a curadoria; adiciona `radar:<score>` aos `source_signals`.
- **Peak frame** (`analysis/peak_frames.json`): ancora o início do candidato no pico visual (rosto/movimento) dentro de +3 s, sem reduzir abaixo de `OPENCUT_MIN_CLIP_S`.
- **Hook density**: novo sinal do pré-score (números, perguntas, claims, enumeração, imperativos e segunda pessoa), combinado com densidade de fala e hook inicial.

```powershell
# Auditoria técnica do projeto (usa renders concluídos; senão, a fonte local)
uv run opencut compliance <id>

# Falha com exit code 2 se o status for blocked
uv run opencut compliance <id> --check

# Refaz a checagem
uv run opencut compliance <id> --force
```

O piso técnico padrão exige áudio, duração ≥ 3 s, lado curto ≥ 720 px, loudness dentro de ±1 LUFS do alvo, true peak ≤ `OPENCUT_AUDIO_TRUE_PEAK` e ausência de end card preto ≥ 2 s. Clipping (> 0 dBTP) bloqueia. Sem FFmpeg/ffprobe, o resultado vira `needs_review` em vez de quebrar o pipeline. Ajuste em `.env.example` (`OPENCUT_COMPLIANCE_*`).

### Download do YouTube (Fase 1 da v2)

O ingest de URL usa `yt-dlp` com um fluxo resistente a falhas comuns:

1. Primeira tentativa com legendas (`pt,pt-BR`, VTT) e o vídeo bruto preservado em `workspaces/<id>/source/source.<ext>`.
2. Se essa tentativa falhar (por exemplo, erro de legendas/429), repete **sem legendas** automaticamente.
3. Salva `metadata.json`, `info.json` (URL, título, canal, duração, vídeo e VTTs encontrados) e registra esses caminhos no `project.json`.
4. Erros finais trazem dicas acionáveis para cookies, login/idade e formato.

Variáveis relevantes (veja `.env.example`):

```text
OPENCUT_YTDLP_FORMAT=bestvideo[height<=1080]+bestaudio/best[height<=1080]/best
OPENCUT_YTDLP_SUBTITLES=true
OPENCUT_YTDLP_SUB_LANGS=pt,pt-BR
OPENCUT_YTDLP_RETRIES=3
OPENCUT_YTDLP_SOCKET_TIMEOUT=20
OPENCUT_YTDLP_COOKIES=cookies.txt
OPENCUT_YTDLP_COOKIES_BROWSER=edge
```

`OPENCUT_YTDLP_COOKIES` aceita um `cookies.txt` no formato Netscape. `OPENCUT_YTDLP_COOKIES_BROWSER` aceita um navegador suportado pelo yt-dlp (`chrome`, `edge`, `firefox`, etc.). Use um ou outro conforme o ambiente; ambos podem ser informados.

> A normalização `loudnorm` já está implementada (Fase 4 da v2) e pode ser ligada com `OPENCUT_AUDIO_NORMALIZE_ENABLED=true`. TTS continua fora do escopo até a V3.3.

### Pré-score local (Fase 2 da v2)

Antes da curadoria, o OpenCut gera janelas candidatas alinhadas aos segmentos da transcrição e as pontua localmente por densidade de fala, hook inicial, **densidade de ganchos**, limites naturais, duração e silêncio. Apenas as melhores janelas vão no prompt — o LLM continua refinando timestamps, títulos e scores finais.

- Artefato: `workspaces/<id>/analysis/heuristics.json`.
- `project.json`: `artifacts.heuristics_json`, `analysis.preferred_windows` e `steps["prescore"]`.
- Cada candidato recebe `source_signals` com `heuristic:<score>`, `radar:<score>` e, quando há LLM, `llm:<provider>:<model>`.
- Se o pré-score falhar, a análise cai automaticamente para a transcrição completa.

Configuração:

```text
OPENCUT_PRESCORE_ENABLED=true
OPENCUT_PRESCORE_MULTIPLIER=3
OPENCUT_PRESCORE_MIN_SCORE=35
OPENCUT_PRESCORE_VERSION=v2
```

`OPENCUT_PRESCORE_ENABLED=false` mantém o comportamento exato da v1. O multiplicador define quantas janelas por candidato são enviadas ao LLM (padrão: `max_candidates * 3`).

### Compilação de vídeo longo (Fase 3 da v2)

Ao renderizar **dois ou mais candidatos aprovados em 16:9**, o OpenCut monta automaticamente uma compilação aditiva a partir dos clipes já renderizados (em 9:16, a compilação é opcional via `--order`/web):

- saída: `workspaces/<id>/renders/16x9/compilation.mp4` (ou `renders/9x16/` quando o formato for Shorts);
- ordem padrão: gancho forte → equilíbrio por score → clímax no meio → fechamento no fim;
- transição padrão: `cut` (concat por stream copy, sem reencode). Use `fade` para `xfade`/`acrossfade`;
- legendas consolidadas: `compilation.ass` e `compilation.srt` com os tempos remapeados para a timeline da compilação;
- metadados: `analysis/compilation.<16x9|9x16>.json`, `compilation.metadata.json` e `compilation.metadata.txt` com ordem, capítulos e transição;
- `project.json`: `compilation_order`, `artifacts.compilation_plan_json`, `steps["compile:16x9"]` e `renders[]` com `render_kind="compilation"`.

Configuração:

```text
OPENCUT_COMPILATION_ENABLED=true
OPENCUT_COMPILATION_STRATEGY=retention
OPENCUT_COMPILATION_TRANSITION=cut
OPENCUT_COMPILATION_TRANSITION_S=0.4
```

Estratégias: `retention` (padrão), `source_order` e `score`. A compilação é aditiva: se falhar, os clipes individuais continuam disponíveis e o aviso fica em `project.json` — o status do projeto permanece `RENDERED`.

```powershell
uv run opencut render --project <id> --format 16:9
uv run opencut render --project <id> --format 16:9 --transition fade --transition-seconds 0.5
uv run opencut render --project <id> --format 16:9 --order clip_003 clip_001 clip_002
uv run opencut render --project <id> --format 16:9 --no-compilation
```

No review interativo, o comando `order clip_003 clip_001 clip_002` define a ordem manual. Na web, o painel de render expõe compilação, transição, duração e ordem.

## Uso

### Pipeline completo

```powershell
# URL do YouTube
uv run opencut run --url "https://www.youtube.com/watch?v=..." --yes

# Arquivo local, sem revisão interativa e sem render
uv run opencut run --file .\video.mp4 --yes --skip-render
```

`run` encadeia: **ingestão → transcrição → curadoria → revisão → render**. Por padrão a revisão e o render perguntam confirmação; use `--yes` para aprovar todos os candidatos e renderizar sem prompts.

### Comandos individuais

```text
opencut run --url ... | --file ... [--format 9:16|16:9] [--yes]
            [--skip-review] [--skip-render] [--force]
            [--no-jump-cut] [--no-auto-crop] [--no-compilation]

opencut ingest --url ... | --file ... [--format ...] [--force]
opencut transcribe --project <id> [--force]
opencut analyze --project <id> [--force]
opencut review --project <id>
opencut render --project <id> [--candidate clip_001] [--format 16:9]
               [--no-jump-cut] [--no-auto-crop] [--force]
               [--no-compilation] [--order clip_002 clip_001]
               [--transition cut|fade] [--transition-seconds 0.4]
opencut projects
```

No comando `review`, use `a clip_001`, `r clip_002`, `e clip_003`, `order clip_002 clip_001`, `d` (done) e `q`.

### Interface web

```powershell
uv run opencut ui
# abra http://127.0.0.1:8000
```

A interface web usa **os mesmos serviços da CLI** (`src/core`), sem reimplementar regras de negócio. Ela serve apenas para criar projetos (URL ou upload), acompanhar jobs em background, revisar candidatos, renderizar e baixar os artefatos.

- A UI Jinja original continua em `http://127.0.0.1:8000/`.
- A SPA React é servida em `http://127.0.0.1:8000/app` e consome a API real em `/api` (React Query + SSE).
- O servidor escuta somente em `127.0.0.1` (uso local, sem autenticação).
- Ingestão/transcrição/curadoria/render rodam em fila separada; a SPA acompanha o progresso por SSE.
- O launcher ajusta o diretório para a raiz do repo, garantindo que os templates do curador sejam encontrados.

Para compilar a SPA:

```powershell
cd frontend
npm install
npm run build
```

O FastAPI serve `frontend/dist` em `/app` com fallback para `index.html`. Sem build, a rota retorna `503` com a instrução de compilação. Em desenvolvimento, `npm run dev` usa proxy de `/api` para `http://127.0.0.1:8000`.

A CLI continua funcionando normalmente; a web UI é apenas um adaptador extra.

#### API JSON (`/api`)

A UI Jinja continua em `/`. Uma API JSON estável está disponível em `/api` para o novo frontend React e para integrações locais:

| Método | Endpoint | Função |
|---|---|---|
| `GET` | `/api/health` | Saúde do servidor |
| `GET` | `/api/config` | Configuração efetiva do motor (workspaces, LLM, flags) |
| `GET` | `/api/projects` | Lista resumida de projetos |
| `POST` | `/api/projects` | Cria projeto por URL ou upload e enfileira a ingestão |
| `GET` | `/api/projects/{id}` | Detalhe do projeto, candidatos, jobs e artefatos |
| `PATCH` | `/api/projects/{id}/settings` | Atualiza configurações do projeto |
| `DELETE` | `/api/projects/{id}` | Exclui o workspace (bloqueado com job ativo) |
| `POST` | `/api/projects/{id}/run` | Pipeline completo em background |
| `POST` | `/api/projects/{id}/transcribe` | Transcrição em background |
| `POST` | `/api/projects/{id}/analyze` | Curadoria em background |
| `POST` | `/api/projects/{id}/candidates/{cid}/approve` | Aprova candidato |
| `POST` | `/api/projects/{id}/candidates/{cid}/reject` | Rejeita candidato |
| `POST` | `/api/projects/{id}/candidates/{cid}/update` | Edita título, tempos, hashtags etc. |
| `GET` | `/api/projects/{id}/rights` | Relatório de direitos/proveniência |
| `POST` | `/api/projects/{id}/render` | Renderiza clipes e compilação em background |
| `GET` | `/api/projects/{id}/files/{path}` | Baixa um artefato do workspace |
| `GET` | `/api/jobs` | Lista jobs globais ou filtra por `project_id` |
| `GET` | `/api/jobs/{job_id}` | Estado, progresso e logs do job |
| `GET` | `/api/projects/{id}/events` | SSE com atualizações dos jobs |

O detalhe do projeto omite a transcrição completa (expõe `transcript_available` e `transcript_word_count`) para manter as respostas leves. Os artefatos de render incluem `url` pronta para download. O detalhe também expõe `source_video_url` para o player da SPA. A SPA React em `/app` está conectada a esses contratos e permanece em paralelo à UI Jinja até a paridade funcional.

### Edição automática

- **Jump cuts**: silêncio acima de `OPENCUT_JUMP_CUT_SILENCE_S` (padrão `0.45s`) com padding de `OPENCUT_JUMP_CUT_PADDING_S` (padrão `0.10s`). Desligue com `--no-jump-cut` ou `OPENCUT_JUMP_CUT_ENABLED=false`.
- **Auto-crop 9:16**: rastreamento suave de um falante. Ajuste a amostragem com `OPENCUT_CROP_SAMPLE_FPS` (padrão `2.0`) e a suavização com `OPENCUT_CROP_SMOOTH_WINDOW` (padrão `5`). Desligue com `--no-auto-crop` ou `OPENCUT_AUTO_CROP_ENABLED=false`.
- Se a detecção falhar (ou não houver rosto), o render continua com **center crop** e/ou sem jump cut; o aviso fica em `project.json` (`steps["edit:<candidate_id>"].message`).

Artefatos por candidato ficam em `workspaces/<id>/analysis/<candidate_id>.silences.json` e `<candidate_id>.crop_path.json`. Legendas ASS e SRT são remapeadas para a timeline pós-jump-cut.

## Qualidade

```powershell
uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy

cd frontend
npm test
npx tsc --noEmit
npm run build
```

## Princípios

- **Local-first para mídia**: vídeo/áudio processados localmente.
- **Inteligência gratuita**: local (Ollama/LM Studio) por padrão; free-tier opcional; Gemini recebe apenas texto/timestamps.
- **Core desacoplado**: `src/core` independente de CLI/UI.
- **Estado persistido**: `project.json` como fonte de verdade por workspace.
- **Cache por etapa**: reprocessamento incremental; `--force` refaz.
- **Artefatos preservados**: JSON de palavras, SRT, ASS, resposta LLM, crop path, silêncios e metadata.

## Estrutura

```text
src/
  cli/    # interface Typer/Rich
  core/   # domínio, contratos, serviços, adapters, pipeline e utils
  web/    # FastAPI: UI Jinja em /, API JSON em /api e SPA em /app
frontend/ # SPA React/Vite/TanStack Router (base /app)
templates/
  subtitles/  # templates ASS (viral, clean, horizontal)
  prompts/    # prompt/schema do curador
workspaces/   # project.json e artefatos por projeto
tests/
  unit/       # domínio, serviços e adapters
  integration/# smoke ponta a ponta com vídeo sintético e API/SPA
```

## Troubleshooting

| Sintoma | Verificação / ação |
|---|---|
| `ffmpeg não encontrado` | Instale o FFmpeg e adicione ao `PATH`, ou use o pacote Winget `Gyan.FFmpeg`. |
| Sem LLM / `GEMINI_API_KEY` ausente | Nada a fazer: `auto` cai em heurística. Para LLM local, instale Ollama e defina `OPENCUT_LLM_PROVIDER=ollama`; para Gemini, defina `OPENCUT_LLM_PROVIDER=gemini` + `GEMINI_API_KEY`. |
| Nenhum candidato para render | Rode `review --project <id>` e aprove ao menos um (`a clip_001`), ou use `run --yes`. |
| Etapa não reexecuta | Cache por hash está ativo; use `--force` na etapa correspondente. |
| Crop não acompanha o rosto | Use `--no-auto-crop` (center crop), aumente `OPENCUT_CROP_SAMPLE_FPS` ou ajuste `OPENCUT_CROP_SMOOTH_WINDOW`. |
| Legenda dessincronizada após cortes | Confira `analysis/<id>.silences.json`; ASS/SRT são remapeados automaticamente via `core/utils/time_remap.py`. |

## Licença

A definir.
