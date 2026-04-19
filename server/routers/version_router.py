from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from server.config import BASE_DIR
from server.services import version_service
from server.services.project_service import get_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


# ── Page routes ───────────────────────────────────────────────────────────────

@router.get("/project/{slug}/phase/{phase_id}/history", response_class=HTMLResponse)
async def history_page(request: Request, slug: str, phase_id: str):
    try:
        project = get_project(slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")
    phase = next((p for p in project.phases if p.id == phase_id), None)
    if phase is None:
        raise HTTPException(status_code=404, detail="Phase not found")
    history = version_service.get_history(slug, phase_id, limit=50)
    return templates.TemplateResponse(
        "history.html",
        {
            "request": request,
            "project": project.model_dump(),
            "slug": slug,
            "phase_id": phase_id,
            "phase": phase.model_dump(),
            "history": history,
        },
    )


@router.get("/project/{slug}/diff", response_class=HTMLResponse)
async def diff_page(
    request: Request,
    slug: str,
    old: str = Query(""),
    new: str = Query(""),
    phase_id: str = Query(""),
):
    if not old or not new:
        raise HTTPException(status_code=400, detail="old and new query params required")
    try:
        if new == "working":
            diff_data = version_service.compare_with_working(slug, phase_id)
        else:
            diff_data = version_service.get_diff(slug, old, new)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    try:
        project = get_project(slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")
    return templates.TemplateResponse(
        "diff.html",
        {
            "request": request,
            "project": project.model_dump(),
            "slug": slug,
            "phase_id": phase_id,
            "old_hash": old,
            "new_hash": new,
            "diff": diff_data,
        },
    )


# ── Commit API ────────────────────────────────────────────────────────────────

class CreateCommitRequest(BaseModel):
    content: str
    message: Optional[str] = None
    scope: str = "prompt"


@router.post("/api/projects/{slug}/phases/{phase_id}/commits")
async def create_commit(slug: str, phase_id: str, body: CreateCommitRequest):
    try:
        return version_service.create_commit(slug, phase_id, body.content, body.message, body.scope)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/projects/{slug}/phases/{phase_id}/commits")
async def get_phase_history(
    slug: str,
    phase_id: str,
    branch: str = "main",
    limit: int = 50,
    offset: int = 0,
):
    try:
        return version_service.get_history(slug, phase_id, branch, limit, offset)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/commits")
async def get_project_history(
    slug: str,
    branch: str = "main",
    limit: int = 50,
    offset: int = 0,
):
    try:
        return version_service.get_history(slug, None, branch, limit, offset)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/commits/{hash}/content")
async def get_snapshot_content(slug: str, hash: str):
    try:
        content = version_service.get_snapshot_content(slug, hash)
        return {"hash": hash, "content": content}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/commits/{hash}")
async def get_commit(slug: str, hash: str):
    try:
        return version_service.get_commit(slug, hash)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── Diff API ──────────────────────────────────────────────────────────────────

@router.get("/api/projects/{slug}/diff")
async def get_diff(slug: str, old: str = Query(...), new: str = Query(...)):
    try:
        return version_service.get_diff(slug, old, new)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/phases/{phase_id}/diff/working")
async def diff_working(slug: str, phase_id: str):
    try:
        return version_service.compare_with_working(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── Rollback API ──────────────────────────────────────────────────────────────

@router.post("/api/projects/{slug}/phases/{phase_id}/rollback/{hash}")
async def rollback(slug: str, phase_id: str, hash: str):
    try:
        return version_service.rollback(slug, phase_id, hash)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── Tag API ───────────────────────────────────────────────────────────────────

class CreateTagRequest(BaseModel):
    commit_hash: str
    name: str
    message: Optional[str] = None


@router.post("/api/projects/{slug}/tags")
async def create_tag(slug: str, body: CreateTagRequest):
    try:
        return version_service.create_tag(slug, body.commit_hash, body.name, body.message)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/projects/{slug}/tags")
async def list_tags(slug: str):
    try:
        return version_service.list_tags(slug)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/phases/{phase_id}/tags")
async def list_phase_tags(slug: str, phase_id: str):
    try:
        return version_service.list_tags(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/api/projects/{slug}/tags/{tag_name}")
async def delete_tag(slug: str, tag_name: str):
    deleted = version_service.delete_tag(slug, tag_name)
    if not deleted:
        raise HTTPException(status_code=404, detail="Tag not found")
    return {"deleted": True}


@router.get("/api/projects/{slug}/tags/{tag_name}/commit")
async def get_commit_by_tag(slug: str, tag_name: str):
    try:
        return version_service.get_commit_by_tag(slug, tag_name)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── Version summary ───────────────────────────────────────────────────────────

@router.get("/api/projects/{slug}/version-summary")
async def version_summary(slug: str):
    try:
        return version_service.get_version_summary(slug)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
