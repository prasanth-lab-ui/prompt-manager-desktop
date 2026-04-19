import difflib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from server.config import PROJECTS_DIR
from server.database.db import get_db
from server.services.branch_service import find_common_ancestor, _get_project_and_phase


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_branch_head_content(conn, project_slug: str, project_id: int, phase_db_id: Optional[int], branch_name: str) -> tuple[Optional[str], Optional[str]]:
    """Return (commit_hash, content) for the HEAD of a branch."""
    if phase_db_id is not None:
        br = conn.execute(
            "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
            (project_id, phase_db_id, branch_name),
        ).fetchone()
    else:
        br = conn.execute(
            "SELECT head_hash FROM branches WHERE project_id = ? AND phase_id IS NULL AND name = ?",
            (project_id, branch_name),
        ).fetchone()

    if not br:
        return None, None

    commit_hash = br["head_hash"]
    snap_row = conn.execute(
        "SELECT snapshot_path FROM commits WHERE hash = ?", (commit_hash,)
    ).fetchone()
    if not snap_row or not snap_row["snapshot_path"]:
        return commit_hash, ""

    snap = PROJECTS_DIR / project_slug / snap_row["snapshot_path"]
    content = snap.read_text(encoding="utf-8") if snap.exists() else ""
    return commit_hash, content


def _get_commit_content(conn, project_slug: str, commit_hash: str) -> str:
    snap_row = conn.execute(
        "SELECT snapshot_path FROM commits WHERE hash = ?", (commit_hash,)
    ).fetchone()
    if not snap_row or not snap_row["snapshot_path"]:
        return ""
    snap = PROJECTS_DIR / project_slug / snap_row["snapshot_path"]
    return snap.read_text(encoding="utf-8") if snap.exists() else ""


def _detect_section(lines: list[str], line_index: int) -> str:
    """Find the nearest ## section header at or before line_index."""
    for i in range(min(line_index, len(lines) - 1), -1, -1):
        line = lines[i].rstrip("\n") if i < len(lines) else ""
        if line.startswith("## "):
            return line[3:].strip()
    return "Preamble"


def three_way_merge(base_content: str, source_content: str, target_content: str) -> dict:
    """
    Perform a three-way merge. Returns:
    {
        status: "clean" | "conflict",
        merged_content: str,
        conflicts: list[dict],
        auto_resolved_count: int,
        conflict_count: int,
    }
    """
    base = base_content.splitlines(keepends=True)
    src = source_content.splitlines(keepends=True)
    tgt = target_content.splitlines(keepends=True)

    # Get change hunks: (base_start, base_end, replacement_lines)
    def get_hunks(a_lines, b_lines):
        hunks = []
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False).get_opcodes():
            if op != "equal":
                hunks.append((i1, i2, b_lines[j1:j2]))
        return hunks

    src_hunks = get_hunks(base, src)
    tgt_hunks = get_hunks(base, tgt)

    # Build a map: base line index -> (source_replacement, target_replacement)
    # to detect overlapping changes
    src_change_map = {}  # base_line_idx -> hunk index
    tgt_change_map = {}

    for hidx, (i1, i2, repl) in enumerate(src_hunks):
        for i in range(i1, max(i2, i1 + 1)):
            src_change_map[i] = hidx

    for hidx, (i1, i2, repl) in enumerate(tgt_hunks):
        for i in range(i1, max(i2, i1 + 1)):
            tgt_change_map[i] = hidx

    # Walk through base lines and apply changes
    merged_lines = []
    conflicts = []
    conflict_id = 0
    auto_resolved = 0

    i = 0
    while i < len(base):
        s_hunk_idx = src_change_map.get(i)
        t_hunk_idx = tgt_change_map.get(i)

        if s_hunk_idx is None and t_hunk_idx is None:
            merged_lines.append(base[i])
            i += 1
            continue

        if s_hunk_idx is not None and t_hunk_idx is None:
            # Only source changed this region
            s_start, s_end, s_repl = src_hunks[s_hunk_idx]
            merged_lines.extend(s_repl)
            # Skip all base lines in this hunk
            i = max(s_end, i + 1)
            auto_resolved += 1
            continue

        if s_hunk_idx is None and t_hunk_idx is not None:
            # Only target changed this region
            t_start, t_end, t_repl = tgt_hunks[t_hunk_idx]
            merged_lines.extend(t_repl)
            i = max(t_end, i + 1)
            auto_resolved += 1
            continue

        # Both changed this region
        s_start, s_end, s_repl = src_hunks[s_hunk_idx]
        t_start, t_end, t_repl = tgt_hunks[t_hunk_idx]

        # Find the full overlap span
        overlap_base_start = min(s_start, t_start)
        overlap_base_end = max(s_end, t_end)

        # Get what each side contributes for the overlapping base region
        # Re-extract replacements for full overlap context
        s_full = list(src_hunks[s_hunk_idx][2])
        t_full = list(tgt_hunks[t_hunk_idx][2])

        if s_full == t_full:
            # Both made the same change — auto-resolve
            merged_lines.extend(s_full)
            auto_resolved += 1
        else:
            # Check if difference is only whitespace
            s_text = "".join(s_full).strip()
            t_text = "".join(t_full).strip()
            if s_text == t_text:
                # Whitespace-only difference — take source
                merged_lines.extend(s_full)
                auto_resolved += 1
            else:
                # Real conflict
                base_conflict_lines = base[overlap_base_start:overlap_base_end]
                section = _detect_section(base, overlap_base_start)

                conflicts.append({
                    "id": conflict_id,
                    "base_start": overlap_base_start,
                    "base_end": overlap_base_end,
                    "base_content": "".join(base_conflict_lines),
                    "source_start": s_start,
                    "source_end": s_end,
                    "source_content": "".join(s_full),
                    "target_start": t_start,
                    "target_end": t_end,
                    "target_content": "".join(t_full),
                    "section": section,
                    "resolved": False,
                    "resolution": None,
                })
                # Use conflict markers in merged content
                merged_lines.append(f"<<<<<<< SOURCE\n")
                merged_lines.extend(s_full)
                merged_lines.append(f"=======\n")
                merged_lines.extend(t_full)
                merged_lines.append(f">>>>>>> TARGET\n")
                conflict_id += 1

        i = max(overlap_base_end, i + 1)

    # Handle insertions at end of base (both sides added content after last base line)
    # These are captured in hunks with i1 == len(base)
    for i1, i2, repl in src_hunks:
        if i1 >= len(base):
            # Insertion at end from source
            if repl not in merged_lines:
                merged_lines.extend(repl)
                auto_resolved += 1

    merged_content = "".join(merged_lines)
    has_conflicts = len(conflicts) > 0

    return {
        "status": "conflict" if has_conflicts else "clean",
        "merged_content": merged_content,
        "conflicts": conflicts,
        "auto_resolved_count": auto_resolved,
        "conflict_count": len(conflicts),
    }


def _compute_stats(base_content: str, merged_content: str) -> dict:
    base_lines = base_content.splitlines(keepends=True)
    merged_lines = merged_content.splitlines(keepends=True)
    additions = deletions = modifications = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base_lines, merged_lines, autojunk=False).get_opcodes():
        if op == "insert":
            additions += j2 - j1
        elif op == "delete":
            deletions += i2 - i1
        elif op == "replace":
            modifications += max(i2 - i1, j2 - j1)
    return {"additions": additions, "deletions": deletions, "modifications": modifications}


# ── Public API ────────────────────────────────────────────────────────────────

def preview_merge(
    project_slug: str,
    source_branch: str,
    target_branch: str,
    phase_id: Optional[str] = None,
) -> dict:
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        base_hash = find_common_ancestor(conn, project_id, phase_db_id, source_branch, target_branch)

        source_hash, source_content = _get_branch_head_content(conn, project_slug, project_id, phase_db_id, source_branch)
        target_hash, target_content = _get_branch_head_content(conn, project_slug, project_id, phase_db_id, target_branch)

        if source_hash is None:
            raise FileNotFoundError(f"Source branch '{source_branch}' has no commits")
        if target_hash is None:
            raise FileNotFoundError(f"Target branch '{target_branch}' has no commits")

        base_content = _get_commit_content(conn, project_slug, base_hash) if base_hash else ""

        # Get commit details
        def _commit_info(h):
            if not h:
                return None
            r = conn.execute("SELECT hash, message, created_at, branch FROM commits WHERE hash = ?", (h,)).fetchone()
            return dict(r) if r else {"hash": h, "message": None, "created_at": None, "branch": None}

        source_commit = _commit_info(source_hash)
        target_commit = _commit_info(target_hash)
        base_commit = _commit_info(base_hash)

    # Check fast-forward: target has no commits since common ancestor
    is_fast_forward = (base_hash == target_hash) if base_hash else False

    if is_fast_forward:
        return {
            "can_auto_merge": True,
            "is_fast_forward": True,
            "base_commit": base_commit,
            "source_commit": source_commit,
            "target_commit": target_commit,
            "merged_content": source_content,
            "conflicts": [],
            "auto_resolved_count": 0,
            "conflict_count": 0,
            "stats": _compute_stats(target_content, source_content),
        }

    merge_result = three_way_merge(base_content, source_content, target_content)

    return {
        "can_auto_merge": merge_result["status"] == "clean",
        "is_fast_forward": False,
        "base_commit": base_commit,
        "source_commit": source_commit,
        "target_commit": target_commit,
        "merged_content": merge_result["merged_content"],
        "conflicts": merge_result["conflicts"],
        "auto_resolved_count": merge_result["auto_resolved_count"],
        "conflict_count": merge_result["conflict_count"],
        "stats": _compute_stats(base_content, merge_result["merged_content"]),
    }


def execute_merge(
    project_slug: str,
    source_branch: str,
    target_branch: str,
    phase_id: Optional[str] = None,
    resolved_content: Optional[str] = None,
    message: Optional[str] = None,
) -> dict:
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        base_hash = find_common_ancestor(conn, project_id, phase_db_id, source_branch, target_branch)
        source_hash, source_content = _get_branch_head_content(conn, project_slug, project_id, phase_db_id, source_branch)
        target_hash, target_content = _get_branch_head_content(conn, project_slug, project_id, phase_db_id, target_branch)

        if source_hash is None:
            raise FileNotFoundError(f"Source branch '{source_branch}' has no commits")
        if target_hash is None:
            raise FileNotFoundError(f"Target branch '{target_branch}' has no commits")

        base_content = _get_commit_content(conn, project_slug, base_hash) if base_hash else ""

    is_fast_forward = (base_hash == target_hash) if base_hash else False

    if resolved_content is not None:
        # Validate no remaining conflict markers
        if "<<<<<<< SOURCE" in resolved_content:
            raise ValueError("Resolved content still contains conflict markers")
        final_content = resolved_content
    elif is_fast_forward:
        final_content = source_content
    else:
        merge_result = three_way_merge(base_content, source_content, target_content)
        if merge_result["status"] == "conflict":
            raise ValueError(f"Merge has {merge_result['conflict_count']} conflict(s) that must be resolved manually")
        final_content = merge_result["merged_content"]

    commit_message = message or f"Merge '{source_branch}' into '{target_branch}'"

    if is_fast_forward:
        # Fast-forward: just move target HEAD to source HEAD
        with get_db() as conn:
            project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)
            if phase_db_id is not None:
                conn.execute(
                    "UPDATE branches SET head_hash = ? WHERE project_id = ? AND phase_id = ? AND name = ?",
                    (source_hash, project_id, phase_db_id, target_branch),
                )
                # Write content to prompt.md if target is current
                current = conn.execute(
                    "SELECT is_current FROM branches WHERE project_id = ? AND phase_id = ? AND name = ?",
                    (project_id, phase_db_id, target_branch),
                ).fetchone()
                if current and current["is_current"]:
                    from server.services.prompt_service import _find_phase
                    _, prompt_path = _find_phase(project_slug, phase_id)
                    from server.services.branch_service import _write_text
                    _write_text(prompt_path, final_content)
            return {
                "status": "fast-forward",
                "source_branch": source_branch,
                "target_branch": target_branch,
                "head_hash": source_hash,
                "message": f"Fast-forwarded '{target_branch}' to '{source_branch}'",
            }

    # Create merge commit on target branch
    # We need to temporarily switch to target branch context for create_commit
    from server.services import version_service

    # Temporarily ensure the target branch is what create_commit will use
    # by passing merge_parent_hash explicitly
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        # Temporarily set target branch as current (save original)
        if phase_db_id is not None:
            original_current = conn.execute(
                "SELECT name FROM branches WHERE project_id = ? AND phase_id = ? AND is_current = 1",
                (project_id, phase_db_id),
            ).fetchone()
            conn.execute(
                "UPDATE branches SET is_current = 0 WHERE project_id = ? AND phase_id = ?",
                (project_id, phase_db_id),
            )
            conn.execute(
                "UPDATE branches SET is_current = 1 WHERE project_id = ? AND phase_id = ? AND name = ?",
                (project_id, phase_db_id, target_branch),
            )
        else:
            original_current = conn.execute(
                "SELECT name FROM branches WHERE project_id = ? AND phase_id IS NULL AND is_current = 1",
                (project_id,),
            ).fetchone()
            conn.execute(
                "UPDATE branches SET is_current = 0 WHERE project_id = ? AND phase_id IS NULL",
                (project_id,),
            )
            conn.execute(
                "UPDATE branches SET is_current = 1 WHERE project_id = ? AND phase_id IS NULL AND name = ?",
                (project_id, target_branch),
            )

    merge_commit = version_service.create_commit(
        project_slug, phase_id, final_content,
        message=commit_message,
        merge_parent_hash=source_hash,
    )

    # Restore original current branch if it wasn't target
    if original_current and original_current["name"] != target_branch:
        with get_db() as conn:
            project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)
            if phase_db_id is not None:
                conn.execute(
                    "UPDATE branches SET is_current = 0 WHERE project_id = ? AND phase_id = ?",
                    (project_id, phase_db_id),
                )
                conn.execute(
                    "UPDATE branches SET is_current = 1 WHERE project_id = ? AND phase_id = ? AND name = ?",
                    (project_id, phase_db_id, original_current["name"]),
                )

    # Write merged content to prompt.md
    if phase_id:
        from server.services.prompt_service import _find_phase
        from server.services.branch_service import _write_text
        _, prompt_path = _find_phase(project_slug, phase_id)
        _write_text(prompt_path, final_content)

    # Clear any in-progress merge state
    abort_merge(project_slug, phase_id)

    return {
        "status": "merged",
        "merge_commit": merge_commit,
        "source_branch": source_branch,
        "target_branch": target_branch,
        "message": f"Successfully merged '{source_branch}' into '{target_branch}'",
    }


def abort_merge(project_slug: str, phase_id: Optional[str] = None) -> dict:
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        if phase_db_id is not None:
            conn.execute(
                "UPDATE merge_state SET status = 'aborted' WHERE project_id = ? AND phase_id = ? AND status = 'in_progress'",
                (project_id, phase_db_id),
            )
        else:
            conn.execute(
                "UPDATE merge_state SET status = 'aborted' WHERE project_id = ? AND phase_id IS NULL AND status = 'in_progress'",
                (project_id,),
            )

    return {"status": "aborted"}


def get_merge_state(project_slug: str, phase_id: Optional[str] = None) -> Optional[dict]:
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        if phase_db_id is not None:
            row = conn.execute(
                "SELECT * FROM merge_state WHERE project_id = ? AND phase_id = ? AND status = 'in_progress' ORDER BY created_at DESC LIMIT 1",
                (project_id, phase_db_id),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM merge_state WHERE project_id = ? AND phase_id IS NULL AND status = 'in_progress' ORDER BY created_at DESC LIMIT 1",
                (project_id,),
            ).fetchone()

    if not row:
        return None
    r = dict(row)
    r["conflicts"] = json.loads(r.pop("conflicts_json") or "[]")
    return r


def save_merge_state(
    project_slug: str,
    source_branch: str,
    target_branch: str,
    base_hash: str,
    source_hash: str,
    target_hash: str,
    conflicts: list,
    phase_id: Optional[str] = None,
) -> dict:
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        # Abort any existing in-progress merge
        if phase_db_id is not None:
            conn.execute(
                "UPDATE merge_state SET status = 'aborted' WHERE project_id = ? AND phase_id = ? AND status = 'in_progress'",
                (project_id, phase_db_id),
            )
        else:
            conn.execute(
                "UPDATE merge_state SET status = 'aborted' WHERE project_id = ? AND phase_id IS NULL AND status = 'in_progress'",
                (project_id,),
            )

        now = _now()
        conn.execute(
            """INSERT INTO merge_state
               (project_id, phase_id, source_branch, target_branch, base_hash, source_hash, target_hash, status, conflicts_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'in_progress', ?, ?)""",
            (project_id, phase_db_id, source_branch, target_branch, base_hash, source_hash, target_hash, json.dumps(conflicts), now),
        )

    return {"status": "saved"}


def update_merge_conflicts(project_slug: str, phase_id: Optional[str], conflicts: list, resolved_content: Optional[str] = None) -> dict:
    with get_db() as conn:
        project_id, phase_db_id = _get_project_and_phase(conn, project_slug, phase_id)

        if phase_db_id is not None:
            conn.execute(
                "UPDATE merge_state SET conflicts_json = ?, resolved_content = ? WHERE project_id = ? AND phase_id = ? AND status = 'in_progress'",
                (json.dumps(conflicts), resolved_content, project_id, phase_db_id),
            )
        else:
            conn.execute(
                "UPDATE merge_state SET conflicts_json = ?, resolved_content = ? WHERE project_id = ? AND phase_id IS NULL AND status = 'in_progress'",
                (json.dumps(conflicts), resolved_content, project_id),
            )

    return {"status": "updated"}
