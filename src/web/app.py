from __future__ import annotations

import asyncio
import json
import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from core.config import get_settings
from core.domain.enums import InputType, OutputFormat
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
from web.api import router as api_router
from web.jobs import Job, get_job_manager, update_job
from web.schemas import CandidateUpdate, ForceRequest, RenderRequest, RunRequest, SettingsUpdate
from web.uploads import copy_upload_limited, validate_source_url, validate_upload_filename

WEB_DIR = Path(__file__).resolve().parent

FRONTEND_DIST = Path(
    os.environ.get("OPENCUT_FRONTEND_DIST")
    or (Path(__file__).resolve().parents[2] / "frontend" / "dist")
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Diretórios seguros de dados/temp/modelos (não no repo; não sobrescritos por Git).
    from core.utils import process_registry
    from core.utils.data_dirs import ensure_data_dirs

    try:
        ensure_data_dirs(get_settings())
    except Exception:  # pragma: no cover - não quebrar startup
        pass
    try:
        yield
    finally:
        # encerramento limpo: jobs + kill process tree -> sem órfãos FFmpeg/Uvicorn
        get_job_manager().shutdown()
        process_registry.kill_all()


app = FastAPI(
    title="OpenCut Web",
    description="Interface web local do OpenCut",
    lifespan=lifespan,
)
app.include_router(api_router)
app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))


def _spa_response(path: str) -> Any:
    dist = FRONTEND_DIST.resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise HTTPException(
            status_code=503,
            detail="Frontend não compilado. Execute `npm run build` em frontend/.",
        )
    if path:
        target = (dist / path).resolve()
        if target.is_file() and target.is_relative_to(dist):
            return FileResponse(target)
    return FileResponse(index)


def get_ws() -> WorkspaceService:
    settings = get_settings()
    setup_logging(settings.log_level)
    return WorkspaceService(settings.workspaces_dir)


def _parse_format(value: str | None, default: OutputFormat | None = None) -> OutputFormat:
    if not value:
        return default or OutputFormat.VERTICAL_9_16
    try:
        return OutputFormat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Formato inválido. Use 9:16 ou 16:9.") from exc


def _settings_from_form(fmt: str, no_jump_cut: bool, no_auto_crop: bool) -> ProjectSettings:
    cfg = get_settings()
    return ProjectSettings(
        default_format=_parse_format(fmt),
        gemini_model=cfg.gemini_model,
        whisper_model=cfg.whisper_model,
        whisper_device=cfg.whisper_device,
        whisper_compute_type=cfg.whisper_compute_type,
        language=cfg.language,
        max_candidates=cfg.max_candidates,
        min_clip_s=cfg.min_clip_s,
        max_clip_s=cfg.max_clip_s,
        jump_cut_enabled=not no_jump_cut and cfg.jump_cut_enabled,
        jump_cut_silence_s=cfg.jump_cut_silence_s,
        jump_cut_padding_s=cfg.jump_cut_padding_s,
        auto_crop_enabled=not no_auto_crop and cfg.auto_crop_enabled,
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


def _load_or_404(ws: WorkspaceService, project_id: str) -> Project:
    try:
        return ws.load_project(str(ws.resolve_workspace_project_path(project_id)))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.") from exc


def _render_artifacts(project_data: dict[str, Any]) -> list[dict[str, str]]:
    workspace = Path(project_data["workspace_dir"]).resolve()
    labels = {
        "video_path": "MP4",
        "srt_path": "SRT",
        "ass_path": "ASS",
        "metadata_json_path": "metadata.json",
        "metadata_txt_path": "metadata.txt",
        "thumbnail_path": "Thumbnail",
    }
    artifacts: list[dict[str, str]] = []
    for render in project_data.get("renders", []):
        for key, label in labels.items():
            value = render.get(key)
            if not value:
                continue
            try:
                relative = Path(value).resolve().relative_to(workspace).as_posix()
            except ValueError:
                continue
            artifacts.append(
                {
                    "candidate_id": str(render.get("candidate_id", "")),
                    "format": str(render.get("format", "")),
                    "label": label,
                    "path": relative,
                }
            )
    return artifacts


def _project_view(project: Project, jobs: list[Job] | None = None) -> dict[str, Any]:
    data = project.model_dump(mode="json")
    selected_jobs = (
        jobs if jobs is not None else get_job_manager().list_by_project(project.project_id)
    )
    data["jobs"] = [job.to_dict() for job in selected_jobs]
    data["render_artifacts"] = _render_artifacts(data)
    return data


@app.get("/health")
def health() -> Any:
    payload = check_health(get_settings(), FRONTEND_DIST)
    return JSONResponse(status_code=200 if payload["ok"] else 503, content=payload)


@app.get("/")
def index(request: Request) -> Any:
    ws = get_ws()
    projects = [_project_view(project) for project in ws.list_projects()]
    return templates.TemplateResponse(
        request=request, name="projects.html", context={"request": request, "projects": projects}
    )


@app.post("/projects")
def create_project(
    url: str | None = Form(None),
    file: UploadFile | None = File(None),
    format: str = Form("9:16"),
    no_jump_cut: bool = Form(False),
    no_auto_crop: bool = Form(False),
) -> Any:
    ws = get_ws()
    clean_url = (url or "").strip() or None
    has_file = file is not None and bool((file.filename or "").strip())
    if bool(clean_url) == has_file:
        raise HTTPException(
            status_code=400, detail="Informe exatamente uma entrada: URL ou arquivo."
        )

    settings = _settings_from_form(format, no_jump_cut, no_auto_crop)

    if clean_url:
        clean_url = validate_source_url(clean_url)
        project = ws.create_project(
            origin=clean_url,
            input_type=InputType.YOUTUBE_URL,
            settings=settings,
        )
    else:
        assert file is not None
        filename, suffix = validate_upload_filename(file.filename)
        project = ws.create_project(
            origin=filename,
            input_type=InputType.LOCAL_FILE,
            settings=settings,
            title_hint=Path(filename).stem,
        )
        target = Path(project.workspace_dir) / "source" / f"upload{suffix}"
        try:
            copy_upload_limited(file, target, get_settings().max_upload_mb * 1024 * 1024)
        except Exception:
            shutil.rmtree(project.workspace_dir, ignore_errors=True)
            raise
        project.source.origin = str(target)
        project.source.local_video_path = str(target)
        ws.save_project(project)

    project_id = project.project_id

    def _ingest_job(job: Job) -> Any:
        update_job(job, "1/5 Ingestão", 10, "Preparando mídia...")
        current = IngestService(ws).ingest(ws.load_project(project_id))
        update_job(job, "1/5 Ingestão", 100, "Ingestão concluída.")
        return current

    job = get_job_manager().submit(project_id, "ingest", _ingest_job, stage="1/5 Ingestão")
    return RedirectResponse(url=f"/projects/{project_id}?job={job.id}", status_code=303)


@app.get("/projects/{project_id}")
def project_detail(project_id: str, request: Request) -> Any:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    manager = get_job_manager()
    job_id = request.query_params.get("job")
    active_job = manager.get(job_id) if job_id else None
    jobs = [active_job] if active_job else manager.list_by_project(project_id)
    view = _project_view(project, jobs)
    return templates.TemplateResponse(
        request=request,
        name="project.html",
        context={
            "request": request,
            "project": view,
            "active_job": active_job.to_dict() if active_job else None,
        },
    )


@app.get("/projects/{project_id}/review")
def review_page(project_id: str, request: Request) -> Any:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    view = _project_view(project)
    return templates.TemplateResponse(
        request=request,
        name="review.html",
        context={"request": request, "project": view},
    )


@app.get("/projects/{project_id}/rights")
def rights_report(project_id: str, force: bool = False) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    report = RightsService(ws).analyze(project, force=force)
    ws.save_project(project)
    return {
        "summary": RightsService.summary(report),
        "report": report.model_dump(mode="json"),
        "artifact": project.artifacts.rights_report_json,
    }


@app.patch("/projects/{project_id}/settings")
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
    )
    ws.save_project(project)
    return {"ok": True, "project": _project_view(project)}


@app.post("/projects/{project_id}/run")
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
        current = TranscribeService(ws).transcribe(current, force=body.force)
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


@app.post("/projects/{project_id}/transcribe")
def transcribe_project(project_id: str, body: ForceRequest) -> dict[str, Any]:
    ws = get_ws()
    _load_or_404(ws, project_id)

    def _job(job: Job) -> Any:
        update_job(job, "Transcrição", 20, "Transcrevendo áudio...")
        current = TranscribeService(ws).transcribe(ws.load_project(project_id), force=body.force)
        update_job(job, "Transcrição", 100, "Transcrição concluída.")
        return current

    job = get_job_manager().submit(project_id, "transcribe", _job, stage="Transcrição", progress=10)
    return {"job_id": job.id, "status": job.status}


@app.post("/projects/{project_id}/analyze")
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


@app.post("/projects/{project_id}/candidates/{candidate_id}/approve")
def approve_candidate(project_id: str, candidate_id: str) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    try:
        candidate = ReviewService(ws).approve(project, candidate_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "candidate_id": candidate.id, "status": candidate.status.value}


@app.post("/projects/{project_id}/candidates/{candidate_id}/reject")
def reject_candidate(project_id: str, candidate_id: str) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    try:
        candidate = ReviewService(ws).reject(project, candidate_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "candidate_id": candidate.id, "status": candidate.status.value}


@app.post("/projects/{project_id}/candidates/{candidate_id}/update")
def update_candidate(project_id: str, candidate_id: str, body: CandidateUpdate) -> dict[str, Any]:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    values = {key: value for key, value in body.model_dump().items() if value is not None}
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


@app.post("/projects/{project_id}/render")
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


@app.get("/projects/{project_id}/files/{file_path:path}")
def download_file(project_id: str, file_path: str) -> Any:
    ws = get_ws()
    project = _load_or_404(ws, project_id)
    base = Path(project.workspace_dir).resolve()
    target = (base / file_path).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    return FileResponse(target, filename=target.name)


@app.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    job = get_job_manager().get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job não encontrado.")
    return job.to_dict()


@app.get("/projects/{project_id}/events")
async def project_events(project_id: str, request: Request) -> StreamingResponse:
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


@app.get("/app", include_in_schema=False)
@app.get("/app/", include_in_schema=False)
def spa_index() -> Any:
    return _spa_response("")


@app.get("/app/{path:path}", include_in_schema=False)
def spa_asset(path: str) -> Any:
    return _spa_response(path)
