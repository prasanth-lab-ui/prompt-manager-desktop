from mcp.server.fastmcp import FastMCP

from server.services import story_service, prompt_service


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
                f"Use generate_story to create one — Claude Desktop will write it for you."
            )
        is_outdated = data.get("needs_regeneration", False)
        outdated_note = (
            "\n\n⚠️ Story may be outdated (prompt was updated after story was generated). "
            "Call generate_story to regenerate."
        ) if is_outdated else ""
        return (
            f"# Story: {phase_id}\n\n"
            f"{data['content']}{outdated_note}"
        )

    @mcp.tool()
    def generate_story(project_slug: str, phase_id: str) -> str:
        """
        Prepare a phase prompt for story generation by Claude Desktop.
        Returns the prompt content with story-writing instructions.
        Claude should write the story, then call save_story to persist it.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
        """
        data = prompt_service.get_prompt(project_slug, phase_id)
        content = data.get("raw", "").strip()
        if not content:
            return f"Phase `{phase_id}` has no prompt content yet. Write the prompt first."

        return (
            f"## Story Generation Task for `{phase_id}`\n\n"
            f"Write a plain-English story for the prompt below using these instructions:\n\n"
            f"{story_service.STORY_SYSTEM_PROMPT}\n\n"
            f"---\n\n"
            f"### Prompt Content\n\n"
            f"{content}\n\n"
            f"---\n\n"
            f"After writing the story, call `save_story` with project_slug=`{project_slug}` "
            f"and phase_id=`{phase_id}` to save it."
        )

    @mcp.tool()
    def save_story(project_slug: str, phase_id: str, content: str) -> str:
        """
        Save a story for a phase. Use this after Claude Desktop has written
        the story via generate_story.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
            content: The story content to save (plain-English explanation)
        """
        result = story_service.save_story(project_slug, phase_id, content)
        return (
            f"Story saved for `{phase_id}`.\n"
            f"**Word count:** {result.get('word_count', '?')}"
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
            outdated = " ⚠️ outdated" if s.get("needs_regeneration") else ""
            lines.append(
                f"- {has_story} **{s['phase_id']}: {s['phase_name']}**{outdated}"
            )
        return "\n".join(lines)
