from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.requests import Request

from server.config import BASE_DIR
from server.services import review_service
from server.services.prompt_service import get_prompt
from server.services.project_service import get_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


# ── Request models ────────────────────────────────────────────────────────────

class EnhanceRequest(BaseModel):
    instructions: Optional[str] = None


class OptimizeRequest(BaseModel):
    target_reduction: Optional[int] = None
    instructions: Optional[str] = None


class DetailUIRequest(BaseModel):
    design_framework: Optional[str] = None
    instructions: Optional[str] = None


class ApplyReviewRequest(BaseModel):
    action: str
    mode: str  # "accept_all" | "accept_sections" | "reject"
    improved_content: Optional[str] = None
    original_content: Optional[str] = None
    selections: Optional[dict] = None
    commit_message: Optional[str] = None
    review_id: Optional[int] = None


# ── Page route ────────────────────────────────────────────────────────────────

@router.get("/project/{slug}/phase/{phase_id}/review", response_class=HTMLResponse)
def review_page(request: Request, slug: str, phase_id: str):
    try:
        project = get_project(slug)
        prompt_data = get_prompt(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    phase = next((p for p in project.phases if p.id == phase_id), None)
    if not phase:
        raise HTTPException(status_code=404, detail=f"Phase '{phase_id}' not found")

    return templates.TemplateResponse(
        "review.html",
        {
            "request": request,
            "project": project,
            "slug": slug,
            "phase": phase,
            "phase_id": phase_id,
            "prompt": prompt_data,
        },
    )


# ── Review action routes ──────────────────────────────────────────────────────

@router.post("/api/projects/{slug}/phases/{phase_id}/review/enhance")
def enhance(slug: str, phase_id: str, body: EnhanceRequest,
            x_api_key: str = Header(None, alias="X-Api-Key")):
    if not x_api_key:
        raise HTTPException(status_code=400, detail="X-Api-Key header is required")
    try:
        return review_service.enhance_prompt(slug, phase_id, x_api_key, body.instructions)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.post("/api/projects/{slug}/phases/{phase_id}/review/optimize")
def optimize(slug: str, phase_id: str, body: OptimizeRequest,
             x_api_key: str = Header(None, alias="X-Api-Key")):
    if not x_api_key:
        raise HTTPException(status_code=400, detail="X-Api-Key header is required")
    try:
        return review_service.optimize_prompt(slug, phase_id, x_api_key,
                                               body.target_reduction, body.instructions)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.post("/api/projects/{slug}/phases/{phase_id}/review/detail-ui")
def detail_ui(slug: str, phase_id: str, body: DetailUIRequest,
              x_api_key: str = Header(None, alias="X-Api-Key")):
    if not x_api_key:
        raise HTTPException(status_code=400, detail="X-Api-Key header is required")
    try:
        return review_service.detail_ui_prompt(slug, phase_id, x_api_key,
                                                body.design_framework, body.instructions)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.post("/api/projects/{slug}/phases/{phase_id}/review/apply")
def apply_review(slug: str, phase_id: str, body: ApplyReviewRequest):
    try:
        return review_service.apply_review(
            slug, phase_id,
            body.action, body.mode,
            body.improved_content, body.original_content,
            body.selections, body.commit_message, body.review_id,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/projects/{slug}/review/history")
def review_history(slug: str, phase_id: Optional[str] = None):
    try:
        return review_service.get_review_history(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/review/cost-summary")
def cost_summary(slug: str):
    try:
        return review_service.get_cost_summary(slug)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
