from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from server.config import BASE_DIR
from server.services import project_service
from server.services.token_service import (
    CLAUDE_MODELS,
    check_budget,
    compare_models,
    count_full_prompt_tokens,
    count_tokens,
    count_tokens_by_section,
    generate_optimization_tips,
    get_project_token_summary,
    get_token_history,
    update_model_preference,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


class TokenCountRequest(BaseModel):
    content: str
    model: str = "claude-sonnet-4-6"


class CompareRequest(BaseModel):
    content: str


class ModelUpdateRequest(BaseModel):
    model: str


# ── Page routes ───────────────────────────────────────────────────────────────

@router.get("/project/{slug}/tokens", response_class=HTMLResponse)
async def token_dashboard(request: Request, slug: str):
    try:
        project = project_service.get_project(slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")
    return templates.TemplateResponse(
        "token_dashboard.html",
        {
            "request": request,
            "project": project.model_dump(),
            "slug": slug,
            "models": CLAUDE_MODELS,
        },
    )


# ── Token counting endpoints ──────────────────────────────────────────────────

@router.post("/api/tokens/count")
async def api_count_tokens(body: TokenCountRequest):
    return count_tokens(body.content, body.model)


@router.post("/api/tokens/count/sections")
async def api_count_sections(body: TokenCountRequest):
    return count_tokens_by_section(body.content, body.model)


@router.post("/api/tokens/compare")
async def api_compare_models(body: CompareRequest):
    return compare_models(body.content)


@router.get("/api/tokens/models")
async def api_list_models():
    return CLAUDE_MODELS


# ── Phase token endpoints ─────────────────────────────────────────────────────

@router.get("/api/projects/{slug}/phases/{phase_id}/tokens")
async def api_phase_tokens(
    slug: str,
    phase_id: str,
    model: str = Query(default="claude-sonnet-4-6"),
):
    try:
        return count_full_prompt_tokens(slug, phase_id, model)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/phases/{phase_id}/tokens/budget")
async def api_check_budget(
    slug: str,
    phase_id: str,
    model: str = Query(default="claude-sonnet-4-6"),
):
    try:
        return check_budget(slug, phase_id, model)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/phases/{phase_id}/tokens/history")
async def api_token_history(slug: str, phase_id: str):
    try:
        return get_token_history(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── Project-level endpoints ───────────────────────────────────────────────────

@router.get("/api/projects/{slug}/tokens/summary")
async def api_project_token_summary(
    slug: str,
    model: str = Query(default="claude-sonnet-4-6"),
):
    try:
        summary = get_project_token_summary(slug, model)
        tips = generate_optimization_tips(summary)
        summary["optimization_tips"] = tips
        return summary
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/api/projects/{slug}/settings/model")
async def api_update_model(slug: str, body: ModelUpdateRequest):
    try:
        return update_model_preference(slug, body.model)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
