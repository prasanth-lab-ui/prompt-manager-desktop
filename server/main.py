import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from server.config import BASE_DIR, PROJECTS_DIR
from server.database.db import init_db
from server.database.migrations import migrate_from_json
from server.routers import project_router, prompt_router
from server.routers import story_router, version_router, branch_router
from server.routers import token_router
from server.routers import review_router
from server.routers import handoff_router
from server.routers import settings_router
from server.services.project_service import seed_sample_project


@asynccontextmanager
async def lifespan(app: FastAPI):
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    migrate_from_json()
    seed_sample_project()
    yield


app = FastAPI(title="Prompt Manager", lifespan=lifespan)

_origins_env = os.environ.get(
    "ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
)
_allowed_origins = [o.strip() for o in _origins_env.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "web" / "static")),
    name="static",
)

# token_router, branch_router and version_router first (most specific paths)
app.include_router(token_router.router)
app.include_router(branch_router.router)
app.include_router(version_router.router)
app.include_router(story_router.router)
app.include_router(review_router.router)
app.include_router(handoff_router.router)
app.include_router(settings_router.router)
app.include_router(prompt_router.router)
app.include_router(project_router.router)
