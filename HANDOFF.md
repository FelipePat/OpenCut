# HANDOFF — OpenCut v2

> **Prompt de retomada:** você está continuando o OpenCut, um programa local-first que automatiza a criação de cortes para YouTube. A raiz do produto é: **gerar cortes virais em Shorts 9:16 e cortes longos em 16:9, buscando sempre o máximo de retenção**. Preserve a arquitetura `src/core`, a compatibilidade da CLI e da web UI. Antes de mudar qualquer coisa, leia este arquivo, `README.md` e `PLAN_V2.md` (este último fica fora do repo, em `C:\Users\FelipePamplona\.opencode\plan\PLAN_V2.md`; se não existir, reconstrua a partir daqui).

---

## 1. Regras fixas

- **Nunca usar e-mail corporativo.** Identidade Git obrigatória: `Felipe Pamplona <iso.felipepamplona@gmail.com>`.
- Repositório: `https://github.com/FelipePat/OpenCut.git`. Branch local `master` rastreia `origin/main`.
- **GamerTurbo é referência somente leitura**: `C:\Users\FelipePamplona\Gamerturbo`. Não editar nada lá.
- Portar **comportamentos/algoritmos** do GamerTurbo para dentro da arquitetura do OpenCut; não copiar a estrutura de script único dele.
- Upload e agendamento estão **fora de escopo**.
- O Gemini continua sendo a etapa final de curadoria. Heurísticas locais **auxiliam**, não substituem.
- Ao final de qualquer rodada de código: `uv run ruff format src tests`, `uv run ruff check src tests`, `uv run mypy`, `uv run pytest -q`.

---

## 2. Estado atual

- **v1 concluída**: Fases 1 a 7 do `PLAN.md`, com CLI e interface web local.
- **v2 Fase 1 concluída**: downloader resiliente (yt-dlp com retry sem legendas, cookies, `info.json`, VTTs).
- **v2 Fase 2 concluída**: pré-score local antes do Gemini, reduzindo o prompt para as melhores janelas.
- Validação no último commit: **64 testes passando**, `ruff` e `mypy` limpos.
- Último commit desta entrega: `feat: downloader resiliente e pre-score local para cortes virais`.

---

## 3. O que já foi feito

### v1 — base existente

- Pipeline: `ingest → transcribe → analyze → review → render`.
- CLI Typer/Rich em `src/cli`, serviços em `src/core/services`, adapters em `src/core/adapters`.
- Contratos Pydantic e estado em `project.json`.
- Cache por etapa com `core/pipeline/cache.py`.
- Transcrição local com `faster-whisper` (palavras + segmentos).
- Curadoria Gemini com prompt/schema em `templates/prompts/`.
- Revisão interativa (`a`, `r`, `e`, `d`, `q`) e web UI local em `src/web`.
- Jump cuts, auto-crop single-speaker, legendas ASS/SRT karaokê e remapeamento temporal.
- Testes unitários e de integração, incluindo web UI.

### v2 Fase 1 — downloader resiliente

Arquivos principais:

- `src/core/config.py`: `OPENCUT_YTDLP_FORMAT`, `OPENCUT_YTDLP_SUBTITLES`, `OPENCUT_YTDLP_SUB_LANGS`, `OPENCUT_YTDLP_RETRIES`, `OPENCUT_YTDLP_SOCKET_TIMEOUT`, `OPENCUT_YTDLP_COOKIES`, `OPENCUT_YTDLP_COOKIES_BROWSER`.
- `src/core/adapters/media/ytdlp_options.py`: builder central das opções do yt-dlp; formato padrão `bestvideo[height<=1080]+bestaudio/best[height<=1080]/best`; ffmpeg automático; cookies por arquivo e/ou navegador; legendas VTT `pt,pt-BR`.
- `src/core/adapters/media/yt_dlp_source.py`: tenta com legendas e repete sem legendas; preserva o bruto em `source/source.<ext>`; grava `metadata.json` e `info.json`; erros com dicas de 429/login/cookies/formato.
- `src/core/utils/paths.py`: `resolve_ffmpeg()` compartilhado com o renderer.
- `src/core/domain/project.py`: `ArtifactIndex.source_info_json`, `ArtifactIndex.source_subtitles`.

### v2 Fase 2 — pré-score local

Arquivos principais:

- `src/core/domain/heuristics.py`: `HeuristicSignals` e `HeuristicWindow`.
- `src/core/adapters/scoring/local_scorer.py`: janelas alinhadas a segmentos; score por densidade de fala, hook inicial, limites naturais, duração e penalidade de silêncio.
- `src/core/services/prescore_service.py`: etapa `prescore` cacheável, grava `analysis/heuristics.json`, fallback silencioso para transcrição completa se falhar.
- `src/core/services/curate_service.py`: roda o pré-score antes do Gemini; `source_signals` ganha `heuristic:<score>`; cache key inclui config de prescore.
- `src/core/adapters/ai/gemini_curator.py`: prompt recebe `candidate_windows` e apenas os segmentos das janelas escolhidas; schema JSON do Gemini não mudou; `preferred_windows` preservado após a resposta.
- `src/core/config.py`: `OPENCUT_PRESCORE_ENABLED`, `OPENCUT_PRESCORE_MULTIPLIER`, `OPENCUT_PRESCORE_MIN_SCORE`, `OPENCUT_PRESCORE_VERSION`.
- `src/core/domain/project.py`: `ArtifactIndex.heuristics_json`, `AnalysisResult.preferred_windows`.

Variáveis padrão:

```text
OPENCUT_PRESCORE_ENABLED=true
OPENCUT_PRESCORE_MULTIPLIER=3
OPENCUT_PRESCORE_MIN_SCORE=35
OPENCUT_PRESCORE_VERSION=v1
```

`OPENCUT_PRESCORE_ENABLED=false` restaura exatamente o comportamento v1.

---

## 4. O que falta ser feito

### Fase 3 — compilação de vídeos longos (próxima prioridade)

- Juntar **vários clipes aprovados** em uma única renderização.
- Ordenação dos clipes visando **retenção**: gancho forte no início, clímax no meio, fechamento no fim.
- Transições configuráveis e continuidade de legendas ASS/SRT remapeadas.
- Manter `review` como fonte de verdade do que foi aprovado.
- Artefato sugerido: `renders/<format>/compilation.<ext>` e entrada no `RenderResult`.

### Fase 4 — normalização de áudio

- Filtro `loudnorm` com alvo sugerido de **−14 LUFS**.
- **Decisão pendente:** aplicar por padrão ou só via flag/env.

### Fase 5 — narração / TTS

- Camada opcional de commentary TTS no estilo GamerTurbo.
- **Decisão pendente:** incluir ou não no v2.

### Fase 6 — release v0.2.0

- Bump de versão no `pyproject.toml`, changelog e tag.
- Piloto real ponta a ponta com uma URL longa que maximize retenção.
- O usuário já testou o download real com sucesso, mas a URL exata não foi registrada.

### Melhorias futuras do pré-score

- Sinais de energia de áudio e presença de rosto (hoje a v1 usa só transcrição).
- Peso configurável por sinal.
- Relatório de QC comparando score local vs. score final do Gemini.

---

## 5. Decisões já tomadas

- Cookies: **ambos os modos suportados** (`cookies.txt` e navegador); nenhum obrigatório por padrão.
- Pré-score: ativo por padrão, com fallback integral; Gemini não substituído.
- Legenda: tentar com VTT primeiro; se falhar, baixar sem legenda.
- Formato de download: até 1080p, com fallback progressivo e `best`.
- Arquitetura: `src/core` continua desacoplado de CLI/web.

---

## 6. Comandos úteis

```powershell
cd C:\Users\FelipePamplona\opencut
uv sync --extra dev

uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy

uv run opencut ingest --url "https://www.youtube.com/watch?v=..." --force
uv run opencut transcribe --project <id> --force
uv run opencut analyze --project <id> --force
uv run opencut review --project <id>
uv run opencut render --project <id> --candidate clip_001
uv run opencut ui
```

Conferir pré-score:

```powershell
Get-Content workspaces\<id>\analysis\heuristics.json -Raw | ConvertFrom-Json | Format-List
Get-Content workspaces\<id>\project.json -Raw | ConvertFrom-Json | Select-Object -ExpandProperty analysis
```

---

## 7. Comitência

- Sempre usar `Felipe Pamplona <iso.felipepamplona@gmail.com>`.
- Push: `git push origin HEAD:main`.
- Não usar e-mail corporativo em nenhum commit, tag ou mensagem.
