from mcp.server.fastmcp import FastMCP

from server.services import story_service


def register_story_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def get_story(project_slug: str, phase_id: str) -> str:
        """
        Get the plain-English story explanation for a phase.

        Args:
            project_slug: Project slug
            phase_id: Phase ID (e.g., "phase_02")
        """
        data = story_service.get_story(project_slug, phase_id)
        if not data.get("content", "").strip():
            return (
                f"No story for `{phase_id}` yet. "
                f"Use generate_story with your Claude API key to create one."
            )
        is_outdated = data.get("is_outdated", False)
        outdated_note = "\n⚠️ Story may be outdated (prompt was updated after story was generated)." if is_outdated else ""
        return (
            f"# Story: {data.get('phase_name', phase_id)}\n\n"
            f"{data['content']}{outdated_note}"
        )

    @mcp.tool()
    def generate_story(
        project_slug: str,
        phase_id: str,
        api_key: str,
    ) -> str:
        """
        Generate a plain-English story explanation for a phase using Claude AI.
        Translates the technical prompt into easy-to-understand language.
        Requires a Claude API key.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
            api_key: Anthropic API key (from console.anthropic.com)
        """
        result = story_service.generate_story(project_slug, phase_id, api_key)
        return (
            f"Story generated for `{phase_id}`!\n\n"
            f"**Phase:** {result.get('phase_name', phase_id)}\n"
            f"**Word count:** {result.get('word_count', '?')}\n\n"
            f"---\n\n{result.get('content', '')}"
        )

    @mcp.tool()
    def list_story_status(project_slug: str) -> str:
        """
        List story generation status for all phases in a project.

        Args:
            project_slug: Project slug
        """
        statuses = story_service.get_story_status_for_project(project_slug)
        if not statuses:
            return f"No phases found in `{project_slug}`."
        lines = [f"# Story Status: `{project_slug}`\n"]
        for s in statuses:
            has_story = "📖" if s.get("has_story") else "⬜"
            outdated = " ⚠️ outdated" if s.get("is_outdated") else ""
            lines.append(
                f"- {has_story} **{s['phase_id']}: {s['phase_name']}**{outdated}"
            )
        return "\n".join(lines)
