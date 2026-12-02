"""FastAPI endpoint tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

STORIES_DIR = Path(__file__).resolve().parents[1] / "app" / "stories"
DEMO_NAMES = ["escape_mansion", "space_station", "minimal"]

client = TestClient(app)

MINIMAL_SOURCE = (STORIES_DIR / "minimal.story").read_text(encoding="utf-8")


def demo_source(name: str) -> str:
    return (STORIES_DIR / f"{name}.story").read_text(encoding="utf-8")


def test_index_page_renders() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Séance" in response.text
    assert "Демо-истории" in response.text


def test_healthz() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_static_css_is_served() -> None:
    response = client.get("/static/style.css")
    assert response.status_code == 200
    assert "--accent" in response.text


def test_stories_endpoint_lists_demos() -> None:
    response = client.get("/api/stories")
    assert response.status_code == 200
    data = response.json()
    names = {story["name"] for story in data}
    assert set(DEMO_NAMES) <= names
    assert all(story["nodes"] > 0 for story in data)
    assert all(story["endings"] > 0 for story in data)


@pytest.mark.parametrize("name", DEMO_NAMES)
def test_demo_story_page_and_validation(name: str) -> None:
    page = client.get(f"/play/{name}")
    assert page.status_code == 200

    response = client.post("/api/validate", json={"source": demo_source(name)})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["issues"] == []


def test_validate_syntax_error_has_line() -> None:
    source = "@start intro\n=== intro\n> Broken choice\n"
    response = client.post("/api/validate", json={"source": source})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert data["issues"][0]["line"] == 3


def test_validate_dead_end_reports_error() -> None:
    source = "@start intro\n=== intro\nJust text.\n"
    data = client.post("/api/validate", json={"source": source}).json()
    assert data["ok"] is False
    assert any("тупик" in issue["message"] for issue in data["issues"])


def test_graph_endpoint_returns_ascii() -> None:
    response = client.post("/api/graph", json={"source": demo_source("escape_mansion")})
    assert response.status_code == 200
    ascii_graph = response.json()["ascii"]
    assert "intro" in ascii_graph
    assert "safe_open" in ascii_graph
    assert "Слой 0" in ascii_graph


def test_graph_endpoint_rejects_syntax_error() -> None:
    response = client.post("/api/graph", json={"source": "=== broken\n"})
    assert response.status_code == 400


def test_graph_page_renders() -> None:
    response = client.get("/graph/minimal")
    assert response.status_code == 200
    assert "minimal" in response.text
    assert "Слой 0" in response.text


def test_play_start_returns_first_node() -> None:
    response = client.post("/api/play/start", json={"source": MINIMAL_SOURCE})
    assert response.status_code == 200
    data = response.json()
    assert data["node"] == "start"
    assert "Комната" in data["text"]
    assert len(data["choices"]) == 1
    assert data["state"]["variables"] == {"visited": True}
    assert data["ending"] is None


def test_play_step_walks_to_ending() -> None:
    start = client.post("/api/play/start", json={"source": MINIMAL_SOURCE}).json()
    first = client.post(
        "/api/play/step",
        json={
            "source": MINIMAL_SOURCE,
            "state": start["state"],
            "choice_index": 0,
        },
    ).json()
    assert first["node"] == "hall"
    assert len(first["choices"]) == 1

    final = client.post(
        "/api/play/step",
        json={
            "source": MINIMAL_SOURCE,
            "state": first["state"],
            "choice_index": 0,
        },
    ).json()
    assert final["ending"] == "good_ending"
    assert final["choices"] == []


def test_play_step_rejects_invalid_choice() -> None:
    start = client.post("/api/play/start", json={"source": MINIMAL_SOURCE}).json()
    response = client.post(
        "/api/play/step",
        json={
            "source": MINIMAL_SOURCE,
            "state": start["state"],
            "choice_index": 99,
        },
    )
    assert response.status_code == 400


def test_play_step_rejects_bad_state() -> None:
    response = client.post(
        "/api/play/step",
        json={
            "source": MINIMAL_SOURCE,
            "state": {"variables": [], "inventory": [], "current_node": "start"},
            "choice_index": 0,
        },
    )
    assert response.status_code == 400


def test_play_start_rejects_invalid_story() -> None:
    response = client.post("/api/play/start", json={"source": "@start a\n=== a\nText.\n"})
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["ok"] is False
    assert detail["issues"]


def test_play_custom_page_renders() -> None:
    response = client.get("/play/custom")
    assert response.status_code == 200
    assert 'window.SEANCE_STORY' in response.text


def test_unknown_story_returns_404() -> None:
    assert client.get("/play/does-not-exist").status_code == 404
    assert client.get("/graph/does-not-exist").status_code == 404


def test_validate_rejects_empty_source() -> None:
    response = client.post("/api/validate", json={"source": ""})
    assert response.status_code == 422
