from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from core.config import get_settings
from core.domain.compliance import ComplianceStatus
from core.domain.enums import CandidateStatus, InputType, OutputFormat
from core.domain.project import ProjectSettings
from core.services.compliance_service import ComplianceService
from core.services.curate_service import CurateService
from core.services.ingest_service import IngestService
from core.services.render_service import RenderService
from core.services.review_service import ReviewService
from core.services.rights_service import RightsService
from core.services.transcribe_service import TranscribeService
from core.services.workspace_service import WorkspaceService
from core.utils.logging import setup_logging

app = typer.Typer(help="OpenCut - cortes virais para YouTube (v1).", no_args_is_help=True)
console = Console()


def _workspace_service() -> WorkspaceService:
    settings = get_settings()
    setup_logging(settings.log_level)
    return WorkspaceService(settings.workspaces_dir)


def _build_settings(fmt: str, no_jump_cut: bool, no_auto_crop: bool = False) -> ProjectSettings:
    settings = get_settings()
    try:
        default_format = OutputFormat(fmt)
    except ValueError as exc:
        raise typer.BadParameter("Formato inválido. Use 9:16 ou 16:9.") from exc

    return ProjectSettings(
        default_format=default_format,
        gemini_model=settings.gemini_model,
        whisper_model=settings.whisper_model,
        whisper_device=settings.whisper_device,
        whisper_compute_type=settings.whisper_compute_type,
        language=settings.language,
        max_candidates=settings.max_candidates,
        min_clip_s=settings.min_clip_s,
        max_clip_s=settings.max_clip_s,
        jump_cut_enabled=not no_jump_cut and settings.jump_cut_enabled,
        jump_cut_silence_s=settings.jump_cut_silence_s,
        jump_cut_padding_s=settings.jump_cut_padding_s,
        auto_crop_enabled=not no_auto_crop and settings.auto_crop_enabled,
        crop_mode=settings.crop_mode,
        crop_sample_fps=settings.crop_sample_fps,
        crop_smooth_window=settings.crop_smooth_window,
        subtitle_style=settings.subtitle_style,
        subtitle_words_per_line=settings.subtitle_words_per_line,
        compilation_enabled=settings.compilation_enabled,
        compilation_strategy=settings.compilation_strategy,
        compilation_transition=settings.compilation_transition,
        compilation_transition_s=settings.compilation_transition_s,
        audio_normalize_enabled=settings.audio_normalize_enabled,
        audio_target_lufs=settings.audio_target_lufs,
        audio_true_peak=settings.audio_true_peak,
        audio_lra=settings.audio_lra,
        commentary_enabled=settings.commentary_enabled,
        rights_license=settings.rights_license,
        rights_attribution=settings.rights_attribution,
        rights_channel=settings.rights_channel,
        rights_auto_credit=settings.rights_auto_credit,
        source_radar_enabled=settings.source_radar_enabled,
        peak_frame_enabled=settings.peak_frame_enabled,
        peak_frame_search_s=settings.peak_frame_search_s,
        peak_frame_sample_fps=settings.peak_frame_sample_fps,
        compliance_enabled=settings.compliance_enabled,
        compliance_strict=settings.compliance_strict,
        compliance_min_duration_s=settings.compliance_min_duration_s,
        compliance_min_short_side=settings.compliance_min_short_side,
        compliance_lufs_tolerance=settings.compliance_lufs_tolerance,
        compliance_end_card_s=settings.compliance_end_card_s,
    )


def _create_project_from_input(
    ws: WorkspaceService,
    url: str | None,
    file: Path | None,
    fmt: str,
    no_jump_cut: bool,
    no_auto_crop: bool = False,
):
    if bool(url) == bool(file):
        raise typer.BadParameter("Informe exatamente uma entrada: --url OU --file.")

    project_settings = _build_settings(fmt, no_jump_cut, no_auto_crop)
    if url:
        project = ws.create_project(
            origin=url,
            input_type=InputType.YOUTUBE_URL,
            settings=project_settings,
        )
    else:
        assert file is not None
        resolved = file.expanduser().resolve()
        if not resolved.exists():
            raise typer.BadParameter(f"Arquivo não encontrado: {resolved}")
        project = ws.create_project(
            origin=str(resolved),
            input_type=InputType.LOCAL_FILE,
            settings=project_settings,
            title_hint=resolved.stem,
        )
        project.source.local_video_path = str(resolved)
        ws.save_project(project)
    return project


def _print_project_summary(project, title: str = "OpenCut - Projeto") -> None:
    table = Table(title=title)
    table.add_column("Campo", style="cyan")
    table.add_column("Valor", style="white")
    table.add_row("project_id", project.project_id)
    table.add_row("status", str(getattr(project.status, "value", project.status)))
    table.add_row("source", project.source.origin)
    table.add_row("workspace", project.workspace_dir)
    table.add_row(
        "format",
        str(getattr(project.settings.default_format, "value", project.settings.default_format)),
    )
    if project.source.local_video_path:
        table.add_row("local_video", project.source.local_video_path)
    if project.source.duration_s:
        table.add_row("duration_s", f"{project.source.duration_s:.2f}")
    if project.transcript and project.transcript.language:
        table.add_row("language", project.transcript.language)
    if project.artifacts.transcript_words_json:
        table.add_row("transcript_words", project.artifacts.transcript_words_json)
    if project.artifacts.transcript_srt:
        table.add_row("transcript_srt", project.artifacts.transcript_srt)
    if project.artifacts.gemini_response_json:
        table.add_row("gemini_response", project.artifacts.gemini_response_json)
    if project.candidates:
        table.add_row("candidates", str(len(project.candidates)))
    console.print(table)


@app.command()
def run(
    url: str | None = typer.Option(None, "--url", help="URL do YouTube."),
    file: Path | None = typer.Option(None, "--file", help="Arquivo de vídeo local."),
    project: str | None = typer.Option(None, "--project", help="ID/caminho de projeto existente."),
    format: str = typer.Option("9:16", "--format", help="Formato de saída padrão: 9:16 ou 16:9."),
    no_jump_cut: bool = typer.Option(False, "--no-jump-cut", help="Desativa jump cut."),
    no_auto_crop: bool = typer.Option(False, "--no-auto-crop", help="Desativa auto-crop por face."),
    force: bool = typer.Option(False, "--force", help="Força reexecução das etapas."),
    skip_review: bool = typer.Option(False, "--skip-review", help="Não abre a revisão interativa."),
    skip_render: bool = typer.Option(False, "--skip-render", help="Não renderiza automaticamente."),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Aprova todos os candidatos e renderiza sem perguntar."
    ),
    no_compilation: bool = typer.Option(
        False, "--no-compilation", help="Desativa a compilação do vídeo longo."
    ),
    loudnorm: bool = typer.Option(False, "--loudnorm", help="Ativa normalização de áudio."),
    no_loudnorm: bool = typer.Option(
        False, "--no-loudnorm", help="Desativa normalização de áudio."
    ),
) -> None:
    """Executa o pipeline completo: ingestão, transcrição, curadoria, revisão e render."""
    ws = _workspace_service()
    if project:
        if url or file:
            raise typer.BadParameter(
                "Use --project sozinho, ou --url/--file para criar novo projeto."
            )
        proj = ws.load_project(project)
    else:
        proj = _create_project_from_input(ws, url, file, format, no_jump_cut, no_auto_crop)

    if loudnorm and no_loudnorm:
        raise typer.BadParameter("Use --loudnorm ou --no-loudnorm, não ambos.")
    if no_compilation:
        proj.settings.compilation_enabled = False
    if loudnorm:
        proj.settings.audio_normalize_enabled = True
    if no_loudnorm:
        proj.settings.audio_normalize_enabled = False
    if no_compilation or loudnorm or no_loudnorm:
        ws.save_project(proj)

    ingest_svc = IngestService(ws)
    transcribe_svc = TranscribeService(ws)
    curate_svc = CurateService(ws)

    console.print(f"[bold]Projeto:[/bold] {proj.project_id}")
    try:
        console.print("[cyan]1/5 Ingestão...[/cyan]")
        proj = ingest_svc.ingest(proj, force=force)
        console.print("[green]Ingestão concluída.[/green]")

        console.print("[cyan]2/5 Transcrição...[/cyan]")
        proj = transcribe_svc.transcribe(proj, force=force)
        console.print("[green]Transcrição concluída.[/green]")

        console.print("[cyan]3/5 Análise Gemini...[/cyan]")
        proj = curate_svc.analyze(proj, force=force)
        console.print(f"[green]Análise concluída: {len(proj.candidates)} candidato(s).[/green]")
    except Exception as exc:
        console.print(f"[red]Erro no pipeline:[/red] {exc}")
        console.print(f"Veja detalhes em: {Path(proj.workspace_dir) / 'project.json'}")
        raise typer.Exit(code=1) from exc

    _print_project_summary(proj, title="OpenCut - Pipeline")
    if proj.candidates:
        table = Table(title="Candidatos sugeridos")
        table.add_column("ID", style="cyan")
        table.add_column("Início")
        table.add_column("Fim")
        table.add_column("Dur.")
        table.add_column("Score")
        table.add_column("Título")
        for c in proj.candidates[:10]:
            table.add_row(
                c.id,
                f"{c.start:.2f}s",
                f"{c.end:.2f}s",
                f"{c.duration:.1f}s",
                f"{c.score:.0f}",
                (c.title[:60] + "…") if len(c.title) > 60 else c.title,
            )
        console.print(table)

    review_svc = ReviewService(ws)
    if yes and proj.candidates:
        review_svc.bulk_approve(proj, [c.id for c in proj.candidates])
        proj = review_svc.mark_reviewed(proj)
        console.print(f"[green]{len(proj.candidates)} candidato(s) aprovado(s).[/green]")
    elif skip_review:
        console.print("[yellow]Revisão pulada (--skip-review).[/yellow]")
    elif not proj.candidates:
        console.print("[yellow]Nenhum candidato para revisar.[/yellow]")
    elif Confirm.ask("Revisar os candidatos agora?", default=True):
        console.print("[cyan]4/5 Revisão...[/cyan]")
        _review_project(proj.project_id)
        proj = ws.load_project(proj.project_id)
    else:
        console.print("[yellow]Revisão ignorada.[/yellow]")

    if skip_render:
        console.print("[yellow]Render pulado (--skip-render).[/yellow]")
        return

    approved = ReviewService.approved_candidates(proj)
    if not approved:
        console.print("[yellow]Nenhum candidato aprovado; render ignorado.[/yellow]")
        return
    if not yes and not Confirm.ask(
        f"Renderizar {len(approved)} candidato(s) aprovado(s) agora?", default=True
    ):
        console.print("[yellow]Render ignorado.[/yellow]")
        return

    console.print("[cyan]5/5 Render...[/cyan]")
    _render_project(proj.project_id, format=format, force=force)


@app.command()
def ingest(
    url: str | None = typer.Option(None, "--url", help="URL do YouTube."),
    file: Path | None = typer.Option(None, "--file", help="Arquivo de vídeo local."),
    project: str | None = typer.Option(None, "--project", help="ID/caminho de projeto existente."),
    format: str = typer.Option("9:16", "--format", help="Formato de saída padrão."),
    no_jump_cut: bool = typer.Option(False, "--no-jump-cut", help="Desativa jump cut."),
    no_auto_crop: bool = typer.Option(False, "--no-auto-crop", help="Desativa auto-crop por face."),
    force: bool = typer.Option(False, "--force", help="Força reexecução da ingestão."),
) -> None:
    """Ingere mídia (YouTube URL ou arquivo local) e extrai metadata via ffprobe."""
    ws = _workspace_service()
    if project:
        if url or file:
            raise typer.BadParameter(
                "Use --project sozinho, ou --url/--file para criar novo projeto."
            )
        proj = ws.load_project(project)
    else:
        proj = _create_project_from_input(ws, url, file, format, no_jump_cut, no_auto_crop)

    try:
        proj = IngestService(ws).ingest(proj, force=force)
    except Exception as exc:
        console.print(f"[red]Erro na ingestão:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    _print_project_summary(proj, title="OpenCut - Ingestão concluída")


@app.command()
def transcribe(
    project: str | None = typer.Argument(None, help="ID do projeto ou caminho do workspace."),
    project_opt: str | None = typer.Option(
        None, "--project", "-p", help="ID do projeto ou caminho do workspace."
    ),
    force: bool = typer.Option(False, "--force", help="Força reexecução da transcrição."),
) -> None:
    """Transcreve a mídia ingerida com faster-whisper e gera JSON/SRT."""
    ws = _workspace_service()
    project_ref = project_opt or project
    if not project_ref:
        raise typer.BadParameter("Informe o projeto: opencut transcribe <id> ou --project <id>")
    proj = ws.load_project(project_ref)
    try:
        proj = TranscribeService(ws).transcribe(proj, force=force)
    except Exception as exc:
        console.print(f"[red]Erro na transcrição:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    _print_project_summary(proj, title="OpenCut - Transcrição concluída")


@app.command()
def analyze(
    project: str | None = typer.Argument(None, help="ID do projeto ou caminho do workspace."),
    project_opt: str | None = typer.Option(
        None, "--project", "-p", help="ID do projeto ou caminho do workspace."
    ),
    force: bool = typer.Option(False, "--force", help="Força reexecução da análise."),
) -> None:
    """Analisa transcrição com Gemini e gera candidatos virais."""
    ws = _workspace_service()
    project_ref = project_opt or project
    if not project_ref:
        raise typer.BadParameter("Informe o projeto: opencut analyze <id> ou --project <id>")
    proj = ws.load_project(project_ref)
    try:
        proj = CurateService(ws).analyze(proj, force=force)
    except Exception as exc:
        console.print(f"[red]Erro na análise:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    _print_project_summary(proj, title="OpenCut - Análise concluída")
    if proj.candidates:
        table = Table(title="Candidatos sugeridos")
        table.add_column("ID", style="cyan")
        table.add_column("Início")
        table.add_column("Fim")
        table.add_column("Dur.")
        table.add_column("Score")
        table.add_column("Hook")
        table.add_column("Título")
        for c in proj.candidates[:10]:
            table.add_row(
                c.id,
                f"{c.start:.2f}s",
                f"{c.end:.2f}s",
                f"{c.duration:.1f}s",
                f"{c.score:.0f}",
                (c.hook_text[:40] + "…") if len(c.hook_text) > 40 else c.hook_text,
                (c.title[:50] + "…") if len(c.title) > 50 else c.title,
            )
        console.print(table)


def _status_style(status: CandidateStatus | str) -> str:
    value = str(getattr(status, "value", status))
    return {
        "suggested": "yellow",
        "approved": "green",
        "rejected": "red",
        "rendered": "cyan",
    }.get(value, "white")


def _render_candidates_table(project) -> None:
    table = Table(title=f"Candidatos - {project.project_id}")
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Status")
    table.add_column("Score", justify="right")
    table.add_column("Hook", justify="right")
    table.add_column("Dur.", justify="right")
    table.add_column("Início", justify="right")
    table.add_column("Fim", justify="right")
    table.add_column("Título")
    table.add_column("Motivo editorial / tese")
    for c in project.candidates:
        status_val = str(getattr(c.status, "value", c.status))
        tese = (c.narrative_summary or c.reason or "").strip()
        headline = (c.editorial_headline or "").strip()
        editorial = tese
        if headline:
            editorial = f"[bold]{headline}[/bold] {tese}".strip()
        table.add_row(
            c.id,
            f"[{_status_style(c.status)}]{status_val}[/{_status_style(c.status)}]",
            f"{c.score:.0f}",
            f"{c.hook_score:.0f}",
            f"{c.duration:.1f}s",
            f"{c.start:.2f}",
            f"{c.end:.2f}",
            (c.title[:55] + "…") if len(c.title) > 55 else c.title,
            (editorial[:90] + "…") if len(editorial) > 90 else editorial,
        )
    console.print(table)


def _parse_float(value: str, default: float) -> float:
    v = value.strip()
    if not v:
        return default
    return float(v.replace(",", "."))


def _review_help() -> None:
    console.print(
        Panel(
            "\n".join(
                [
                    "[bold]Comandos[/bold]",
                    "a <id>   - aprovar candidato",
                    "r <id>   - rejeitar candidato",
                    "s <id>   - voltar para suggested",
                    "e <id>   - editar início/fim/título/descrição/hook/hashtags",
                    "aa       - aprovar todos os SUGGESTED",
                    "l        - listar candidatos",
                    "p        - gerar planos de edição para aprovados",
                    "order <ids...> - definir ordem da compilação",
                    "d        - finalizar revisão (marca REVIEWED e salva)",
                    "h        - ajuda",
                    "q        - sair",
                ]
            ),
            title="Review",
        )
    )


@app.command("review")
def review_cmd(
    project: str | None = typer.Argument(None, help="ID do projeto ou caminho do workspace."),
    project_opt: str | None = typer.Option(
        None, "--project", "-p", help="ID do projeto ou caminho do workspace."
    ),
) -> None:
    """Revisão interativa de candidatos (aprovar/rejeitar/ajustar)."""
    project_ref = project_opt or project
    if not project_ref:
        raise typer.BadParameter("Informe o projeto: opencut review <id> ou --project <id>")
    _review_project(project_ref)


def _review_project(project_ref: str) -> None:
    ws = _workspace_service()
    proj = ws.load_project(project_ref)
    svc = ReviewService(ws)
    try:
        svc.ensure_reviewable(proj)
    except Exception as exc:
        console.print(f"[red]Erro:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    console.print(f"[bold]Revisão do projeto:[/bold] {proj.project_id}")
    _render_candidates_table(proj)
    _review_help()

    while True:
        try:
            cmd_raw = Prompt.ask("\n[bold cyan]review>[/bold cyan]").strip()
        except (EOFError, KeyboardInterrupt):
            console.print(
                "\n[yellow]Saindo da revisão. Alterações já salvas no project.json.[/yellow]"
            )
            break

        if not cmd_raw:
            continue
        parts = cmd_raw.split()
        cmd = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else None

        try:
            if cmd in {"q", "quit", "exit"}:
                console.print(
                    "[yellow]Saindo da revisão. Alterações já salvas no project.json.[/yellow]"
                )
                break

            if cmd in {"h", "help"}:
                _review_help()
                continue

            if cmd in {"l", "list"}:
                proj = ws.load_project(proj.project_id)
                _render_candidates_table(proj)
                continue

            if cmd == "aa":
                suggested = [c.id for c in proj.candidates if c.status == CandidateStatus.SUGGESTED]
                if not suggested:
                    console.print("[dim]Nenhum candidato SUGGESTED para aprovar.[/dim]")
                else:
                    svc.bulk_approve(proj, suggested)
                    console.print(f"[green]{len(suggested)} candidato(s) aprovado(s).[/green]")
                proj = ws.load_project(proj.project_id)
                continue

            if cmd == "p":
                plans = svc.generate_edit_plans(proj)
                console.print(
                    f"[green]{len(plans)} plano(s) de edição gerado(s) em edits/.[/green]"
                )
                continue

            if cmd == "order":
                ids = parts[1:]
                if not ids:
                    console.print("[red]Uso: order clip_001 clip_002 ...[/red]")
                    continue
                proj = ws.load_project(proj.project_id)
                known = {c.id for c in proj.candidates}
                invalid = [cid for cid in ids if cid not in known]
                if invalid:
                    console.print(f"[red]IDs desconhecidos: {', '.join(invalid)}[/red]")
                    continue
                proj.compilation_order = ids
                ws.save_project(proj)
                console.print(f"[green]Ordem da compilação definida: {', '.join(ids)}[/green]")
                continue

            if cmd in {"d", "done"}:
                proj = svc.mark_reviewed(proj)
                plans = svc.generate_edit_plans(proj)
                status = getattr(proj.status, "value", proj.status)
                console.print(f"[green]Revisão finalizada. Status: {status}[/green]")
                console.print(
                    f"[green]{len(plans)} plano(s) de edição gerado(s) em edits/.[/green]"
                )
                break

            if cmd in {"a", "approve", "r", "reject", "s", "reset", "e", "edit"}:
                if not arg:
                    console.print("[red]Informe o ID do candidato. Ex: a clip_001[/red]")
                    continue
                # reload to get latest
                proj = ws.load_project(proj.project_id)
                if cmd in {"a", "approve"}:
                    svc.approve(proj, arg)
                    console.print(f"[green]{arg} aprovado.[/green]")
                elif cmd in {"r", "reject"}:
                    svc.reject(proj, arg)
                    console.print(f"[green]{arg} rejeitado.[/green]")
                elif cmd in {"s", "reset"}:
                    svc.reset_to_suggested(proj, arg)
                    console.print(f"[green]{arg} voltou para suggested.[/green]")
                elif cmd in {"e", "edit"}:
                    candidate = next((c for c in proj.candidates if c.id == arg), None)
                    if not candidate:
                        console.print(f"[red]Candidato não encontrado: {arg}[/red]")
                        continue
                    console.print(
                        f"Editando [cyan]{candidate.id}[/cyan] "
                        f"({candidate.start:.2f}s - {candidate.end:.2f}s)"
                    )
                    try:
                        start_in = Prompt.ask("Início (s)", default=f"{candidate.start:.2f}")
                        end_in = Prompt.ask("Fim (s)", default=f"{candidate.end:.2f}")
                        title_in = Prompt.ask("Título", default=candidate.title or "")
                        desc_in = Prompt.ask("Descrição", default=candidate.description or "")
                        hook_in = Prompt.ask("Hook", default=candidate.hook_text or "")
                        tags_in = Prompt.ask(
                            "Hashtags (separadas por espaço)", default=" ".join(candidate.hashtags)
                        )
                        new_start = _parse_float(start_in, candidate.start)
                        new_end = _parse_float(end_in, candidate.end)
                        tags = [t.strip() for t in tags_in.split() if t.strip()]
                        svc.update_candidate(
                            proj,
                            arg,
                            start=new_start,
                            end=new_end,
                            title=title_in,
                            description=desc_in,
                            hook_text=hook_in,
                            hashtags=tags,
                        )
                        console.print(f"[green]{arg} atualizado.[/green]")
                    except Exception as exc:
                        console.print(f"[red]Erro ao editar {arg}:[/red] {exc}")
                proj = ws.load_project(proj.project_id)
                _render_candidates_table(proj)
                continue

            console.print("[red]Comando desconhecido.[/red] Digite 'h' para ajuda.")
        except Exception as exc:
            console.print(f"[red]Erro:[/red] {exc}")

    proj = ws.load_project(proj.project_id)
    _print_project_summary(proj, title="OpenCut - Revisão")
    approved = ReviewService.approved_candidates(proj)
    console.print(f"[bold]Aprovados:[/bold] {len(approved)} / {len(proj.candidates)}")


@app.command()
def render(
    project: str | None = typer.Argument(None, help="ID do projeto ou caminho do workspace."),
    project_opt: str | None = typer.Option(
        None, "--project", "-p", help="ID do projeto ou caminho do workspace."
    ),
    candidate: str | None = typer.Option(None, "--candidate", help="ID do candidato."),
    format: str = typer.Option("9:16", "--format", help="Formato de saída: 9:16 ou 16:9."),
    no_jump_cut: bool = typer.Option(
        False, "--no-jump-cut", help="Desativa jump cut neste render."
    ),
    no_auto_crop: bool = typer.Option(
        False, "--no-auto-crop", help="Desativa auto-crop neste render."
    ),
    force: bool = typer.Option(False, "--force", help="Força reexecução do render."),
    no_compilation: bool = typer.Option(
        False, "--no-compilation", help="Não gera a compilação do vídeo longo."
    ),
    order: list[str] | None = typer.Option(
        None, "--order", help="Ordem explícita dos clipes na compilação (IDs separados por espaço)."
    ),
    transition: str | None = typer.Option(
        None, "--transition", help="Transição da compilação: cut ou fade."
    ),
    transition_seconds: float | None = typer.Option(
        None,
        "--transition-seconds",
        min=0.0,
        max=5.0,
        help="Duração da transição fade em segundos.",
    ),
    loudnorm: bool = typer.Option(False, "--loudnorm", help="Ativa normalização de áudio."),
    no_loudnorm: bool = typer.Option(
        False, "--no-loudnorm", help="Desativa normalização de áudio."
    ),
) -> None:
    """Renderiza candidatos aprovados com FFmpeg (ASS burn-in + exports)."""
    project_ref = project_opt or project
    if not project_ref:
        raise typer.BadParameter("Informe o projeto: opencut render <id> ou --project <id>")
    _render_project(
        project_ref,
        candidate=candidate,
        format=format,
        no_jump_cut=no_jump_cut,
        no_auto_crop=no_auto_crop,
        force=force,
        no_compilation=no_compilation,
        order=order,
        transition=transition,
        transition_seconds=transition_seconds,
        loudnorm=loudnorm,
        no_loudnorm=no_loudnorm,
    )


def _render_project(
    project_ref: str,
    candidate: str | None = None,
    format: str = "9:16",
    no_jump_cut: bool = False,
    no_auto_crop: bool = False,
    force: bool = False,
    no_compilation: bool = False,
    order: list[str] | None = None,
    transition: str | None = None,
    transition_seconds: float | None = None,
    loudnorm: bool = False,
    no_loudnorm: bool = False,
) -> None:
    ws = _workspace_service()
    proj = ws.load_project(project_ref)
    try:
        fmt = OutputFormat(format)
    except ValueError as exc:
        raise typer.BadParameter("Formato inválido. Use 9:16 ou 16:9.") from exc

    if no_jump_cut:
        proj.settings.jump_cut_enabled = False
    if no_auto_crop:
        proj.settings.auto_crop_enabled = False
    if no_jump_cut or no_auto_crop:
        ws.save_project(proj)
    if loudnorm and no_loudnorm:
        raise typer.BadParameter("Use --loudnorm ou --no-loudnorm, não ambos.")
    if loudnorm:
        proj.settings.audio_normalize_enabled = True
    if no_loudnorm:
        proj.settings.audio_normalize_enabled = False
    if candidate and order:
        raise typer.BadParameter("--order não pode ser usado junto com --candidate.")
    if order is not None:
        proj.compilation_order = list(order)
    if no_compilation:
        proj.settings.compilation_enabled = False
    elif order or transition or transition_seconds is not None:
        proj.settings.compilation_enabled = True
    if transition is not None:
        normalized = transition.strip().lower()
        if normalized not in {"cut", "fade"}:
            raise typer.BadParameter("Transição inválida. Use 'cut' ou 'fade'.")
        proj.settings.compilation_transition = normalized
    if transition_seconds is not None:
        proj.settings.compilation_transition_s = transition_seconds
    if (
        order is not None
        or no_compilation
        or transition
        or transition_seconds is not None
        or loudnorm
        or no_loudnorm
    ):
        ws.save_project(proj)

    try:
        proj = RenderService(ws).render(
            proj,
            candidate_id=candidate,
            output_format=fmt,
            force=force,
            compile=False if no_compilation else None,
            order=list(order) if order else None,
        )
    except Exception as exc:
        console.print(f"[red]Erro no render:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    _print_project_summary(proj, title="OpenCut - Render concluído")
    renders = [
        r
        for r in proj.renders
        if str(getattr(r.format, "value", r.format)) == str(getattr(fmt, "value", fmt))
    ]
    if renders:
        table = Table(title=f"Renders {getattr(fmt, 'value', fmt)}")
        table.add_column("Candidato", style="cyan")
        table.add_column("Status")
        table.add_column("Vídeo")
        table.add_column("ASS")
        table.add_column("Metadata")
        for r in renders:
            status_val = str(getattr(r.status, "value", r.status))
            table.add_row(
                r.candidate_id,
                status_val,
                r.video_path or "",
                r.ass_path or "",
                r.metadata_json_path or "",
            )
        console.print(table)


@app.command("rights")
def rights_report(
    project: str = typer.Argument(..., help="ID do projeto ou caminho do workspace."),
    force: bool = typer.Option(False, "--force", help="Refazer a checagem."),
) -> None:
    """Mostra sinais heurísticos de risco de direitos para revisão humana."""
    ws = _workspace_service()
    proj = ws.load_project(project)
    report = RightsService(ws).analyze(proj, force=force)
    ws.save_project(proj)
    console.print(
        Panel(
            f"Projeto: {report.project_id}\n"
            f"Licença: {report.license or 'não informada'}\n"
            f"Crédito automático: {'sim' if report.auto_credit_applied else 'não'}\n"
            f"Relatório: {proj.artifacts.rights_report_json or 'indisponível'}",
            title="OpenCut - Direitos",
        )
    )
    if not report.flags:
        console.print("[green]Nenhum sinal heurístico encontrado.[/green]")
        return
    table = Table(title="Sinais para revisão")
    table.add_column("Candidato", style="cyan")
    table.add_column("Severidade")
    table.add_column("Motivo")
    table.add_column("Evidência")
    for flag in report.flags:
        table.add_row(flag.candidate_id, flag.severity, flag.reason, flag.evidence)
    console.print(table)
    console.print("[yellow]Este relatório não detecta Content ID nem garante monetização.[/yellow]")


@app.command("compliance")
def compliance_cmd(
    project: str = typer.Argument(..., help="ID do projeto ou caminho do workspace."),
    check: bool = typer.Option(
        False, "--check", help="Retorna exit code 2 quando o status for blocked."
    ),
    force: bool = typer.Option(False, "--force", help="Refaz a checagem."),
) -> None:
    """QC técnico local: duração, resolução, áudio, loudness e end card."""
    ws = _workspace_service()
    proj = ws.load_project(project)
    report = ComplianceService(ws).evaluate(proj, force=force)
    ws.save_project(proj)

    status = str(getattr(report.status, "value", report.status))
    console.print(
        Panel(
            f"Projeto: {report.project_id}\n"
            f"Status: {status}\n"
            f"Relatório: {proj.artifacts.compliance_json or 'indisponível'}",
            title="OpenCut - Compliance",
        )
    )
    table = Table(title="Checagens")
    table.add_column("Alvo", style="cyan")
    table.add_column("Status")
    table.add_column("Check")
    table.add_column("Detalhe")
    for target in report.targets:
        for item in target.checks:
            item_status = str(getattr(item.status, "value", item.status))
            table.add_row(target.target, item_status, item.name, item.detail)
    console.print(table)
    console.print("[yellow]QC técnico local; não garante aprovação nem monetização.[/yellow]")

    if check and status == ComplianceStatus.BLOCKED.value:
        raise typer.Exit(code=2)


@app.command("projects")
def list_projects() -> None:
    """Lista projetos existentes no workspace."""
    ws = _workspace_service()
    projects = ws.list_projects()
    table = Table(title="Projetos OpenCut")
    table.add_column("ID", style="cyan")
    table.add_column("Status")
    table.add_column("Formato")
    table.add_column("Origem")
    for p in projects:
        table.add_row(
            p.project_id,
            str(getattr(p.status, "value", p.status)),
            str(getattr(p.settings.default_format, "value", p.settings.default_format)),
            p.source.origin,
        )
    if not projects:
        console.print("[dim]Nenhum projeto encontrado.[/dim]")
        return
    console.print(table)


@app.command("logs")
def logs_cmd(
    project: str | None = typer.Argument(None, help="ID do projeto."),
    name: str | None = typer.Argument(None, help="Nome do log .log."),
) -> None:
    """Lista/imprime logs persistentes (workspaces/<id>/logs/*.log). Read-only."""
    ws = _workspace_service()
    root = ws.workspaces_dir.resolve()
    if project is None:
        found: list[Path] = []
        if root.is_dir():
            for proj_dir in root.iterdir():
                logs_dir = proj_dir / "logs"
                if proj_dir.is_dir() and logs_dir.is_dir():
                    found.extend(logs_dir.glob("*.log"))
        if not found:
            console.print("[dim]Nenhum log.[/dim]")
            return
        for f in sorted(found, key=lambda p: p.stat().st_mtime, reverse=True):
            console.print(f"{f.parent.parent.name}/{f.name}")
        return
    safe_name = Path(name or "").name
    pid = Path(project).name
    target = (root / pid / "logs" / safe_name).resolve()
    logs_dir = (root / pid / "logs").resolve()
    if name is None:
        logs_dir = (root / pid / "logs").resolve()
        if not logs_dir.is_dir():
            console.print("[dim]Nenhum log.[/dim]")
            return
        for f in sorted(logs_dir.glob("*.log"), reverse=True):
            console.print(f.name)
        return
    if not target.is_relative_to(logs_dir) or not safe_name.endswith(".log") or not target.exists():
        console.print("[red]Log não encontrado.[/red]")
        raise typer.Exit(code=1)
    console.print(target.read_text(encoding="utf-8", errors="replace"))


@app.command()
def ui(port: int = typer.Option(8000, "--port", help="Porta HTTP da interface web.")) -> None:
    """Inicia a interface web local em http://127.0.0.1:8000."""
    import os
    import threading
    import webbrowser

    import uvicorn

    from core.utils import process_registry
    from core.utils.data_dirs import ensure_data_dirs

    _workspace_service()
    root = Path(__file__).resolve()
    for parent in root.parents:
        if (parent / "pyproject.toml").exists():
            os.chdir(parent)
            break

    # Diretórios seguros de dados/temp/modelos (%LOCALAPPDATA%\OpenCut etc.); não no repo Git.
    try:
        ensure_data_dirs()
    except Exception:
        pass

    url = f"http://127.0.0.1:{port}/app"
    console.print(f"[green]OpenCut Web:[/green] {url}")
    console.print("[dim]Encerrar: Ctrl+C ou POST /api/shutdown; sem processos órfãos.[/dim]")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    try:
        uvicorn.run("web.app:app", host="127.0.0.1", port=port)
    finally:
        # encerramento limpo: kill FFmpeg/yt-dlp filhos + jobs
        process_registry.kill_all()


if __name__ == "__main__":
    app()
