from pathlib import Path
from types import SimpleNamespace

from core.adapters.media import ffmpeg_renderer as renderer_module
from core.adapters.media.ffmpeg_renderer import FFmpegRenderer
from core.domain.compilation import (
    CompilationChapter,
    CompilationClip,
    CompilationPlan,
    CompilationTransition,
)
from core.domain.enums import OutputFormat


def _plan(tmp_path: Path, transition: CompilationTransition) -> CompilationPlan:
    clips = []
    for cid, duration in (("a", 10.0), ("b", 8.0)):
        video = tmp_path / f"{cid}.mp4"
        video.write_bytes(b"video")
        clips.append(
            CompilationClip(
                candidate_id=cid,
                video_path=video,
                source_start=0,
                source_end=duration,
                offset_s=0.0 if cid == "a" else 10.0,
                duration_s=duration,
            )
        )
    return CompilationPlan(
        format=OutputFormat.HORIZONTAL_16_9,
        strategy="retention",
        transition=transition,
        transition_s=0.5,
        order=["a", "b"],
        clips=clips,
        total_duration_s=18.0 if transition == CompilationTransition.CUT else 17.5,
        chapters=[CompilationChapter(time_s=0.0, title="a")],
    )


def test_cut_command_uses_concat_copy(tmp_path: Path) -> None:
    plan = _plan(tmp_path, CompilationTransition.CUT)
    cmd = FFmpegRenderer()._build_compilation_command(
        "ffmpeg", plan, tmp_path / "out.mp4", tmp_path
    )

    assert "-f" in cmd and "concat" in cmd
    assert "-c" in cmd and "copy" in cmd
    concat = tmp_path / "compilation.concat.txt"
    assert concat.exists()
    assert concat.read_text(encoding="utf-8").count("file '") == 2


def test_fade_filter_complex_uses_xfade_with_overlap(tmp_path: Path) -> None:
    plan = _plan(tmp_path, CompilationTransition.FADE)
    filters = FFmpegRenderer._build_compilation_filter_complex(plan)

    assert "xfade=transition=fade:duration=0.500:offset=9.500" in filters
    assert "acrossfade=d=0.500" in filters
    assert filters.endswith("[v0]null[vout];[a0]anull[aout]") is False
    assert "null[vout]" in filters and "anull[aout]" in filters


def test_render_compilation_writes_artifacts(tmp_path: Path, monkeypatch) -> None:
    plan = _plan(tmp_path, CompilationTransition.CUT)
    ass = tmp_path / "compilation.ass"
    srt = tmp_path / "compilation.srt"
    ass.write_text("[Events]", encoding="utf-8")
    srt.write_text("1", encoding="utf-8")

    def fake_run_command(cmd):
        out = Path(cmd[-1])
        out.write_bytes(b"video")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(renderer_module, "run_command", fake_run_command)
    monkeypatch.setattr(FFmpegRenderer, "_resolve_ffmpeg", lambda self: "ffmpeg")
    monkeypatch.setattr(FFmpegRenderer, "_generate_thumbnail", lambda *args, **kwargs: False)

    outputs = FFmpegRenderer().render_compilation(
        plan=plan,
        ass_path=ass,
        srt_path=srt,
        output_dir=tmp_path / "renders",
    )

    assert outputs.video_path.exists()
    metadata = outputs.metadata_json_path.read_text(encoding="utf-8")
    assert '"kind": "compilation"' in metadata
