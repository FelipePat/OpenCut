from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from core.adapters.subtitles.ass_karaoke_builder import AssKaraokeBuilder
from core.config import get_settings
from core.domain.candidate import ClipCandidate
from core.domain.enums import CandidateStatus, InputType, OutputFormat
from core.domain.project import Project, ProjectSettings
from core.services.curate_service import CurateService
from core.services.ingest_service import IngestService
from core.services.render_service import RenderService
from core.services.review_service import ReviewService
from core.services.rights_service import RightsService
from core.services.transcribe_service import TranscribeService
from core.services.workspace_service import WorkspaceService
from core.utils.health import check_health
from core.utils.logging import setup_logging
from web.jobs import Job, get_job_manager, update_job
from web.schemas import (
    CandidateUpdate,
    ForceRequest,
    RenderRequest,
    RunRequest,
    SettingsUpdate,
    SubtitleOverridesUpdate,
)
from web.uploads import copy_upload_limited, validate_source_url, validate_upload_filename

router = APIRouter(prefix="/api", tags=["api"])
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def get_ws() -> WorkspaceService:
    settings = get_settings()
    setup_logging(settings.log_level)
    return WorkspaceService(settings.workspaces_dir)


def _call_transcribe(service: Any, current: Project, *, force: bool, on_progress: Any) -> Project:
    """Chama transcribe com on_progress só se suportado (compat com fakes/adapters)."""
    import inspect

    try:
        accepts = "on_progress" in inspect.signature(service.transcribe).parameters
    except (TypeError, ValueError):
        accepts = False
    if accepts:
        return service.transcribe(current, force=force, on_progress=on_progress)
    return service.transcribe(current, force=force)


def _parse_format(value: str | None, default: OutputFormat | None = None) -> OutputFormat:
    if not value:
        return default or OutputFormat.VERTICAL_9_16
    try:
        return OutputFormat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Formato inválido. Use 9:16 ou 16:9.") from exc


def _settings_from_form(
    fmt: str,
    *,
    language: str | None = None,
    jump_cut: bool | None = None,
    auto_crop: bool | None = None,
    max_candidates: int | None = None,
    min_clip_s: float | None = None,
    max_clip_s: float | None = None,
) -> ProjectSettings:
    cfg = get_settings()
    settings = ProjectSettings(
        default_format=_parse_format(fmt),
        gemini_model=cfg.gemini_model,
        whisper_model=cfg.whisper_model,
        whisper_device=cfg.whisper_device,
        whisper_compute_type=cfg.whisper_compute_type,
        language=language or cfg.language,
        max_candidates=max_candidates or cfg.max_candidates,
        min_clip_s=min_clip_s or cfg.min_clip_s,
        max_clip_s=max_clip_s or cfg.max_clip_s,
        jump_cut_enabled=(
            cfg.jump_cut_enabled if jump_cut is None else jump_cut and cfg.jump_cut_enabled
        ),
        jump_cut_silence_s=cfg.jump_cut_silence_s,
        jump_cut_padding_s=cfg.jump_cut_padding_s,
        auto_crop_enabled=(
            cfg.auto_crop_enabled if auto_crop is None else auto_crop and cfg.auto_crop_enabled
        ),
        crop_mode=cfg.crop_mode,
        crop_sample_fps=cfg.crop_sample_fps,
        crop_smooth_window=cfg.crop_smooth_window,
        subtitle_style=cfg.subtitle_style,
        subtitle_words_per_line=cfg.subtitle_words_per_line,
        compilation_enabled=cfg.compilation_enabled,
        compilation_strategy=cfg.compilation_strategy,
        compilation_transition=cfg.compilation_transition,
        compilation_transition_s=cfg.compilation_transition_s,
        audio_normalize_enabled=cfg.audio_normalize_enabled,
        audio_target_lufs=cfg.audio_target_lufs,
        audio_true_peak=cfg.audio_true_peak,
        audio_lra=cfg.audio_lra,
        rights_license=cfg.rights_license,
        rights_attribution=cfg.rights_attribution,
        rights_channel=cfg.rights_channel,
        rights_auto_credit=cfg.rights_auto_credit,
        source_radar_enabled=cfg.source_radar_enabled,
        peak_frame_enabled=cfg.peak_frame_enabled,
        peak_frame_search_s=cfg.peak_frame_search_s,
        peak_frame_sample_fps=cfg.peak_frame_sample_fps,
        compliance_enabled=cfg.compliance_enabled,
        compliance_strict=cfg.compliance_strict,
        compliance_min_duration_s=cfg.compliance_min_duration_s,
        compliance_min_short_side=cfg.compliance_min_short_side,
        compliance_lufs_tolerance=cfg.compliance_lufs_tolerance,
        compliance_end_card_s=cfg.compliance_end_card_s,
    )
    if settings.min_clip_s > settings.max_clip_s:
        raise HTTPException(status_code=400, detail="min_clip_s não pode ser maior que max_clip_s.")
    return settings


def _patch_settings(
    project: Project,
    *,
    default_format: str | None = None,
    jump_cut_enabled: bool | None = None,
    auto_crop_enabled: bool | None = None,
    min_clip_s: float | None = None,
    max_clip_s: float | None = None,
    max_candidates: int | None = None,
    audio_normalize_enabled: bool | None = None,
    audio_target_lufs: float | None = None,
    audio_true_peak: float | None = None,
    audio_lra: float | None = None,
    rights_license: str | None = None,
    rights_attribution: str | None = None,
    rights_auto_credit: bool | None = None,
    zoom_enabled: bool | None = None,
    zoom_strength: float | None = None,
    zoom_max_pulses: int | None = None,
) -> None:
    if default_format:
        project.settings.default_format = _parse_format(default_format)
    if jump_cut_enabled is not None:
        project.settings.jump_cut_enabled = jump_cut_enabled
    if auto_crop_enabled is not None:
        project.settings.auto_crop_enabled = auto_crop_enabled
    if min_clip_s is not None:
        project.settings.min_clip_s = min_clip_s
    if max_clip_s is not None:
        project.settings.max_clip_s = max_clip_s
    if max_candidates is not None:
        project.settings.max_candidates = max_candidates
    if audio_normalize_enabled is not None:
        project.settings.audio_normalize_enabled = audio_normalize_enabled
    if audio_target_lufs is not None:
        project.settings.audio_target_lufs = audio_target_lufs
    if audio_true_peak is not None:
        project.settings.audio_true_peak = audio_true_peak
    if audio_lra is not None:
        project.settings.audio_lra = audio_lra
    if rights_license is not None:
        project.settings.rights_license = rights_license
    if rights_attribution is not None:
        project.settings.rights_attribution = rights_attribution
    if rights_auto_credit is not None:
        project.settings.rights_auto_credit = rights_auto_credit
    if zoom_enabled is not None:
        project.settings.zoom_enabled = zoom_enabled
    if zoom_strength is not None:
        project.settings.zoom_strength = zoom_strength
    if zoom_max_pulses is not None:
        project.settings.zoom_max_pulses = zoom_max_pulses


def _load_or_404(ws: WorkspaceService, project_id: str) -> Project:
    try:
        return ws.load_project(str(ws.resolve_workspace_project_path(project_id)))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.") from exc


def _relative_to_workspace(project: Project, value: str | None) -> str | None:
    if not value:
        return None
    try:
        return Path(value).resolve().relative_to(Path(project.workspace_dir).resolve()).as_posix()
    except (OSError, ValueError):
        return None


def _file_url(project_id: str, relative_path: str) -> str:
    return f"/api/projects/{project_id}/files/{quote(relative_path, safe='/')}"


def _enum_value(value: Any) -> str:
    return str(getattr(value, "value", value))


def _thumbnail_url(project: Project) -> str | None:
    for render in project.renders:
        relative = _relative_to_workspace(project, render.thumbnail_path)
        if relative and (Path(project.workspace_dir) / relative).is_file():
            return _file_url(project.project_id, relative)
    return None


def _source_video_url(project: Project) -> str | None:
    candidates: list[str | None] = [project.source.local_video_path]
    source_dir = Path(project.workspace_dir) / "source"
    if source_dir.is_dir():
        for pattern in ("source.*", "upload.*"):
            candidates.extend(str(path) for path in sorted(source_dir.glob(pattern)))
    for value in candidates:
        relative = _relative_to_workspace(project, value)
        if relative and (Path(project.workspace_dir) / relative).is_file():
            return _file_url(project.project_id, relative)
    return None


def _render_artifacts(project: Project) -> list[dict[str, str]]:
    labels = {
        "video_path": "MP4",
        "srt_path": "SRT",
        "ass_path": "ASS",
        "metadata_json_path": "metadata.json",
        "metadata_txt_path": "metadata.txt",
        "thumbnail_path": "Thumbnail",
    }
    artifacts: list[dict[str, str]] = []
    for render in project.renders:
        for key, label in labels.items():
            value = getattr(render, key, None)
            relative = _relative_to_workspace(project, value)
            if not relative:
                continue
            artifacts.append(
                {
                    "candidate_id": render.candidate_id,
                    "format": _enum_value(render.format),
                    "label": label,
                    "path": relative,
                    "url": _file_url(project.project_id, relative),
                }
            )
    return artifacts


def _project_title(project: Project) -> str:
    if project.source.title:
        return project.source.title
    if project.source.input_type == InputType.LOCAL_FILE.value:
        return Path(project.source.origin).name
    return project.source.origin


def _project_summary(project: Project) -> dict[str, Any]:
    approved = sum(
        1 for candidate in project.candidates if candidate.status == CandidateStatus.APPROVED
    )
    return {
        "project_id": project.project_id,
        "title": _project_title(project),
        "status": project.status,
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
        "duration_s": project.source.duration_s,
        "candidate_count": len(project.candidates),
        "approved_candidate_count": approved,
        "render_count": len(project.renders),
        "thumbnail_url": _thumbnail_url(project),
        "source": project.source.model_dump(mode="json"),
        "settings": {
            "default_format": project.settings.default_format,
            "language": project.settings.language,
            "auto_crop_enabled": project.settings.auto_crop_enabled,
            "jump_cut_enabled": project.settings.jump_cut_enabled,
        },
    }


def _project_detail(project: Project, jobs: list[Job] | None = None) -> dict[str, Any]:
    data = project.model_dump(mode="json")
    data.pop("transcript", None)
    selected_jobs = (
        jobs if jobs is not None else get_job_manager().list_by_project(project.project_id)
    )
    data["title"] = _project_title(project)
    data["thumbnail_url"] = _thumbnail_url(project)
    data["source_video_url"] = _source_video_url(project)
    data["transcript_available"] = project.transcript is not None
    data["transcript_word_count"] = len(project.transcript.words) if project.transcript else 0
    data["jobs"] = [job.to_dict() for job in selected_jobs]
    data["render_artifacts"] = _render_artifacts(project)
    return data


def _candidate_or_404(project: Project, candidate_id: str) -> ClipCandidate:
    for candidate in project.candidates:
        if candidate.id == candidate_id:
            return candidate
    raise HTTPException(status_code=404, detail="Candidato não encontrado.")


def _subtitle_preview(project: Project, candidate: ClipCandidate) -> dict[str, Any]:
    if project.transcript is None:
        raise HTTPException(status_code=400, detail="Projeto não possui transcrição.")
    cues = AssKaraokeBuilder().preview_cues(
        project.transcript,
        candidate.start,
        candidate.end,
        project.settings.subtitle_words_per_line,
    )
    overrides = {
        round(override.source_start, 2): override.text for override in candidate.subtitle_overrides
    }
    for cue in cues:
        saved = overrides.get(round(float(cue["source_start"]), 2))
        cue["override"] = saved
        cue["edited_text"] = saved or cue["text"]
    return {
        "candidate_id": candidate.id,
        "words_per_line": project.settings.subtitle_words_per_line,
        "cues": cues,
    }


@router.get("/health")
def health() -> Any:
    payload = check_health(get_settings(), FRONTEND_DIST)
    return JSONResponse(status_code=200 if payload["ok"] else 503, content=payload)


@router.get("/config")
def config() -> dict[str, Any]:
    cfg = get_settings()
    return {
        "workspaces_dir": str(cfg.workspaces_dir.resolve()),
        "templates_dir": str(cfg.templates_dir.resolve()),
        "default_format": cfg.default_format,
        "language": cfg.language,
        "llm_provider": cfg.llm_provider,
        "data_dir": str(cfg.data_dir) if cfg.data_dir else None,
        "max_concurrent_jobs": cfg.max_concurrent_jobs,
        "prescore_enabled": cfg.prescore_enabled,
        "audio_normalize_enabled": cfg.audio_normalize_enabled,
        "compliance_enabled": cfg.compliance_enabled,
    }


@router.get("/projects")
def list_projects() -> dict[str, list[dict[str, Any]]]:
    projects = sorted(
        get_ws().list_projects(),
        key=lambda project: project.updated_at,
        reverse=True,
    )
    return {"projects": [_project_summary(project) for project in projects]}


@router.post("/projects", status_code=202)
def create_project(
    url: str | None = Form(None),
    file: UploadFile | None = File(None),
    title_hint: str | None = Form(None),
    format: str = Form("9:16"),
    language: str | None = Form(None),
    auto_crop: bool | None = Form(None),
    jump_cut: bool | None = Form(None),
    max_candidates: int | None = Form(None, ge=1),
    min_clip_s: float | None = Form(None, gt=0),
    max_clip_s: float | None = Form(None, gt=0),
) -> dict[str, Any]:
    ws = get_ws()
    clean_url = (url or "").strip() or None
    clean_title = (title_hint or "").strip() or None
    has_file = file is not None and bool((file.filename or "").strip())
    if bool(clean_url) == has_file:
        raise HTTPException(
            status_code=400, detail="Informe exatamente uma entrada: URL ou arquivo."
        )

    settings = _settings_from_form(
        format,
        language=language,
        jump_cut=jump_cut,
        auto_crop=auto_crop,
        max_candidates=max_candidates,
        min_clip_s=min_clip_s,
        max_clip_s=max_clip_s,
    )

    if clean_url:
        clean_url = validate_source_url(clean_url)
        project = ws.create_project(
            origin=clean_url,
            input_type=InputType.YOUTUBE_URL,
            settings=settings,
            title_hint=clean_title,
        )
        if clean_title:
            project.source.title = clean_title
            ws.save_project(project)
    else:
        assert file is not None
        filename, suffix = validate_upload_filename(file.filename)
        project = ws.create_project(
            origin=filename,
            input_type=InputType.LOCAL_FILE,
            settings=settings,
            title_hint=clean_title or Path(filename).stem,
        )
        target = Path(project.workspace_dir) / "source" / f"upload{suffix}"
        try:
            copy_upload_limited(file, target, get_settings().max_upload_mb * 1024 * 1024)
        except Exception:
            shutil.rmtree(project.workspace_dir, ignore_errors=True)
            raise
        project.source.origin = str(target)
        project.source.local_video_path = str(target)
        if clean_title:
            project.source.title = clean_title
        ws.save_project(project)

    project_id = project.project_id

    def _ingest_job(job: Job) -> Any:
        update_job(job, "1/5 Ingestão", 10, "Preparando mídia...")
        current = IngestService(ws).ingest(ws.load_project(project_id))
        update_job(job, "1/5 Ingestão", 100, "Ingestão concluída.")
        return current

    job = get_job_manager().submit(project_id, "ingest", _ingest_job, stage="1/5 Ingestão")
    return {
        "project": _project_detail(project, [job]),
        "job_id": job.id,
        "status": job.status,
    }


@router.get("/projects/{project_id}")
def project_detail(project_id: str) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    return _project_detail(project)


@router.patch("/projects/{project_id}/settings")
def update_settings(project_id: str, body: SettingsUpdate) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    _patch_settings(
        project,
        default_format=body.default_format,
        jump_cut_enabled=body.jump_cut_enabled,
        auto_crop_enabled=body.auto_crop_enabled,
        min_clip_s=body.min_clip_s,
        max_clip_s=body.max_clip_s,
        max_candidates=body.max_candidates,
        audio_normalize_enabled=body.audio_normalize_enabled,
        audio_target_lufs=body.audio_target_lufs,
        audio_true_peak=body.audio_true_peak,
        audio_lra=body.audio_lra,
        rights_license=body.rights_license,
        rights_attribution=body.rights_attribution,
        rights_auto_credit=body.rights_auto_credit,
        zoom_enabled=body.zoom_enabled,
        zoom_strength=body.zoom_strength,
        zoom_max_pulses=body.zoom_max_pulses,
    )
    ws.save_project(project)
    return {"ok": True, "project": _project_detail(project)}


@router.delete("/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    manager = get_job_manager()
    active = [
        job
        for job in manager.list_by_project(project.project_id)
        if job.status in {"queued", "running"}
    ]
    if active:
        raise HTTPException(
            status_code=409,
            detail="Não é possível excluir um projeto com job em andamento.",
        )
    try:
        ws.delete_project(project.project_id)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "project_id": project.project_id}


@router.post("/projects/{project_id}/run")
def run_pipeline(project_id: str, body: RunRequest) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    fmt = _parse_format(body.format, project.settings.default_format)
    _patch_settings(
        project,
        default_format=body.format,
        jump_cut_enabled=False if body.no_jump_cut else None,
        auto_crop_enabled=False if body.no_auto_crop else None,
        audio_normalize_enabled=True if body.loudnorm else None,
    )
    ws.save_project(project)

    def _run_job(job: Job) -> Any:
        current = ws.load_project(project_id)
        update_job(job, "1/5 Ingestão", 10, "Ingestão...")
        current = IngestService(ws).ingest(current, force=body.force)
        update_job(job, "2/5 Transcrição", 35, "Transcrevendo áudio...")
        current = _call_transcribe(
            TranscribeService(ws),
            current,
            force=body.force,
            on_progress=lambda pct: update_job(
                job,
                "2/5 Transcrição",
                35.0 + max(0.0, min(100.0, pct)) * 0.25,
                f"Transcrevendo áudio... {pct:.0f}%",
            ),
        )
        update_job(job, "3/5 Análise Gemini", 60, "Selecionando cortes...")
        current = CurateService(ws).analyze(current, force=body.force)
        if body.approve_all and current.candidates:
            review = ReviewService(ws)
            review.bulk_approve(current, [candidate.id for candidate in current.candidates])
            current = review.mark_reviewed(current)
        if body.approve_all and not body.skip_render:
            update_job(job, "5/5 Render", 85, "Renderizando clipes...")
            current = RenderService(ws).render(current, output_format=fmt, force=body.force)
        else:
            update_job(job, "4/5 Revisão", 80, "Candidatos prontos para revisão.")
        return current

    job = get_job_manager().submit(project_id, "run", _run_job, stage="1/5 Ingestão")
    return {"job_id": job.id, "status": job.status}


@router.post("/projects/{project_id}/transcribe")
def transcribe_project(project_id: str, body: ForceRequest) -> dict[str, Any]:
    ws = get_ws()
    _load_or_404(ws, project_id)

    def _job(job: Job) -> Any:
        update_job(job, "Transcrição", 20, "Transcrevendo áudio...")
        current = _call_transcribe(
            TranscribeService(ws),
            ws.load_project(project_id),
            force=body.force,
            on_progress=lambda pct: update_job(
                job,
                "Transcrição",
                20.0 + max(0.0, min(100.0, pct)) * 0.79,
                f"Transcrevendo áudio... {pct:.0f}%",
            ),
        )
        update_job(job, "Transcrição", 100, "Transcrição concluída.")
        return current

    job = get_job_manager().submit(project_id, "transcribe", _job, stage="Transcrição", progress=10)
    return {"job_id": job.id, "status": job.status}


@router.post("/projects/{project_id}/analyze")
def analyze_project(project_id: str, body: ForceRequest) -> dict[str, Any]:
    ws = get_ws()
    _load_or_404(ws, project_id)

    def _job(job: Job) -> Any:
        update_job(job, "Curadoria Gemini", 20, "Analisando transcrição...")
        current = CurateService(ws).analyze(ws.load_project(project_id), force=body.force)
        update_job(job, "Curadoria Gemini", 100, "Análise concluída.")
        return current

    job = get_job_manager().submit(
        project_id, "analyze", _job, stage="Curadoria Gemini", progress=10
    )
    return {"job_id": job.id, "status": job.status}


@router.get("/projects/{project_id}/rights")
def rights_report(project_id: str, force: bool = False) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    report = RightsService(ws).analyze(project, force=force)
    ws.save_project(project)
    artifact = project.artifacts.rights_report_json
    relative = _relative_to_workspace(project, artifact)
    return {
        "summary": RightsService.summary(report),
        "report": report.model_dump(mode="json"),
        "artifact": artifact,
        "artifact_url": _file_url(project.project_id, relative) if relative else None,
    }


@router.post("/projects/{project_id}/candidates/{candidate_id}/approve")
def approve_candidate(project_id: str, candidate_id: str) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    try:
        candidate = ReviewService(ws).approve(project, candidate_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "candidate_id": candidate.id, "status": candidate.status.value}


@router.post("/projects/{project_id}/candidates/{candidate_id}/reject")
def reject_candidate(project_id: str, candidate_id: str) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    try:
        candidate = ReviewService(ws).reject(project, candidate_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "candidate_id": candidate.id, "status": candidate.status.value}


@router.post("/projects/{project_id}/candidates/{candidate_id}/update")
def update_candidate(project_id: str, candidate_id: str, body: CandidateUpdate) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    values = body.model_dump(exclude_unset=True)
    if "subtitle_overrides" in values:
        values["subtitle_overrides"] = body.subtitle_overrides
    try:
        candidate = ReviewService(ws).update_candidate(project, candidate_id, **values)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "ok": True,
        "candidate_id": candidate.id,
        "start": candidate.start,
        "end": candidate.end,
    }


@router.get("/projects/{project_id}/candidates/{candidate_id}/subtitles")
def candidate_subtitles(project_id: str, candidate_id: str) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    return _subtitle_preview(project, _candidate_or_404(project, candidate_id))


@router.post("/projects/{project_id}/candidates/{candidate_id}/subtitles")
def update_candidate_subtitles(
    project_id: str, candidate_id: str, body: SubtitleOverridesUpdate
) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    candidate = _candidate_or_404(project, candidate_id)
    ReviewService(ws).update_candidate(project, candidate.id, subtitle_overrides=body.overrides)
    return _subtitle_preview(project, candidate)


@router.post("/projects/{project_id}/render")
def render_project(project_id: str, body: RenderRequest) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    fmt = _parse_format(body.format, project.settings.default_format)
    _patch_settings(
        project,
        default_format=body.format,
        jump_cut_enabled=False if body.no_jump_cut else None,
        auto_crop_enabled=False if body.no_auto_crop else None,
        audio_normalize_enabled=True if body.loudnorm else None,
    )
    ws.save_project(project)
    selected = list(body.candidate_ids or [])
    if body.transition is not None:
        normalized = body.transition.strip().lower()
        if normalized not in {"cut", "fade"}:
            raise HTTPException(status_code=400, detail="Transição inválida. Use cut ou fade.")
        project.settings.compilation_transition = normalized
    if body.transition_s is not None:
        project.settings.compilation_transition_s = body.transition_s
    project.compilation_order = list(body.order or selected)
    ws.save_project(project)

    def _render_job(job: Job) -> Any:
        current = ws.load_project(project_id)
        if selected:
            ReviewService(ws).bulk_approve(current, selected)
            ws.save_project(current)
            total = len(selected)
            for index, candidate_id in enumerate(selected, start=1):
                update_job(
                    job,
                    f"Render {index}/{total}",
                    20 + int(70 * index / total),
                    f"Renderizando {candidate_id}...",
                )
                current = RenderService(ws).render(
                    current,
                    candidate_id=candidate_id,
                    output_format=fmt,
                    force=body.force,
                    compile=False,
                )
            if body.compile:
                update_job(job, "Compilando longo", 95, "Montando compilação...")
                current = RenderService(ws).render(
                    current,
                    candidate_ids=selected,
                    output_format=fmt,
                    force=body.force,
                    compile=True,
                    order=list(body.order or selected),
                    transition=body.transition,
                    transition_s=body.transition_s,
                )
        else:
            update_job(job, "Renderizando", 50, "Renderizando candidatos aprovados...")
            current = RenderService(ws).render(
                current,
                output_format=fmt,
                force=body.force,
                compile=body.compile,
                order=body.order,
                transition=body.transition,
                transition_s=body.transition_s,
            )
        return current

    job = get_job_manager().submit(
        project_id, "render", _render_job, stage="Renderizando", progress=10
    )
    return {"job_id": job.id, "status": job.status}


@router.get("/projects/{project_id}/files/{file_path:path}")
def download_file(project_id: str, file_path: str) -> Any:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    base = Path(project.workspace_dir).resolve()
    target = (base / file_path).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    return FileResponse(target, filename=target.name, content_disposition_type="inline")


@router.get("/jobs")
def list_jobs(project_id: str | None = None) -> dict[str, list[dict[str, Any]]]:
    manager = get_job_manager()
    jobs = manager.list_all() if project_id is None else manager.list_by_project(project_id)
    return {"jobs": [job.to_dict() for job in jobs]}


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    job = get_job_manager().get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job não encontrado.")
    return job.to_dict()


def _logs_root() -> Path:
    root = get_settings().workspaces_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_log_path(project_id: str, name: str) -> Path:
    root = _logs_root()
    # project_ref restrito; sem path traversal; só *.log em workspaces/<id>/logs
    pid = Path(project_id).name
    safe_name = Path(name).name
    if safe_name != name or not safe_name.endswith(".log"):
        raise HTTPException(status_code=400, detail="Nome de log inválido.")
    target = (root / pid / "logs" / safe_name).resolve()
    logs_dir = (root / pid / "logs").resolve()
    if not target.is_relative_to(logs_dir) or not logs_dir.is_relative_to(root):
        raise HTTPException(status_code=400, detail="Caminho inválido.")
    return target


@router.get("/logs")
def list_logs() -> dict[str, Any]:
    """Lista logs persistentes de jobs (workspaces/<id>/logs/*.log). Sem scan de mídia."""
    root = _logs_root()
    items: list[dict[str, Any]] = []
    for proj_dir in root.iterdir():
        if not proj_dir.is_dir():
            continue
        logs_dir = proj_dir / "logs"
        if not logs_dir.is_dir():
            continue
        for f in logs_dir.glob("*.log"):
            try:
                st = f.stat()
                size = st.st_size
                mtime = st.st_mtime
            except OSError:
                size = 0
                mtime = 0.0
            items.append(
                {
                    "project_id": proj_dir.name,
                    "name": f.name,
                    "size": size,
                    "mtime": mtime,
                    "url": f"/api/logs/{proj_dir.name}/{f.name}",
                }
            )
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return {"logs": items}


@router.get("/logs/{project_id}/{name}")
def read_log(project_id: str, name: str) -> dict[str, Any]:
    target = _safe_log_path(project_id, name)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Log não encontrado.")
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    # limita tamanho retornado (mantém tail)
    max_chars = 200_000
    truncated = len(text) > max_chars
    if truncated:
        text = text[-max_chars:]
    return {"project_id": Path(project_id).name, "name": name, "truncated": truncated, "text": text}


@router.get("/projects/{project_id}/logs")
def list_project_logs(project_id: str) -> dict[str, Any]:
    _load_or_404(get_ws(), project_id)
    root = _logs_root()
    pid = Path(project_id).name
    logs_dir = root / pid / "logs"
    items: list[dict[str, Any]] = []
    if logs_dir.is_dir():
        for f in logs_dir.glob("*.log"):
            items.append({"name": f.name, "url": f"/api/logs/{pid}/{f.name}"})
    items.sort(key=lambda x: x["name"], reverse=True)
    return {"project_id": pid, "logs": items}


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, Any]:
    """Cancelamento limpo: mata subprocessos (FFmpeg) associados e sinaliza o job."""
    ok = get_job_manager().cancel(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Job não encontrado.")
    return {"job_id": job_id, "status": "cancelled", "ok": True}


@router.post("/shutdown")
def shutdown_server(request: Request) -> dict[str, Any]:
    """Encerra limpo: jobs + kill process tree + lifespan shutdown. Sem órfãos."""
    import os
    import threading

    def _bye() -> None:
        try:
            get_job_manager().shutdown()
        finally:
            from core.utils import process_registry

            process_registry.kill_all()
            os._exit(0)  # noqa: S105 - encerramento intencional após responder

    threading.Timer(0.3, _bye).start()
    return {"ok": True, "message": "Encerrando OpenCut..."}


@router.get("/projects/{project_id}/events")
async def project_events(project_id: str, request: Request) -> StreamingResponse:
    _load_or_404(get_ws(), project_id)
    manager = get_job_manager()

    async def stream() -> Any:
        last_payload = ""
        while True:
            if await request.is_disconnected():
                break
            jobs = [job.to_dict() for job in manager.list_by_project(project_id)]
            payload = json.dumps(jobs, ensure_ascii=False)
            if payload != last_payload:
                yield f"data: {payload}\n\n"
                last_payload = payload
            await asyncio.sleep(1.0)

    return StreamingResponse(stream(), media_type="text/event-stream")
