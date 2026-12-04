import json
import logging
from pathlib import Path

from core.domain.enums import ProjectStatus
from core.domain.project import Project
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp
from core.utils.data_dirs import models_dir
from core.utils.paths import ensure_dir
from core.utils.timecode import format_srt

logger = logging.getLogger(__name__)


def _vad_enabled() -> bool:
    """`OPENCUT_WHISPER_VAD` (default true). `vad_filter` Silero VAD."""
    try:
        from core.config import get_settings

        return bool(getattr(get_settings(), "whisper_vad", True))
    except Exception:
        return True


def _is_vad_missing_error(exc: Exception) -> bool:
    """ONNX VAD `silero_vad_v6.onnx` ausente (PyInstaller `_MEI`) ou `NO_SUCHFILE`."""
    msg = str(exc).lower()
    needles = (
        "silero_vad",
        "no_suchfile",
        "nosuchfile",
        "no such file",
        "doesn't exist",
        "does not exist",
        "load model from",
    )
    return any(n in msg for n in needles) and (
        "vad" in msg
        or "onnx" in msg
        or "silero" in msg
        or "no_suchfile" in msg
        or "nosuchfile" in msg
        or "no such file" in msg
        or "doesn't exist" in msg
        or "does not exist" in msg
    )


class FasterWhisperTranscriber:
    def transcribe(self, project: Project, on_progress=None) -> Project:
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except Exception as exc:  # pragma: no cover - dependency missing
            raise RuntimeError(
                "faster-whisper não está instalado. Execute `uv sync` para instalar dependências."
            ) from exc

        if not project.source.local_video_path:
            raise RuntimeError("Projeto não possui mídia local ingerida. Execute ingest primeiro.")

        media_path = Path(project.source.local_video_path)
        if not media_path.exists():
            raise FileNotFoundError(f"Arquivo de mídia não encontrado: {media_path}")

        ws = Path(project.workspace_dir)
        transcripts_dir = ensure_dir(ws / "transcripts")

        settings = project.settings
        model_name = settings.whisper_model
        device = settings.whisper_device or "auto"
        compute_type = settings.whisper_compute_type or "int8"
        language = None if settings.language in (None, "", "auto") else settings.language

        model = self._load_model(WhisperModel, model_name, device, compute_type)

        vad_enabled = _vad_enabled()
        transcript_segments: list[TranscriptSegment] = []
        all_words: list[WordTimestamp] = []

        def _collect(segments_iter, info) -> None:
            for seg in segments_iter:
                seg_words: list[WordTimestamp] = []
                for w in getattr(seg, "words", None) or []:
                    word = WordTimestamp(
                        start=max(0.0, float(w.start)) if w.start is not None else 0.0,
                        end=max(0.0, float(w.end)) if w.end is not None else 0.0,
                        text=str(w.word or "").strip(),
                        confidence=float(w.probability)
                        if getattr(w, "probability", None) is not None
                        else None,
                    )
                    if word.text:
                        seg_words.append(word)
                        all_words.append(word)

                segment = TranscriptSegment(
                    start=max(0.0, float(seg.start)) if seg.start is not None else 0.0,
                    end=max(0.0, float(seg.end)) if seg.end is not None else 0.0,
                    text=str(seg.text or "").strip(),
                    words=seg_words,
                )
                if segment.text or segment.words:
                    transcript_segments.append(segment)

                if on_progress is not None:
                    try:
                        total = float(getattr(info, "duration", 0.0) or 0.0)
                        end = max(0.0, float(seg.end) if seg.end is not None else 0.0)
                        pct = min(99.0, (end / total * 100.0) if total > 0 else 0.0)
                        on_progress(pct)
                    except Exception:
                        pass

        def _transcribe(*, vad_filter: bool):
            return model.transcribe(
                str(media_path),
                language=language,
                word_timestamps=True,
                vad_filter=vad_filter,
            )

        try:
            segments_iter, info = _transcribe(vad_filter=vad_enabled)
            _collect(segments_iter, info)
        except Exception as exc:
            if vad_enabled and _is_vad_missing_error(exc):
                logger.warning(
                    "VAD silero_vad_v6.onnx indisponível (%s); re-transcrevendo sem VAD.",
                    exc,
                )
                transcript_segments.clear()
                all_words.clear()
                segments_iter, info = _transcribe(vad_filter=False)
                _collect(segments_iter, info)
            else:
                raise

        words_json_path = transcripts_dir / "transcript.words.json"
        segments_json_path = transcripts_dir / "transcript.segments.json"
        srt_path = transcripts_dir / "transcript.srt"

        words_payload = [w.model_dump(mode="json") for w in all_words]
        segments_payload = [s.model_dump(mode="json") for s in transcript_segments]

        words_json_path.write_text(
            json.dumps(words_payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        segments_json_path.write_text(
            json.dumps(segments_payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        srt_entries = [(s.start, s.end, s.text) for s in transcript_segments if s.text]
        srt_path.write_text(format_srt(srt_entries), encoding="utf-8")

        detected_language = getattr(info, "language", None)
        duration = float(getattr(info, "duration", 0.0) or 0.0) or project.source.duration_s

        transcript = Transcript(
            language=detected_language,
            model=model_name,
            duration_s=duration,
            segments=transcript_segments,
            words=all_words,
            srt_path=str(srt_path),
            words_json_path=str(words_json_path),
            segments_json_path=str(segments_json_path),
        )

        project.transcript = transcript
        project.artifacts.transcript_words_json = str(words_json_path)
        project.artifacts.transcript_segments_json = str(segments_json_path)
        project.artifacts.transcript_srt = str(srt_path)
        project.status = ProjectStatus.TRANSCRIBED
        project.touch()
        return project

    @staticmethod
    def _load_model(WhisperModel, model_name: str, device: str, compute_type: str):
        attempts = []
        dev = device or "auto"
        if dev == "auto":
            attempts = [
                ("cuda", compute_type),
                ("cpu", "int8" if compute_type != "int8" else compute_type),
            ]
        else:
            attempts = [(dev, compute_type)]
            if dev != "cpu":
                attempts.append(("cpu", "int8"))

        last_exc: Exception | None = None
        download_root = models_dir()
        try:
            download_root.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        logger.info(
            "Carregando faster-whisper '%s' (download sob demanda; cache=%s). "
            "1ª execução pode baixar o modelo.",
            model_name,
            download_root,
        )
        for dev_try, ct_try in attempts:
            try:
                return WhisperModel(
                    model_name,
                    device=dev_try,
                    compute_type=ct_try,
                    download_root=str(download_root),
                )
            except Exception as exc:  # pragma: no cover - depends on env
                last_exc = exc
        raise RuntimeError(f"Falha ao carregar modelo faster-whisper '{model_name}': {last_exc}")
