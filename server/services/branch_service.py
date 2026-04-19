import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from server.config import PROJECTS_DIR
from server.database.db import get_db

BRANCH_RE = re.compile(r"^[a-zA-Z0-9._/-]{1,100}$")
MAX_BRANCHES_PER_PHASE = 20
MAX_BRANCHES_PROJECT = 10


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


def _validate_branch_name(name: str) -> None:
    if not BRANCH_RE.match(name):
        raise ValueError("Branch name may only contain letters, digits, hyphens, dots, underscores, or slashes (max 100 chars)")
    if name == "main":
        raise ValueError("'main' is a reserved branch name")
    if name.startswith("-") or name.startswith("."):
        raise ValueError("Branch name cannot start with '-' or '.'")
    if ".." in name or "//" in name:
        raise ValueError("Branch name cannot contain '..' or '//'")


def _get_project_and_phase(conn, project_slug: str, phase_id: Optional[str]):
    project = conn.execute(
        "SELECT id FROM projects WHERE slug = ?", (project_slug,)
    ).fetchone()
    if not project:
        raise FileNotFoundError(f"Project '{project_slug}' not found")
    project_id = project["id"]

    phase_db_id = None
    if phase_id:
        phase = conn.execute(
            "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
            (project_id, phase_id),
        ).fetchone()
        if not phase:
            raise FileNotFoundError(f"Phase '{phase_id}' not found")
        phase_db_id = phase["id"]

    return project_id, phase_db_id


def _get_ancestors(conn, commit_hash: str) -> list[str]:
    ancestors = []
    current = commit_hash
    seen = set()
    while current and current not in seen:
        seen.add(current)
        ancestors.append(current)
        row = conn.execute(
            "SELECT parent_hash FROM commits WHERE hash = ?", (current,)
        ).fetchone()
        current = row["parent_hash"] if row and row["parent_hash"] else None
    return ancestors


def find_common_ancestor(
    conn, project_id: int, phase_db_id: Optional[int], branch_a: str, branch_b: str
) -> Optional[str]:
    if phase_db_id is not None:
        where = "project_id = ? AND phase_id = ? AND name = ?"
        params_a = (project_id, phase_db_id, branch_a)
        params_b = (project_id, phase_db_id, branch_b)
    else:
        where = "project_id = ? AND phase_id IS NULL AND name = ?"
        params_a = (project_id, branch_a)
        params_b = (project_id, branch_b)

    head_a = conn.execute(f"SELECT head_hash FROM branches WHERE {where}", params_a).fetchone()
    head_b = conn.execute(f"SELECT head_hash FROM branches WHERE {where}", params_b).fetchone()

    if not head_a or not head_b:
        return None

    ancestors_a = set(_get_ancestors(conn, head_a["head_hash"]))

    current = head_b["head_hash"]
    seen = set()
    while current and current not in seen:
        if current in ancestors_a:
            return current
        seen.add(current)
        row = conn.execute("SELECT parent_hash FROM commits WHERE hash = ?", (current,)).fetchone()
        current = row["parent_hash"] if row and row["parent_hash"] else None

    return None


def _count_commits_after(conn, project_id: int, phase_db_id: Optional[int], branch_name: str, base_hash: Optional[str]) -> int:
    if phase_db_id is not None:
        head_row = conn.execute(
            "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
            (project_id, phase_db_id, branch_name),
        ).fetchone()
    else:
        head_row = conn.execute(
            "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id IS NULL AND name = ?",
            (project_id, branch_name),
        ).fetchone()

    if not head_row:
        return 0

    count = 0
    current = head_row["head_hash"]
    seen = set()
    while current and current not in seen and current != base_hash:
        seen.add(current)
        count += 1
        row = conn.execute("SELECT parent_hash FROM commits WHERE hash = ?", (current,)).fetchone()
        current = row["parent_hash"] if row and row["parent_hash"] else None

    return count


# ── Public API ────────────────────────────────────────────────────────────────

def create_branch(
    project_slug: str,
    branch_name: str,
    phase_id: Optional[str] = None,
    from_branch: str = "main",
    from_hash: Optional[str] = None,
) -> dict:
    _validate_branch_name(branch_name)

    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)
        scope = "prompt" if phase_db_id is not None else "project"

        # Enforce max branch limits
        if phase_db_id is not None:
            count = conn.execute(
                "SELECT COUNT(*) as cnt FROM branches WHERE project_id = ? AND phase_id = ?",
                (project_id, phase_db_id),
            ).fetchone()["cnt"]
            if count >= MAX_BRANCHES_PER_PHASE:
                raise ValueError(f"Maximum {MAX_BRANCHES_PER_PHASE} branches per phase reached")
        else:
            count = conn.execute(
                "SELECT COUNT(*) as cnt FROM branches WHERE project_id = ? AND phase_id IS NULL",
                (project_id,),
            ).fetchone()["cnt"]
            if count >= MAX_BRANCHES_PROJECT:
                raise ValueError(f"Maximum {MAX_BRANCHES_PROJECT} project-level branches reached")

        # Check uniqueness
        if phase_db_id is not None:
            existing = conn.execute(
                "SELECT id FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
                (project_id, phase_db_id, branch_name),
            ).fetchone()
        else:
            existing = conn.execute(
                "SELECT id FROM branches WHERE project_id = ? AND phase_id IS NULL AND name = ?",
                (project_id, branch_name),
            ).fetchone()
        if existing:
            raise ValueError(f"Branch '{branch_name}' already exists")

        # Determine starting commit
        if from_hash:
            commit_row = conn.execute(
                "SELECT hash FROM commits WHERE hash = ? AND project_id = ?",
                (from_hash, project_id),
            ).fetchone()
            if not commit_row:
                raise FileNotFoundError(f"Commit '{from_hash}' not found")
            start_hash = from_hash
        else:
            if phase_db_id is not None:
                from_row = conn.execute(
                    "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
                    (project_id, phase_db_id, from_branch),
                ).fetchone()
            else:
                from_row = conn.execute(
                    "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id IS NULL AND name = ?",
                    (project_id, from_branch),
                ).fetchone()
            if not from_row:
                raise FileNotFoundError(f"Source branch '{from_branch}' has no commits yet")
            start_hash = from_row["head_hash"]

        now = _now()

        if phase_db_id is not None:
            conn.execute(
                """INSERT INTO branches (project_id, phase_id, scope, name, head_hash, is_current, created_at)
                   VALUES (?, ?, ?, ?, ?, 0, ?)""",
                (project_id, phase_db_id, scope, branch_name, start_hash, now),
            )
        else:
            # Project-level branch: create entries for each phase that has commits
            conn.execute(
                """INSERT INTO branches (project_id, phase_id, scope, name, head_hash, is_current, created_at)
                   VALUES (?, NULL, 'project', ?, ?, 0, ?)""",
                (project_id, branch_name, start_hash, now),
            )
            # Also create per-phase branches mirroring current HEAD
            phase_rows = conn.execute(
                "SELECT p.id, b.head_hash FROM phases p "
                "JOIN branches b ON b.project_id = p.project_id AND b.phase_id = p.id AND b.name = ? "
                "WHERE p.project_id = ?",
                (from_branch, project_id),
            ).fetchall()
            for pr in phase_rows:
                conn.execute(
                    """INSERT OR IGNORE INTO branches (project_id, phase_id, scope, name, head_hash, is_current, created_at)
                       VALUES (?, ?, 'prompt', ?, ?, 0, ?)""",
                    (project_id, pr["id"], branch_name, pr["head_hash"], now),
                )

    return {
        "name": branch_name,
        "scope": scope,
        "phase_id": phase_id,
        "head_hash": start_hash,
        "from_branch": from_branch,
        "from_hash": start_hash,
        "created_at": now,
    }


def switch_branch(
    project_slug: str,
    branch_name: str,
    phase_id: Optional[str] = None,
    force: bool = False,
) -> dict:
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        if phase_db_id is not None:
            target = conn.execute(
                "SELECT head_hash, name FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
                (project_id, phase_db_id, branch_name),
            ).fetchone()
        else:
            target = conn.execute(
                "SELECT head_hash, name FROM branches WHERE project_id = ? AND phase_id IS NULL AND name = ?",
                (project_id, branch_name),
            ).fetchone()

        if not target:
            raise FileNotFoundError(f"Branch '{branch_name}' not found")

        if not force and phase_db_id is not None:
            # Check for uncommitted changes
            from server.services.prompt_service import _find_phase
            try:
                phase_dict, prompt_path = _find_phase(project_slug, phase_id)
                working = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""
            except Exception:
                working = ""

            current_br = conn.execute(
                "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id = ? AND is_current = 1",
                (project_id, phase_db_id),
            ).fetchone()

            if current_br:
                snap_row = conn.execute(
                    "SELECT snapshot_path FROM commits WHERE hash = ?", (current_br["head_hash"],)
                ).fetchone()
                if snap_row and snap_row["snapshot_path"]:
                    snap = PROJECTS_DIR / project_slug / snap_row["snapshot_path"]
                    head_content = snap.read_text(encoding="utf-8") if snap.exists() else ""
                    if working.strip() != head_content.strip():
                        return {
                            "status": "uncommitted_changes",
                            "message": "You have uncommitted changes. Commit or discard before switching.",
                            "changed_files": [f"{phase_id}/prompt.md"],
                        }

        # Set all branches for this scope to not current, set target to current
        if phase_db_id is not None:
            conn.execute(
                "UPDATE branches SET is_current = 0 WHERE project_id = ? AND phase_id = ?",
                (project_id, phase_db_id),
            )
            conn.execute(
                "UPDATE branches SET is_current = 1 WHERE project_id = ? AND phase_id = ? AND name = ?",
                (project_id, phase_db_id, branch_name),
            )
        else:
            conn.execute(
                "UPDATE branches SET is_current = 0 WHERE project_id = ? AND phase_id IS NULL",
                (project_id,),
            )
            conn.execute(
                "UPDATE branches SET is_current = 1 WHERE project_id = ? AND phase_id IS NULL AND name = ?",
                (project_id, branch_name),
            )

        target_head = target["head_hash"]
        head_message = None

        # Write content to prompt.md
        if phase_db_id is not None:
            snap_row = conn.execute(
                "SELECT snapshot_path, message FROM commits WHERE hash = ?", (target_head,)
            ).fetchone()
            if snap_row:
                head_message = snap_row["message"]
                if snap_row["snapshot_path"]:
                    snap = PROJECTS_DIR / project_slug / snap_row["snapshot_path"]
                    if snap.exists():
                        content = snap.read_text(encoding="utf-8")
                        from server.services.prompt_service import _find_phase
                        _, prompt_path = _find_phase(project_slug, phase_id)
                        _write_text(prompt_path, content)
        else:
            # Project-level: also switch per-phase branches
            phase_branches = conn.execute(
                "SELECT b.phase_id, b.head_hash, b.name FROM branches b "
                "WHERE b.project_id = ? AND b.phase_id IS NOT NULL AND b.name = ?",
                (project_id, branch_name),
            ).fetchall()
            for pb in phase_branches:
                conn.execute(
                    "UPDATE branches SET is_current = 0 WHERE project_id = ? AND phase_id = ?",
                    (project_id, pb["phase_id"]),
                )
                conn.execute(
                    "UPDATE branches SET is_current = 1 WHERE project_id = ? AND phase_id = ? AND name = ?",
                    (project_id, pb["phase_id"], branch_name),
                )
                snap_row = conn.execute(
                    "SELECT snapshot_path FROM commits WHERE hash = ?", (pb["head_hash"],)
                ).fetchone()
                if snap_row and snap_row["snapshot_path"]:
                    phase_row = conn.execute(
                        "SELECT phase_id, prompt_path FROM phases WHERE id = ?", (pb["phase_id"],)
                    ).fetchone()
                    if phase_row:
                        snap = PROJECTS_DIR / project_slug / snap_row["snapshot_path"]
                        if snap.exists():
                            content = snap.read_text(encoding="utf-8")
                            prompt_path = PROJECTS_DIR / project_slug / phase_row["prompt_path"]
                            _write_text(prompt_path, content)

    return {
        "status": "switched",
        "branch": branch_name,
        "head_hash": target_head,
        "head_message": head_message,
    }


def list_branches(project_slug: str, phase_id: Optional[str] = None) -> list[dict]:
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        if phase_db_id is not None:
            rows = conn.execute(
                """SELECT b.name, b.head_hash, b.is_current, b.created_at, b.scope,
                          c.message as head_message, c.created_at as head_date,
                          c.token_count as head_tokens
                   FROM branches b
                   LEFT JOIN commits c ON c.hash = b.head_hash
                   WHERE b.project_id = ? AND b.phase_id = ?
                   ORDER BY b.is_current DESC, b.created_at DESC""",
                (project_id, phase_db_id),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT b.name, b.head_hash, b.is_current, b.created_at, b.scope,
                          c.message as head_message, c.created_at as head_date,
                          c.token_count as head_tokens
                   FROM branches b
                   LEFT JOIN commits c ON c.hash = b.head_hash
                   WHERE b.project_id = ? AND b.phase_id IS NULL
                   ORDER BY b.is_current DESC, b.created_at DESC""",
                (project_id,),
            ).fetchall()

        result = []
        for row in rows:
            r = dict(row)
            r["is_current"] = bool(r["is_current"])

            # Calculate commit count
            if phase_db_id is not None:
                cnt = conn.execute(
                    "SELECT COUNT(*) as cnt FROM commits WHERE project_id = ? AND phase_id = ? AND branch = ?",
                    (project_id, phase_db_id, r["name"]),
                ).fetchone()["cnt"]
            else:
                cnt = conn.execute(
                    "SELECT COUNT(*) as cnt FROM commits WHERE project_id = ? AND branch = ?",
                    (project_id, r["name"]),
                ).fetchone()["cnt"]
            r["commit_count"] = cnt

            # Calculate ahead/behind vs main (skip for main itself)
            if r["name"] != "main":
                base = find_common_ancestor(conn, project_id, phase_db_id, r["name"], "main")
                r["is_ahead"] = _count_commits_after(conn, project_id, phase_db_id, r["name"], base)
                r["is_behind"] = _count_commits_after(conn, project_id, phase_db_id, "main", base)
            else:
                r["is_ahead"] = 0
                r["is_behind"] = 0

            result.append(r)

    return result


def delete_branch(
    project_slug: str,
    branch_name: str,
    phase_id: Optional[str] = None,
    force: bool = False,
) -> dict:
    if branch_name == "main":
        raise ValueError("Cannot delete the 'main' branch")

    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        if phase_db_id is not None:
            branch = conn.execute(
                "SELECT id, is_current FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
                (project_id, phase_db_id, branch_name),
            ).fetchone()
        else:
            branch = conn.execute(
                "SELECT id, is_current FROM branches WHERE project_id = ? AND phase_id IS NULL AND name = ?",
                (project_id, branch_name),
            ).fetchone()

        if not branch:
            raise FileNotFoundError(f"Branch '{branch_name}' not found")
        if branch["is_current"]:
            raise ValueError("Cannot delete the currently active branch. Switch to another branch first.")

        if not force:
            # Check for unmerged commits (commits on this branch not reachable from main)
            base = find_common_ancestor(conn, project_id, phase_db_id, branch_name, "main")
            unmerged = _count_commits_after(conn, project_id, phase_db_id, branch_name, base)
            if unmerged > 0:
                return {
                    "status": "unmerged",
                    "message": f"Branch has {unmerged} unmerged commit(s). Use force=true to delete.",
                    "unmerged_count": unmerged,
                }

        if phase_db_id is not None:
            conn.execute(
                "DELETE FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
                (project_id, phase_db_id, branch_name),
            )
        else:
            conn.execute(
                "DELETE FROM branches WHERE project_id = ? AND name = ?",
                (project_id, branch_name),
            )

    return {"status": "deleted", "name": branch_name}


def rename_branch(
    project_slug: str,
    old_name: str,
    new_name: str,
    phase_id: Optional[str] = None,
) -> dict:
    if old_name == "main":
        raise ValueError("Cannot rename 'main' branch")
    _validate_branch_name(new_name)

    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        if phase_db_id is not None:
            existing = conn.execute(
                "SELECT id FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
                (project_id, phase_db_id, old_name),
            ).fetchone()
            conflict = conn.execute(
                "SELECT id FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
                (project_id, phase_db_id, new_name),
            ).fetchone()
        else:
            existing = conn.execute(
                "SELECT id FROM branches WHERE project_id = ? AND phase_id IS NULL AND name = ?",
                (project_id, old_name),
            ).fetchone()
            conflict = conn.execute(
                "SELECT id FROM branches WHERE project_id = ? AND phase_id IS NULL AND name = ?",
                (project_id, new_name),
            ).fetchone()

        if not existing:
            raise FileNotFoundError(f"Branch '{old_name}' not found")
        if conflict:
            raise ValueError(f"Branch '{new_name}' already exists")

        conn.execute(
            "UPDATE branches SET name = ? WHERE project_id = ? AND name = ?",
            (new_name, project_id, old_name),
        )
        conn.execute(
            "UPDATE commits SET branch = ? WHERE project_id = ? AND branch = ?",
            (new_name, project_id, old_name),
        )

    return {"old_name": old_name, "new_name": new_name}


def get_current_branch(project_slug: str, phase_id: Optional[str] = None) -> dict:
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        if phase_db_id is not None:
            row = conn.execute(
                """SELECT b.name, b.head_hash, b.is_current, b.scope,
                          c.message as head_message, c.created_at as head_date
                   FROM branches b
                   LEFT JOIN commits c ON c.hash = b.head_hash
                   WHERE b.project_id = ? AND b.phase_id = ? AND b.is_current = 1""",
                (project_id, phase_db_id),
            ).fetchone()
        else:
            row = conn.execute(
                """SELECT b.name, b.head_hash, b.is_current, b.scope,
                          c.message as head_message, c.created_at as head_date
                   FROM branches b
                   LEFT JOIN commits c ON c.hash = b.head_hash
                   WHERE b.project_id = ? AND b.phase_id IS NULL AND b.is_current = 1""",
                (project_id,),
            ).fetchone()

    if not row:
        return {"name": "main", "head_hash": None, "is_current": True, "scope": "prompt"}
    return dict(row)
