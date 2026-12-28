"""Production UI shell checks."""

from pathlib import Path

from fastapi.testclient import TestClient

from co_scientist.web.app import create_app

STATIC_DIR = Path(__file__).parents[2] / "web" / "static"


def test_app_shell_has_core_screens(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        home = client.get("/")
        settings = client.get("/settings")
        history = client.get("/history")

    assert home.status_code == 200
    html = home.text
    assert "你想研究什么" in html
    assert "开始研究" in html
    assert 'data-lang="zh"' in html
    assert 'data-lang="en"' in html
    assert 'id="goal-form"' in html
    assert 'id="settings-form"' in html
    assert 'id="literature-list"' in html
    assert 'id="hypothesis-list"' in html
    assert "Simulation" not in html
    assert "STATIC DEMO" not in html
    assert settings.status_code == 200
    assert history.status_code == 200


def test_app_fonts_are_served_locally() -> None:
    for font in (
        "inter-latin.woff2",
        "newsreader-latin.woff2",
        "jetbrains-mono-latin.woff2",
    ):
        path = STATIC_DIR / "fonts" / font
        assert path.is_file()
        assert path.stat().st_size > 10_000
