import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from server.config import PROJECTS_DIR
from server.database.db import get_db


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


def _find_phase(project_slug: str, phase_id: str) -> tuple[dict, Path]:
    """Return (phase_dict_with_depends_on, prompt_md_path) or raise FileNotFoundError."""
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")

        phase = conn.execute(
            "SELECT * FROM phases WHERE project_id = ? AND phase_id = ?",
            (project["id"], phase_id),
        ).fetchone()
        if not phase:
            raise FileNotFoundError(f"Phase '{phase_id}' not found")

        deps = conn.execute(
            """SELECT p2.phase_id AS dep_phase_id
               FROM phase_dependencies pd
               JOIN phases p2 ON pd.depends_on_phase_id = p2.id
               WHERE pd.phase_id = ?""",
            (phase["id"],),
        ).fetchall()

    phase_dict = dict(phase)
    phase_dict["depends_on"] = [d["dep_phase_id"] for d in deps]
    prompt_path = PROJECTS_DIR / project_slug / phase_dict["prompt_path"]
    return phase_dict, prompt_path


def parse_sections(content: str) -> list[dict]:
    lines = content.split("\n")
    sections: list[dict] = []
    current: Optional[dict] = None

    for idx, line in enumerate(lines):
        if line.startswith("## "):
            if current is not None:
                current["line_end"] = idx - 1
                sections.append(current)
            current = {
                "title": line[3:].strip(),
                "content": "",
                "line_start": idx,
                "line_end": idx,
            }
        elif current is not None:
            current["content"] += line + "\n"
            current["line_end"] = idx

    if current is not None:
        sections.append(current)
    return sections


def parse_ui_details(content: str) -> list[dict]:
    colors: list[dict] = []
    ui_match = re.search(r"## UI Details\n([\s\S]*?)(?=\n## |\n# |$)", content)
    if not ui_match:
        return colors

    hex_re = re.compile(
        r"^[-*]\s+([^:]+):\s*(#[0-9A-Fa-f]{3,8})(?:\s+\(([^)]*)\))?", re.MULTILINE
    )
    for m in hex_re.finditer(ui_match.group(1)):
        colors.append(
            {
                "label": m.group(1).strip(),
                "hex": m.group(2),
                "description": m.group(3) or "",
            }
        )
    return colors


def get_prompt(project_slug: str, phase_id: str) -> dict:
    phase, prompt_path = _find_phase(project_slug, phase_id)
    try:
        raw = prompt_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raw = ""

    stat = prompt_path.stat() if prompt_path.exists() else None
    last_modified = (
        datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
        if stat
        else _now()
    )
    words = len(raw.split()) if raw.strip() else 0

    return {
        "raw": raw,
        "sections": parse_sections(raw),
        "phase_id": phase_id,
        "phase_name": phase.get("name", ""),
        "phase_status": phase.get("status", ""),
        "last_modified": last_modified,
        "word_count": words,
    }


def save_prompt(
    project_slug: str,
    phase_id: str,
    content: str,
    commit_message: Optional[str] = None,
    should_commit: bool = False,
) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        project_id = project["id"]

        phase = conn.execute(
            "SELECT * FROM phases WHERE project_id = ? AND phase_id = ?",
            (project_id, phase_id),
        ).fetchone()
        if not phase:
            raise FileNotFoundError(f"Phase '{phase_id}' not found")

        pd = dict(phase)
        if pd["status"] == "locked":
            raise PermissionError("Cannot edit a locked phase")

        now = _now()
        new_status = pd["status"]
        if pd["status"] == "completed":
            new_status = "in_progress"
            conn.execute(
                "UPDATE phases SET status = 'in_progress', updated_at = ? WHERE id = ?",
                (now, pd["id"]),
            )

        is_first_save = conn.execute(
            "SELECT COUNT(*) as cnt FROM commits WHERE project_id = ? AND phase_id = ?",
            (project_id, pd["id"]),
        ).fetchone()["cnt"] == 0

        conn.execute("UPDATE phases SET updated_at = ? WHERE id = ?", (now, pd["id"]))
        conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id))

    prompt_path = PROJECTS_DIR / project_slug / pd["prompt_path"]
    _write_text(prompt_path, content)

    commit = None
    do_commit = should_commit or (commit_message is not None) or is_first_save
    if do_commit and content.strip():
        from server.services import version_service
        try:
            commit = version_service.create_commit(
                project_slug, phase_id, content, commit_message
            )
        except Exception:
            pass

    words = len(content.split()) if content.strip() else 0
    return {
        "raw": content,
        "sections": parse_sections(content),
        "phase_id": phase_id,
        "phase_name": pd.get("name", ""),
        "phase_status": new_status,
        "last_modified": now,
        "word_count": words,
        "commit": commit,
    }


def create_prompt_from_template(
    project_slug: str, phase_id: str, template_type: str
) -> dict:
    phase, prompt_path = _find_phase(project_slug, phase_id)
    phase_name = phase.get("name", "Phase")
    content = _render_template(template_type, phase_name, phase_id)
    _write_text(prompt_path, content)

    now = _now()
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if project:
            conn.execute(
                "UPDATE phases SET updated_at = ? WHERE project_id = ? AND phase_id = ?",
                (now, project["id"], phase_id),
            )
            conn.execute(
                "UPDATE projects SET updated_at = ? WHERE id = ?",
                (now, project["id"]),
            )

    return {
        "raw": content,
        "sections": parse_sections(content),
        "phase_id": phase_id,
        "phase_name": phase_name,
        "phase_status": phase.get("status", ""),
        "last_modified": now,
        "word_count": len(content.split()),
    }


def inject_project_context(project_slug: str, phase_id: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        proj = dict(project)

        phases_rows = conn.execute(
            "SELECT phase_id, name, status FROM phases WHERE project_id = ? ORDER BY sort_order",
            (proj["id"],),
        ).fetchall()

    import json

    ts = json.loads(proj["tech_stack"] or "[]")
    tech_stack = ", ".join(ts) or "Not specified"

    ds = json.loads(proj["design_system"] or "{}")
    colors = ds.get("colors", {})
    color_str = (
        " | ".join(f"{k}: {v}" for k, v in colors.items()) if colors else "Not defined"
    )

    completed = [r for r in phases_rows if r["status"] == "completed"]
    completed_str = (
        ", ".join(f'{r["phase_id"]} ({r["name"]})' for r in completed)
        if completed
        else "None"
    )

    phase, prompt_path = _find_phase(project_slug, phase_id)
    try:
        raw = prompt_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raw = ""

    context_block = (
        f"## Context\n"
        f"**Project:** {proj['name']} — {proj['description']}\n"
        f"**Tech Stack:** {tech_stack}\n"
        f"**Design System:**\n"
        f"- {color_str}\n"
        f"**Completed Phases:** {completed_str}\n"
        f"**Current Phase:** {phase['phase_id']} ({phase['name']})"
    )

    placeholder = "## Context\n<!-- Project context will be injected here -->"
    if placeholder in raw:
        updated = raw.replace(placeholder, context_block)
    else:
        context_re = re.compile(r"## Context\n[\s\S]*?(?=\n## |\Z)")
        if context_re.search(raw):
            updated = context_re.sub(context_block, raw, count=1)
        else:
            updated = context_block + "\n\n" + raw

    _write_text(prompt_path, updated)

    now = _now()
    with get_db() as conn:
        project_row = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if project_row:
            conn.execute(
                "UPDATE phases SET updated_at = ? WHERE project_id = ? AND phase_id = ?",
                (now, project_row["id"], phase_id),
            )
            conn.execute(
                "UPDATE projects SET updated_at = ? WHERE id = ?",
                (now, project_row["id"]),
            )

    return {
        "raw": updated,
        "sections": parse_sections(updated),
        "phase_id": phase_id,
        "phase_name": phase.get("name", ""),
        "phase_status": phase.get("status", ""),
        "last_modified": now,
        "word_count": len(updated.split()),
    }


# ── Templates ─────────────────────────────────────────────────────────────────

def _render_template(template_type: str, phase_name: str, phase_id: str) -> str:
    templates = {
        "screen": _SCREEN_TEMPLATE,
        "feature": _FEATURE_TEMPLATE,
        "architecture": _ARCH_TEMPLATE,
        "api": _API_TEMPLATE,
        "custom": _CUSTOM_TEMPLATE,
    }
    tpl = templates.get(template_type, _CUSTOM_TEMPLATE)
    return tpl.replace("{Phase Name}", phase_name).replace("{id}", phase_id)


_SCREEN_TEMPLATE = """\
# {Phase Name}

## Context
<!-- Project context will be injected here -->

## Screen Overview
Brief description of what this screen does and why it exists.

## UI Details
- Background: #
- Text Primary: #
- Text Secondary: #
- Accent: #
- Icons:
  - icon_name, color: #

## Layout
Describe the screen layout from top to bottom:
1. Top bar:
2. Main content:
3. Bottom section:

## Components
List each UI component:
1. **Component Name** — Description, behavior

## Features
1. Feature description
2. Feature description

## Logic
- Business logic explanation
- Data flow

## States
- Loading state:
- Empty state:
- Error state:
- Success state:

## Constraints
- Performance requirements
- Platform-specific considerations

## Expected Output
- File1.kt
- File2.kt
- Agent confirmation: "Phase {id} code complete"
"""

_FEATURE_TEMPLATE = """\
# {Phase Name}

## Context
<!-- Project context will be injected here -->

## Feature Overview
What this feature does and the problem it solves.

## UI Details
- Related colors and icons

## Input
- What data/events trigger this feature

## Processing Logic
1. Step by step logic
2. Edge cases to handle

## Output
- What the feature produces/changes

## Dependencies
- Other features or libraries this depends on

## Constraints
-

## Expected Output
- Files to generate
- Agent confirmation: "Phase {id} code complete"
"""

_ARCH_TEMPLATE = """\
# {Phase Name}

## Context
<!-- Project context will be injected here -->

## Architecture Overview
High-level architecture decisions and patterns.

## Project Structure
```
app/
├── src/main/java/com/example/
│   ├── di/
│   ├── ui/
│   ├── data/
│   └── domain/
```

## Patterns
- Architecture pattern (MVVM, Clean Architecture, etc.)
- Dependency injection approach
- State management strategy

## Base Classes / Interfaces
List foundational classes to create.

## Dependencies (Libraries)
- Library name — purpose — version

## Configuration
- Build config, gradle setup, manifest

## Constraints
-

## Expected Output
- Files to generate
- Agent confirmation: "Phase {id} code complete"
"""

_API_TEMPLATE = """\
# {Phase Name}

## Context
<!-- Project context will be injected here -->

## API Overview
What API integration this covers.

## Endpoints
| Method | Path | Description |
|--------|------|-------------|
| GET    |      |             |

## Request/Response Models
```json
{}
```

## Error Handling
- Error codes and handling strategy

## Authentication
- Auth mechanism

## Caching Strategy
- What to cache, TTL

## Constraints
-

## Expected Output
- Files to generate
- Agent confirmation: "Phase {id} code complete"
"""

_CUSTOM_TEMPLATE = """\
# {Phase Name}

## Context
<!-- Project context will be injected here -->

## Overview


## Details


## Logic


## Constraints


## Expected Output
- Agent confirmation: "Phase {id} code complete"
"""
