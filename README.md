# OpenCut

Pipeline local-first para gerar cortes de vídeo focados no YouTube (Shorts 9:16 e 16:9), com curadoria viral via Gemini, transcrição local, legendas karaokê, jump cuts e auto-crop.

## Status

**v1 concluída — Fases 1 a 7 implementadas, com interface web local.** O blueprint completo está em [`PLAN.md`](PLAN.md).

Validação atual: `49 passed`, `ruff check`/`ruff format` limpos e `mypy` sem erros.

## Stack

- Python 3.11+ (ambiente de desenvolvimento validado em 3.12)
- `uv` + `pyproject.toml` + `uv.lock`
- `Typer` + `Rich` (CLI)
- `Pydantic v2` (contratos e `project.json`)
- `yt-dlp` + `FFmpeg`/`ffprobe` (mídia)
- `faster-whisper` (transcrição local com timestamps por palavra)
- `google-genai` (curadoria Gemini, apenas texto/timestamps)
- `mediapipe` + `opencv-python` (auto-crop single-speaker)

## Setup rápido

```powershell
# 1) Instalar uv (se necessário)
python -m pip install uv

# 2) Criar ambiente e instalar dependências (inclui dev: pytest, ruff, mypy)
uv sync --extra dev

# 3) Configurar ambiente
Copy-Item .env.example .env
# Edite .env e defina GEMINI_API_KEY (necessário para analyze/run completo)

# 4) Verificar CLI
uv run opencut --help
```

FFmpeg e ffprobe precisam estar no `PATH`. No Windows com Winget, o renderer também procura automaticamente em `AppData/Local/Microsoft/WinGet/Packages/*FFmpeg*/`.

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
            [--no-jump-cut] [--no-auto-crop]

opencut ingest --url ... | --file ... [--format ...] [--force]
opencut transcribe --project <id> [--force]
opencut analyze --project <id> [--force]
opencut review --project <id>
opencut render --project <id> [--candidate clip_001] [--format 16:9]
               [--no-jump-cut] [--no-auto-crop] [--force]
opencut projects
```

No comando `review`, use `a clip_001`, `r clip_002`, `e clip_003`, `d` (done) e `q`.

### Interface web

```powershell
uv run opencut ui
# abra http://127.0.0.1:8000
```

A interface web usa **os mesmos serviços da CLI** (`src/core`), sem reimplementar regras de negócio. Ela serve apenas para criar projetos (URL ou upload), acompanhar jobs em background, revisar candidatos, renderizar e baixar os artefatos.

- O servidor escuta somente em `127.0.0.1` (uso local, sem autenticação).
- Ingestão/transcrição/curadoria/render rodam em fila separada; a tela faz polling do progresso.
- Também existe o endpoint SSE `GET /projects/<id>/events` para integrações.
- O launcher ajusta o diretório para a raiz do repo, garantindo que os templates do Gemini sejam encontrados.

A CLI continua funcionando normalmente; a web UI é apenas um adaptador extra.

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
```

## Princípios

- **Local-first para mídia**: vídeo/áudio processados localmente.
- **Cloud leve para inteligência**: Gemini recebe apenas texto/timestamps.
- **Core desacoplado**: `src/core` independente de CLI/UI.
- **Estado persistido**: `project.json` como fonte de verdade por workspace.
- **Cache por etapa**: reprocessamento incremental; `--force` refaz.
- **Artefatos preservados**: JSON de palavras, SRT, ASS, resposta Gemini, crop path, silêncios e metadata.

## Estrutura

```text
src/
  cli/    # interface Typer/Rich
  core/   # domínio, contratos, serviços, adapters, pipeline e utils
templates/
  subtitles/  # templates ASS (viral, clean, horizontal)
  prompts/    # prompt/schema do curador
workspaces/   # project.json e artefatos por projeto
tests/
  unit/       # domínio, serviços e adapters
  integration/# smoke ponta a ponta com vídeo sintético
```

## Troubleshooting

| Sintoma | Verificação / ação |
|---|---|
| `ffmpeg não encontrado` | Instale o FFmpeg e adicione ao `PATH`, ou use o pacote Winget `Gyan.FFmpeg`. |
| `GEMINI_API_KEY` ausente | Copie `.env.example` para `.env` e defina a chave; comandos locais (ingest/transcribe/render) funcionam sem ela. |
| Nenhum candidato para render | Rode `review --project <id>` e aprove ao menos um (`a clip_001`), ou use `run --yes`. |
| Etapa não reexecuta | Cache por hash está ativo; use `--force` na etapa correspondente. |
| Crop não acompanha o rosto | Use `--no-auto-crop` (center crop), aumente `OPENCUT_CROP_SAMPLE_FPS` ou ajuste `OPENCUT_CROP_SMOOTH_WINDOW`. |
| Legenda dessincronizada após cortes | Confira `analysis/<id>.silences.json`; ASS/SRT são remapeados automaticamente via `core/utils/time_remap.py`. |

## Licença

A definir.
