import hashlib
import random
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from server.config import PROJECTS_DIR
from server.database.db import get_db
from server.services.prompt_service import parse_sections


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


def _unique_hash(conn) -> str:
    while True:
        raw = f"{time.time()}-{random.random()}"
        h = hashlib.sha256(raw.encode()).hexdigest()[:8]
        if not conn.execute("SELECT 1 FROM commits WHERE hash = ?", (h,)).fetchone():
            return h


def auto_generate_message(old_content: Optional[str], new_content: str) -> str:
    if old_content is None:
        return "Initial commit"

    old_sections = parse_sections(old_content)
    new_sections = parse_sections(new_content)
    old_titles = {s["title"] for s in old_sections}
    new_titles = {s["title"] for s in new_sections}

    added = new_titles - old_titles
    removed = old_titles - new_titles
    modified = [
        ns["title"]
        for ns in new_sections
        for os_ in old_sections
        if ns["title"] == os_["title"] and ns["content"] != os_["content"]
    ]

    parts = []
    if added:
        parts.append(f"Added {', '.join(sorted(added))}")
    if removed:
        parts.append(f"Removed {', '.join(sorted(removed))}")
    if modified:
        if len(modified) <= 2:
            parts.append(f"Modified {', '.join(modified)}")
        else:
            parts.append(f"Modified {len(modified)} sections")

    return "; ".join(parts) if parts else "Minor changes"


def _snapshot_path(project_slug: str, phase_prompt_path: str, commit_hash: str) -> Path:
    phase_dir = (PROJECTS_DIR / project_slug / phase_prompt_path).parent
    return phase_dir / ".history" / "objects" / f"{commit_hash}.md"


# ── Core commit operations ────────────────────────────────────────────────────

def create_commit(
    project_slug: str,
    phase_id: str,
    content: str,
    message: Optional[str] = None,
    scope: str = "prompt",
    merge_parent_hash: Optional[str] = None,
) -> dict:
    if not content.strip():
        raise ValueError("Cannot commit empty prompt")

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
        phase_dict = dict(phase)
        phase_db_id = phase_dict["id"]

        branch_row = conn.execute(
            "SELECT name, head_hash FROM branches WHERE project_id = ? AND phase_id = ? AND is_current = 1",
            (project_id, phase_db_id),
        ).fetchone()
        current_branch = branch_row["name"] if branch_row else "main"
        parent_hash = branch_row["head_hash"] if branch_row else None

        # Auto-generate message when not provided
        if message is None:
            old_content = None
            if parent_hash:
                parent_row = conn.execute(
                    "SELECT snapshot_path FROM commits WHERE hash = ?", (parent_hash,)
                ).fetchone()
                if parent_row and parent_row["snapshot_path"]:
                    parent_snap = PROJECTS_DIR / project_slug / parent_row["snapshot_path"]
                    if parent_snap.exists():
                        old_content = parent_snap.read_text(encoding="utf-8")
            message = auto_generate_message(old_content, content)

        commit_hash = _unique_hash(conn)

        snap = _snapshot_path(project_slug, phase_dict["prompt_path"], commit_hash)
        _write_text(snap, content)
        snapshot_rel = snap.relative_to(PROJECTS_DIR / project_slug).as_posix()

        try:
            from server.services.token_service import count_tokens, get_project_settings
            _model = get_project_settings(project_slug).get("model_preference", "claude-sonnet-4-6")
            token_count = count_tokens(content, _model)["token_count"]
        except Exception:
            token_count = max(1, int(len(content.split()) * 1.3))
        now = _now()

        conn.execute(
            """INSERT INTO commits (hash, project_id, phase_id, scope, branch, parent_hash,
               merge_parent_hash, message, snapshot_path, token_count, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (commit_hash, project_id, phase_db_id, scope, current_branch, parent_hash,
             merge_parent_hash, message, snapshot_rel, token_count, now),
        )

        if branch_row:
            conn.execute(
                "UPDATE branches SET head_hash = ? WHERE project_id = ? AND phase_id = ? AND is_current = 1",
                (commit_hash, project_id, phase_db_id),
            )
        else:
            conn.execute(
                """INSERT INTO branches (project_id, phase_id, scope, name, head_hash, is_current)
                   VALUES (?, ?, 'prompt', 'main', ?, 1)""",
                (project_id, phase_db_id, commit_hash),
            )

        return {
            "hash": commit_hash,
            "parent_hash": parent_hash,
            "merge_parent_hash": merge_parent_hash,
            "branch": current_branch,
            "message": message,
            "token_count": token_count,
            "created_at": now,
            "snapshot_path": snapshot_rel,
        }


def get_commit(project_slug: str, commit_hash: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")

        row = conn.execute(
            """SELECT c.*, p.phase_id as phase_id_str
               FROM commits c
               LEFT JOIN phases p ON c.phase_id = p.id
               WHERE c.hash = ? AND c.project_id = ?""",
            (commit_hash, project["id"]),
        ).fetchone()
        if not row:
            raise FileNotFoundError(f"Commit '{commit_hash}' not found")
        commit = dict(row)

    content = ""
    if commit.get("snapshot_path"):
        snap = PROJECTS_DIR / project_slug / commit["snapshot_path"]
        if snap.exists():
            content = snap.read_text(encoding="utf-8")
    commit["content"] = content
    return commit


def get_history(
    project_slug: str,
    phase_id: Optional[str] = None,
    branch: str = "main",
    limit: int = 50,
    offset: int = 0,
) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        project_id = project["id"]

        phase_db_id = None
        if phase_id:
            phase_row = conn.execute(
                "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
                (project_id, phase_id),
            ).fetchone()
            if phase_row:
                phase_db_id = phase_row["id"]

        if phase_db_id is not None:
            base_params = [project_id, phase_db_id, branch]
            where = "c.project_id = ? AND c.phase_id = ? AND c.branch = ?"
        else:
            base_params = [project_id, branch]
            where = "c.project_id = ? AND c.branch = ?"

        total = conn.execute(
            f"SELECT COUNT(*) as cnt FROM commits c WHERE {where}", base_params
        ).fetchone()["cnt"]

        rows = conn.execute(
            f"""SELECT c.hash, c.parent_hash, c.merge_parent_hash, c.branch, c.message, c.token_count,
                       c.created_at, p.phase_id, p.name as phase_name,
                       (SELECT GROUP_CONCAT(t.name, ',') FROM tags t WHERE t.commit_hash = c.hash) as tag_names
                FROM commits c
                LEFT JOIN phases p ON c.phase_id = p.id
                WHERE {where}
                ORDER BY c.created_at DESC
                LIMIT ? OFFSET ?""",
            base_params + [limit, offset],
        ).fetchall()

        current_head = None
        if phase_db_id is not None:
            br = conn.execute(
                "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id = ? AND is_current = 1",
                (project_id, phase_db_id),
            ).fetchone()
            if br:
                current_head = br["head_hash"]

    commits = []
    for row in rows:
        c = dict(row)
        c["tags"] = [t for t in (c.pop("tag_names") or "").split(",") if t]
        commits.append(c)

    return {
        "commits": commits,
        "total_count": total,
        "has_more": offset + limit < total,
        "current_branch": branch,
        "current_head": current_head,
    }


def _build_side_by_side(old_lines: list, new_lines: list) -> list:
    import difflib

    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    result = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                result.append({
                    "type": "equal",
                    "left_line": i + 1, "right_line": j + 1,
                    "left": old_lines[i].rstrip("\n"),
                    "right": new_lines[j].rstrip("\n"),
                })
        elif op == "replace":
            for k in range(max(i2 - i1, j2 - j1)):
                left = old_lines[i1 + k].rstrip("\n") if i1 + k < i2 else None
                right = new_lines[j1 + k].rstrip("\n") if j1 + k < j2 else None
                result.append({
                    "type": "modified",
                    "left_line": (i1 + k + 1) if left is not None else None,
                    "right_line": (j1 + k + 1) if right is not None else None,
                    "left": left, "right": right,
                })
        elif op == "delete":
            for i in range(i1, i2):
                result.append({
                    "type": "deleted",
                    "left_line": i + 1, "right_line": None,
                    "left": old_lines[i].rstrip("\n"), "right": None,
                })
        elif op == "insert":
            for j in range(j1, j2):
                result.append({
                    "type": "added",
                    "left_line": None, "right_line": j + 1,
                    "left": None, "right": new_lines[j].rstrip("\n"),
                })
    return result


def get_diff(project_slug: str, old_hash: str, new_hash: str) -> dict:
    old_commit = get_commit(project_slug, old_hash)
    new_commit = get_commit(project_slug, new_hash)

    old_lines = old_commit["content"].splitlines(keepends=True)
    new_lines = new_commit["content"].splitlines(keepends=True)
    lines = _build_side_by_side(old_lines, new_lines)

    return {
        "old_commit": {
            "hash": old_hash,
            "message": old_commit.get("message"),
            "created_at": old_commit.get("created_at"),
            "token_count": old_commit.get("token_count"),
        },
        "new_commit": {
            "hash": new_hash,
            "message": new_commit.get("message"),
            "created_at": new_commit.get("created_at"),
            "token_count": new_commit.get("token_count"),
        },
        "stats": {
            "additions": sum(1 for d in lines if d["type"] == "added"),
            "deletions": sum(1 for d in lines if d["type"] == "deleted"),
            "modifications": sum(1 for d in lines if d["type"] == "modified"),
            "token_delta": (new_commit.get("token_count") or 0) - (old_commit.get("token_count") or 0),
        },
        "lines": lines,
    }


def rollback(project_slug: str, phase_id: str, target_hash: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        phase = conn.execute(
            "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
            (project["id"], phase_id),
        ).fetchone()
        if not phase:
            raise FileNotFoundError(f"Phase '{phase_id}' not found")
        commit_row = conn.execute(
            "SELECT * FROM commits WHERE hash = ? AND project_id = ? AND phase_id = ?",
            (target_hash, project["id"], phase["id"]),
        ).fetchone()
        if not commit_row:
            raise FileNotFoundError(f"Commit '{target_hash}' not found for this phase")
        commit = dict(commit_row)

    if not commit.get("snapshot_path"):
        raise FileNotFoundError("Commit has no snapshot file")
    snap = PROJECTS_DIR / project_slug / commit["snapshot_path"]
    if not snap.exists():
        raise FileNotFoundError(f"Snapshot file not found")

    content = snap.read_text(encoding="utf-8")

    from server.services.prompt_service import _find_phase, _write_text as _pt_write
    _, prompt_path = _find_phase(project_slug, phase_id)
    _pt_write(prompt_path, content)

    new_commit = create_commit(project_slug, phase_id, content, f"Rolled back to {target_hash}")

    now = _now()
    with get_db() as conn:
        proj = conn.execute("SELECT id FROM projects WHERE slug = ?", (project_slug,)).fetchone()
        ph = conn.execute(
            "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
            (proj["id"], phase_id),
        ).fetchone()
        conn.execute("UPDATE phases SET updated_at = ? WHERE id = ?", (now, ph["id"]))
        conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, proj["id"]))

    return {**new_commit, "content": content}


def get_snapshot_content(project_slug: str, commit_hash: str) -> str:
    return get_commit(project_slug, commit_hash).get("content", "")


def compare_with_working(project_slug: str, phase_id: str) -> dict:
    from server.services.prompt_service import _find_phase

    _, prompt_path = _find_phase(project_slug, phase_id)
    try:
        working = prompt_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        working = ""

    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        phase = conn.execute(
            "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
            (project["id"], phase_id),
        ).fetchone()
        if not phase:
            raise FileNotFoundError(f"Phase '{phase_id}' not found")
        br = conn.execute(
            "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id = ? AND is_current = 1",
            (project["id"], phase["id"]),
        ).fetchone()

    working_lines = working.splitlines(keepends=True)
    working_tokens = max(1, int(len(working.split()) * 1.3))

    if not br:
        lines = [
            {"type": "added", "left_line": None, "right_line": j + 1,
             "left": None, "right": l.rstrip("\n")}
            for j, l in enumerate(working_lines)
        ]
        return {
            "old_commit": {"hash": "none", "message": "No commits yet", "created_at": None, "token_count": 0},
            "new_commit": {"hash": "working", "message": "Working copy", "created_at": None, "token_count": working_tokens},
            "stats": {"additions": len(lines), "deletions": 0, "modifications": 0, "token_delta": working_tokens},
            "lines": lines,
        }

    head_commit = get_commit(project_slug, br["head_hash"])
    head_lines = head_commit["content"].splitlines(keepends=True)
    lines = _build_side_by_side(head_lines, working_lines)

    return {
        "old_commit": {
            "hash": br["head_hash"],
            "message": head_commit.get("message"),
            "created_at": head_commit.get("created_at"),
            "token_count": head_commit.get("token_count"),
        },
        "new_commit": {"hash": "working", "message": "Working copy", "created_at": None, "token_count": working_tokens},
        "stats": {
            "additions": sum(1 for d in lines if d["type"] == "added"),
            "deletions": sum(1 for d in lines if d["type"] == "deleted"),
            "modifications": sum(1 for d in lines if d["type"] == "modified"),
            "token_delta": working_tokens - (head_commit.get("token_count") or 0),
        },
        "lines": lines,
    }


def get_commit_count(project_slug: str, phase_id: Optional[str] = None) -> int:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return 0
        if phase_id:
            phase = conn.execute(
                "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
                (project["id"], phase_id),
            ).fetchone()
            if not phase:
                return 0
            return conn.execute(
                "SELECT COUNT(*) as cnt FROM commits WHERE project_id = ? AND phase_id = ?",
                (project["id"], phase["id"]),
            ).fetchone()["cnt"]
        return conn.execute(
            "SELECT COUNT(*) as cnt FROM commits WHERE project_id = ?", (project["id"],)
        ).fetchone()["cnt"]


def get_version_summary(project_slug: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return {"total_commits": 0, "latest_message": None, "latest_at": None, "total_tags": 0, "phases": []}
        project_id = project["id"]

        total_commits = conn.execute(
            "SELECT COUNT(*) as cnt FROM commits WHERE project_id = ?", (project_id,)
        ).fetchone()["cnt"]

        latest_row = conn.execute(
            "SELECT message, created_at FROM commits WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
            (project_id,),
        ).fetchone()

        total_tags = conn.execute(
            "SELECT COUNT(*) as cnt FROM tags WHERE project_id = ?", (project_id,)
        ).fetchone()["cnt"]

        phase_rows = conn.execute(
            """SELECT p.phase_id,
                      COUNT(c.id) as commit_count,
                      MAX(c.created_at) as latest_at
               FROM phases p
               LEFT JOIN commits c ON c.phase_id = p.id AND c.project_id = p.project_id
               WHERE p.project_id = ?
               GROUP BY p.id, p.phase_id
               ORDER BY p.sort_order""",
            (project_id,),
        ).fetchall()

        phases = []
        for row in phase_rows:
            r = dict(row)
            if r["commit_count"] > 0:
                msg_row = conn.execute(
                    """SELECT message FROM commits
                       WHERE project_id = ? AND phase_id = (
                           SELECT id FROM phases WHERE project_id = ? AND phase_id = ?
                       )
                       ORDER BY created_at DESC LIMIT 1""",
                    (project_id, project_id, r["phase_id"]),
                ).fetchone()
                r["latest_message"] = msg_row["message"] if msg_row else None
            else:
                r["latest_message"] = None
            phases.append(r)

    return {
        "total_commits": total_commits,
        "latest_message": latest_row["message"] if latest_row else None,
        "latest_at": latest_row["created_at"] if latest_row else None,
        "total_tags": total_tags,
        "phases": phases,
    }


# ── Tag operations ────────────────────────────────────────────────────────────

TAG_RE = re.compile(r"^[a-zA-Z0-9._-]{1,50}$")


def create_tag(
    project_slug: str,
    commit_hash: str,
    tag_name: str,
    message: Optional[str] = None,
) -> dict:
    if not TAG_RE.match(tag_name):
        raise ValueError("Tag name must be alphanumeric with hyphens/dots only, max 50 chars")

    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        project_id = project["id"]

        commit = conn.execute(
            "SELECT id, phase_id FROM commits WHERE hash = ? AND project_id = ?",
            (commit_hash, project_id),
        ).fetchone()
        if not commit:
            raise FileNotFoundError(f"Commit '{commit_hash}' not found")

        existing = conn.execute(
            "SELECT id FROM tags WHERE project_id = ? AND phase_id IS ? AND name = ?",
            (project_id, commit["phase_id"], tag_name),
        ).fetchone()
        if existing:
            raise ValueError(f"Tag '{tag_name}' already exists")

        now = _now()
        conn.execute(
            """INSERT INTO tags (project_id, phase_id, name, commit_hash, message, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (project_id, commit["phase_id"], tag_name, commit_hash, message, now),
        )

    return {"name": tag_name, "commit_hash": commit_hash, "message": message, "created_at": now}


def list_tags(project_slug: str, phase_id: Optional[str] = None) -> list[dict]:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return []
        project_id = project["id"]

        if phase_id:
            phase = conn.execute(
                "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
                (project_id, phase_id),
            ).fetchone()
            if not phase:
                return []
            rows = conn.execute(
                """SELECT t.name, t.commit_hash, t.message, t.created_at, c.message as commit_message
                   FROM tags t LEFT JOIN commits c ON t.commit_hash = c.hash
                   WHERE t.project_id = ? AND t.phase_id = ?
                   ORDER BY t.created_at DESC""",
                (project_id, phase["id"]),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT t.name, t.commit_hash, t.message, t.created_at, c.message as commit_message
                   FROM tags t LEFT JOIN commits c ON t.commit_hash = c.hash
                   WHERE t.project_id = ?
                   ORDER BY t.created_at DESC""",
                (project_id,),
            ).fetchall()

    return [dict(r) for r in rows]


def delete_tag(project_slug: str, tag_name: str) -> bool:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return False
        result = conn.execute(
            "DELETE FROM tags WHERE project_id = ? AND name = ?",
            (project["id"], tag_name),
        )
        return result.rowcount > 0


def get_commit_by_tag(project_slug: str, tag_name: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        tag = conn.execute(
            "SELECT commit_hash FROM tags WHERE project_id = ? AND name = ?",
            (project["id"], tag_name),
        ).fetchone()
        if not tag:
            raise FileNotFoundError(f"Tag '{tag_name}' not found")

    return get_commit(project_slug, tag["commit_hash"])
