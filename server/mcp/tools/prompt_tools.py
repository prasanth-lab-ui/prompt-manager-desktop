from mcp.server.fastmcp import FastMCP

from server.services import prompt_service, token_service
from server.services.token_service import get_project_settings


def _get_project_model(slug: str) -> str:
    return get_project_settings(slug).get("model_preference", "claude-sonnet-4-6")


def register_prompt_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def read_prompt(project_slug: str, phase_id: str) -> str:
        """
        Read the current prompt content for a phase.

        Args:
            project_slug: Project slug
            phase_id: Phase ID (e.g., "phase_02")
        """
        data = prompt_service.get_prompt(project_slug, phase_id)
        if not data["raw"].strip():
            return (
                f"Phase `{phase_id}` prompt is empty. "
                f"Use write_prompt or auto_generate_phase_prompt to add content."
            )
        tok = token_service.count_tokens(data["raw"])
        return (
            f"# Prompt: {phase_id}\n"
            f"**Tokens:** {tok['token_count']} | "
            f"**Words:** {data['word_count']} | "
            f"**Sections:** {len(data['sections'])}\n\n"
            f"---\n\n{data['raw']}"
        )

    @mcp.tool()
    def write_prompt(
        project_slug: str,
        phase_id: str,
        content: str,
        commit: bool = True,
        commit_message: str = "",
    ) -> str:
        """
        Write or update the prompt content for a phase.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
            content: Full markdown prompt. Use ## sections: Context, UI Details,
                     Features, Logic, Constraints, Expected Output.
            commit: Create a version commit (default True)
            commit_message: Optional commit message
        """
        result = prompt_service.save_prompt(
            project_slug,
            phase_id,
            content,
            commit_message=commit_message or None,
            should_commit=commit,
        )
        tok = token_service.count_tokens(content)
        resp = f"Prompt saved for `{phase_id}`\n"
        resp += f"**Tokens:** {tok['token_count']} | **Words:** {result['word_count']}\n"
        if result.get("commit"):
            c = result["commit"]
            resp += f"**Committed:** `{c['hash']}` — {c['message']}\n"
        budget = token_service.check_budget(
            project_slug, phase_id, _get_project_model(project_slug)
        )
        if budget["status"] == "exceeded":
            resp += f"\n⚠️ Budget exceeded! {budget['message']}"
        elif budget["status"] == "warning":
            resp += f"\n⚡ {budget['message']}"
        return resp

    @mcp.tool()
    def write_prompt_section(
        project_slug: str,
        phase_id: str,
        section_title: str,
        section_content: str,
        commit: bool = True,
    ) -> str:
        """
        Update a specific section of a prompt without rewriting the whole thing.
        Appends new section if it doesn't exist.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
            section_title: Section title WITHOUT "## " prefix (e.g., "UI Details")
            section_content: New content for this section (without the ## header)
            commit: Create a version commit
        """
        current = prompt_service.get_prompt(project_slug, phase_id)
        content = current["raw"]
        sections = prompt_service.parse_sections(content)
        found = False

        for s in sections:
            if s["title"].lower() == section_title.lower():
                old_block = f"## {s['title']}\n{s['content']}"
                new_block = f"## {section_title}\n{section_content}"
                content = content.replace(old_block, new_block, 1)
                found = True
                break

        if not found:
            content = content.rstrip() + f"\n\n## {section_title}\n{section_content}\n"

        prompt_service.save_prompt(
            project_slug,
            phase_id,
            content,
            commit_message=f"Updated section: {section_title}",
            should_commit=commit,
        )
        action = "Updated" if found else "Added"
        return f"{action} section **{section_title}** in `{phase_id}`"

    @mcp.tool()
    def inject_context(project_slug: str, phase_id: str) -> str:
        """
        Inject project context into the prompt's Context section.
        Fills in project name, tech stack, design system, and completed phases.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
        """
        result = prompt_service.inject_project_context(project_slug, phase_id)
        completed = result.get("completed_count", 0)
        return (
            f"Context injected into `{phase_id}`. "
            f"Includes project info, design system, and {completed} completed phase summaries."
        )
