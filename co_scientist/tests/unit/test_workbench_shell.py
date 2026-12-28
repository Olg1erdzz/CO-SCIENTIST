"""SPA shell and local font checks."""

from pathlib import Path

from fastapi.testclient import TestClient

from co_scientist.web.app import SPA_DIR, create_app

STATIC_DIR = Path(__file__).parents[2] / "web" / "static"


def test_spa_index_is_served_when_built(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        response = client.get("/")
    if (SPA_DIR / "index.html").is_file():
        assert response.status_code == 200
        assert "Co-Scientist" in response.text
        assert 'id="root"' in response.text
    else:
        assert response.status_code == 503


def test_healthz(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        assert client.get("/healthz").json() == {"ok": True}


def test_workbench_fonts_are_served_locally() -> None:
    for font in (
        "inter-latin.woff2",
        "newsreader-latin.woff2",
        "jetbrains-mono-latin.woff2",
    ):
        path = STATIC_DIR / "fonts" / font
        assert path.is_file()
        assert path.stat().st_size > 10_000
