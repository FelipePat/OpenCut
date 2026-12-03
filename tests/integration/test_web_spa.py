from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app


@pytest.fixture()
def spa_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    assets = dist / "assets"
    assets.mkdir()
    (dist / "index.html").write_text(
        '<!doctype html><div id="root">OpenCut SPA</div>',
        encoding="utf-8",
    )
    (assets / "app.js").write_text("console.log('spa');", encoding="utf-8")
    monkeypatch.setattr(web_app, "FRONTEND_DIST", dist)
    with TestClient(web_app.app) as client:
        yield client, dist


def test_spa_serves_index_and_assets(spa_client) -> None:
    client, _ = spa_client

    assert "OpenCut SPA" in client.get("/app").text
    assert "OpenCut SPA" in client.get("/app/").text
    assert "OpenCut SPA" in client.get("/app/projects").text
    assert "OpenCut SPA" in client.get("/app/editor?project=demo").text
    asset = client.get("/app/assets/app.js")
    assert asset.status_code == 200
    assert "console.log" in asset.text


def test_spa_reports_missing_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(web_app, "FRONTEND_DIST", tmp_path / "missing-dist")
    with TestClient(web_app.app) as client:
        response = client.get("/app")
        assert response.status_code == 503
        assert "npm run build" in response.json()["detail"]
        assert client.get("/app/projects").status_code == 503
