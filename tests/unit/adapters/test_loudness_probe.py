import core.adapters.media.loudness_probe as loudness_probe
from core.adapters.media.loudness_probe import (
    detect_black_segments,
    measure_loudness,
    parse_blackdetect,
    parse_loudnorm_text,
)
from core.utils.subprocess_runner import CommandResult

LOUDNORM_STDERR = """
[Parsed_loudnorm_0 @ 000001] 
{
	"input_i" : "-14.20",
	"input_tp" : "-1.10",
	"input_lra" : "8.20",
	"input_thresh" : "-24.30",
	"output_i" : "-14.00",
	"output_tp" : "-1.00",
	"output_lra" : "8.20",
	"output_thresh" : "-24.10",
	"normalization_type" : "dynamic",
	"target_offset" : "0.20"
}
"""

BLACKDETECT_STDERR = """
[blackdetect @ 000001] black_start:10.5 black_end:13.0 black_duration:2.5
[blackdetect @ 000001] black_start:20.0 black_end:21.0 black_duration:1.0
"""


def test_parse_loudnorm_text() -> None:
    metrics = parse_loudnorm_text(LOUDNORM_STDERR)

    assert metrics is not None
    assert metrics.integrated_lufs == -14.2
    assert metrics.true_peak_dbtp == -1.1
    assert metrics.lra_lu == 8.2


def test_parse_loudnorm_handles_inf_and_invalid() -> None:
    metrics = parse_loudnorm_text('{"input_i":"-inf","input_tp":"inf","input_lra":""}')

    assert metrics is not None
    assert metrics.integrated_lufs is None
    assert metrics.true_peak_dbtp is None
    assert metrics.lra_lu is None
    assert parse_loudnorm_text("sem json") is None


def test_parse_blackdetect() -> None:
    assert parse_blackdetect(BLACKDETECT_STDERR) == [(10.5, 13.0), (20.0, 21.0)]
    assert parse_blackdetect("nada") == []


def test_measure_loudness_with_injected_runner(monkeypatch) -> None:
    monkeypatch.setattr(loudness_probe, "resolve_ffmpeg", lambda: "ffmpeg")

    def runner(command: list[str]) -> CommandResult:
        return CommandResult(command=command, returncode=0, stdout="", stderr=LOUDNORM_STDERR)

    metrics = measure_loudness("clip.mp4", runner=runner)

    assert metrics is not None
    assert metrics.integrated_lufs == -14.2


def test_detect_black_segments_with_injected_runner(monkeypatch) -> None:
    monkeypatch.setattr(loudness_probe, "resolve_ffmpeg", lambda: "ffmpeg")

    def runner(command: list[str]) -> CommandResult:
        return CommandResult(command=command, returncode=0, stdout="", stderr=BLACKDETECT_STDERR)

    segments = detect_black_segments("clip.mp4", runner=runner)

    assert segments == [(10.5, 13.0), (20.0, 21.0)]


def test_detect_black_segments_returns_none_on_failure(monkeypatch) -> None:
    monkeypatch.setattr(loudness_probe, "resolve_ffmpeg", lambda: "ffmpeg")

    def runner(command: list[str]) -> CommandResult:
        return CommandResult(command=command, returncode=1, stdout="", stderr="erro")

    assert detect_black_segments("clip.mp4", runner=runner) is None


def test_compute_p10_and_parse_ebur128_short_term() -> None:
    from core.adapters.media.loudness_probe import compute_p10, parse_ebur128_short_term

    assert compute_p10([]) is None
    assert compute_p10([-50.0, -30.0, -20.0, -10.0, -5.0]) == -42.0
    text = (
        "t: 1.0 TARGET:-23 LUFS M: -24.2 S: -23.5 I: -23.5 LUFS LRA: 0.0 LU\n"
        "t: 2.0 TARGET:-23 LUFS M: -25.0 S: -24.1 I: -23.8 LUFS LRA: 0.1 LU"
    )
    vals = parse_ebur128_short_term(text)
    assert vals == [-23.5, -24.1]
    assert compute_p10(vals) == -24.04
