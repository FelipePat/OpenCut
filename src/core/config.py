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

    whisper_model: str = Field(default="small", alias="OPENCUT_WHISPER_MODEL")
    whisper_device: str = Field(default="auto", alias="OPENCUT_WHISPER_DEVICE")
    whisper_compute_type: str = Field(default="int8", alias="OPENCUT_WHISPER_COMPUTE_TYPE")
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


def get_settings() -> Settings:
    return Settings()
