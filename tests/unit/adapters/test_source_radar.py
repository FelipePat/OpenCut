from datetime import UTC, datetime

from core.adapters.scoring.source_radar import (
    SOURCE_RADAR_WEIGHTS,
    evaluate_source_radar,
    normalize_license,
)
from core.domain.enums import InputType
from core.domain.project import Project, ProjectSettings, SourceAsset

NOW = datetime(2026, 12, 1, tzinfo=UTC)


def _project(tmp_path, **overrides) -> Project:
    settings_data = {"rights_license": "own", "rights_channel": "Meu Canal"}
    source_data = {
        "input_type": InputType.YOUTUBE_URL,
        "origin": "https://youtube.com/watch?v=abc",
        "title": "Fonte própria",
        "channel": "Meu Canal",
        "duration_s": 1200.0,
        "video_id": "abc",
    }
    settings_data.update(overrides.pop("settings", {}))
    source_data.update(overrides.pop("source", {}))
    return Project(
        project_id="proj_radar",
        workspace_dir=str(tmp_path),
        source=SourceAsset(**source_data),
        settings=ProjectSettings(**settings_data),
    )


def test_source_radar_clears_own_recent_long_source(tmp_path) -> None:
    project = _project(tmp_path)
    report = evaluate_source_radar(
        project,
        {
            "upload_date": "20261101",
            "view_count": 100_000,
            "channel": "Meu Canal",
        },
        now=NOW,
    )

    assert report.status == "cleared"
    assert report.score >= 70
    assert report.signals.license == 100
    assert report.signals.channel == 100
    assert report.signals.uniqueness == 100
    assert report.license == "own"


def test_source_radar_flags_unknown_short_old_reupload(tmp_path) -> None:
    project = _project(
        tmp_path,
        settings={"rights_license": "", "rights_channel": "Meu Canal"},
        source={
            "title": "Compilado de TikTok",
            "channel": "Outro Canal",
            "duration_s": 60.0,
        },
    )
    report = evaluate_source_radar(project, {"upload_date": "20100101"}, now=NOW)

    flags = " ".join(report.flags).casefold()
    assert report.status == "needs_review"
    assert report.score < 60
    assert "licença" in flags
    assert "curta" in flags
    assert "antiga" in flags
    assert "canal" in flags
    assert "reupload" in flags


def test_source_radar_respects_local_file(tmp_path) -> None:
    project = _project(
        tmp_path,
        settings={"rights_license": "permission", "rights_channel": ""},
        source={
            "input_type": InputType.LOCAL_FILE,
            "origin": "C:/videos/fonte.mp4",
            "local_video_path": "C:/videos/fonte.mp4",
            "channel": None,
        },
    )
    report = evaluate_source_radar(project, None, now=NOW)

    assert report.signals.channel == 70
    assert report.signals.metadata == 40


def test_normalize_license_aliases() -> None:
    assert normalize_license("CC BY 4.0") == "cc-by"
    assert normalize_license("domínio público") == "public-domain"
    assert normalize_license("autorização do autor") == "permission"
    assert normalize_license("próprio") == "own"
    assert normalize_license("") == ""
    assert normalize_license("licença exótica") == "other"


def test_source_radar_weights_sum_to_one() -> None:
    assert abs(sum(SOURCE_RADAR_WEIGHTS.values()) - 1.0) < 1e-9
