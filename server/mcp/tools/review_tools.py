from mcp.server.fastmcp import FastMCP

from server.services import review_service


def register_review_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def enhance_prompt(
        project_slug: str,
        phase_id: str,
        api_key: str,
        model: str = "claude-sonnet-4-6",
    ) -> str:
        """
        Enhance a prompt by adding missing edge cases, error handling, accessibility,
        and loading states. Uses Claude API — requires an API key.

        Args:
            project_slug: Project slug
            phase_id: Phase ID to enhance
            api_key: Anthropic API key (get from console.anthropic.com)
            model: Claude model to use (default: claude-sonnet-4-6)
        """
        result = review_service.enhance_prompt(project_slug, phase_id, api_key, model)
        enhancements = result.get("enhancements", [])
        enh_str = (
            "\n".join(f"- {e['category']}: {e['description']}" for e in enhancements)
            if enhancements
            else "No enhancements added."
        )
        return (
            f"Prompt enhanced for `{phase_id}`!\n\n"
            f"**Enhancements added ({len(enhancements)}):**\n{enh_str}\n\n"
            f"**Tokens:** before={result.get('before_tokens', '?')} → "
            f"after={result.get('after_tokens', '?')}\n\n"
            f"Use apply_review with action='enhance' to accept changes."
        )

    @mcp.tool()
    def optimize_prompt(
        project_slug: str,
        phase_id: str,
        api_key: str,
        model: str = "claude-sonnet-4-6",
    ) -> str:
        """
        Optimize a prompt to reduce token count without losing any meaning.
        Uses Claude API — requires an API key.

        Args:
            project_slug: Project slug
            phase_id: Phase ID to optimize
            api_key: Anthropic API key
            model: Claude model to use
        """
        result = review_service.optimize_prompt(project_slug, phase_id, api_key, model)
        return (
            f"Prompt optimized for `{phase_id}`!\n\n"
            f"**Token reduction:** {result.get('reduction_pct', '?')}%\n"
            f"**Tokens:** {result.get('before_tokens', '?')} → {result.get('after_tokens', '?')}\n\n"
            f"Use apply_review with action='optimize' to accept changes."
        )

    @mcp.tool()
    def detail_ui_prompt(
        project_slug: str,
        phase_id: str,
        api_key: str,
        model: str = "claude-sonnet-4-6",
    ) -> str:
        """
        Expand vague UI descriptions into precise specifications with hex colors,
        typography, spacing, icon sizes, and component states.
        Uses Claude API — requires an API key.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
            api_key: Anthropic API key
            model: Claude model to use
        """
        result = review_service.detail_ui_prompt(project_slug, phase_id, api_key, model)
        new_colors = result.get("new_colors", [])
        colors_str = (
            "\n".join(f"- {c['key']}: {c['value']}" for c in new_colors)
            if new_colors
            else "No new colors added."
        )
        return (
            f"UI details expanded for `{phase_id}`!\n\n"
            f"**New colors ({len(new_colors)}):**\n{colors_str}\n\n"
            f"**Tokens:** {result.get('before_tokens', '?')} → {result.get('after_tokens', '?')}\n\n"
            f"Use apply_review with action='detail_ui' to accept changes."
        )

    @mcp.tool()
    def apply_review(
        project_slug: str,
        phase_id: str,
        action: str,
        mode: str = "all",
    ) -> str:
        """
        Apply pending review changes to the prompt (accept all or specific sections).

        Args:
            project_slug: Project slug
            phase_id: Phase ID
            action: "enhance" | "optimize" | "detail_ui"
            mode: "all" (accept everything) | "sections" (use section_ids param)
        """
        result = review_service.apply_review(project_slug, phase_id, action, mode)
        return (
            f"Review applied for `{phase_id}` (action: {action}, mode: {mode})\n"
            f"**Committed:** `{result.get('hash', 'N/A')}` — {result.get('message', '')}"
        )
