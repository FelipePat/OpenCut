import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core.adapters.media.ffmpeg_renderer import (
    CropKeyframe,
    FFmpegRenderer,
    KeptSegment,
    ZoomPulse,
)
from core.domain.enums import OutputFormat

REPO_ROOT = Path(__file__).resolve().parents[3]


def _ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if path:
        return path
    candidates = list(
        Path.home().glob("AppData/Local/Microsoft/WinGet/Packages/*FFmpeg*/**/ffmpeg.exe")
    )
    if candidates:
        return str(candidates[0])
    pytest.skip("ffmpeg não disponível")


def _make_test_video(path: Path) -> Path:
    ffmpeg = _ffmpeg()
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=320x240:d=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=2",
        "-t",
        "2",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr or result.stdout
    return path


def test_crop_expression_interpolates_keyframes() -> None:
    expr = FFmpegRenderer._build_crop_x_expression(
        [CropKeyframe(t=0.0, cx=0.2), CropKeyframe(t=1.0, cx=0.8)]
    )

    assert "if(lt(t,1.000)" in expr
    assert "0.200000" in expr
    # A expressão usa o delta (c1-c0), não o valor absoluto do segundo keyframe.
    assert "0.600000" in expr
    assert "clip(" in expr


def test_crop_y_expression_uses_face_center_and_top_margin() -> None:
    expr = FFmpegRenderer._build_crop_y_expression(
        [CropKeyframe(t=0.0, cx=0.5, cy=0.3)], vertical_bias=0.1
    )

    assert "0.300000*ih-0.600000*oh" in expr
    assert "clip(" in expr


def test_crop_x_override_wins_over_face_keyframes() -> None:
    crop = FFmpegRenderer()._vertical_crop_filter(
        [CropKeyframe(t=0.0, cx=0.2, cy=0.5)], crop_x_override=0.8
    )

    assert "0.800000*iw-ow/2" in crop
    assert "0.200000" not in crop


def test_crop_expressions_stay_within_keyframe_limit() -> None:
    keyframes = [CropKeyframe(t=i * 0.1, cx=i / 40, cy=0.4) for i in range(40)]

    x_expr = FFmpegRenderer._build_crop_x_expression(keyframes)
    y_expr = FFmpegRenderer._build_crop_y_expression(keyframes)

    assert x_expr.count("if(lt(t,") <= 16
    assert y_expr.count("if(lt(t,") <= 16


def test_zoom_expression_is_smooth_and_bounded() -> None:
    expr = FFmpegRenderer._build_zoom_expression(
        [
            ZoomPulse(start=0.0, end=1.0, strength=0.05),
            ZoomPulse(start=1.0, end=2.0, strength=0.05),
        ]
    )

    assert expr.startswith("1+")
    assert expr.count("pow(sin(") == 2
    assert "between(t,0.000,1.000)" in expr
    # No máximo 6 pulsos entram na expressão, mesmo com muitos candidatos.
    limited = FFmpegRenderer._build_zoom_expression(
        [ZoomPulse(start=i * 2.0, end=i * 2.0 + 1.0, strength=0.05) for i in range(20)]
    )
    assert limited.count("pow(sin(") == 6


def test_filter_complex_concatenates_segments_and_burns_subtitles(tmp_path: Path) -> None:
    renderer = FFmpegRenderer()
    filter_complex = renderer._build_filter_complex(
        segments=[
            KeptSegment(src_start=0.0, src_end=1.0, dst_start=0.0, dst_end=1.0),
            KeptSegment(src_start=1.5, src_end=2.0, dst_start=1.0, dst_end=1.5),
        ],
        output_format=OutputFormat.VERTICAL_9_16,
        ass_path=tmp_path / "clip.ass",
        crop_keyframes=None,
    )

    assert "trim=start=0.000:end=1.000" in filter_complex
    assert "trim=start=1.500:end=2.000" in filter_complex
    assert filter_complex.count(",setpts=PTS-STARTPTS[") == 2
    assert filter_complex.count("asetpts=PTS-STARTPTS") == 2
    assert "concat=n=2:v=1:a=1[vcat][aout]" in filter_complex
    assert "subtitles=" in filter_complex and "[vout]" in filter_complex


def test_escape_filter_path_handles_windows_drive_and_quote() -> None:
    # Explicit path with a drive letter: `tmp_path` has no colon on Linux, so the
    # old assertion only passed on Windows. The quote check is independent.
    escaped = FFmpegRenderer._escape_filter_path(Path("C:/Users/test/a'b.ass"))

    assert "C\\:" in escaped
    assert "'\\\\''" in escaped


def test_render_clip_applies_crop_and_jump_cuts(tmp_path: Path) -> None:
    video = _make_test_video(tmp_path / "in.mp4")
    ass_path = tmp_path / "clip.ass"
    ass_path.write_text(
        (REPO_ROOT / "templates" / "subtitles" / "viral_short.ass").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    outputs = FFmpegRenderer().render_clip(
        source_video=video,
        clip_start=0.0,
        clip_end=2.0,
        ass_path=ass_path,
        srt_path=tmp_path / "clip.srt",
        output_dir=tmp_path / "exports",
        output_format=OutputFormat.VERTICAL_9_16,
        candidate_id="clip_001",
        title="Título",
        description="Descrição",
        hashtags=["#teste"],
        kept_segments=[
            KeptSegment(src_start=0.0, src_end=0.8, dst_start=0.0, dst_end=0.8),
            KeptSegment(src_start=1.2, src_end=2.0, dst_start=0.8, dst_end=1.6),
        ],
        crop_keyframes=[CropKeyframe(t=0.0, cx=0.3), CropKeyframe(t=1.5, cx=0.7)],
        auto_crop_enabled=True,
    )

    assert outputs.jump_cut_applied is True
    assert outputs.auto_crop_applied is True
    assert outputs.video_path.exists()
    metadata = json.loads(outputs.metadata_json_path.read_text(encoding="utf-8"))
    assert metadata["jump_cut_applied"] is True
    assert metadata["auto_crop_applied"] is True
    assert abs(metadata["duration_s"] - 1.6) < 0.05


def test_render_clip_mixes_commentary_wav(tmp_path: Path) -> None:
    video = _make_test_video(tmp_path / "in.mp4")
    ass_path = tmp_path / "clip.ass"
    ass_path.write_text(
        (REPO_ROOT / "templates" / "subtitles" / "viral_short.ass").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    commentary = tmp_path / "commentary.wav"
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-t",
            "1",
            str(commentary),
        ],
        check=True,
    )

    outputs = FFmpegRenderer().render_clip(
        source_video=video,
        clip_start=0.0,
        clip_end=2.0,
        ass_path=ass_path,
        srt_path=tmp_path / "clip.srt",
        output_dir=tmp_path / "exports",
        output_format=OutputFormat.VERTICAL_9_16,
        candidate_id="clip_001",
        title="T",
        description="D",
        hashtags=[],
        normalize_audio=True,
        commentary_path=commentary,
    )

    assert outputs.commentary_applied is True
    assert outputs.video_path.exists()
    metadata = json.loads(outputs.metadata_json_path.read_text(encoding="utf-8"))
    assert metadata["commentary_applied"] is True
    assert metadata["commentary_synthetic"] is False


def test_render_clip_ignores_missing_commentary(tmp_path: Path) -> None:
    video = _make_test_video(tmp_path / "in.mp4")
    ass_path = tmp_path / "clip.ass"
    ass_path.write_text(
        (REPO_ROOT / "templates" / "subtitles" / "viral_short.ass").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    outputs = FFmpegRenderer().render_clip(
        source_video=video,
        clip_start=0.0,
        clip_end=2.0,
        ass_path=ass_path,
        srt_path=tmp_path / "clip.srt",
        output_dir=tmp_path / "exports",
        output_format=OutputFormat.VERTICAL_9_16,
        candidate_id="clip_001",
        title="T",
        description="D",
        hashtags=[],
        commentary_path=tmp_path / "nope.wav",
    )

    assert outputs.commentary_applied is False
    assert outputs.video_path.exists()
