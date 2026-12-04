# HANDOFF — OpenCut v3

> **Prompt de retomada:** você está continuando o OpenCut, um programa local-first que automatiza a criação de cortes para YouTube. A raiz do produto é: **gerar cortes virais em Shorts 9:16 e cortes longos em 16:9, buscando o máximo de retenção com conformidade total às políticas de monetização do YouTube (YPP 2027 — valor transformativo, arco narrativo completo e prevenção contra conteúdo reutilizado/repetitivo)**. Preserve a arquitetura `src/core`, a compatibilidade da CLI e da web UI. Antes de mudar qualquer coisa, leia este arquivo, `README.md` e `PLAN_V2.md` (este último fica fora do repo, em `C:\Users\FelipePamplona\.opencode\plan\PLAN_V2.md`; se não existir, reconstrua a partir daqui).

---

## 1. Regras fixas

- **Nunca usar e-mail corporativo.** Identidade Git obrigatória: `Felipe Pamplona <iso.felipepamplona@gmail.com>`.
- Repositório: `https://github.com/FelipePat/OpenCut.git`. Branch local `master` rastreia `origin/main`.
- **GamerTurbo é referência somente leitura**: `C:\Users\FelipePamplona\Gamerturbo`. Não editar nada lá.
- Portar **comportamentos/algoritmos** do GamerTurbo para dentro da arquitetura do OpenCut; não copiar a estrutura de script único dele.
- Upload e agendamento estão **fora de escopo**.
- O Gemini continua sendo a etapa final de curadoria. Heurísticas locais **auxiliam**, não substituem.
- **Diretriz de Monetização YouTube (YPP 2027 — Anti-Reused/Repetitious Content):**
  - Nenhum corte deve ser apenas um recorte bruto ("clip seco"). Todo corte aprovado deve carregar **valor transformativo mensurável**: contexto editorial, edição visual ativa (zoom/reenquadramento, headline contextual, legendas dinâmicas) e estrutura narrativa fechada (início, meio e fim).
  - Evitar padrões de produção em massa idênticos (templates visuais estáticos sem variação entre clipes).
  - Narração sintética (TTS) genérica **nunca** deve ser usada como substituta de comentário humano; priorizar roteiros de gancho/comentário para locução real e sinalizar uso de IA quando aplicável.
- Ao final de qualquer rodada de código: `uv run ruff format src tests`, `uv run ruff check src tests`, `uv run mypy`, `uv run pytest -q`.

---

## 2. Estado atual

- **v1 concluída**: Fases 1 a 7 do `PLAN.md`, com CLI e interface web local.
- **v2 Fase 1 concluída**: downloader resiliente (yt-dlp com retry sem legendas, cookies, `info.json`, VTTs).
- **v2 Fase 2 concluída**: pré-score local antes do Gemini, reduzindo o prompt para as melhores janelas.
- **Revisão de conformidade YPP 2027 adicionada**: pendências mapeadas para refatorar curadoria, pré-score e renderização antes de fechar a v0.2.0.
- **v2 Fase 3 concluída**: compilação aditiva dos clipes aprovados, com ordem por retenção, transições `cut`/`fade` e legendas ASS/SRT consolidadas.
- **v3.0 concluída**: camada de providers LLM free-first (Ollama/LM Studio, free-tier opcional e fallback heurístico).
- **v3.1 concluída**: source radar, in-point no pico visual, densidade de ganchos e QC técnico/compliance.
- **Integração React — Fase 0 concluída**: frontend em `frontend/` instalado e validado com `npm install`, `npm run build` e `npm test` (13 testes).
- **Integração React — Fase 1 concluída**: API JSON em `/api` para projetos, criação por URL/upload, settings, jobs, SSE, candidatos, rights, render, download e exclusão segura. UI Jinja em `/` preservada.
- **Integração React — Fase 2 concluída**: SPA servida em `/app`, Vite/TanStack Router com basepath `/app`, API real, React Query, SSE, player, candidatos, edição, render, downloads, configuração do motor, relatório de rights/proveniência e estados de erro reais.
- **Homologação — Fase 1 concluída em 2026-12-03**: ASR real validado (`av 18.1.1` + `faster-whisper 1.2.1`), SPA rebuildada e piloto local ponta a ponta (`run --file ... --yes`) chegou a `rendered` com MP4 1080x1920, ASS e metadata. Corrigido o `run`, que chamava `render`/`review` como comandos Typer e recebia `OptionInfo` em vez dos valores.
- **Homologação — Fase 2 parcial**: `/api/health` e `/health` validam FFmpeg, ffprobe, templates, workspaces, provider LLM e build da SPA, retornando 503 em falha crítica; upload limitado por `OPENCUT_MAX_UPLOAD_MB` com allowlist de extensões; URL http(s) validada; `project_ref` da web restrito a `workspaces/`; jobs com logs persistentes em `workspaces/<id>/logs/`, poda automática (300 jobs/72 h) e shutdown no lifespan do FastAPI.
- **Schema e homologação**: `project.json` passa por normalização versionada (`core/domain/project_schema.py`), aceita documentos antigos e rejeita schemas mais novos; `scripts/homologate.py` reproduz o gate local e `.github/workflows/ci.yml` executa Python + frontend no GitHub Actions.
- Validação atual: `ruff format`, `ruff check`, `mypy` (70 arquivos em `src`) e `pytest` (148 testes) limpos; frontend com 18 testes, `tsc --noEmit` e `npm run build` passando.

### 2.0 Arquitetura da integração React

- Backend único: FastAPI. A UI Jinja continua em `/` até a paridade funcional; a SPA fica em `/app`.
- A API JSON fica em `src/web/api.py`, com `APIRouter(prefix="/api")`, e é incluída por `src/web/app.py`.
- O FastAPI serve `frontend/dist` em `/app` com fallback para `index.html`; sem build a rota retorna `503`.
- Em desenvolvimento, o Vite usa base `/app/` e proxy de `/api` para `http://127.0.0.1:8000`.
- A SPA usa `src/features/workspace/api.ts` + `queries.ts` (React Query e SSE). Projetos, jobs, candidatos e renders vêm sempre da API; apenas preferências locais ficam em `localStorage`.
- `WorkspaceService.delete_project` só remove diretórios diretamente sob `workspaces_dir`.
- Exclusão via API retorna `409` quando há job `queued`/`running` no projeto.

---

## 2.1 v3.1 — Seleção e QC

Arquivos principais:

- `src/core/domain/source_radar.py` + `src/core/adapters/scoring/source_radar.py`: score determinístico da fonte (licença, duração, recência, canal, unicidade e metadata).
- `src/core/services/source_radar_service.py`: grava `analysis/source_radar.json` e marca `steps["source_radar"]`.
- `src/core/adapters/vision/peak_frame.py`: `choose_peak` puro + amostrador OpenCV (Haar + movimento).
- `src/core/services/curate_service.py`: roda o radar antes do pré-score, adiciona `radar:<score>` e ancora o in-point no pico visual.
- `src/core/adapters/scoring/local_scorer.py`: `hook_density` e `OPENCUT_PRESCORE_VERSION=v2`.
- `src/core/domain/compliance.py` + `src/core/adapters/media/loudness_probe.py` + `src/core/services/compliance_service.py`: ffprobe, loudnorm e blackdetect; grava `analysis/compliance.json`.
- `src/core/services/render_service.py`: gate de compliance (bloqueia só em falha dura quando ligado/estrito; loudness fora do alvo vira aviso).
- `src/cli/app.py`: `opencut compliance <id> [--check] [--force]`; `--check` retorna exit code 2 em `blocked`.

Decisões:

- Radar **não bloqueia** a curadoria; é sinal/score.
- Pico visual busca **somente para frente (+3 s)** para não sobrepor clipes e manter `min_clip_s`.
- Sem OpenCV/FFmpeg: radar/peak viram aviso; compliance vira `needs_review` (exceto mídia ilegível).
- `ProjectSettings.compliance_enabled` é `False` por padrão no modelo; CLI/web passam `True` a partir de `Settings`.
- Piso técnico: áudio presente, duração ≥ 3 s, lado curto ≥ 720 px, loudness ±1 LUFS, true peak ≤ alvo (clipping > 0 dBTP bloqueia) e end card preto ≥ 2 s = `needs_review`.
- p10 ≥ −45 dBFS **implementado na V3.1.1** (`loudnorm` não expõe p10; usa `ebur128=framelog=verbose`, `measure_p10`/`compute_p10`, `LoudnessMetrics.p10_db`, check `loudness_p10`, só quando medido).

---

## 3. O que já foi feito (e ajustes necessários para YPP 2027)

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

> **Ajuste necessário na v1 (Renderer & Revisão — Pendência YPP 2027):**
> - Adicionar camada visual transformativa no renderer: **headline/título contextual persistente ou de abertura**, variação sutil de enquadramento/zoom em momentos de ênfase e crédito/contexto da fonte original, evitando que o vídeo pareça um espelho cru do original.
> - Na etapa `review`, exibir o **motivo editorial / tese do corte** para validação humana antes de renderizar.

### v2 Fase 1 — downloader resiliente

Arquivos principais:

- `src/core/config.py`: `OPENCUT_YTDLP_FORMAT`, `OPENCUT_YTDLP_SUBTITLES`, `OPENCUT_YTDLP_SUB_LANGS`, `OPENCUT_YTDLP_RETRIES`, `OPENCUT_YTDLP_SOCKET_TIMEOUT`, `OPENCUT_YTDLP_COOKIES`, `OPENCUT_YTDLP_COOKIES_BROWSER`.
- `src/core/adapters/media/ytdlp_options.py`: builder central das opções do yt-dlp; formato padrão `bestvideo[height<=1080]+bestaudio/best[height<=1080]/best`; ffmpeg automático; cookies por arquivo e/ou navegador; legendas VTT `pt,pt-BR`.
- `src/core/adapters/media/yt_dlp_source.py`: tenta com legendas e repete sem legendas; preserva o bruto em `source/source.<ext>`; grava `metadata.json` e `info.json`; erros com dicas de 429/login/cookies/formato.
- `src/core/utils/paths.py`: `resolve_ffmpeg()` compartilhado com o renderer.
- `src/core/domain/project.py`: `ArtifactIndex.source_info_json`, `ArtifactIndex.source_subtitles`.

> **Ajuste necessário na Fase 1 (Pendência YPP 2027):**
> - Extrair e preservar metadados de autoria/canal e capítulo do `info.json` no `metadata.json` para alimentar o contexto editorial e créditos automáticos na curadoria e no render.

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
OPENCUT_PRESCORE_VERSION=v2
```

`OPENCUT_PRESCORE_ENABLED=false` restaura exatamente o comportamento v1.

> **Ajuste necessário na Fase 2 (Curadoria & Pré-score — Crítico para YPP 2027):**
> - Atualizar `templates/prompts/` e `gemini_curator.py` para exigir que cada candidato selecionado possua: (1) **arco narrativo autossuficiente** (sem depender de contexto externo não explicado), (2) **headline editorial** (título de gancho exibido no vídeo) e (3) **roteiro curto de introdução/comentário** (1–2 frases para gancho inicial ou fechamento analítico).
> - Atualizar `local_scorer.py` (`OPENCUT_PRESCORE_VERSION=v2`) para penalizar janelas muito curtas (< 25s) ou truncadas no meio de raciocínio, favorecendo blocos temáticos coesos.

---

## 4. O que falta ser feito (Pendências)

### ~~Integração React — Fase 2~~ (concluída)

- Vite/TanStack Router com base `/app/` e `frontend/dist` servido pelo FastAPI; `/` intacto.
- Bridge `window.openCutDesktop`, localStorage de projetos e dados demo substituídos pela API `/api`.
- Criação por URL/upload, progresso via SSE, candidatos, player real, aprovação/edição, render, compilação 16:9, downloads e estados de erro conectados.

### Paridade antes de remover a UI Jinja

- ~~Expor o relatório de rights/proveniência na SPA~~ (concluído: painel na página de análise, endpoint `/api/projects/{id}/rights` e link para o JSON).
- Piloto com arquivo local real: concluído em 2026-12-03 (`rendered`, 9:16 1080x1920).
- Validar manualmente o fluxo completo com uma URL longa real; se a rede falhar, registrar como dependência externa com retry/mensagem clara.
- Só remover a UI Jinja depois que essa paridade restante for confirmada.

### Fase 2.5 — Adequação YPP 2027 (Refatoração de Curadoria e Edição Transformativa)

- ~~Atualizar o prompt e o schema de resposta do Gemini para gerar `editorial_headline`, `narrative_summary` e `commentary_hook` por clipe candidato.~~ **(feito:** `CuratedCandidate` + `ClipCandidate`, `curator_schema.json`, `curator_system.md`, propagação em `curate_service`, tese editorial na review**)**
- Refinar o `local_scorer.py` (`v2`) para priorizar coesão semântica e duração adequada ao formato (Shorts 30–58s; Longos 3–10 min). **(parcial:** penalização explícita de janelas <25s; sinais de energia/rosto **pendentes**)**
- Adicionar no renderer opções de **camada editorial visual** (barra/título de contexto no topo do 9:16, micro-zooms em pontos-chave e card/texto de fechamento). **(parcial: barra+headline, crédito da fonte, card de fechamento; `visual_editorial_enabled`; `drawtext`+`fontfile`; micro-zooms pendente)**

### ~~Fase 3 — compilação de vídeos longos~~ (concluída)

- Compilação automática quando há **2+ clipes aprovados** e `--no-compilation` não foi usado.
- Ordenação dos clipes visando **retenção e progressão temática**: gancho forte no início, escalada de argumentos no meio, síntese/fechamento no fim. Ordem manual via `--order`, `review order` ou web.
- Transição padrão `cut` (concat demuxer, stream copy); `fade` opcional com `xfade`/`acrossfade`.
- ASS/SRT consolidados remapeados para a timeline da compilação, além das legendas queimadas em cada clipe.
- Artefatos: `renders/<16x9|9x16>/compilation.mp4`, `compilation.ass`, `compilation.srt`, metadados e `analysis/compilation.<fmt>.json`.
- `review` continua sendo a fonte da verdade; apenas aprovados/renderizados entram. Falha na compilação é não fatal e registrada em `project.json`.

### Fase 4 — normalização de áudio

- Filtro `loudnorm` com alvo sugerido de **−14 LUFS** (padrão YouTube).
- **Decisão atualizada:** aplicar por padrão (`OPENCUT_AUDIO_NORMALIZE_ENABLED=true`) para garantir padrão profissional uniforme, mantendo flag para desativar. Nome da flag corrigido (era `OPENCUT_AUDIO_LOUDNORM`). **Implementado** (default `true` em `Settings` e `ProjectSettings`); robustez contra NaN do `loudnorm` em áudio silencioso/curto via `afftfilt` (scrub NaN→0) + `aresample=async=1`.

### Fase 5 — comentário / gancho editorial (antiga "narração / TTS")

- **Redefinição para YPP 2027:** em vez de narração TTS automatizada no vídeo inteiro (alto risco de desmonetização por conteúdo sintético/repetitivo), gerar **roteiros de gancho inicial (3–5s) e comentário de fechamento** no `project.json` / UI para o criador gravar sua própria voz (ou inserir faixa de áudio externa `commentary.wav` no renderer). **Implementado:** `opening_script`/`closing_script` + `commentary_hook` por candidato; `commentary.wav` opcional em `workspaces/<id>/commentary/<clip_id>.wav`; mixagem `adelay`/`amix` + re-`loudnorm` + scrub NaN; `OPENCUT_COMMENTARY_ENABLED` (default true); edit plan inclui roteiros.
- Caso TTS seja usado experimentalmente, manter **desativado por padrão** e sinalizar no manifesto do projeto a necessidade de marcar "conteúdo alterado ou sintético" no YouTube Studio. **TTS não implementado**; proveniência sinaliza `synthetic_audio=false`, `commentary="human_or_external"`; `RenderResult.synthetic_audio`.

### Fase 6 — release v0.2.0

- ~~Bump de versão no `pyproject.toml`, changelog e tag.~~ **(feito: `0.2.0`, `CHANGELOG.md`, `uv.lock`, tag `v0.2.0`)**
- Piloto real ponta a ponta com uma URL longa que maximize retenção e passe no checklist editorial YPP 2027.
- Registrar a URL de referência usada no piloto.

### Melhorias futuras do pré-score

- Sinais de energia de áudio e presença de rosto (hoje a v1 usa só transcrição).
- Peso configurável por sinal.
- Relatório de QC comparando score local vs. score final do Gemini e checklist de originalidade.

---

## 5. Decisões já tomadas

- Cookies: **ambos os modos suportados** (`cookies.txt` e navegador); nenhum obrigatório por padrão.
- Pré-score: ativo por padrão, com fallback integral; Gemini não substituído.
- Legenda: tentar com VTT primeiro; se falhar, baixar sem legenda.
- Formato de download: até 1080p, com fallback progressivo e `best`.
- Arquitetura: `src/core` continua desacoplado de CLI/web.
- Monetização YPP 2027: priorizar **edição transformativa + contexto editorial + voz humana** em detrimento de automação puramente extrativa ou TTS genérico.
- Compilação: habilitada por padrão, transição `cut`, `loudnorm` e TTS fora do v2.
- Cortes longos são **16:9**; saída recomendada `renders/16x9/compilation.mp4`.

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