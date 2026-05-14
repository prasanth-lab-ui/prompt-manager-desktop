from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from server.config import BASE_DIR
from server.services.token_service import (
    CLAUDE_MODELS,
    get_all_project_settings,
    update_budget_alert,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


@router.get("/health")
async def health():
    return {"status": "ok"}

_VENV_PYTHON = str(BASE_DIR / ".venv" / "Scripts" / "python.exe")
_SERVER_SCRIPT = str(BASE_DIR / "server" / "mcp" / "server.py")


class BudgetUpdateRequest(BaseModel):
    budget: int


# ── Page route ────────────────────────────────────────────────────────────────

@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    return templates.TemplateResponse(
        "settings.html",
        {
            "request": request,
            "models": CLAUDE_MODELS,
            "venv_python": _VENV_PYTHON,
            "server_script": _SERVER_SCRIPT,
        },
    )


# ── API routes ────────────────────────────────────────────────────────────────

@router.get("/api/settings")
async def api_get_settings():
    return get_all_project_settings()


@router.put("/api/projects/{slug}/settings/budget")
async def api_update_budget(slug: str, body: BudgetUpdateRequest):
    try:
        return update_budget_alert(slug, body.budget)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
