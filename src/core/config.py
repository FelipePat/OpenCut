from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")

    workspaces_dir: Path = Field(default=Path("workspaces"), alias="OPENCUT_WORKSPACES_DIR")
    templates_dir: Path = Field(default=Path("templates"), alias="OPENCUT_TEMPLATES_DIR")
    log_level: str = Field(default="INFO", alias="OPENCUT_LOG_LEVEL")
    max_upload_mb: int = Field(default=2048, ge=1, alias="OPENCUT_MAX_UPLOAD_MB")
    # Fase: execução Windows / dados do usuário. NÃO misturar temp com projetos finais.
    data_dir: Path | None = Field(default=None, alias="OPENCUT_DATA_DIR")
    temp_dir: Path | None = Field(default=None, alias="OPENCUT_TEMP_DIR")
    # faster-whisper: cache persistente de modelos (download sob demanda; fora do repo).
    whisper_model_dir: Path | None = Field(default=None, alias="OPENCUT_WHISPER_MODEL_DIR")
    # Concorrência: 1 job pesado (transcrição/render) por vez por padrão.
    max_concurrent_jobs: int = Field(default=1, ge=1, alias="OPENCUT_MAX_CONCURRENT_JOBS")

    whisper_model: str = Field(default="small", alias="OPENCUT_WHISPER_MODEL")
    whisper_device: str = Field(default="auto", alias="OPENCUT_WHISPER_DEVICE")
    whisper_compute_type: str = Field(default="int8", alias="OPENCUT_WHISPER_COMPUTE_TYPE")
    whisper_vad: bool = Field(default=True, alias="OPENCUT_WHISPER_VAD")
    language: str = Field(default="auto", alias="OPENCUT_LANGUAGE")

    default_format: str = Field(default="9:16", alias="OPENCUT_DEFAULT_FORMAT")
    max_candidates: int = Field(default=8, alias="OPENCUT_MAX_CANDIDATES")
    min_clip_s: float = Field(default=20.0, alias="OPENCUT_MIN_CLIP_S")
    max_clip_s: float = Field(default=75.0, alias="OPENCUT_MAX_CLIP_S")
    jump_cut_enabled: bool = Field(default=True, alias="OPENCUT_JUMP_CUT_ENABLED")
    jump_cut_silence_s: float = Field(default=0.45, alias="OPENCUT_JUMP_CUT_SILENCE_S")
    jump_cut_padding_s: float = Field(default=0.10, alias="OPENCUT_JUMP_CUT_PADDING_S")
    auto_crop_enabled: bool = Field(default=True, alias="OPENCUT_AUTO_CROP_ENABLED")
    crop_mode: str = Field(default="single_speaker", alias="OPENCUT_CROP_MODE")
    crop_sample_fps: float = Field(default=2.0, alias="OPENCUT_CROP_SAMPLE_FPS")
    crop_smooth_window: int = Field(default=5, alias="OPENCUT_CROP_SMOOTH_WINDOW")
    subtitle_style: str = Field(default="viral_karaoke", alias="OPENCUT_SUBTITLE_STYLE")
    subtitle_words_per_line: int = Field(default=3, alias="OPENCUT_SUBTITLE_WORDS_PER_LINE")

    compilation_enabled: bool = Field(default=True, alias="OPENCUT_COMPILATION_ENABLED")
    compilation_strategy: str = Field(default="retention", alias="OPENCUT_COMPILATION_STRATEGY")
    compilation_transition: str = Field(default="cut", alias="OPENCUT_COMPILATION_TRANSITION")
    compilation_transition_s: float = Field(
        default=0.4, gt=0, le=5.0, alias="OPENCUT_COMPILATION_TRANSITION_S"
    )

    audio_normalize_enabled: bool = Field(default=True, alias="OPENCUT_AUDIO_NORMALIZE_ENABLED")
    audio_target_lufs: float = Field(
        default=-14.0, ge=-30, le=-5, alias="OPENCUT_AUDIO_TARGET_LUFS"
    )
    audio_true_peak: float = Field(default=-1.0, ge=-9, le=0, alias="OPENCUT_AUDIO_TRUE_PEAK")
    audio_lra: float = Field(default=11.0, ge=5, le=20, alias="OPENCUT_AUDIO_LRA")
    # Fase 5 — comentário humano/externo (commentary.wav); sem TTS por padrão
    commentary_enabled: bool = Field(default=True, alias="OPENCUT_COMMENTARY_ENABLED")

    rights_license: str = Field(default="", alias="OPENCUT_RIGHTS_LICENSE")
    rights_attribution: str = Field(default="", alias="OPENCUT_RIGHTS_ATTRIBUTION")
    rights_channel: str = Field(default="", alias="OPENCUT_RIGHTS_CHANNEL")
    rights_auto_credit: bool = Field(default=True, alias="OPENCUT_RIGHTS_AUTO_CREDIT")
    provenance_secret: str = Field(default="", alias="OPENCUT_PROVENANCE_SECRET")

    source_radar_enabled: bool = Field(default=True, alias="OPENCUT_SOURCE_RADAR_ENABLED")
    peak_frame_enabled: bool = Field(default=True, alias="OPENCUT_PEAK_FRAME_ENABLED")
    peak_frame_search_s: float = Field(
        default=3.0, gt=0, le=10, alias="OPENCUT_PEAK_FRAME_SEARCH_S"
    )
    peak_frame_sample_fps: float = Field(
        default=4.0, gt=0, le=15, alias="OPENCUT_PEAK_FRAME_SAMPLE_FPS"
    )

    compliance_enabled: bool = Field(default=True, alias="OPENCUT_COMPLIANCE_ENABLED")
    compliance_strict: bool = Field(default=True, alias="OPENCUT_COMPLIANCE_STRICT")
    compliance_min_duration_s: float = Field(
        default=3.0, gt=0, alias="OPENCUT_COMPLIANCE_MIN_DURATION_S"
    )
    compliance_min_short_side: int = Field(
        default=720, ge=240, alias="OPENCUT_COMPLIANCE_MIN_SHORT_SIDE"
    )
    compliance_lufs_tolerance: float = Field(
        default=1.0, ge=0, le=6, alias="OPENCUT_COMPLIANCE_LUFS_TOLERANCE"
    )
    compliance_end_card_s: float = Field(default=2.0, gt=0, alias="OPENCUT_COMPLIANCE_END_CARD_S")

    # LLM free-first. provider: auto|ollama|lmstudio|groq|openrouter|gemini|openai|none
    llm_provider: str = Field(default="auto", alias="OPENCUT_LLM_PROVIDER")
    llm_model: str = Field(default="", alias="OPENCUT_LLM_MODEL")
    llm_base_url: str = Field(default="", alias="OPENCUT_LLM_BASE_URL")
    llm_api_key: str = Field(default="", alias="OPENCUT_LLM_API_KEY")
    llm_timeout_s: float = Field(default=120.0, gt=0, alias="OPENCUT_LLM_TIMEOUT_S")
    llm_temperature: float = Field(default=0.4, ge=0, le=2, alias="OPENCUT_LLM_TEMPERATURE")
    llm_max_prompt_chars: int = Field(
        default=120_000, ge=1_000, alias="OPENCUT_LLM_MAX_PROMPT_CHARS"
    )

    ytdlp_format: str = Field(
        default="bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        alias="OPENCUT_YTDLP_FORMAT",
    )
    ytdlp_subtitles: bool = Field(default=True, alias="OPENCUT_YTDLP_SUBTITLES")
    ytdlp_sub_langs: str = Field(default="pt,pt-BR", alias="OPENCUT_YTDLP_SUB_LANGS")
    ytdlp_retries: int = Field(default=3, ge=1, alias="OPENCUT_YTDLP_RETRIES")
    ytdlp_socket_timeout: int = Field(default=20, ge=1, alias="OPENCUT_YTDLP_SOCKET_TIMEOUT")
    ytdlp_cookies: Path | None = Field(default=None, alias="OPENCUT_YTDLP_COOKIES")
    ytdlp_cookies_browser: str | None = Field(default=None, alias="OPENCUT_YTDLP_COOKIES_BROWSER")

    prescore_enabled: bool = Field(default=True, alias="OPENCUT_PRESCORE_ENABLED")
    prescore_multiplier: int = Field(default=3, ge=1, alias="OPENCUT_PRESCORE_MULTIPLIER")
    prescore_min_score: float = Field(
        default=35.0, ge=0, le=100, alias="OPENCUT_PRESCORE_MIN_SCORE"
    )
    prescore_version: str = Field(default="v2", alias="OPENCUT_PRESCORE_VERSION")


def get_settings() -> Settings:
    return Settings()
