import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx

from server.config import PROJECTS_DIR
from server.database.db import get_db

CLAUDE_API_URL = "https://api.anthropic.com/v1/messages"

STORY_SYSTEM_PROMPT = (
    "You are a technical writer who explains software features in simple English. "
    "Your audience is someone who has never written code but needs to understand "
    "what a feature does, why it exists, and how it works at a high level. "
    "Write in a warm, clear, conversational tone. Use analogies when helpful. "
    "No code snippets. No technical jargon without explanation. "
    "Structure your explanation with these exact sections:\n"
    "## What This Screen/Feature Does\n"
    "## Why It Exists\n"
    "## How It Works\n"
    "## What The User Sees\n"
    "## Key Decisions"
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


def _get_phase_and_story_path(
    conn, project_slug: str, project_id: int, phase_id: str
) -> tuple[dict, Path]:
    phase = conn.execute(
        "SELECT * FROM phases WHERE project_id = ? AND phase_id = ?",
        (project_id, phase_id),
    ).fetchone()
    if not phase:
        raise FileNotFoundError(f"Phase '{phase_id}' not found")
    pd = dict(phase)
    story_rel = pd.get("story_path") or pd["prompt_path"].replace("prompt.md", "story.md")
    story_path = PROJECTS_DIR / project_slug / story_rel
    return pd, story_path


def get_story(project_slug: str, phase_id: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        project_id = project["id"]

        phase, story_path = _get_phase_and_story_path(
            conn, project_slug, project_id, phase_id
        )
        story_row = conn.execute(
            "SELECT * FROM stories WHERE project_id = ? AND phase_id = ?",
            (project_id, phase["id"]),
        ).fetchone()

    try:
        content = story_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        content = ""

    has_content = bool(content.strip())
    sd = dict(story_row) if story_row else {}

    needs_regeneration = False
    if has_content and sd:
        needs_regeneration = (phase.get("updated_at", "") or "") > (
            sd.get("updated_at", "") or ""
        )

    return {
        "content": content,
        "has_story": has_content,
        "is_auto_generated": bool(sd.get("is_auto_generated", False)),
        "needs_regeneration": needs_regeneration,
        "last_updated": sd.get("updated_at"),
        "generated_from_prompt_version": sd.get("last_generated_from_hash"),
    }


def save_story(project_slug: str, phase_id: str, content: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        project_id = project["id"]

        phase, story_path = _get_phase_and_story_path(
            conn, project_slug, project_id, phase_id
        )

        _write_text(story_path, content)
        now = _now()

        existing = conn.execute(
            "SELECT id FROM stories WHERE project_id = ? AND phase_id = ?",
            (project_id, phase["id"]),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE stories SET is_auto_generated = 0, updated_at = ? WHERE id = ?",
                (now, existing["id"]),
            )
        else:
            conn.execute(
                """INSERT INTO stories (project_id, phase_id, is_auto_generated,
                   created_at, updated_at) VALUES (?, ?, 0, ?, ?)""",
                (project_id, phase["id"], now, now),
            )

    words = len(content.split()) if content.strip() else 0
    return {
        "content": content,
        "has_story": bool(content.strip()),
        "is_auto_generated": False,
        "needs_regeneration": False,
        "last_updated": now,
        "word_count": words,
    }


def _call_claude(api_key: str, prompt_content: str, project_context: str) -> str:
    user_message = f"{project_context}\n\n=== PROMPT CONTENT ===\n{prompt_content}"
    response = httpx.post(
        CLAUDE_API_URL,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": "claude-sonnet-4-6",
            "max_tokens": 2000,
            "system": STORY_SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": user_message}],
        },
        timeout=90.0,
    )
    if response.status_code != 200:
        err = response.json().get("error", {})
        raise RuntimeError(f"Claude API error: {err.get('message', response.text)}")
    return response.json()["content"][0]["text"]


def generate_story(project_slug: str, phase_id: str, api_key: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        proj = dict(project)
        project_id = proj["id"]

        phase, story_path = _get_phase_and_story_path(
            conn, project_slug, project_id, phase_id
        )

    prompt_path = PROJECTS_DIR / project_slug / phase["prompt_path"]
    try:
        prompt_content = prompt_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        prompt_content = ""

    if not prompt_content.strip():
        raise ValueError("Prompt is empty. Add content before generating a story.")

    ts = json.loads(proj["tech_stack"] or "[]")
    project_context = (
        f"Project: {proj['name']} — {proj['description']}\n"
        f"Tech Stack: {', '.join(ts) or 'Not specified'}\n"
        f"Phase: {phase['phase_id']} — {phase['name']}\n"
        f"Description: {phase['description']}"
    )

    story_content = _call_claude(api_key, prompt_content, project_context)
    _write_text(story_path, story_content)

    now = _now()
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        project_id = project["id"]
        phase_row = conn.execute(
            "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
            (project_id, phase_id),
        ).fetchone()
        phase_db_id = phase_row["id"]

        existing = conn.execute(
            "SELECT id FROM stories WHERE project_id = ? AND phase_id = ?",
            (project_id, phase_db_id),
        ).fetchone()
        if existing:
            conn.execute(
                """UPDATE stories SET is_auto_generated = 1,
                   last_generated_from_hash = NULL, updated_at = ? WHERE id = ?""",
                (now, existing["id"]),
            )
        else:
            conn.execute(
                """INSERT INTO stories (project_id, phase_id, is_auto_generated,
                   created_at, updated_at) VALUES (?, ?, 1, ?, ?)""",
                (project_id, phase_db_id, now, now),
            )

    return {
        "content": story_content,
        "has_story": True,
        "is_auto_generated": True,
        "needs_regeneration": False,
        "last_updated": now,
        "word_count": len(story_content.split()),
    }


def regenerate_story(project_slug: str, phase_id: str, api_key: str) -> dict:
    return generate_story(project_slug, phase_id, api_key)


def get_story_status_for_project(project_slug: str) -> list[dict]:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return []
        project_id = project["id"]

        phases = conn.execute(
            "SELECT * FROM phases WHERE project_id = ? ORDER BY sort_order",
            (project_id,),
        ).fetchall()

        statuses = []
        for phase in phases:
            pd = dict(phase)
            story_row = conn.execute(
                "SELECT * FROM stories WHERE project_id = ? AND phase_id = ?",
                (project_id, pd["id"]),
            ).fetchone()

            story_rel = pd.get("story_path") or pd["prompt_path"].replace(
                "prompt.md", "story.md"
            )
            story_path = PROJECTS_DIR / project_slug / story_rel

            has_story = False
            try:
                has_story = bool(story_path.read_text(encoding="utf-8").strip())
            except FileNotFoundError:
                pass

            sd = dict(story_row) if story_row else {}
            needs_regeneration = False
            if has_story and sd:
                needs_regeneration = (pd.get("updated_at", "") or "") > (
                    sd.get("updated_at", "") or ""
                )

            statuses.append(
                {
                    "phase_id": pd["phase_id"],
                    "phase_name": pd["name"],
                    "has_story": has_story,
                    "needs_regeneration": needs_regeneration,
                    "is_auto_generated": bool(sd.get("is_auto_generated", False)),
                }
            )

    return statuses
