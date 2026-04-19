from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.requests import Request

from server.config import BASE_DIR
from server.services import story_service
from server.services.prompt_service import get_prompt
from server.services.project_service import get_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


class SaveStoryRequest(BaseModel):
    content: str


# ── Page route ────────────────────────────────────────────────────────────────

@router.get("/project/{slug}/phase/{phase_id}/story", response_class=HTMLResponse)
def story_viewer_page(request: Request, slug: str, phase_id: str):
    try:
        project = get_project(slug)
        prompt_data = get_prompt(slug, phase_id)
        story_data = story_service.get_story(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    phase = next((p for p in project.phases if p.id == phase_id), None)
    if not phase:
        raise HTTPException(status_code=404, detail=f"Phase '{phase_id}' not found")

    return templates.TemplateResponse(
        "story_viewer.html",
        {
            "request": request,
            "project": project,
            "slug": slug,
            "phase": phase,
            "phase_id": phase_id,
            "story": story_data,
            "prompt": prompt_data,
        },
    )


# ── API routes ────────────────────────────────────────────────────────────────

@router.get("/api/projects/{slug}/phases/{phase_id}/story")
def get_story(slug: str, phase_id: str):
    try:
        return story_service.get_story(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/api/projects/{slug}/phases/{phase_id}/story")
def save_story(slug: str, phase_id: str, body: SaveStoryRequest):
    try:
        return story_service.save_story(slug, phase_id, body.content)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/api/projects/{slug}/phases/{phase_id}/story/generate")
def generate_story(
    slug: str,
    phase_id: str,
    x_api_key: str = Header(None, alias="X-Api-Key"),
):
    if not x_api_key:
        raise HTTPException(status_code=400, detail="X-Api-Key header required")
    try:
        return story_service.generate_story(slug, phase_id, x_api_key)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.post("/api/projects/{slug}/phases/{phase_id}/story/regenerate")
def regenerate_story(
    slug: str,
    phase_id: str,
    x_api_key: str = Header(None, alias="X-Api-Key"),
):
    if not x_api_key:
        raise HTTPException(status_code=400, detail="X-Api-Key header required")
    try:
        return story_service.regenerate_story(slug, phase_id, x_api_key)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/api/projects/{slug}/stories/status")
def get_story_status(slug: str):
    return story_service.get_story_status_for_project(slug)
