# PLAN.md — OpenCut v1 (Blueprint Mestre)

> **Status:** v1 implementada — Fases 1 a 7 concluídas.  
> **Validação:** `pytest`, `ruff check`, `ruff format` e `mypy` passando; 45 testes (unitários + smoke de integração + CLI).  
> **Data:** 2026-11-27

## 1. Visão do produto

Construir um programa automatizado/assistido para gerar **cortes de vídeo focados no YouTube**, começando por **podcasts/entrevistas**, com pipeline híbrido:

- **Local-first para mídia**: download, transcrição, análise de áudio/visão, legendas, render.
- **Cloud leve para inteligência**: Gemini recebe **apenas texto/timestamps** para curadoria viral.

A v1 entrega clipes já editados; o usuário revisa/seleciona e faz export/download. Publicação automática no YouTube fica fora da v1 (v1.5).

## 2. Decisões fechadas

| # | Decisão | Valor v1 |
|---|---|---|
| 1 | Gerenciador de ambiente/deps | `uv` + `pyproject.toml` + `uv.lock` |
| 2 | Entrada | URL YouTube (`yt-dlp`) **e** arquivo local (`--file`) |
| 3 | Formato padrão | `9:16` padrão; `16:9`/original via `--format` |
| 4 | Modelo Gemini padrão | `gemini-2.5-flash`, configurável por `GEMINI_MODEL` |
| 5 | Jump cut | Moderado por padrão, opcional: silêncio > `0.45s`, margem `0.10s`; flag `--no-jump-cut`/ajuste de limiar |
| 6 | Auto-crop 2 pessoas | v1: **single-speaker tracking suave**; arquitetura preparada para `split-stack` na v2 |
| 7 | Publicação YouTube | **Fora da v1**. Cada corte salva `metadata.json`/`.txt` com título, descrição e hashtags. v1.5: adapter OAuth2/YouTube Data API |

## 3. Escopo v1

### Inclui
- Ingestão por URL YouTube e arquivo local.
- Extração de metadados com `ffprobe`.
- Transcrição local com `faster-whisper` gerando timestamps por palavra, JSON e SRT.
- Curadoria viral com Gemini (`google-genai`) usando Structured Output validado por Pydantic.
- Geração de candidatos com score, hook, razão, título, descrição/caption e hashtags.
- Revisão/seleção via CLI antes do render.
- Legendas `.ass` dinâmicas estilo viral/karaokê (2–4 palavras, destaque palavra a palavra, safe area).
- Preservação de artefatos intermediários: `transcript.words.json`, `.srt`, `.ass`, `project.json`, resposta Gemini.
- Renderização FFmpeg: 9:16 padrão, 16:9 opcional.
- Auto-crop single-speaker 16:9→9:16 com suavização.
- Jump cuts moderados opcionais.
- Exportação de pacote por corte: MP4, SRT, ASS, thumbnail opcional, `metadata.json`.

### Não inclui (v1)
- Upload/agendamento automático no YouTube.
- UI web/desktop (v2; núcleo já preparado).
- Split-stack automático para 2 pessoas (v2).
- Live clipping.
- Publicação multi-plataforma.

## 4. Stack técnica

| Camada | Tecnologia | Papel |
|---|---|---|
| Linguagem | Python 3.11+ | Base única do projeto |
| Deps/env | `uv`, `pyproject.toml`, `uv.lock` | Gerenciamento reprodutível |
| CLI | `Typer` + `Rich` | Comandos, tabelas, progresso, revisão |
| Contratos | `Pydantic v2` | Modelos, validação, JSON schema, `project.json` |
| Ingestão | `yt-dlp` | Download/metadata de URL YouTube |
| Mídia | `FFmpeg`/`ffprobe` via subprocesso | Corte, crop, legendas, áudio, render |
| ASR | `faster-whisper` (compatível com evolução para WhisperX) | Transcrição local com word timestamps |
| IA | `google-genai` (Gemini) | Curadoria viral, títulos, hashtags, metadata |
| Visão | `mediapipe` + `opencv-python` | Detecção facial e tracking para auto-crop |
| Legendas | `pysubs2` + templates ASS + FFmpeg/libass | Geração e burn-in de legendas |
| Testes | `pytest` | Unit/integration |
| Qualidade | `ruff`, `mypy` ou `pyright` | Lint, format, tipos |

## 5. Arquitetura

```text
┌─────────────┐   ┌──────────────┐   ┌───────────────┐   ┌────────────────┐   ┌──────────────┐
│  Ingestão   │──▶│ Transcrição  │──▶│ Curadoria IA  │──▶│ Edição/Plano   │──▶│ Render/Export│
│ yt-dlp/file │   │ faster-whisper│  │ Gemini texto  │   │ crop/sub/cuts  │   │ FFmpeg+ASS   │
└─────────────┘   └──────────────┘   └───────────────┘   └────────────────┘   └──────────────┘
       │                 │                   │                    │                     │
       └─────────────────┴───────────────────┴─────────┬──────────┴─────────────────────┘
                                                       ▼
                                             ┌──────────────────┐
                                             │ project.json     │
                                             │ workspaces/<id>/ │
                                             └──────────────────┘
                                                       ▼
                                             ┌──────────────────┐
                                             │ CLI (v1)         │
                                             │ Web/API (v2)     │
                                             └──────────────────┘
```

### Princípios
- **Core desacoplado**: `src/core` sem dependência de CLI/UI.
- **Contratos estáveis**: adapters implementam `Protocol`/interfaces.
- **Estado persistido**: `project.json` é a fonte de verdade do workspace.
- **Reprocessamento incremental**: cache por hash/input; `--force` para refazer.
- **IA explicável**: cada candidato tem score, hook, razão e riscos.
- **Segurança de custo**: só texto/timestamps vão ao Gemini.

## 6. Estrutura de diretórios

```text
opencut/
├─ pyproject.toml
├─ uv.lock
├─ .env.example
├─ .gitignore
├─ PLAN.md
├─ README.md
├─ templates/
│  ├─ subtitles/
│  │  ├─ viral_short.ass
│  │  ├─ clean_short.ass
│  │  └─ horizontal.ass
│  └─ prompts/
│     ├─ curator_system.md
│     └─ curator_schema.json
├─ workspaces/
│  └─ <video_slug>/
│     ├─ project.json
│     ├─ source/
│     │  ├─ source.mp4
│     │  ├─ audio.wav
│     │  └─ metadata.json
│     ├─ transcripts/
│     │  ├─ transcript.words.json
│     │  ├─ transcript.segments.json
│     │  └─ transcript.srt
│     ├─ analysis/
│     │  ├─ gemini_response.json
│     │  ├─ clip_001.silences.json
│     │  ├─ clip_001.crop_path.json
│     │  └─ clip_002.silences.json
│     ├─ edits/
│     │  ├─ clip_001.plan.json
│     │  ├─ clip_001.ass
│     │  └─ clip_001.srt
│     ├─ exports/
│     │  ├─ 9x16/
│     │  │  ├─ clip_001.mp4
│     │  │  ├─ clip_001.cover.jpg
│     │  │  ├─ clip_001.metadata.json
│     │  │  └─ clip_001.metadata.txt
│     │  └─ 16x9/
│     └─ logs/
│        └─ pipeline.log
├─ src/
│  ├─ cli/
│  │  ├─ __init__.py
│  │  ├─ app.py
│  │  ├─ commands/
│  │  │  ├─ ingest.py
│  │  │  ├─ transcribe.py
│  │  │  ├─ analyze.py
│  │  │  ├─ review.py
│  │  │  ├─ render.py
│  │  │  └─ run.py
│  │  └─ presenters/
│  │     ├─ tables.py
│  │     └─ progress.py
│  └─ core/
│     ├─ __init__.py
│     ├─ domain/
│     │  ├─ project.py
│     │  ├─ transcript.py
│     │  ├─ candidate.py
│     │  ├─ render.py
│     │  └─ enums.py
│     ├─ contracts/
│     │  ├─ source_provider.py
│     │  ├─ transcriber.py
│     │  ├─ curator.py
│     │  ├─ reframer.py
│     │  ├─ subtitle_builder.py
│     │  └─ renderer.py
│     ├─ services/
│     │  ├─ ingest_service.py
│     │  ├─ transcribe_service.py
│     │  ├─ curate_service.py
│     │  ├─ edit_plan_service.py
│     │  ├─ render_service.py
│     │  └─ workspace_service.py
│     ├─ adapters/
│     │  ├─ media/
│     │  │  ├─ yt_dlp_source.py
│     │  │  ├─ local_file_source.py
│     │  │  ├─ ffprobe.py
│     │  │  └─ ffmpeg_renderer.py
│     │  ├─ asr/
│     │  │  └─ faster_whisper_transcriber.py
│     │  ├─ ai/
│     │  │  └─ gemini_curator.py
│     │  ├─ vision/
│     │  │  ├─ mediapipe_face_tracker.py
│     │  │  └─ crop_path.py
│     │  └─ subtitles/
│     │     └─ ass_karaoke_builder.py
│     ├─ pipeline/
│     │  ├─ runner.py
│     │  ├─ cache.py
│     │  └─ artifacts.py
│     └─ utils/
│        ├─ timecode.py
│        ├─ time_remap.py
│        ├─ paths.py
│        ├─ subprocess_runner.py
│        └─ hashing.py
└─ tests/
   ├─ unit/
   │  ├─ domain/
   │  ├─ services/
   │  └─ adapters/
   ├─ integration/
   └─ fixtures/
```

## 7. Contratos de dados e `project.json`

### 7.1 Entidades principais (Pydantic)

```text
Project
  schema_version: "1.0.0"
  project_id: str
  created_at: datetime
  updated_at: datetime
  status: ProjectStatus
  source: SourceAsset
  settings: ProjectSettings
  artifacts: ArtifactIndex
  transcript: Transcript | None
  analysis: AnalysisResult | None
  candidates: list[ClipCandidate]
  renders: list[RenderResult]
  errors: list[PipelineError]

SourceAsset
  input_type: "youtube_url" | "local_file"
  origin: str
  video_id: str | None
  local_video_path: str | None
  title: str | None
  channel: str | None
  duration_s: float | None
  width: int | None
  height: int | None
  fps: float | None

ProjectSettings
  default_format: "9:16"
  optional_formats: ["16:9"]
  whisper_model: "small" | "medium" | ...
  whisper_device: "auto" | "cpu" | "cuda"
  gemini_model: "gemini-2.5-flash"
  language: "auto" | "pt" | "en" | ...
  max_candidates: 8
  min_clip_s: 20
  max_clip_s: 75
  jump_cut_enabled: true
  jump_cut_silence_s: 0.45
  jump_cut_padding_s: 0.10
  auto_crop_enabled: true
  crop_mode: "single_speaker"
  crop_sample_fps: 2.0
  crop_smooth_window: 5
  subtitle_style: "viral_karaoke"
  subtitle_words_per_line: 2-4

Transcript
  language: str
  segments: list[TranscriptSegment]
  words: list[WordTimestamp]
  srt_path: str
  words_json_path: str

WordTimestamp
  start: float
  end: float
  text: str
  confidence: float | None
  speaker: str | None

ClipCandidate
  id: str
  start: float
  end: float
  duration: float
  score: float                 # 0-100
  hook_score: float
  retention_score: float
  clarity_score: float
  hook_text: str
  reason: str
  title: str
  description: str
  hashtags: list[str]
  status: "suggested" | "approved" | "rejected" | "rendered"
  source_signals: list[str]

RenderResult
  candidate_id: str
  format: "9:16" | "16:9"
  status: "pending" | "done" | "failed"
  video_path: str
  ass_path: str
  srt_path: str
  metadata_json_path: str
  metadata_txt_path: str
  thumbnail_path: str | None
  ffmpeg_log_path: str | None
  jump_cut_applied: bool
  auto_crop_applied: bool
```

### 7.2 Esboço de `project.json`

```json
{
  "schema_version": "1.0.0",
  "project_id": "abc123",
  "status": "reviewed",
  "source": {
    "input_type": "youtube_url",
    "origin": "https://www.youtube.com/watch?v=...",
    "video_id": "...",
    "local_video_path": "workspaces/.../source/source.mp4"
  },
  "settings": {
    "default_format": "9:16",
    "gemini_model": "gemini-2.5-flash",
    "jump_cut_enabled": true,
    "jump_cut_silence_s": 0.45,
    "jump_cut_padding_s": 0.10,
    "auto_crop_enabled": true,
    "crop_mode": "single_speaker",
    "crop_sample_fps": 2.0,
    "crop_smooth_window": 5
  },
  "artifacts": {
    "transcript_words_json": "workspaces/.../transcripts/transcript.words.json",
    "transcript_srt": "workspaces/.../transcripts/transcript.srt",
    "gemini_response_json": "workspaces/.../analysis/gemini_response.json"
  },
  "candidates": [
    {
      "id": "clip_001",
      "start": 842.12,
      "end": 901.40,
      "score": 91.3,
      "hook_text": "A maioria erra nisso nos primeiros 10 segundos...",
      "title": "O erro que mata seu conteúdo",
      "description": "...",
      "hashtags": ["#shorts", "#podcast", "#empreendedorismo"],
      "status": "approved"
    }
  ],
  "renders": []
}
```

### 7.3 Contrato de saída Gemini (Structured Output)

O Gemini deve retornar JSON validado por Pydantic, por exemplo:

```text
ClipCurationResponse
  video_summary: str
  language: str
  candidates: list[
    start_s: float
    end_s: float
    hook: str
    climax: str
    closing: str
    viral_score: 0-100
    retention_score: 0-100
    hook_strength: 0-100
    reason: str
    title: str
    description: str
    hashtags: list[str]
    editing_notes: list[str]
  ]
```

Pós-validação local obrigatória: limites de duração, timestamps válidos, sem sobreposição excessiva, snap em fronteira de frase/palavra, remoção de candidato inválido.

## 8. Pipeline de legendas e acabamento

1. **Transcrição** gera `transcript.words.json` com timestamps por palavra.
2. **Gerador ASS** transforma palavras em blocos curtos (2–4 palavras), posicionamento central seguro, fonte bold, contorno/sombra.
3. **Karaokê/highlight**: palavra ativa recebe cor/destaque; estilo base vem de template `.ass`.
4. **Revisão opcional**: usuário pode editar `.srt`/`.ass` ou ajustar candidato.
5. **Burn-in FFmpeg** usa `subtitles=...`/libass; artefatos intermediários são preservados.

## 9. Pipeline de vídeo (Shorts)

- **9:16 padrão**: crop/reframe a partir de 16:9.
- **Single-speaker tracking suave**: detectar rosto principal/ativo, suavizar trajetória (EMA/Kalman simples), limitar velocidade de pan.
- **Jump cut moderado**: detectar silêncios > 0.45s, manter 0.10s de padding antes/depois.
- **Fallback**: sem rosto confiável → center crop seguro.
- **Áudio**: normalização leve opcional em fase posterior; v1 prioriza clareza e sincronia.

## 10. CLI v1 (proposta)

```text
opencut run --url <youtube_url> [--format 9:16] [--no-jump-cut] [--no-auto-crop]
            [--skip-review] [--skip-render] [--yes] [--force]
opencut run --file <path.mp4> [--yes] [--skip-render]

opencut ingest --url ... | --file ...
opencut transcribe --project <id> [--force]
opencut analyze --project <id> [--force]
opencut review --project <id>
opencut render --project <id> [--candidate clip_001] [--format 16:9]
               [--no-jump-cut] [--no-auto-crop] [--force]
```

**Fluxo padrão:** `run` executa ingestão→transcrição→análise→revisão interativa→render aprovados. Use `--yes` para aprovar todos sem prompts, `--skip-review`/`--skip-render` para pular etapas e `--force` para ignorar cache.

**Configuração:** variáveis de ambiente (`.env`), por exemplo `GEMINI_MODEL=gemini-2.5-flash`, `OPENCUT_CROP_SAMPLE_FPS=2.0` e `OPENCUT_CROP_SMOOTH_WINDOW=5`.

## 11. Fases de implementação

### Fase 1 — Setup e fundação
- [x] Inicializar projeto com `uv` e `pyproject.toml`.
- [x] Criar estrutura `src/core`, `src/cli`, `templates`, `workspaces`, `tests`.
- [x] Adicionar `.env.example`, `.gitignore`, `README.md`.
- [x] Implementar modelos Pydantic e leitura/escrita de `project.json`.
- [x] Implementar CLI base (`typer`) e logging/config.

### Fase 2 — Ingestão e transcrição
- [x] Adapter `yt-dlp` para URL.
- [x] Adapter arquivo local.
- [x] `ffprobe` para metadata.
- [x] `faster-whisper` com timestamps por palavra.
- [x] Salvar `transcript.words.json`, `segments.json`, `.srt`.

### Fase 3 — Curadoria Gemini
- [x] Prompt de editor-chefe para podcasts/entrevistas.
- [x] `google-genai` + Structured Output.
- [x] Validação Pydantic e pós-processamento de timestamps.
- [x] Persistir `gemini_response.json` e candidatos no `project.json`.

### Fase 4 — Revisão e plano de edição
- [x] Comando `review` com tabela Rich (score, hook, duração, título).
- [x] Aprovar/rejeitar/ajustar candidatos.
- [x] Gerar plano de edição por corte.

### Fase 5 — Legendas ASS e render FFmpeg
- [x] Templates `.ass` virais.
- [x] Gerador de legendas por palavra a partir do transcript.
- [x] Render 9:16 padrão e 16:9 opcional.
- [x] Exportar MP4, SRT, ASS, thumbnail, `metadata.json/.txt`.

### Fase 6 — Auto-crop e jump cuts
- [x] Face tracking MediaPipe + suavização (`crop_sample_fps`, `crop_smooth_window`).
- [x] Crop path para single-speaker, persistido por candidato em `analysis/`.
- [x] Detecção de silêncio e jump cut moderado, com remapeamento de ASS/SRT.
- [x] Flags de configuração/desativação e fallback para center crop/sem corte em caso de falha.

### Fase 7 — Qualidade e empacotamento
- [x] Testes unitários para domínio/serviços/adapters (45 testes no total).
- [x] Testes de integração com fixtures pequenos (smoke ingest→transcribe→analyze→review→render e CLI `run`).
- [x] Tratamento de erros, retomada por etapa, cache e artefatos por candidato.
- [x] CLI ponta a ponta (`run` com `--skip-review`, `--skip-render`, `--yes`, `--force`).
- [x] `ruff check`, `ruff format` e `mypy` limpos.
- [x] Documentação de uso e troubleshooting.

## 12. Repositórios de referência

### Auto-crop / reframing (Python)
| Repo | Uso | Observação |
|---|---|---|
| [KazKozDev/auto-vertical-reframe](https://github.com/KazKozDev/auto-vertical-reframe) | presets de crop 9:16, tracking por sujeito | bom para contratos de reframer |
| [RishikeshAluguvelli/VerticalMaker](https://github.com/RishikeshAluguvelli/VerticalMaker) | `track/fill/multi`, CPU-only, YuNet | forte referência para podcasts; `multi` inspira v2 |
| [shubhdotai/AutoFrame](https://github.com/shubhdotai/AutoFrame) | active speaker + crop estável | bom para lógica de speaker-follow |
| [algometrix/vertical_video_convertor](https://github.com/algometrix/vertical_video_convertor) | face tracking + suavização | útil para evitar jitter/flip |

### Legendas ASS / karaokê
| Repo | Uso | Observação |
|---|---|---|
| [nicolaigaina/ai-video-captions](https://github.com/nicolaigaina/ai-video-captions) | estilos Hormozi/Karaoke, `pysubs2`+FFmpeg | referência visual principal |
| [DorXmoon/karaoke-subs](https://github.com/DorXmoon/karaoke-subs) | ASS `\k`, core simples | boa base para gerador puro de ASS |
| [sebetancurch/auto-caption](https://github.com/sebetancurch/auto-caption) | pop/karaoke, burn-in, SRT auxiliar | fluxo prático local-first |
| [Axeeh/wordcaps](https://github.com/Axeeh/wordcaps) | JSON editável, export ASS/SRT | bom padrão para correção antes do render |

### Pipelines completos / curadoria
| Repo | Uso | Observação |
|---|---|---|
| [modelscope/FunClip](https://github.com/modelscope/FunClip) | ASR + clipping por texto/LLM | referência de UX e recorte por transcript |
| [SamurAIGPT/AI-Youtube-Shorts-Generator](https://github.com/SamurAIGPT/AI-Youtube-Shorts-Generator) | pipeline YouTube→shorts com LLM | referência simples; avaliar acoplamento externo |
| [aminedrif/ai-shorts-generator](https://github.com/aminedrif/ai-shorts-generator) | Whisper+LLM+crop+karaokê | próximo do alvo; usar como referência, não base cega |

### Fundacionais
| Repo | Uso |
|---|---|
| [yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp) | ingestão YouTube/metadata |
| [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) | ASR local com timestamps |
| [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | render/corte/crop/subtitles |
| [Breakthrough/PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | detecção de cenas para snap de bordas |

## 13. Riscos e mitigação

| Risco | Impacto | Mitigação |
|---|---|---|
| Word timestamps imprecisos | legenda dessincronizada | validar com VAD/alignment; permitir re-render a partir de JSON/SRT/ASS |
| Gemini devolve JSON inválido | quebra pipeline | Structured Output + Pydantic + retry com correção |
| Auto-crop erra rosto em podcast | enquadramento ruim | suavização, fallback center crop, modo manual futuro |
| Jump cut agressivo | fala cortada | padrão moderado, padding 0.10s, flag para desligar |
| Download YouTube instável | falha de ingestão | retries, cache, suporte a arquivo local |
| Custo/latência Gemini | lentidão | enviar só texto; cache por hash da transcrição; modelo flash |
| Licenças de repos de referência | risco legal | usar como inspiração; revisar licença antes de copiar código |

## 14. Definição de pronto da v1

A v1 está pronta quando, dado uma URL do YouTube ou arquivo local de podcast/entrevista, o sistema consegue:

1. Criar workspace com `project.json`.
2. Transcrever localmente com timestamps por palavra e salvar `.json/.srt`.
3. Gerar candidatos virais via Gemini com score, hook, título, descrição e hashtags.
4. Permitir revisão/aprovação na CLI.
5. Renderizar cortes aprovados em 9:16 com legendas `.ass` queimadas e artefatos intermediários preservados.
6. Aplicar auto-crop single-speaker suave e jump cut moderado opcional.
7. Exportar `metadata.json/.txt` por corte para upload manual.

## 15. Estado final e próximos passos

A v1 está entregue: as Fases 1–7 foram concluídas e validadas. Próximos incrementos (fora da v1):

- **v1.5:** publicação no YouTube (OAuth2/Data API), normalização de áudio, retry inteligente do Gemini.
- **v2:** UI web/desktop sobre `src/core`, split-stack para dois falantes e edição visual do crop path.

Para executar localmente, veja o [`README.md`](README.md).