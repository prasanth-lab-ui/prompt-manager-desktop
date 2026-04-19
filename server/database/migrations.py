"""One-time migration from JSON files to SQLite. Safe to run repeatedly."""
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from server.config import PROJECTS_DIR
from server.database.db import get_db
from server.services.db_service import generate_hash

_DEFAULT_SETTINGS = {
    "model_preference": "claude-sonnet-4-6",
    "change_thresholds": {
        "auto_apply_max_lines": 10,
        "auto_apply_categories": ["color", "spacing", "text_copy"],
        "approval_required": ["logic", "architecture", "new_feature", "delete"],
        "custom_rules": [],
    },
    "token_budget_alert": 50000,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default if default is not None else {}


def migrate_from_json() -> None:
    if not PROJECTS_DIR.exists():
        return

    for project_dir in sorted(PROJECTS_DIR.iterdir()):
        if not project_dir.is_dir() or project_dir.name.startswith("."):
            continue

        slug = project_dir.name
        graph_data = _read_json(project_dir / "main_graph.json")
        if not graph_data:
            continue

        meta_data = _read_json(project_dir / "project_meta.json", {})
        settings_data = _read_json(project_dir / "settings.json", _DEFAULT_SETTINGS)

        with get_db() as conn:
            existing = conn.execute(
                "SELECT id FROM projects WHERE slug = ?", (slug,)
            ).fetchone()
            if existing:
                continue  # Already migrated

            now_str = _now()
            created_at = meta_data.get("created_at", now_str)
            updated_at = meta_data.get("updated_at", now_str)

            ds = graph_data.get("design_system", {})
            ts = graph_data.get("tech_stack", [])

            cur = conn.execute(
                """INSERT INTO projects (slug, name, description, tech_stack, design_system,
                   created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    slug,
                    graph_data.get("project_name", slug),
                    graph_data.get("description", ""),
                    json.dumps(ts),
                    json.dumps(ds),
                    created_at,
                    updated_at,
                ),
            )
            project_id = cur.lastrowid

            ct = settings_data.get("change_thresholds", {})
            conn.execute(
                """INSERT INTO project_settings
                   (project_id, model_preference, auto_apply_max_lines,
                    auto_apply_categories, approval_required, custom_rules,
                    token_budget_alert)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    project_id,
                    settings_data.get("model_preference", "claude-sonnet-4-6"),
                    ct.get("auto_apply_max_lines", 10),
                    json.dumps(ct.get("auto_apply_categories", [])),
                    json.dumps(ct.get("approval_required", [])),
                    json.dumps(ct.get("custom_rules", [])),
                    settings_data.get("token_budget_alert", 50000),
                ),
            )

            phase_id_map: dict[str, int] = {}
            for sort_order, phase in enumerate(graph_data.get("phases", [])):
                prompt_rel = phase.get("prompt_path", "")
                story_rel = prompt_rel.replace("prompt.md", "story.md") if prompt_rel else ""

                phase_cur = conn.execute(
                    """INSERT INTO phases
                       (project_id, phase_id, name, description, status, sort_order,
                        prompt_path, story_path, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        project_id,
                        phase["id"],
                        phase["name"],
                        phase.get("description", ""),
                        phase.get("status", "locked"),
                        sort_order,
                        prompt_rel,
                        story_rel,
                        created_at,
                        updated_at,
                    ),
                )
                phase_id_map[phase["id"]] = phase_cur.lastrowid

            for phase in graph_data.get("phases", []):
                phase_db_id = phase_id_map.get(phase["id"])
                if phase_db_id is None:
                    continue
                for dep_str in phase.get("depends_on", []):
                    dep_db_id = phase_id_map.get(dep_str)
                    if dep_db_id is not None:
                        conn.execute(
                            """INSERT OR IGNORE INTO phase_dependencies
                               (phase_id, depends_on_phase_id) VALUES (?, ?)""",
                            (phase_db_id, dep_db_id),
                        )
