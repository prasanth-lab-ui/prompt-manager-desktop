import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from slugify import slugify

from server.config import PROJECTS_DIR
from server.database.db import get_db
from server.models.schemas import (
    DesignSystem,
    MainGraph,
    Phase,
    PhaseCreate,
    ProjectCreate,
    ProjectSummary,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp"
    ) as f:
        f.write(content)
        tmp = Path(f.name)
    tmp.replace(path)


def _phase_prompt_template(phase_name: str, phase_id: str) -> str:
    return f"""# {phase_name}

## Context
<!-- Project context will be injected here -->

## UI Details
- Primary:
- Background:
- Icons:

## Features
1.

## Logic
-

## Constraints
-

## Expected Output
-
- Agent confirmation: "Phase {phase_id} code complete"
"""


def _load_phases(conn, project_id: int) -> list[Phase]:
    rows = conn.execute(
        "SELECT * FROM phases WHERE project_id = ? ORDER BY sort_order",
        (project_id,),
    ).fetchall()
    phases = []
    for row in rows:
        rd = dict(row)
        deps = conn.execute(
            """SELECT p2.phase_id AS dep_phase_id
               FROM phase_dependencies pd
               JOIN phases p2 ON pd.depends_on_phase_id = p2.id
               WHERE pd.phase_id = ?""",
            (rd["id"],),
        ).fetchall()
        phases.append(
            Phase(
                id=rd["phase_id"],
                name=rd["name"],
                description=rd["description"],
                status=rd["status"],
                depends_on=[d["dep_phase_id"] for d in deps],
                prompt_path=rd["prompt_path"],
                token_estimate=rd["token_estimate"],
                completion_marker=rd["completion_marker"],
            )
        )
    return phases


def create_project(project: ProjectCreate) -> MainGraph:
    slug = slugify(project.name)
    project_dir = PROJECTS_DIR / slug
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "prompts").mkdir(exist_ok=True)
    (project_dir / ".project_history").mkdir(exist_ok=True)

    now = _now()
    ds = DesignSystem()

    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO projects (slug, name, description, tech_stack, design_system,
               created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                slug,
                project.name,
                project.description,
                json.dumps(project.tech_stack),
                json.dumps(ds.model_dump()),
                now,
                now,
            ),
        )
        project_id = cur.lastrowid

        conn.execute(
            """INSERT INTO project_settings
               (project_id, model_preference, auto_apply_max_lines,
                auto_apply_categories, approval_required, custom_rules,
                token_budget_alert)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                project_id,
                "claude-sonnet-4-6",
                10,
                json.dumps(["color", "spacing", "text_copy"]),
                json.dumps(["logic", "architecture", "new_feature", "delete"]),
                json.dumps([]),
                50000,
            ),
        )

    return MainGraph(
        project_name=project.name,
        description=project.description,
        tech_stack=project.tech_stack,
        design_system=ds,
        phases=[],
    )


def list_projects() -> list[ProjectSummary]:
    with get_db() as conn:
        rows = conn.execute(
            """SELECT p.slug, p.name, p.description, p.created_at, p.updated_at,
                      COUNT(ph.id) AS phase_count,
                      SUM(CASE WHEN ph.status = 'completed' THEN 1 ELSE 0 END) AS completed_phases
               FROM projects p
               LEFT JOIN phases ph ON ph.project_id = p.id
               GROUP BY p.id
               ORDER BY p.updated_at DESC"""
        ).fetchall()
    return [
        ProjectSummary(
            slug=r["slug"],
            name=r["name"],
            description=r["description"],
            phase_count=r["phase_count"] or 0,
            completed_phases=r["completed_phases"] or 0,
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )
        for r in rows
    ]


def get_project(slug: str) -> MainGraph:
    with get_db() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE slug = ?", (slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{slug}' not found")
        pd = dict(project)
        phases = _load_phases(conn, pd["id"])

    ds_data = json.loads(pd["design_system"] or "{}")
    ts_data = json.loads(pd["tech_stack"] or "[]")
    return MainGraph(
        project_name=pd["name"],
        description=pd["description"],
        tech_stack=ts_data,
        design_system=DesignSystem(**ds_data),
        phases=phases,
    )


def update_project(slug: str, updates: dict) -> MainGraph:
    with get_db() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE slug = ?", (slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{slug}' not found")
        pd = dict(project)

        allowed = {"project_name", "description", "tech_stack", "design_system"}
        set_parts = []
        params = []

        for key, value in updates.items():
            if key not in allowed:
                continue
            if key == "project_name":
                set_parts.append("name = ?")
                params.append(value)
            elif key == "tech_stack":
                set_parts.append("tech_stack = ?")
                params.append(json.dumps(value))
            elif key == "design_system":
                set_parts.append("design_system = ?")
                params.append(json.dumps(value) if isinstance(value, dict) else value)
            else:
                set_parts.append(f"{key} = ?")
                params.append(value)

        if set_parts:
            set_parts.append("updated_at = ?")
            params.append(_now())
            params.append(slug)
            conn.execute(
                f"UPDATE projects SET {', '.join(set_parts)} WHERE slug = ?", params
            )

        project = conn.execute(
            "SELECT * FROM projects WHERE slug = ?", (slug,)
        ).fetchone()
        pd = dict(project)
        phases = _load_phases(conn, pd["id"])

    ds_data = json.loads(pd["design_system"] or "{}")
    ts_data = json.loads(pd["tech_stack"] or "[]")
    return MainGraph(
        project_name=pd["name"],
        description=pd["description"],
        tech_stack=ts_data,
        design_system=DesignSystem(**ds_data),
        phases=phases,
    )


def delete_project(slug: str) -> bool:
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (slug,)
        ).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM projects WHERE slug = ?", (slug,))

    project_dir = PROJECTS_DIR / slug
    if project_dir.exists():
        shutil.rmtree(project_dir)
    return True


def add_phase(slug: str, phase: PhaseCreate) -> Phase:
    project_dir = PROJECTS_DIR / slug

    with get_db() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE slug = ?", (slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{slug}' not found")
        pd = dict(project)
        project_id = pd["id"]

        count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM phases WHERE project_id = ?", (project_id,)
        ).fetchone()["cnt"]
        next_num = count + 1
        phase_id = f"phase_{next_num:02d}"

        status = "locked" if phase.depends_on else "in_progress"
        phase_folder_name = f"{phase_id}_{slugify(phase.name)}"
        phase_dir = project_dir / "prompts" / phase_folder_name
        phase_dir.mkdir(parents=True, exist_ok=True)
        (phase_dir / ".history").mkdir(exist_ok=True)

        prompt_rel = f"prompts/{phase_folder_name}/prompt.md"
        story_rel = f"prompts/{phase_folder_name}/story.md"

        _write_text(phase_dir / "prompt.md", _phase_prompt_template(phase.name, phase_id))
        _write_text(phase_dir / "story.md", "")

        now = _now()
        cur = conn.execute(
            """INSERT INTO phases
               (project_id, phase_id, name, description, status, sort_order,
                prompt_path, story_path, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                project_id,
                phase_id,
                phase.name,
                phase.description,
                status,
                count,
                prompt_rel,
                story_rel,
                now,
                now,
            ),
        )
        phase_db_id = cur.lastrowid

        # Resolve dependency string IDs to DB integer IDs
        for dep_str in phase.depends_on:
            dep_row = conn.execute(
                "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
                (project_id, dep_str),
            ).fetchone()
            if dep_row:
                conn.execute(
                    """INSERT OR IGNORE INTO phase_dependencies
                       (phase_id, depends_on_phase_id) VALUES (?, ?)""",
                    (phase_db_id, dep_row["id"]),
                )

        conn.execute(
            "UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id)
        )

    return Phase(
        id=phase_id,
        name=phase.name,
        description=phase.description,
        status=status,
        depends_on=phase.depends_on,
        prompt_path=prompt_rel,
    )


def reorder_phases(slug: str, phase_ids: list[str]) -> list[Phase]:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{slug}' not found")
        project_id = project["id"]

        now = _now()
        for order, pid in enumerate(phase_ids):
            conn.execute(
                "UPDATE phases SET sort_order = ?, updated_at = ? WHERE project_id = ? AND phase_id = ?",
                (order, now, project_id, pid),
            )

        phases = _load_phases(conn, project_id)

        completed_ids: set[str] = set()
        for phase in phases:
            all_deps_done = all(d in completed_ids for d in phase.depends_on)
            if phase.status == "completed":
                completed_ids.add(phase.id)
            elif phase.depends_on and not all_deps_done:
                conn.execute(
                    "UPDATE phases SET status = 'locked', updated_at = ? WHERE project_id = ? AND phase_id = ?",
                    (now, project_id, phase.id),
                )
            elif phase.status == "locked" and all_deps_done:
                conn.execute(
                    "UPDATE phases SET status = 'in_progress', updated_at = ? WHERE project_id = ? AND phase_id = ?",
                    (now, project_id, phase.id),
                )

        conn.execute(
            "UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id)
        )
        phases = _load_phases(conn, project_id)

    return phases


def update_phase_status(slug: str, phase_id: str, status: str) -> Phase:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{slug}' not found")
        project_id = project["id"]

        target = conn.execute(
            "SELECT * FROM phases WHERE project_id = ? AND phase_id = ?",
            (project_id, phase_id),
        ).fetchone()
        if not target:
            raise FileNotFoundError(f"Phase '{phase_id}' not found in project '{slug}'")

        now = _now()
        conn.execute(
            "UPDATE phases SET status = ?, updated_at = ? WHERE id = ?",
            (status, now, target["id"]),
        )

        if status == "completed":
            # Unlock phases whose all dependencies are now completed
            all_phases = conn.execute(
                "SELECT * FROM phases WHERE project_id = ? AND status = 'locked'",
                (project_id,),
            ).fetchall()
            completed_ids = {
                r["phase_id"]
                for r in conn.execute(
                    "SELECT phase_id FROM phases WHERE project_id = ? AND status = 'completed'",
                    (project_id,),
                ).fetchall()
            }
            # Include the phase we just completed
            completed_ids.add(phase_id)

            for locked in all_phases:
                deps = conn.execute(
                    """SELECT p2.phase_id AS dep_phase_id
                       FROM phase_dependencies pd
                       JOIN phases p2 ON pd.depends_on_phase_id = p2.id
                       WHERE pd.phase_id = ?""",
                    (locked["id"],),
                ).fetchall()
                if deps and all(d["dep_phase_id"] in completed_ids for d in deps):
                    conn.execute(
                        "UPDATE phases SET status = 'in_progress', updated_at = ? WHERE id = ?",
                        (now, locked["id"]),
                    )

        conn.execute(
            "UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id)
        )

        updated = conn.execute(
            "SELECT * FROM phases WHERE id = ?", (target["id"],)
        ).fetchone()
        rd = dict(updated)
        deps = conn.execute(
            """SELECT p2.phase_id AS dep_phase_id
               FROM phase_dependencies pd
               JOIN phases p2 ON pd.depends_on_phase_id = p2.id
               WHERE pd.phase_id = ?""",
            (rd["id"],),
        ).fetchall()

    return Phase(
        id=rd["phase_id"],
        name=rd["name"],
        description=rd["description"],
        status=rd["status"],
        depends_on=[d["dep_phase_id"] for d in deps],
        prompt_path=rd["prompt_path"],
        token_estimate=rd["token_estimate"],
        completion_marker=rd["completion_marker"],
    )


def seed_sample_project() -> None:
    with get_db() as conn:
        count = conn.execute("SELECT COUNT(*) AS cnt FROM projects").fetchone()["cnt"]
    if count > 0:
        return

    create_project(
        ProjectCreate(
            name="saithanyam",
            description="A sample mobile app project to demonstrate Prompt Manager",
            tech_stack=["Kotlin", "Jetpack Compose", "Material3"],
        )
    )
    slug = slugify("saithanyam")

    phase1 = add_phase(
        slug,
        PhaseCreate(
            name="Base Architecture",
            description="Set up project structure, navigation, DI, and theming",
            depends_on=[],
        ),
    )
    update_phase_status(slug, phase1.id, "completed")

    phase2 = add_phase(
        slug,
        PhaseCreate(
            name="Home Screen",
            description="Main home screen with feature list and navigation",
            depends_on=[],
        ),
    )

    add_phase(
        slug,
        PhaseCreate(
            name="Settings Screen",
            description="App settings, preferences, and theme switcher",
            depends_on=[phase2.id],
        ),
    )
