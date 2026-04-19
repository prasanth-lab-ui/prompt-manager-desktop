from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from typing import Optional

from server.config import BASE_DIR
from server.services import prompt_service
from server.services.project_service import get_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


# ── Page route ────────────────────────────────────────────────────────────────

@router.get("/project/{slug}/phase/{phase_id}/edit", response_class=HTMLResponse)
async def editor_page(request: Request, slug: str, phase_id: str):
    try:
        project = get_project(slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")

    phase = next((p for p in project.phases if p.id == phase_id), None)
    if phase is None:
        raise HTTPException(status_code=404, detail="Phase not found")

    prompt_data = prompt_service.get_prompt(slug, phase_id)

    return templates.TemplateResponse(
        "editor.html",
        {
            "request": request,
            "project": project,
            "slug": slug,
            "phase": phase,
            "phase_id": phase_id,
            "prompt": prompt_data,
        },
    )


# ── API routes ────────────────────────────────────────────────────────────────

@router.get("/api/projects/{slug}/phases/{phase_id}/prompt")
async def get_prompt(slug: str, phase_id: str):
    try:
        return prompt_service.get_prompt(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


class SavePromptRequest(BaseModel):
    content: str
    commit_message: Optional[str] = None
    should_commit: bool = False


@router.put("/api/projects/{slug}/phases/{phase_id}/prompt")
async def save_prompt(slug: str, phase_id: str, body: SavePromptRequest):
    try:
        return prompt_service.save_prompt(
            slug, phase_id, body.content, body.commit_message, body.should_commit
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


class TemplateRequest(BaseModel):
    template_type: str


@router.post("/api/projects/{slug}/phases/{phase_id}/prompt/template")
async def create_from_template(slug: str, phase_id: str, body: TemplateRequest):
    try:
        return prompt_service.create_prompt_from_template(
            slug, phase_id, body.template_type
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/phases/{phase_id}/prompt/colors")
async def get_prompt_colors(slug: str, phase_id: str):
    try:
        data = prompt_service.get_prompt(slug, phase_id)
        return prompt_service.parse_ui_details(data["raw"])
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/api/projects/{slug}/phases/{phase_id}/prompt/inject-context")
async def inject_context(slug: str, phase_id: str):
    try:
        return prompt_service.inject_project_context(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
