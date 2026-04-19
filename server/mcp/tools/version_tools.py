from typing import Optional
from mcp.server.fastmcp import FastMCP

from server.services import version_service, branch_service
from server.services.prompt_service import get_prompt


def register_version_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def commit_prompt(
        project_slug: str,
        phase_id: str,
        message: str = "",
    ) -> str:
        """
        Create a version commit for the current prompt content.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
            message: Optional commit message (auto-generated if empty)
        """
        content = get_prompt(project_slug, phase_id)["raw"]
        commit = version_service.create_commit(
            project_slug, phase_id, content, message or None
        )
        return (
            f"Committed: `{commit['hash']}` — {commit['message']}\n"
            f"Tokens: {commit['token_count']}"
        )

    @mcp.tool()
    def get_version_history(
        project_slug: str,
        phase_id: str = "",
        limit: int = 10,
    ) -> str:
        """
        View commit history for a phase or entire project.

        Args:
            project_slug: Project slug
            phase_id: Phase ID (leave empty for project-level history)
            limit: Number of commits to show (default 10)
        """
        history = version_service.get_history(
            project_slug, phase_id or None, limit=limit
        )
        lines = ["# Version History\n"]
        for c in history["commits"]:
            tags = f" 🏷️ {c['tags']}" if c.get("tags") else ""
            branch = f" [{c.get('branch', 'main')}]" if c.get("branch") else ""
            lines.append(
                f"- `{c['hash']}` {c.get('message') or '(no message)'} "
                f"({c['token_count']} tk, {c['created_at']}){branch}{tags}"
            )
        lines.append(
            f"\n*Showing {len(history['commits'])} of {history['total_count']} commits*"
        )
        return "\n".join(lines)

    @mcp.tool()
    def diff_versions(
        project_slug: str,
        old_hash: str,
        new_hash: str,
    ) -> str:
        """
        Compare two versions of a prompt. Shows additions and deletions.

        Args:
            project_slug: Project slug
            old_hash: Commit hash of the older version
            new_hash: Commit hash of the newer version
        """
        diff = version_service.get_diff(project_slug, old_hash, new_hash)
        stats = diff["stats"]
        lines = [
            f"# Diff: `{old_hash}` → `{new_hash}`\n",
            f"**Stats:** +{stats['additions']} / -{stats['deletions']} "
            f"/ ~{stats['modifications']} mod / {stats['token_delta']:+d} tokens\n",
        ]
        shown = 0
        for line in diff["lines"]:
            if line["type"] == "equal":
                continue
            if line["type"] == "added":
                lines.append(f"+ {line['right']}")
            elif line["type"] == "deleted":
                lines.append(f"- {line['left']}")
            elif line["type"] == "modified":
                lines.append(f"- {line['left']}")
                lines.append(f"+ {line['right']}")
            shown += 1
            if shown > 100:
                lines.append("... (diff truncated, too many changes)")
                break
        return "\n".join(lines)

    @mcp.tool()
    def rollback_prompt(
        project_slug: str,
        phase_id: str,
        target_hash: str,
    ) -> str:
        """
        Restore a prompt to a previous version. Creates a new commit recording the rollback.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
            target_hash: Commit hash to rollback to (from get_version_history)
        """
        result = version_service.rollback(project_slug, phase_id, target_hash)
        return (
            f"Rolled back to `{target_hash}`\n"
            f"New commit: `{result['hash']}` — {result['message']}\n"
            f"Tokens: {result['token_count']}"
        )

    @mcp.tool()
    def create_tag(
        project_slug: str,
        commit_hash: str,
        tag_name: str,
        message: str = "",
    ) -> str:
        """
        Tag a specific commit with a label (e.g., "v1.0-stable", "tested-working").

        Args:
            project_slug: Project slug
            commit_hash: Commit hash to tag
            tag_name: Tag name (letters, numbers, hyphens, dots)
            message: Optional tag description
        """
        version_service.create_tag(
            project_slug, commit_hash, tag_name, message or None
        )
        return f"Tag `{tag_name}` created on commit `{commit_hash}`"

    @mcp.tool()
    def list_tags(project_slug: str, phase_id: str = "") -> str:
        """
        List all tags for a project or specific phase.

        Args:
            project_slug: Project slug
            phase_id: Phase ID (leave empty for all project tags)
        """
        tags = version_service.list_tags(project_slug, phase_id or None)
        if not tags:
            return "No tags found."
        lines = ["# Tags\n"]
        for t in tags:
            lines.append(
                f"- 🏷️ **{t['name']}** → `{t['commit_hash']}` "
                f"({t.get('message') or 'no message'}, {t['created_at']})"
            )
        return "\n".join(lines)

    @mcp.tool()
    def create_branch(
        project_slug: str,
        branch_name: str,
        phase_id: str = "",
        from_branch: str = "main",
    ) -> str:
        """
        Create a new branch for experimenting with prompt variations.

        Args:
            project_slug: Project slug
            branch_name: New branch name
            phase_id: Phase ID for phase-level branch (empty for project-level)
            from_branch: Branch to create from (default "main")
        """
        result = branch_service.create_branch(
            project_slug, branch_name, phase_id or None, from_branch
        )
        scope = f"phase `{phase_id}`" if phase_id else "project"
        return (
            f"Branch `{branch_name}` created for {scope} from `{from_branch}`\n"
            f"HEAD: `{result.get('head_hash', 'none')}`"
        )

    @mcp.tool()
    def switch_branch(
        project_slug: str,
        branch_name: str,
        phase_id: str = "",
    ) -> str:
        """
        Switch to a different branch. Updates the working prompt file.

        Args:
            project_slug: Project slug
            branch_name: Branch name to switch to
            phase_id: Phase ID (for phase-level branch switch)
        """
        result = branch_service.switch_branch(
            project_slug, branch_name, phase_id or None
        )
        return (
            f"Switched to branch `{branch_name}`\n"
            f"HEAD: `{result.get('head_hash', 'none')}`"
        )

    @mcp.tool()
    def list_branches(project_slug: str, phase_id: str = "") -> str:
        """
        List all branches for a project or specific phase.

        Args:
            project_slug: Project slug
            phase_id: Phase ID (leave empty for project-level branches)
        """
        branches = branch_service.list_branches(project_slug, phase_id or None)
        if not branches:
            return "No branches found."
        lines = ["# Branches\n"]
        for b in branches:
            current = " ← current" if b.get("is_current") else ""
            lines.append(
                f"- **{b['name']}**{current} "
                f"(HEAD: `{b.get('head_hash', 'none')}`, "
                f"{b.get('commit_count', 0)} commits)"
            )
        return "\n".join(lines)
