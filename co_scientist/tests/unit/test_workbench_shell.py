"""Workbench shell, design-token and static research-view checks."""

from pathlib import Path

from fastapi.testclient import TestClient

from co_scientist.web.app import create_app

STATIC_DIR = Path(__file__).parents[2] / "web" / "static"


def test_workbench_shell_has_the_required_regions(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        response = client.get("/")

    assert response.status_code == 200
    html = response.text

    assert 'data-theme="light"' in html
    for component in (
        "command-bar",
        "telemetry-rail panel-scroll",
        "hypothesis-arena",
        "evidence-inspector",
        "inspector-scroll panel-scroll",
        "telemetry-bar",
    ):
        assert f'class="{component}"' in html

    # Phase 2 contains explicit static demo snapshots, never live claims.
    for content in (
        "Tournament",
        "Evolution",
        "Meta-Review",
        "Reflection",
        "Matchups",
        "Citations",
        "STATIC DEMO",
        "No active events",
        "过程验证约束下的失败轨迹课程",
        "偏差校正的序列推荐与长期价值优化",
        "跨本体操作迁移与闭环动作重规划",
    ):
        assert content in html
    assert 'data-arena-view="tournament"' in html
    assert 'data-arena-view="evolution"' in html
    assert 'data-arena-view="review"' in html
    assert 'class="lineage-graph"' in html
    assert html.count('class="hypothesis-table"') == 3
    assert 'id="workbench-data"' in html


def test_workbench_tokens_cover_both_themes_and_precise_geometry() -> None:
    css = (STATIC_DIR / "workbench.css").read_text(encoding="utf-8")

    assert ':root[data-theme="light"]' in css
    assert ':root[data-theme="dark"]' in css
    for token in (
        "--bg-canvas",
        "--bg-surface",
        "--ink-primary",
        "--accent",
        "--status-pass",
        "--status-warn",
        "--status-pruned",
    ):
        assert css.count(token) >= 3  # Two definitions plus a use or shared token block.
    for rule in (
        "--command-bar-height: 48px",
        "--telemetry-rail-width: 248px",
        "--inspector-width: 400px",
        "--telemetry-bar-height: 28px",
        "--font-sans:",
        "--font-editorial:",
        "--font-mono:",
        "font-variant-numeric: tabular-nums",
        "grid-template-columns: var(--telemetry-rail-width) minmax(0, 1fr) var(--inspector-width)",
    ):
        assert rule in css


def test_long_research_goals_have_bounded_layout_rules() -> None:
    shell = (STATIC_DIR / "workbench.css").read_text(encoding="utf-8")
    views = (STATIC_DIR / "workbench_views.css").read_text(encoding="utf-8")
    live = (STATIC_DIR / "workbench_live.css").read_text(encoding="utf-8")
    assert ".context-value" in shell and "min-width: 0" in shell
    assert "text-overflow: ellipsis" in shell
    assert "-webkit-line-clamp: 4" in views
    assert '[data-rail-domain="live"].rail-snapshot' in views
    assert "#live-session" in live and "padding-right: 24px" in live


def test_workbench_fonts_are_served_locally() -> None:
    for font in (
        "inter-latin.woff2",
        "newsreader-latin.woff2",
        "jetbrains-mono-latin.woff2",
    ):
        path = STATIC_DIR / "fonts" / font
        assert path.is_file()
        assert path.stat().st_size > 10_000
