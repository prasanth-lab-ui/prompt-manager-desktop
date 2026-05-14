import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# DATA_DIR can be overridden via env var — set to /data in Docker, defaults to
# project root for local dev (backwards-compatible).
DATA_DIR = Path(os.environ.get("DATA_DIR", str(BASE_DIR)))

PROJECTS_DIR = DATA_DIR / "projects"
DB_PATH = DATA_DIR / "prompt_manager.db"
