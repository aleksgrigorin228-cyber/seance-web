"""FastAPI application: pages and the stateless JSON API."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .analysis.graph import render_graph
from .analysis.validator import validate
from .dsl.errors import Issue, StorySyntaxError, has_errors
from .dsl.parser import parse
from .engine.runtime import Runtime
from .engine.state import GameState

BASE_DIR = Path(__file__).resolve().parent
STORIES_DIR = BASE_DIR / "stories"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

MAX_SOURCE_LENGTH = 200_000
_NAME_RE = re.compile(r"^[a-z0-9_-]+$")

app = FastAPI(title="Séance Web", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


class SourcePayload(BaseModel):
    source: str = Field(min_length=1, max_length=MAX_SOURCE_LENGTH)


class StepPayload(SourcePayload):
    state: dict[str, Any]
    choice_index: int = Field(ge=0)


# --------------------------------------------------------------------------- utils
def _demo_path(name: str) -> Path:
    if not _NAME_RE.match(name):
        raise HTTPException(status_code=404, detail="история не найдена")
    path = STORIES_DIR / f"{name}.story"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="история не найдена")
    return path


def _read_story(name: str) -> str:
    try:
        return _demo_path(name).read_text(encoding="utf-8")
    except OSError as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=500, detail="не удалось прочитать историю") from exc


def _demo_names() -> list[str]:
    return sorted(path.stem for path in STORIES_DIR.glob("*.story"))


def _issues_payload(issues: list[Issue]) -> list[dict[str, Any]]:
    return [
        {
            "level": issue.level,
            "line": issue.line or 0,
            "message": issue.message,
            "node": issue.node_id,
        }
        for issue in issues
    ]


def _syntax_issue(exc: StorySyntaxError) -> dict[str, Any]:
    return {
        "level": "error",
        "line": exc.line or 0,
        "message": exc.message,
        "node": None,
    }


def _parse_story(source: str):
    return parse(source, source="story")


def _story_for_play(source: str):
    """Parse a story and reject it when blocking issues are found."""

    try:
        story = _parse_story(source)
    except StorySyntaxError as exc:
        raise HTTPException(
            status_code=400,
            detail={"ok": False, "issues": [_syntax_issue(exc)]},
        ) from exc
    issues = validate(story)
    if has_errors(issues):
        raise HTTPException(
            status_code=400,
            detail={"ok": False, "issues": _issues_payload(issues)},
        )
    return story


def _meta(story) -> dict[str, Any]:
    return {
        "title": story.metadata.get("title") or "Без названия",
        "author": story.metadata.get("author") or "Неизвестный автор",
        "nodes": len(story.nodes),
        "endings": len(story.endings()),
        "start": story.start,
    }


# --------------------------------------------------------------------------- pages
@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    stories: list[dict[str, Any]] = []
    for name in _demo_names():
        try:
            story = _parse_story(_read_story(name))
        except StorySyntaxError:
            continue
        stories.append({"name": name, **_meta(story)})
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"stories": stories},
    )


@app.get("/play/{story_name}", response_class=HTMLResponse)
def play_page(request: Request, story_name: str) -> HTMLResponse:
    if story_name == "custom":
        payload = {"name": "custom", "source": "", "title": "Своя история"}
        return templates.TemplateResponse(
            request=request,
            name="play.html",
            context={"name": "custom", "title": "Своя история", "payload": payload},
        )
    source = _read_story(story_name)
    try:
        story = _parse_story(source)
    except StorySyntaxError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    title = story.metadata.get("title") or "Séance"
    payload = {"name": story_name, "source": source, "title": title}
    return templates.TemplateResponse(
        request=request,
        name="play.html",
        context={"name": story_name, "title": title, "payload": payload},
    )


@app.get("/graph/{story_name}", response_class=HTMLResponse)
def graph_page(request: Request, story_name: str) -> HTMLResponse:
    if story_name == "custom":
        payload = {"name": "custom", "source": "", "title": "Своя история"}
        return templates.TemplateResponse(
            request=request,
            name="graph.html",
            context={"name": "custom", "title": "Своя история", "ascii": "", "payload": payload},
        )
    source = _read_story(story_name)
    try:
        story = _parse_story(source)
    except StorySyntaxError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    title = story.metadata.get("title") or "Séance"
    payload = {"name": story_name, "source": source, "title": title}
    return templates.TemplateResponse(
        request=request,
        name="graph.html",
        context={
            "name": story_name,
            "title": title,
            "ascii": render_graph(story),
            "payload": payload,
        },
    )


# ----------------------------------------------------------------------------- api
@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/stories")
def api_stories() -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for name in _demo_names():
        try:
            story = _parse_story(_read_story(name))
        except StorySyntaxError:
            continue
        result.append({"name": name, **_meta(story)})
    return result


@app.post("/api/validate")
def api_validate(payload: SourcePayload) -> dict[str, Any]:
    try:
        story = _parse_story(payload.source)
    except StorySyntaxError as exc:
        return {"ok": False, "issues": [_syntax_issue(exc)]}
    issues = validate(story)
    return {"ok": not has_errors(issues), "issues": _issues_payload(issues)}


@app.post("/api/graph")
def api_graph(payload: SourcePayload) -> dict[str, str]:
    try:
        story = _parse_story(payload.source)
    except StorySyntaxError as exc:
        raise HTTPException(
            status_code=400,
            detail={"ok": False, "issues": [_syntax_issue(exc)]},
        ) from exc
    return {"ascii": render_graph(story)}


@app.post("/api/play/start")
def api_play_start(payload: SourcePayload) -> dict[str, Any]:
    story = _story_for_play(payload.source)
    return Runtime(story).start()


@app.post("/api/play/step")
def api_play_step(payload: StepPayload) -> dict[str, Any]:
    story = _story_for_play(payload.source)
    try:
        state = GameState.from_payload(payload.state)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"ok": False, "error": str(exc)},
        ) from exc
    if state.current_node not in story.nodes:
        raise HTTPException(
            status_code=400,
            detail={"ok": False, "error": f"узел '{state.current_node}' не существует"},
        )
    try:
        runtime = Runtime(story, state)
        return runtime.step(payload.choice_index)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"ok": False, "error": str(exc)},
        ) from exc


if __name__ == "__main__":  # pragma: no cover - convenience for local runs
    import os

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000")),
        reload=False,
    )
