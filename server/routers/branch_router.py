from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from server.config import BASE_DIR
from server.services import branch_service, merge_service
from server.services.project_service import get_project

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


# ── Page routes ───────────────────────────────────────────────────────────────

@router.get("/project/{slug}/phase/{phase_id}/merge", response_class=HTMLResponse)
async def merge_page_phase(
    request: Request,
    slug: str,
    phase_id: str,
    source: str = Query(""),
    target: str = Query("main"),
):
    try:
        project = get_project(slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")
    phase = next((p for p in project.phases if p.id == phase_id), None)
    if phase is None:
        raise HTTPException(status_code=404, detail="Phase not found")

    preview_data = None
    branches = []
    try:
        branches = branch_service.list_branches(slug, phase_id)
        if source:
            preview_data = merge_service.preview_merge(slug, source, target, phase_id)
    except Exception:
        pass

    return templates.TemplateResponse(
        "merge.html",
        {
            "request": request,
            "project": project.model_dump(),
            "slug": slug,
            "phase_id": phase_id,
            "phase": phase.model_dump(),
            "source_branch": source,
            "target_branch": target,
            "preview": preview_data,
            "branches": branches,
            "is_project_level": False,
        },
    )


@router.get("/project/{slug}/merge", response_class=HTMLResponse)
async def merge_page_project(
    request: Request,
    slug: str,
    source: str = Query(""),
    target: str = Query("main"),
):
    try:
        project = get_project(slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")

    branches = []
    try:
        branches = branch_service.list_branches(slug)
    except Exception:
        pass

    return templates.TemplateResponse(
        "merge.html",
        {
            "request": request,
            "project": project.model_dump(),
            "slug": slug,
            "phase_id": "",
            "phase": None,
            "source_branch": source,
            "target_branch": target,
            "preview": None,
            "branches": branches,
            "is_project_level": True,
        },
    )


# ── Branch API ────────────────────────────────────────────────────────────────

class CreateBranchRequest(BaseModel):
    name: str
    phase_id: Optional[str] = None
    from_branch: str = "main"
    from_hash: Optional[str] = None


class SwitchBranchRequest(BaseModel):
    force: bool = False


class RenameBranchRequest(BaseModel):
    new_name: str


class DeleteBranchRequest(BaseModel):
    force: bool = False


@router.post("/api/projects/{slug}/branches")
async def create_branch(slug: str, body: CreateBranchRequest):
    try:
        return branch_service.create_branch(slug, body.name, body.phase_id, body.from_branch, body.from_hash)
    except (FileNotFoundError,) as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/projects/{slug}/branches")
async def list_project_branches(slug: str):
    try:
        return branch_service.list_branches(slug)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/phases/{phase_id}/branches")
async def list_phase_branches(slug: str, phase_id: str):
    try:
        return branch_service.list_branches(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/phases/{phase_id}/branches/current")
async def get_current_branch(slug: str, phase_id: str):
    try:
        return branch_service.get_current_branch(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/api/projects/{slug}/branches/{name}/switch")
async def switch_project_branch(slug: str, name: str, body: SwitchBranchRequest = SwitchBranchRequest()):
    try:
        return branch_service.switch_branch(slug, name, force=body.force)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/projects/{slug}/phases/{phase_id}/branches/{name}/switch")
async def switch_phase_branch(slug: str, phase_id: str, name: str, body: SwitchBranchRequest = SwitchBranchRequest()):
    try:
        result = branch_service.switch_branch(slug, name, phase_id, body.force)
        return result
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/projects/{slug}/branches/{name}")
async def delete_project_branch(slug: str, name: str, force: bool = False):
    try:
        result = branch_service.delete_branch(slug, name, force=force)
        if result.get("status") == "unmerged":
            raise HTTPException(status_code=409, detail=result)
        return result
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/projects/{slug}/phases/{phase_id}/branches/{name}")
async def delete_phase_branch(slug: str, phase_id: str, name: str, force: bool = False):
    try:
        result = branch_service.delete_branch(slug, name, phase_id, force)
        if result.get("status") == "unmerged":
            raise HTTPException(status_code=409, detail=result)
        return result
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/api/projects/{slug}/branches/{name}/rename")
async def rename_branch(slug: str, name: str, body: RenameBranchRequest):
    try:
        return branch_service.rename_branch(slug, name, body.new_name)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/api/projects/{slug}/phases/{phase_id}/branches/{name}/rename")
async def rename_phase_branch(slug: str, phase_id: str, name: str, body: RenameBranchRequest):
    try:
        return branch_service.rename_branch(slug, name, body.new_name, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── Merge API ─────────────────────────────────────────────────────────────────

class ExecuteMergeRequest(BaseModel):
    source_branch: str
    target_branch: str
    resolved_content: Optional[str] = None
    message: Optional[str] = None


class SaveMergeStateRequest(BaseModel):
    source_branch: str
    target_branch: str
    conflicts: list
    resolved_content: Optional[str] = None


@router.get("/api/projects/{slug}/phases/{phase_id}/merge/preview")
async def preview_phase_merge(
    slug: str,
    phase_id: str,
    source: str = Query(...),
    target: str = Query("main"),
):
    try:
        return merge_service.preview_merge(slug, source, target, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/projects/{slug}/merge/preview")
async def preview_project_merge(
    slug: str,
    source: str = Query(...),
    target: str = Query("main"),
):
    try:
        return merge_service.preview_merge(slug, source, target)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/projects/{slug}/phases/{phase_id}/merge")
async def execute_phase_merge(slug: str, phase_id: str, body: ExecuteMergeRequest):
    try:
        return merge_service.execute_merge(
            slug, body.source_branch, body.target_branch, phase_id,
            body.resolved_content, body.message,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/projects/{slug}/merge")
async def execute_project_merge(slug: str, body: ExecuteMergeRequest):
    try:
        return merge_service.execute_merge(
            slug, body.source_branch, body.target_branch, None,
            body.resolved_content, body.message,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/projects/{slug}/phases/{phase_id}/merge/abort")
async def abort_phase_merge(slug: str, phase_id: str):
    try:
        return merge_service.abort_merge(slug, phase_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/api/projects/{slug}/merge/abort")
async def abort_project_merge(slug: str):
    try:
        return merge_service.abort_merge(slug)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/phases/{phase_id}/merge/state")
async def get_phase_merge_state(slug: str, phase_id: str):
    try:
        state = merge_service.get_merge_state(slug, phase_id)
        return state or {"status": "none"}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/api/projects/{slug}/merge/state")
async def get_project_merge_state(slug: str):
    try:
        state = merge_service.get_merge_state(slug)
        return state or {"status": "none"}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/api/projects/{slug}/phases/{phase_id}/merge/resolve")
async def save_phase_merge_resolution(slug: str, phase_id: str, body: SaveMergeStateRequest):
    try:
        return merge_service.update_merge_conflicts(slug, phase_id, body.conflicts, body.resolved_content)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/api/projects/{slug}/merge/resolve")
async def save_project_merge_resolution(slug: str, body: SaveMergeStateRequest):
    try:
        return merge_service.update_merge_conflicts(slug, None, body.conflicts, body.resolved_content)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
