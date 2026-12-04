# Changelog

Todas as mudanças relevantes. Formato inspirado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/).

## [v0.2.0] — 2026-12-04

### Adicionado
- **Fase 2.5 — edição transformativa (YPP 2027):** `editorial_headline`, `narrative_summary`, `commentary_hook`; arco narrativo autossuficiente; revisão mostra motivo editorial/tese.
- **Renderer — camada visual editorial:** headline contextual, barra, crédito/contexto da fonte, card/texto de fechamento (`OPENCUT_*`, `visual_editorial_enabled`); `drawtext` com `fontfile`; degrada sem fonte. *(Micro-zooms por momento-chave: pendente.)*
- **Fase 4 — loudnorm −14 LUFS por padrão** (`OPENCUT_AUDIO_NORMALIZE_ENABLED=true`, `TP=-1`, `LRA=11`); robustez NaN em áudio silencioso/curto (`afftfilt` scrub + `aresample=async=1`).
- **Fase 5 — comentário / gancho editorial:** `opening_script` (3–5s) + `closing_script` + `commentary_hook`; `commentary.wav` opcional por candidato (`workspaces/<id>/commentary/<clip>.wav`); mixagem `adelay`/`amix` + re-`loudnorm`; `OPENCUT_COMMENTARY_ENABLED`; `RenderResult.commentary_*`. **TTS desativado / não implementado.**
- **Proveniência / sinalização sintética:** `synthetic_audio=false`, `commentary="human_or_external"`; nota "marcar conteúdo alterado ou sintético no YouTube Studio".
- **v3.1.1 — `p10`:** `LoudnessMetrics.p10_db`; `measure_p10`/`compute_p10`/`parse_ebur128_short_term` (`ebur128`); check `loudness_p10` ≥ **−45 dBFS** (quando medido).
- **Metadados de proveniência:** autoria/canal/capítulos do yt-dlp → `metadata.json`/`info.json` + `SourceAsset.*`.
- **Transcrição:** falha explícita quando nenhuma fala é detectada (`Nenhuma fala detectada na mídia…`).
- **Schema:** `PROJECT_SCHEMA_VERSION` migration `project_schema.py`; projetos antigos legíveis.
- **CI/homologação:** `.github/workflows/ci.yml` (Python + frontend), `scripts/homologate.py`.

### Corrigido
- CLI `run` chamando `render`/`review` como comandos Typer com `OptionInfo`.
- API web hardening; uploads; `project_ref` restrito; jobs persistentes.
- Fase 4: nome da flag **`OPENCUT_AUDIO_NORMALIZE_ENABLED`** (era referida como `OPENCUT_AUDIO_LOUDNORM`).

### Segurança
- `loudnorm` por padrão + scrub NaN; sem TTS sintético por padrão; sinalização de conteúdo sintético.

### Pendente
- Micro-zooms por momento-chave na camada visual; TTS experimental + `synthetic_audio=true`; re-`loudnorm` na compilação; sinais de energia/rosto no scorer; **paridade SPA→Jinja com URL longa real** (não removendo Jinja); `OPENCUT_LLM_PROVIDER` Gemini-vs-auto reconciliation.

## [v0.1.0]
- Pipeline `ingest → transcribe → analyze → review → render`; CLI Typer; web Jinja; `project.json`; cache; faster-whisper; Gemini; v2 downloader; pré-score; compilação; providers LLM; React `/app`; source radar; QC.
