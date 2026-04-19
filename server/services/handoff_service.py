import json
import re
from datetime import datetime, timezone
from typing import Optional

from server.config import PROJECTS_DIR
from server.database.db import get_db
from server.services.token_service import CLAUDE_MODELS, count_tokens


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fmt_ts(ts: str) -> str:
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y %I:%M %p")
    except Exception:
        return ts


def _duration_minutes(started: str, ended: Optional[str]) -> Optional[int]:
    if not ended:
        return None
    try:
        s = datetime.fromisoformat(started.replace("Z", "+00:00"))
        e = datetime.fromisoformat(ended.replace("Z", "+00:00"))
        return max(0, int((e - s).total_seconds() / 60))
    except Exception:
        return None


# ── Low-level DB helpers ──────────────────────────────────────────────────────

def _get_project_row(conn, project_slug: str) -> dict:
    row = conn.execute("SELECT * FROM projects WHERE slug = ?", (project_slug,)).fetchone()
    if not row:
        raise FileNotFoundError(f"Project '{project_slug}' not found")
    return dict(row)


def _get_phases(conn, project_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM phases WHERE project_id = ? ORDER BY sort_order", (project_id,)
    ).fetchall()
    phases = []
    for row in rows:
        p = dict(row)
        deps = conn.execute(
            """SELECT p2.phase_id AS dep_phase_id
               FROM phase_dependencies pd
               JOIN phases p2 ON pd.depends_on_phase_id = p2.id
               WHERE pd.phase_id = ?""",
            (p["id"],),
        ).fetchall()
        p["depends_on"] = [d["dep_phase_id"] for d in deps]
        phases.append(p)
    return phases


def _read_prompt(project_slug: str, prompt_path: str) -> str:
    path = PROJECTS_DIR / project_slug / prompt_path
    try:
        return path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError):
        return ""


def _read_story(project_slug: str, story_path: Optional[str], prompt_path: str) -> str:
    rel = story_path or prompt_path.replace("prompt.md", "story.md")
    path = PROJECTS_DIR / project_slug / rel
    try:
        return path.read_text(encoding="utf-8").strip()
    except (FileNotFoundError, OSError):
        return ""


def _get_project_settings(conn, project_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM project_settings WHERE project_id = ?", (project_id,)
    ).fetchone()
    return dict(row) if row else {}


def _get_current_branch(conn, project_id: int, phase_db_id: int) -> str:
    row = conn.execute(
        "SELECT name FROM branches WHERE project_id = ? AND phase_id = ? AND is_current = 1",
        (project_id, phase_db_id),
    ).fetchone()
    return row["name"] if row else "main"


def _get_head_hash(conn, project_id: int, phase_db_id: int) -> Optional[str]:
    row = conn.execute(
        "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id = ? AND is_current = 1",
        (project_id, phase_db_id),
    ).fetchone()
    return row["head_hash"] if row else None


def _get_recent_commits(conn, project_id: int, phase_db_id: int, limit: int = 5) -> list[dict]:
    rows = conn.execute(
        """SELECT hash, message, created_at, branch FROM commits
           WHERE project_id = ? AND phase_id = ?
           ORDER BY created_at DESC LIMIT ?""",
        (project_id, phase_db_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def _get_commit_count(conn, project_id: int, phase_db_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM commits WHERE project_id = ? AND phase_id = ?",
        (project_id, phase_db_id),
    ).fetchone()
    return row["cnt"] if row else 0


def _get_total_commit_count(conn, project_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM commits WHERE project_id = ?", (project_id,)
    ).fetchone()
    return row["cnt"] if row else 0


def _get_all_branches(conn, project_id: int) -> list[dict]:
    rows = conn.execute(
        """SELECT b.*, ph.phase_id as phase_id_str, ph.name as phase_name
           FROM branches b
           LEFT JOIN phases ph ON b.phase_id = ph.id
           WHERE b.project_id = ? AND b.scope = 'prompt'
           ORDER BY b.created_at DESC""",
        (project_id,),
    ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        # Count commits on this branch
        if d.get("phase_id"):
            cnt = conn.execute(
                "SELECT COUNT(*) as cnt FROM commits WHERE project_id = ? AND phase_id = ? AND branch = ?",
                (project_id, d["phase_id"], d["name"]),
            ).fetchone()
            d["commit_count"] = cnt["cnt"] if cnt else 0
        else:
            d["commit_count"] = 0
        result.append(d)
    return result


def _get_all_tags(conn, project_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM tags WHERE project_id = ? ORDER BY created_at DESC",
        (project_id,),
    ).fetchall()
    return [dict(r) for r in rows]


# ── Key decision extraction ───────────────────────────────────────────────────

def _extract_key_decisions(project_slug: str, phases: list[dict]) -> list[str]:
    from server.services.prompt_service import parse_sections

    decisions: list[str] = []
    decision_patterns = [
        r"(?:using|chose|selected|picked|decided on)\s+(.{5,60}?)(?:\s+because|\s+for|\s+over|\.|$)",
        r"(?:must use|will use|should use)\s+(.{5,60}?)(?:\s+for|\.|$)",
    ]

    for p in phases:
        if p["status"] not in ("completed", "in_progress"):
            continue
        content = _read_prompt(project_slug, p["prompt_path"])
        if not content:
            continue

        sections = parse_sections(content)
        for section in sections:
            if section["title"].lower() in ("constraints", "decisions", "architecture", "key decisions"):
                for line in section["content"].strip().splitlines():
                    line = line.strip().lstrip("- *").strip()
                    if line and len(line) > 10:
                        decisions.append(f"[{p['name']}] {line}")

        for pattern in decision_patterns:
            for match in re.findall(pattern, content, re.IGNORECASE)[:2]:
                decisions.append(f"[{p['name']}] {match.strip()}")

    seen: set[str] = set()
    unique: list[str] = []
    for d in decisions:
        key = d.lower()[:50]
        if key not in seen:
            seen.add(key)
            unique.append(d)

    return unique[:15]


def _extract_brief_summary(content: str, max_chars: int = 300) -> str:
    from server.services.prompt_service import parse_sections

    sections = parse_sections(content)
    priority = {"overview", "screen overview", "feature overview", "features", "context", "architecture overview"}
    for section in sections:
        if section["title"].lower() in priority:
            text = section["content"].strip()
            if len(text) > max_chars:
                return text[:max_chars].rsplit(" ", 1)[0] + "..."
            return text

    for section in sections:
        text = section["content"].strip()
        if text and len(text) > 20:
            if len(text) > max_chars:
                return text[:max_chars].rsplit(" ", 1)[0] + "..."
            return text

    return content[:max_chars].strip()


def _format_trigger_reason(reason: str) -> str:
    return {
        "token_limit": "Token limit reached — switching to new agent session",
        "agent_switch": "Switching to different agent",
        "manual": "Manual handoff requested by user",
        "session_end": "Agent session ended",
    }.get(reason, reason)


def _generate_next_steps(phases: list[dict], active_phase_id: Optional[str], active_task: Optional[str]) -> list[str]:
    steps: list[str] = []

    if active_task:
        steps.append(f"Complete current task: {active_task}")
    elif active_phase_id:
        active = next((p for p in phases if p["phase_id"] == active_phase_id), None)
        if active:
            steps.append(f"Continue working on {active['phase_id']}: {active['name']}")

    for p in phases:
        if p["status"] == "in_progress" and p["phase_id"] != active_phase_id:
            steps.append(f"Complete {p['phase_id']}: {p['name']}")

    for p in phases:
        if p["status"] == "locked":
            deps = p.get("depends_on", [])
            completed_ids = {ph["phase_id"] for ph in phases if ph["status"] == "completed"}
            if active_phase_id:
                completed_ids.add(active_phase_id)
            if not deps or all(d in completed_ids for d in deps):
                steps.append(f"Start {p['phase_id']}: {p['name']} (dependencies met)")
            elif deps and sum(1 for d in deps if d in completed_ids) / len(deps) >= 0.8:
                steps.append(f"Start {p['phase_id']}: {p['name']} (dependencies almost met)")

    remaining = [p for p in phases if p["status"] == "locked"]
    if remaining and len(steps) < 5:
        steps.append(f"{len(remaining)} more locked phases remaining after current work")

    return steps[:8]


def _find_next_phase(phases: list[dict]) -> Optional[dict]:
    for p in phases:
        if p["status"] == "in_progress":
            return p
    completed_ids = {p["phase_id"] for p in phases if p["status"] == "completed"}
    for p in phases:
        if p["status"] == "locked":
            deps = p.get("depends_on", [])
            if not deps or all(d in completed_ids for d in deps):
                return p
    return None


# ── Transition document ───────────────────────────────────────────────────────

def generate_transition_document(
    project_slug: str,
    trigger_reason: str,
    active_phase_id: Optional[str] = None,
    active_task: Optional[str] = None,
    notes: Optional[str] = None,
) -> dict:
    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        phases = _get_phases(conn, project_id)
        settings = _get_project_settings(conn, project_id)

        ts_data = json.loads(proj["tech_stack"] or "[]")
        ds_data = json.loads(proj["design_system"] or "{}")

        # Resolve active phase db row
        active_phase_row = None
        active_phase_db_id = None
        if active_phase_id:
            active_phase_row = next((p for p in phases if p["phase_id"] == active_phase_id), None)
            if active_phase_row:
                active_phase_db_id = active_phase_row["id"]

        completed = [p for p in phases if p["status"] == "completed"]
        in_progress = [p for p in phases if p["status"] == "in_progress"]
        locked = [p for p in phases if p["status"] == "locked"]

        # Collect branch/tag data
        all_branches = _get_all_branches(conn, project_id)
        non_main_branches = [b for b in all_branches if b["name"] != "main"]
        all_tags = _get_all_tags(conn, project_id)
        total_commits = _get_total_commit_count(conn, project_id)

        # Active phase commit data
        recent_commits = []
        current_branch = "main"
        if active_phase_db_id:
            recent_commits = _get_recent_commits(conn, project_id, active_phase_db_id, 5)
            current_branch = _get_current_branch(conn, project_id, active_phase_db_id)

        # Agent sessions
        sessions = _list_agent_sessions(conn, project_id, limit=5)

    doc_parts: list[str] = []

    # Header
    doc_parts.append(f"""# Agent Handoff — {proj['name']}

**Generated:** {datetime.now().strftime('%B %d, %Y at %I:%M %p')}
**Reason:** {_format_trigger_reason(trigger_reason)}
**Model:** {settings.get('model_preference', 'claude-sonnet-4-6')}""")

    # Project summary
    color_lines = [f"  - {k}: {v}" for k, v in ds_data.get("colors", {}).items()]
    color_block = "\n**Design System Colors:**\n" + "\n".join(color_lines) if color_lines else ""
    doc_parts.append(f"""
## Project Summary

**Name:** {proj['name']}
**Description:** {proj['description']}
**Tech Stack:** {', '.join(ts_data)}{color_block}""")

    # Phase status
    phase_lines = []
    status_icons = {"completed": "✅", "in_progress": "🔄", "locked": "🔒"}
    for p in phases:
        icon = status_icons.get(p["status"], "❓")
        phase_lines.append(f"- {icon} **{p['phase_id']}: {p['name']}** — {p['status']}")

    doc_parts.append(f"""
## Current State

**Overall Progress:** {len(completed)}/{len(phases)} phases completed
**Phases In Progress:** {len(in_progress)}
**Phases Locked:** {len(locked)}
**Total Commits:** {total_commits}

### Phase Status
{chr(10).join(phase_lines)}""")

    # Active work
    if active_phase_row and active_phase_db_id:
        current_prompt = _read_prompt(project_slug, active_phase_row["prompt_path"])
        commit_lines = [
            f"  - `{c['hash']}` {c['message']} ({_fmt_ts(c['created_at'])})"
            for c in recent_commits
        ] or ["  No commits yet"]
        prompt_excerpt = current_prompt[:2000] + ("... (truncated)" if len(current_prompt) > 2000 else "")

        doc_parts.append(f"""
## What Was Being Worked On

**Active Phase:** {active_phase_row['phase_id']}: {active_phase_row['name']}
**Current Task:** {active_task or 'Not specified'}
**Branch:** {current_branch}

### Recent Commits on This Phase
{chr(10).join(commit_lines)}

### Current Prompt Content
```markdown
{prompt_excerpt}
```""")

    # Completed phase summaries
    if completed:
        summaries: list[str] = []
        for p in completed:
            story = _read_story(project_slug, p.get("story_path"), p["prompt_path"])
            if story:
                summary = story[:300] + ("..." if len(story) > 300 else "")
            else:
                content = _read_prompt(project_slug, p["prompt_path"])
                summary = _extract_brief_summary(content, 300)
            summaries.append(f"""
### {p['phase_id']}: {p['name']}
{summary}""")

        doc_parts.append(f"""
## Completed Phases Summary
{''.join(summaries)}""")

    # Key decisions
    decisions = _extract_key_decisions(project_slug, phases)
    if decisions:
        doc_parts.append(f"""
## Key Decisions Made
{chr(10).join('- ' + d for d in decisions)}""")

    # Dependencies
    dep_lines = [
        f"- **{p['phase_id']}** depends on: {', '.join(p['depends_on'])}"
        for p in phases
        if p.get("depends_on")
    ]
    if dep_lines:
        doc_parts.append(f"""
## Phase Dependencies
{chr(10).join(dep_lines)}""")

    # Version control state
    if non_main_branches or all_tags:
        vc_parts: list[str] = ["\n## Version Control State"]
        if non_main_branches:
            branch_lines = [
                f"- `{b['name']}` on {b.get('phase_name') or 'project'}: HEAD `{b['head_hash']}` ({b['commit_count']} commits)"
                for b in non_main_branches
            ]
            vc_parts.append(f"\n### Active Branches\n{chr(10).join(branch_lines)}")
        if all_tags:
            tag_lines = [
                f"- `{t['name']}` → `{t['commit_hash']}` — {t.get('message') or ''}"
                for t in all_tags
            ]
            vc_parts.append(f"\n### Tags\n{chr(10).join(tag_lines)}")
        doc_parts.append("".join(vc_parts))

    # Next steps
    next_steps = _generate_next_steps(phases, active_phase_id, active_task)
    doc_parts.append(f"""
## Recommended Next Steps
{chr(10).join(f'{i + 1}. {s}' for i, s in enumerate(next_steps))}""")

    # Previous agent sessions
    if sessions:
        session_lines = []
        for s in sessions:
            name = s.get("session_name") or f"Session {s['id']}"
            model = s["model_used"] or "unknown model"
            ended = _fmt_ts(s["ended_at"]) if s.get("ended_at") else "ongoing"
            phases_count = len(json.loads(s.get("phases_worked") or "[]"))
            session_lines.append(
                f"- **{name}** ({s['agent_type']}, {model}): {_fmt_ts(s['started_at'])} — {ended}, {phases_count} phases"
            )
        doc_parts.append(f"""
## Previous Agent Sessions
{chr(10).join(session_lines)}""")

    if notes:
        doc_parts.append(f"""
## Additional Notes
{notes}""")

    doc = "\n".join(doc_parts)
    token_info = count_tokens(doc)

    return {
        "document": doc,
        "token_count": token_info["token_count"],
        "stats": {
            "total_phases": len(phases),
            "completed": len(completed),
            "in_progress": len(in_progress),
            "locked": len(locked),
        },
    }


# ── Resumable prompt ──────────────────────────────────────────────────────────

def generate_resumable_prompt(
    project_slug: str,
    active_phase_id: Optional[str] = None,
    active_task: Optional[str] = None,
    include_completed_summaries: bool = True,
    model: str = "claude-sonnet-4-6",
) -> dict:
    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        phases = _get_phases(conn, project_id)

    ts_data = json.loads(proj["tech_stack"] or "[]")
    ds_data = json.loads(proj["design_system"] or "{}")

    completed = [p for p in phases if p["status"] == "completed"]
    locked = [p for p in phases if p["status"] == "locked"]
    active_phase = next((p for p in phases if p["phase_id"] == active_phase_id), None) if active_phase_id else None
    decisions = _extract_key_decisions(project_slug, phases)

    parts: list[str] = []

    # Project context
    color_lines = [f"- {k}: {v}" for k, v in ds_data.get("colors", {}).items()]
    color_block = "\n**Design System:**\n" + "\n".join(color_lines) if color_lines else ""
    parts.append(f"""# Resume Development — {proj['name']}

## Project Context
**Project:** {proj['name']} — {proj['description']}
**Tech Stack:** {', '.join(ts_data)}{color_block}""")

    # Completed phases
    if completed:
        parts.append("\n## Completed Phases (DO NOT rebuild these — they are done)")
        if include_completed_summaries:
            for p in completed:
                story = _read_story(project_slug, p.get("story_path"), p["prompt_path"])
                if story:
                    summary = story[:500] + ("..." if len(story) > 500 else "")
                else:
                    content = _read_prompt(project_slug, p["prompt_path"])
                    summary = _extract_brief_summary(content, 300)
                parts.append(f"\n### ✅ {p['phase_id']}: {p['name']}\n{summary}")
        else:
            parts.append("\n" + "\n".join(f"✅ {p['phase_id']}: {p['name']}" for p in completed))

    # Key decisions
    if decisions:
        parts.append(f"""
## Key Decisions Already Made (follow these)
{chr(10).join('- ' + d for d in decisions[:8])}""")

    # Current task — the main body
    if active_phase:
        current_prompt = _read_prompt(project_slug, active_phase["prompt_path"])
        parts.append(f"""
## YOUR CURRENT TASK: {active_phase['phase_id']}: {active_phase['name']}

**Status:** In progress""")
        if active_task:
            parts.append(f"""**Resume from:** {active_task}
**Important:** Previous agent was working on this specific task when the session ended. Pick up exactly from here.""")
        parts.append(f"""
### Full Prompt for This Phase
{current_prompt}""")
    else:
        next_phase = _find_next_phase(phases)
        if next_phase:
            next_prompt = _read_prompt(project_slug, next_phase["prompt_path"])
            parts.append(f"""
## YOUR CURRENT TASK: {next_phase['phase_id']}: {next_phase['name']}

**Status:** Ready to start
**Dependencies:** All met

### Full Prompt for This Phase
{next_prompt}""")

    # Upcoming phases
    if locked:
        upcoming_lines = []
        for p in locked[:5]:
            deps = p.get("depends_on", [])
            upcoming_lines.append(
                f"- 🔒 {p['phase_id']}: {p['name']}" + (f" (depends on: {', '.join(deps)})" if deps else "")
            )
        parts.append(f"""
## Upcoming Phases (for awareness, do NOT start these yet)
{chr(10).join(upcoming_lines)}""")

    # Agent instructions
    completion_phase = active_phase["phase_id"] if active_phase else (
        _find_next_phase(phases)["phase_id"] if _find_next_phase(phases) else "Phase"
    )
    parts.append(f"""
## Agent Instructions
- Continue development from the current task described above
- Follow all design system colors and specifications exactly
- Follow the key decisions already made — do not change architectural patterns
- When the current phase is complete, respond with: "{completion_phase} code complete"
- Do NOT modify completed phases unless explicitly asked
- Ask for clarification if any requirement is ambiguous""")

    resumable = "\n".join(parts)
    token_info = count_tokens(resumable, model)
    model_info = CLAUDE_MODELS.get(model, CLAUDE_MODELS["claude-sonnet-4-6"])

    return {
        "prompt": resumable,
        "token_count": token_info["token_count"],
        "cost_estimate_usd": token_info["cost_estimate_usd"],
        "cost_estimate_inr": token_info["cost_estimate_inr"],
        "model": model,
        "model_display": model_info["display_name"],
        "fits_in_context": token_info["token_count"] < model_info["max_input_tokens"],
        "percentage_of_limit": token_info["percentage_of_limit"],
        "active_phase": active_phase_id,
        "active_task": active_task,
        "sections_included": {
            "project_context": True,
            "completed_summaries": include_completed_summaries and bool(completed),
            "key_decisions": bool(decisions),
            "current_task": active_phase is not None or _find_next_phase(phases) is not None,
            "upcoming_phases": bool(locked),
        },
    }


def generate_compact_resumable(
    project_slug: str,
    active_phase_id: str,
    model: str = "claude-sonnet-4-6",
) -> dict:
    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        phases = _get_phases(conn, project_id)

    ts_data = json.loads(proj["tech_stack"] or "[]")
    active_phase = next((p for p in phases if p["phase_id"] == active_phase_id), None)
    if not active_phase:
        raise FileNotFoundError(f"Phase '{active_phase_id}' not found")

    current_prompt = _read_prompt(project_slug, active_phase["prompt_path"])
    completed_names = [f"{p['phase_id']}: {p['name']}" for p in phases if p["status"] == "completed"]

    compact = f"""# Resume: {proj['name']}
Tech: {', '.join(ts_data)}
Done: {', '.join(completed_names) if completed_names else 'None'}

## Current Task: {active_phase['phase_id']}: {active_phase['name']}

{current_prompt}

## Rules
- Do NOT modify completed phases
- Follow existing design system colors
- Confirm completion: "{active_phase['phase_id']} code complete"
"""

    token_info = count_tokens(compact, model)
    model_info = CLAUDE_MODELS.get(model, CLAUDE_MODELS["claude-sonnet-4-6"])
    return {
        "prompt": compact,
        "token_count": token_info["token_count"],
        "cost_estimate_usd": token_info["cost_estimate_usd"],
        "cost_estimate_inr": token_info["cost_estimate_inr"],
        "model": model,
        "model_display": model_info["display_name"],
        "is_compact": True,
    }


# ── Snapshot ──────────────────────────────────────────────────────────────────

def _capture_snapshot(conn, project_slug: str, proj: dict, phases: list[dict]) -> dict:
    project_id = proj["id"]
    phase_snapshots = []
    for p in phases:
        phase_db_id = p["id"]
        current_branch = _get_current_branch(conn, project_id, phase_db_id)
        head = _get_head_hash(conn, project_id, phase_db_id)
        commit_count = _get_commit_count(conn, project_id, phase_db_id)
        story = _read_story(project_slug, p.get("story_path"), p["prompt_path"])
        phase_snapshots.append({
            "phase_id": p["phase_id"],
            "name": p["name"],
            "status": p["status"],
            "current_branch": current_branch,
            "head_commit": head,
            "commit_count": commit_count,
            "has_story": bool(story),
        })

    return {
        "project": {"slug": project_slug, "name": proj["name"], "description": proj["description"]},
        "phases": phase_snapshots,
        "total_commits": _get_total_commit_count(conn, project_id),
        "timestamp": _now(),
    }


# ── Full handoff creation ─────────────────────────────────────────────────────

def create_handoff(
    project_slug: str,
    trigger_reason: str,
    active_phase_id: Optional[str] = None,
    active_task: Optional[str] = None,
    notes: Optional[str] = None,
    model: str = "claude-sonnet-4-6",
) -> dict:
    transition = generate_transition_document(
        project_slug, trigger_reason, active_phase_id, active_task, notes
    )
    resumable_full = generate_resumable_prompt(
        project_slug, active_phase_id, active_task,
        include_completed_summaries=True, model=model,
    )
    resumable_compact = None
    if active_phase_id:
        try:
            resumable_compact = generate_compact_resumable(project_slug, active_phase_id, model)
        except Exception:
            pass

    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        phases = _get_phases(conn, project_id)
        snapshot = _capture_snapshot(conn, project_slug, proj, phases)

        active_phase_db_id = None
        if active_phase_id:
            row = conn.execute(
                "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
                (project_id, active_phase_id),
            ).fetchone()
            if row:
                active_phase_db_id = row["id"]

        cur = conn.execute(
            """INSERT INTO handoffs
               (project_id, trigger_reason, active_phase_id, active_task,
                transition_doc, resumable_prompt, transition_tokens, resumable_tokens,
                model, snapshot_data, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))""",
            (
                project_id, trigger_reason, active_phase_db_id, active_task,
                transition["document"], resumable_full["prompt"],
                transition["token_count"], resumable_full["token_count"],
                model, json.dumps(snapshot),
            ),
        )
        handoff_id = cur.lastrowid

        # End current active session
        conn.execute(
            """UPDATE agent_sessions SET status = 'completed', ended_at = datetime('now'), handoff_id = ?
               WHERE project_id = ? AND status = 'active'""",
            (handoff_id, project_id),
        )

    return {
        "handoff_id": handoff_id,
        "transition": transition,
        "resumable_full": resumable_full,
        "resumable_compact": resumable_compact,
        "trigger_reason": trigger_reason,
        "created_at": _now(),
    }


def get_handoff(project_slug: str, handoff_id: int) -> dict:
    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        row = conn.execute(
            """SELECT h.*, ph.phase_id as active_phase_str, ph.name as active_phase_name
               FROM handoffs h
               LEFT JOIN phases ph ON h.active_phase_id = ph.id
               WHERE h.id = ? AND h.project_id = ?""",
            (handoff_id, project_id),
        ).fetchone()
        if not row:
            raise FileNotFoundError(f"Handoff #{handoff_id} not found")
        return dict(row)


def list_handoffs(project_slug: str) -> list[dict]:
    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        rows = conn.execute(
            """SELECT h.*, ph.phase_id as active_phase_str, ph.name as active_phase_name
               FROM handoffs h
               LEFT JOIN phases ph ON h.active_phase_id = ph.id
               WHERE h.project_id = ?
               ORDER BY h.created_at DESC""",
            (project_id,),
        ).fetchall()
        return [dict(r) for r in rows]


# ── Agent session management ──────────────────────────────────────────────────

def _list_agent_sessions(conn, project_id: int, limit: int = 10) -> list[dict]:
    rows = conn.execute(
        """SELECT s.*, h.trigger_reason as handoff_reason
           FROM agent_sessions s
           LEFT JOIN handoffs h ON s.handoff_id = h.id
           WHERE s.project_id = ?
           ORDER BY s.started_at DESC
           LIMIT ?""",
        (project_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def start_agent_session(
    project_slug: str,
    session_name: Optional[str] = None,
    agent_type: str = "claude_code",
    model_used: Optional[str] = None,
) -> dict:
    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        cur = conn.execute(
            """INSERT INTO agent_sessions
               (project_id, session_name, agent_type, model_used, started_at, status)
               VALUES (?, ?, ?, ?, datetime('now'), 'active')""",
            (project_id, session_name, agent_type, model_used),
        )
        return {"session_id": cur.lastrowid, "status": "active"}


def get_agent_sessions(project_slug: str, limit: int = 10) -> list[dict]:
    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        sessions = _list_agent_sessions(conn, project_id, limit)
    return sessions


def get_session_timeline(project_slug: str) -> list[dict]:
    sessions = get_agent_sessions(project_slug, limit=50)
    timeline = []
    for s in sessions:
        phases_worked = json.loads(s.get("phases_worked") or "[]")
        commits_made = json.loads(s.get("commits_made") or "[]")
        timeline.append({
            "session_id": s["id"],
            "session_name": s.get("session_name") or f"Session {s['id']}",
            "agent_type": s["agent_type"],
            "model": s.get("model_used"),
            "started": s["started_at"],
            "ended": s.get("ended_at"),
            "status": s["status"],
            "duration_minutes": _duration_minutes(s["started_at"], s.get("ended_at")),
            "phases_count": len(phases_worked),
            "commits_count": len(commits_made),
            "handoff_reason": s.get("handoff_reason"),
            "handoff_id": s.get("handoff_id"),
        })
    return timeline


def update_session_progress(project_slug: str, phase_id: str, commit_hash: Optional[str] = None) -> dict:
    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        session = conn.execute(
            """SELECT id, phases_worked, commits_made FROM agent_sessions
               WHERE project_id = ? AND status = 'active'
               ORDER BY started_at DESC LIMIT 1""",
            (project_id,),
        ).fetchone()
        if not session:
            return {"updated": False}
        sd = dict(session)
        phases = json.loads(sd["phases_worked"] or "[]")
        commits = json.loads(sd["commits_made"] or "[]")
        if phase_id and phase_id not in phases:
            phases.append(phase_id)
        if commit_hash and commit_hash not in commits:
            commits.append(commit_hash)
        conn.execute(
            "UPDATE agent_sessions SET phases_worked = ?, commits_made = ? WHERE id = ?",
            (json.dumps(phases), json.dumps(commits), sd["id"]),
        )
    return {"updated": True}


def get_active_session(project_slug: str) -> Optional[dict]:
    with get_db() as conn:
        proj = _get_project_row(conn, project_slug)
        project_id = proj["id"]
        row = conn.execute(
            """SELECT * FROM agent_sessions WHERE project_id = ? AND status = 'active'
               ORDER BY started_at DESC LIMIT 1""",
            (project_id,),
        ).fetchone()
        if not row:
            return None
        return dict(row)
