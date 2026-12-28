"""Auth, isolation, history CRUD, settings, and i18n contracts."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from co_scientist.web.app import create_app


def _register(client: TestClient, email: str = "ada@lab.edu", password: str = "correcthorse") -> dict:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "display_name": "Ada"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _save_key(client: TestClient) -> None:
    response = client.put(
        "/api/settings",
        json={"provider": "openrouter", "model": "anthropic/claude-sonnet-4.6", "api_key": "sk-test-key-1234"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["has_key"] is True
    assert "sk-test-key-1234" not in response.text
    assert body["key_hint"].endswith("1234")


def test_register_login_me_logout(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        assert client.get("/api/auth/me").status_code == 401
        user = _register(client)
        assert user["email"] == "ada@lab.edu"
        me = client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json()["display_name"] == "Ada"
        client.post("/api/auth/logout")
        assert client.get("/api/auth/me").status_code == 401
        login = client.post("/api/auth/login", json={"email": "ada@lab.edu", "password": "correcthorse"})
        assert login.status_code == 200
        bad = client.post("/api/auth/login", json={"email": "ada@lab.edu", "password": "wrong-password"})
        assert bad.status_code == 401


def test_settings_never_echo_plaintext_key(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        _register(client)
        _save_key(client)
        settings = client.get("/api/settings")
        assert settings.status_code == 200
        assert "sk-test-key-1234" not in settings.text
        cleared = client.post("/api/settings/clear-key")
        assert cleared.json()["has_key"] is False


def test_runs_require_auth_and_isolate_users(tmp_cfg) -> None:
    run_session = AsyncMock(return_value="ses")
    with patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session), TestClient(create_app(tmp_cfg)) as client:
        assert client.get("/api/runs").status_code == 401
        _register(client, "one@lab.edu")
        _save_key(client)
        created = client.post("/api/runs", json={"goal": "Credit assignment in tool-use agents", "language": "zh"})
        assert created.status_code == 201, created.text
        run_id = created.json()["id"]
        listed = client.get("/api/runs").json()["runs"]
        assert listed[0]["id"] == run_id
        client.post("/api/auth/logout")
        _register(client, "two@lab.edu")
        assert client.get("/api/runs").json()["runs"] == []
        assert client.get(f"/api/runs/{run_id}").status_code == 404


def test_history_rename_pin_search_delete_and_language(tmp_cfg) -> None:
    run_session = AsyncMock(return_value="ses")
    with patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session), TestClient(create_app(tmp_cfg)) as client:
        _register(client)
        _save_key(client)
        created = client.post(
            "/api/runs",
            json={"goal": "Gut microbiome metabolites and depression", "language": "en", "depth": "brief"},
        )
        run_id = created.json()["id"]
        renamed = client.patch(f"/api/runs/{run_id}", json={"title": "Microbiome study"})
        assert renamed.status_code == 200
        pinned = client.post(f"/api/runs/{run_id}/pin", json={"pinned": True})
        assert pinned.json()["pinned"] is True
        found = client.get("/api/runs", params={"q": "Microbiome"}).json()["runs"]
        assert found and found[0]["title"] == "Microbiome study"
        snap = client.get(f"/api/runs/{run_id}").json()
        assert snap["language"] == "en"
        deleted = client.delete(f"/api/runs/{run_id}")
        assert deleted.status_code == 200
        assert client.get("/api/runs").json()["runs"] == []
        kwargs = run_session.await_args.kwargs
        assert kwargs["n_initial"] == 2


def test_create_run_requires_api_key(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        _register(client)
        response = client.post("/api/runs", json={"goal": "A real research question"})
        assert response.status_code == 400
