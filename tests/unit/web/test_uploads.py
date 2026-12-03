from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile

from web.uploads import copy_upload_limited, validate_source_url, validate_upload_filename


def _upload(name: str, data: bytes = b"conteudo") -> UploadFile:
    return UploadFile(filename=name, file=BytesIO(data))


def test_validate_source_url_accepts_http_links() -> None:
    assert validate_source_url(" https://youtu.be/abc ") == "https://youtu.be/abc"


@pytest.mark.parametrize(
    "value",
    [
        "[https://youtu.be/abc](https://youtu.be/abc)",
        "youtu.be/abc",
        "ftp://youtu.be/abc",
    ],
)
def test_validate_source_url_rejects_invalid_links(value: str) -> None:
    with pytest.raises(HTTPException) as exc:
        validate_source_url(value)
    assert exc.value.status_code == 400


def test_validate_upload_filename_normalizes_extension() -> None:
    name, suffix = validate_upload_filename("Corte.MP4")
    assert name == "Corte.MP4"
    assert suffix == ".mp4"


def test_validate_upload_filename_rejects_unknown_extension() -> None:
    with pytest.raises(HTTPException) as exc:
        validate_upload_filename("roteiro.txt")
    assert exc.value.status_code == 400


def test_copy_upload_limited_removes_partial_file_on_overflow(tmp_path: Path) -> None:
    target = tmp_path / "source" / "upload.mp4"

    with pytest.raises(HTTPException) as exc:
        copy_upload_limited(_upload("video.mp4", b"x" * 11), target, max_bytes=10)

    assert exc.value.status_code == 413
    assert not target.exists()


def test_copy_upload_limited_rejects_empty_file(tmp_path: Path) -> None:
    target = tmp_path / "source" / "upload.mp4"

    with pytest.raises(HTTPException) as exc:
        copy_upload_limited(_upload("video.mp4", b""), target, max_bytes=10)

    assert exc.value.status_code == 400
    assert not target.exists()
