from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from server.config import BASE_DIR
from server.models.schemas import MainGraph, Phase, PhaseCreate, ProjectCreate, ProjectSummary
from server.services import project_service

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


# ── Page routes ───────────────────────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    projects = project_service.list_projects()
    return templates.TemplateResponse(
        "dashboard.html", {"request": request, "projects": projects}
    )


@router.get("/project/{slug}", response_class=HTMLResponse)
async def project_detail(request: Request, slug: str):
    try:
        project = project_service.get_project(slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")
    return templates.TemplateResponse(
        "project_detail.html",
        {"request": request, "project": project.model_dump(), "slug": slug},
    )


# ── API routes ────────────────────────────────────────────────────────────────

@router.get("/api/projects", response_model=list[ProjectSummary])
async def list_projects():
    return project_service.list_projects()


@router.post("/api/projects", response_model=MainGraph, status_code=201)
async def create_project(project: ProjectCreate):
    return project_service.create_project(project)


@router.get("/api/projects/{slug}", response_model=MainGraph)
async def get_project(slug: str):
    try:
        return project_service.get_project(slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")


@router.put("/api/projects/{slug}", response_model=MainGraph)
async def update_project(slug: str, updates: dict):
    try:
        return project_service.update_project(slug, updates)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")


@router.delete("/api/projects/{slug}")
async def delete_project(slug: str):
    if not project_service.delete_project(slug):
        raise HTTPException(status_code=404, detail="Project not found")
    return {"deleted": True}


@router.post("/api/projects/{slug}/phases", response_model=Phase, status_code=201)
async def add_phase(slug: str, phase: PhaseCreate):
    try:
        return project_service.add_phase(slug, phase)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")


@router.put("/api/projects/{slug}/phases/reorder", response_model=list[Phase])
async def reorder_phases(slug: str, phase_ids: list[str]):
    try:
        return project_service.reorder_phases(slug, phase_ids)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")


@router.put("/api/projects/{slug}/phases/{phase_id}/status", response_model=Phase)
async def update_phase_status(slug: str, phase_id: str, payload: dict):
    status = payload.get("status")
    if not status:
        raise HTTPException(status_code=422, detail="'status' field required")
    try:
        return project_service.update_phase_status(slug, phase_id, status)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
