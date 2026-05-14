from mcp.server.fastmcp import FastMCP

from server.services import prompt_service, review_service


def register_review_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def enhance_prompt(project_slug: str, phase_id: str) -> str:
        """
        Prepare a prompt for enhancement by Claude Desktop.
        Returns the current prompt content with enhancement instructions.
        Claude should follow the instructions, then call write_prompt to save
        the enhanced version.

        Args:
            project_slug: Project slug
            phase_id: Phase ID to enhance
        """
        data = prompt_service.get_prompt(project_slug, phase_id)
        content = data.get("raw", "").strip()
        if not content:
            return f"Phase `{phase_id}` has no content to enhance. Write the prompt first."

        return (
            f"## Enhancement Task for `{phase_id}`\n\n"
            f"Follow these instructions to enhance the prompt below:\n\n"
            f"{review_service.ENHANCE_SYSTEM_PROMPT}\n\n"
            f"---\n\n"
            f"### Current Prompt\n\n"
            f"{content}\n\n"
            f"---\n\n"
            f"After enhancing, call `write_prompt` with project_slug=`{project_slug}`, "
            f"phase_id=`{phase_id}`, commit=True, and commit_message='enhance: added edge cases and error handling'."
        )

    @mcp.tool()
    def optimize_prompt(project_slug: str, phase_id: str) -> str:
        """
        Prepare a prompt for token optimization by Claude Desktop.
        Returns the current prompt content with optimization instructions.
        Claude should follow the instructions, then call write_prompt to save
        the optimized version.

        Args:
            project_slug: Project slug
            phase_id: Phase ID to optimize
        """
        data = prompt_service.get_prompt(project_slug, phase_id)
        content = data.get("raw", "").strip()
        if not content:
            return f"Phase `{phase_id}` has no content to optimize."

        return (
            f"## Optimization Task for `{phase_id}`\n\n"
            f"Follow these instructions to optimize the prompt below:\n\n"
            f"{review_service.OPTIMIZE_SYSTEM_PROMPT}\n\n"
            f"---\n\n"
            f"### Current Prompt\n\n"
            f"{content}\n\n"
            f"---\n\n"
            f"After optimizing, call `write_prompt` with project_slug=`{project_slug}`, "
            f"phase_id=`{phase_id}`, commit=True, and commit_message='optimize: reduced token count'."
        )

    @mcp.tool()
    def detail_ui_prompt(project_slug: str, phase_id: str) -> str:
        """
        Prepare a UI prompt for detailed specification by Claude Desktop.
        Returns the current prompt content with UI detailing instructions.
        Claude should expand the UI Details section, then call write_prompt to save.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
        """
        data = prompt_service.get_prompt(project_slug, phase_id)
        content = data.get("raw", "").strip()
        if not content:
            return f"Phase `{phase_id}` has no content to detail."

        return (
            f"## UI Detailing Task for `{phase_id}`\n\n"
            f"Follow these instructions to expand the UI specifications below:\n\n"
            f"{review_service.DETAIL_UI_SYSTEM_PROMPT}\n\n"
            f"---\n\n"
            f"### Current Prompt\n\n"
            f"{content}\n\n"
            f"---\n\n"
            f"After detailing, call `write_prompt` with project_slug=`{project_slug}`, "
            f"phase_id=`{phase_id}`, commit=True, and commit_message='detail_ui: expanded UI specifications'."
        )

    @mcp.tool()
    def apply_review(
        project_slug: str,
        phase_id: str,
        content: str,
        commit_message: str = "review: applied changes",
    ) -> str:
        """
        Save reviewed/edited prompt content directly to a phase and commit it.
        Use this after Claude Desktop has reviewed and improved the prompt content.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
            content: The reviewed/improved full prompt content to save
            commit_message: Commit message describing what was changed
        """
        result = prompt_service.save_prompt(
            project_slug,
            phase_id,
            content,
            commit_message=commit_message,
            should_commit=True,
        )
        c = result.get("commit", {})
        return (
            f"Review applied and saved for `{phase_id}`.\n"
            f"**Words:** {result.get('word_count', '?')} | "
            f"**Committed:** `{c.get('hash', 'N/A')}` — {c.get('message', commit_message)}"
        )
