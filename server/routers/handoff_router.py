from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.requests import Request

from server.config import BASE_DIR
from server.services import handoff_service
from server.services.project_service import get_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


# ── Request models ────────────────────────────────────────────────────────────

class CreateHandoffRequest(BaseModel):
    trigger_reason: str = "manual"
    active_phase_id: Optional[str] = None
    active_task: Optional[str] = None
    notes: Optional[str] = None
    model: str = "claude-sonnet-4-6"
    include_completed_summaries: bool = True


class StartSessionRequest(BaseModel):
    model_config = {"protected_namespaces": ()}

    session_name: Optional[str] = None
    agent_type: str = "claude_code"
    model_used: Optional[str] = None


class UpdateSessionRequest(BaseModel):
    phase_id: str
    commit_hash: Optional[str] = None


# ── Page routes ───────────────────────────────────────────────────────────────

@router.get("/project/{slug}/handoff", response_class=HTMLResponse)
def handoff_create_page(request: Request, slug: str):
    try:
        project = get_project(slug)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return templates.TemplateResponse(
        "handoff.html",
        {"request": request, "project": project, "slug": slug, "handoff": None},
    )


@router.get("/project/{slug}/handoff/{handoff_id}", response_class=HTMLResponse)
def handoff_view_page(request: Request, slug: str, handoff_id: int):
    try:
        project = get_project(slug)
        handoff = handoff_service.get_handoff(slug, handoff_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return templates.TemplateResponse(
        "handoff.html",
        {"request": request, "project": project, "slug": slug,
         "handoff": handoff, "handoff_id": handoff_id},
    )


@router.get("/project/{slug}/sessions", response_class=HTMLResponse)
def sessions_page(request: Request, slug: str):
    try:
        project = get_project(slug)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return templates.TemplateResponse(
        "handoff.html",
        {"request": request, "project": project, "slug": slug,
         "handoff": None, "view": "sessions"},
    )


# ── API: Handoff generation ───────────────────────────────────────────────────

@router.post("/api/projects/{slug}/handoff")
def api_create_handoff(slug: str, body: CreateHandoffRequest):
    try:
        result = handoff_service.create_handoff(
            slug,
            trigger_reason=body.trigger_reason,
            active_phase_id=body.active_phase_id,
            active_task=body.active_task,
            notes=body.notes,
            model=body.model,
        )
        return result
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/projects/{slug}/handoff/preview")
def api_preview_handoff(
    slug: str,
    active_phase_id: Optional[str] = Query(None),
    active_task: Optional[str] = Query(None),
    model: str = Query("claude-sonnet-4-6"),
    include_completed_summaries: bool = Query(True),
):
    try:
        transition = handoff_service.generate_transition_document(
            slug, "manual", active_phase_id, active_task
        )
        resumable = handoff_service.generate_resumable_prompt(
            slug, active_phase_id, active_task, include_completed_summaries, model
        )
        compact = None
        if active_phase_id:
            try:
                compact = handoff_service.generate_compact_resumable(slug, active_phase_id, model)
            except Exception:
                pass
        return {
            "transition": transition,
            "resumable_full": resumable,
            "resumable_compact": compact,
            "is_preview": True,
        }
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/projects/{slug}/handoffs")
def api_list_handoffs(slug: str):
    try:
        return handoff_service.list_handoffs(slug)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/handoff/{handoff_id}")
def api_get_handoff(slug: str, handoff_id: int):
    try:
        return handoff_service.get_handoff(slug, handoff_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/handoff/{handoff_id}/transition")
def api_get_transition_doc(slug: str, handoff_id: int):
    try:
        h = handoff_service.get_handoff(slug, handoff_id)
        return {"document": h["transition_doc"], "token_count": h["transition_tokens"]}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/handoff/{handoff_id}/resumable")
def api_get_resumable(slug: str, handoff_id: int):
    try:
        h = handoff_service.get_handoff(slug, handoff_id)
        return {"prompt": h["resumable_prompt"], "token_count": h["resumable_tokens"]}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/handoff/{handoff_id}/compact")
def api_get_compact(slug: str, handoff_id: int, model: str = Query("claude-sonnet-4-6")):
    try:
        h = handoff_service.get_handoff(slug, handoff_id)
        active_phase = h.get("active_phase_str")
        if not active_phase:
            raise HTTPException(status_code=400, detail="No active phase in this handoff to generate compact prompt")
        result = handoff_service.generate_compact_resumable(slug, active_phase, model)
        return result
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/handoff/{handoff_id}/export/transition.md")
def api_export_transition(slug: str, handoff_id: int):
    try:
        h = handoff_service.get_handoff(slug, handoff_id)
        return Response(
            content=h["transition_doc"],
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="handoff-{handoff_id}-transition.md"'},
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/handoff/{handoff_id}/export/resumable.md")
def api_export_resumable(slug: str, handoff_id: int):
    try:
        h = handoff_service.get_handoff(slug, handoff_id)
        return Response(
            content=h["resumable_prompt"],
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="handoff-{handoff_id}-resumable.md"'},
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── API: Quick resume (no save) ───────────────────────────────────────────────

@router.get("/api/projects/{slug}/resume")
def api_quick_resume(
    slug: str,
    phase_id: Optional[str] = Query(None),
    compact: bool = Query(False),
    model: str = Query("claude-sonnet-4-6"),
    include_completed_summaries: bool = Query(True),
):
    try:
        if compact and phase_id:
            return handoff_service.generate_compact_resumable(slug, phase_id, model)
        return handoff_service.generate_resumable_prompt(
            slug, phase_id, None, include_completed_summaries, model
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Agent sessions ───────────────────────────────────────────────────────

@router.post("/api/projects/{slug}/sessions")
def api_start_session(slug: str, body: StartSessionRequest):
    try:
        return handoff_service.start_agent_session(
            slug, body.session_name, body.agent_type, body.model_used
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/api/projects/{slug}/sessions/current")
def api_update_session(slug: str, body: UpdateSessionRequest):
    try:
        return handoff_service.update_session_progress(slug, body.phase_id, body.commit_hash)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/sessions")
def api_get_sessions(slug: str, limit: int = Query(10)):
    try:
        return handoff_service.get_agent_sessions(slug, limit)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/sessions/timeline")
def api_get_timeline(slug: str):
    try:
        return handoff_service.get_session_timeline(slug)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/sessions/active")
def api_get_active_session(slug: str):
    try:
        session = handoff_service.get_active_session(slug)
        return session or {}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
