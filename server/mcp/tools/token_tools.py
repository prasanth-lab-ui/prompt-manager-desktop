from mcp.server.fastmcp import FastMCP

from server.services import token_service, prompt_service
from server.services.token_service import CLAUDE_MODELS, USD_TO_INR


def register_token_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def count_tokens(project_slug: str, phase_id: str) -> str:
        """
        Count tokens in a phase prompt and show breakdown by section.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
        """
        data = prompt_service.get_prompt(project_slug, phase_id)
        if not data["raw"].strip():
            return f"Phase `{phase_id}` prompt is empty."
        tok = token_service.count_tokens(data["raw"])
        sections = token_service.count_tokens_by_section(data["raw"])
        model_info = CLAUDE_MODELS.get("claude-sonnet-4-6", {})
        cost_usd = (tok["token_count"] / 1_000_000) * model_info.get("input_price_per_mtok", 3.0)
        lines = [
            f"# Token Count: `{phase_id}`\n",
            f"**Total tokens:** {tok['token_count']}",
            f"**Cost (Sonnet 4.6):** ${cost_usd:.6f} (₹{cost_usd * USD_TO_INR:.4f})\n",
            "## Section Breakdown",
        ]
        for s in sections.get("sections", []):
            lines.append(f"- {s['title']}: {s['token_count']} tokens ({s['pct']:.0f}%)")
        return "\n".join(lines)

    @mcp.tool()
    def get_project_token_summary(project_slug: str) -> str:
        """
        Get a token summary for the entire project with per-phase breakdown.

        Args:
            project_slug: Project slug
        """
        summary = token_service.get_project_token_summary(project_slug)
        model = summary.get("model", "claude-sonnet-4-6")
        model_info = CLAUDE_MODELS.get(model, CLAUDE_MODELS["claude-sonnet-4-6"])
        lines = [
            f"# Token Summary: `{project_slug}`\n",
            f"**Total tokens:** {summary['total_tokens']}",
            f"**Model:** {model_info['display_name']}",
            f"**Est. cost (input):** ${summary.get('total_cost_usd', 0):.4f} "
            f"(₹{summary.get('total_cost_inr', 0):.2f})\n",
            "## Per Phase",
        ]
        for ph in summary.get("phases", []):
            bar = "█" * min(20, ph["token_count"] // 500)
            lines.append(
                f"- `{ph['phase_id']}` {ph['phase_name']}: {ph['token_count']} tk {bar}"
            )
        tips = token_service.generate_optimization_tips(summary)
        if tips:
            lines.append("\n## Optimization Tips")
            for tip in tips[:3]:
                lines.append(f"- {tip['tip']}")
        return "\n".join(lines)

    @mcp.tool()
    def compare_models(project_slug: str, phase_id: str) -> str:
        """
        Compare token usage and cost across all Claude models for a phase.

        Args:
            project_slug: Project slug
            phase_id: Phase ID
        """
        data = prompt_service.get_prompt(project_slug, phase_id)
        if not data["raw"].strip():
            return f"Phase `{phase_id}` is empty."
        comparisons = token_service.compare_models(data["raw"])
        lines = [f"# Model Comparison: `{phase_id}`\n"]
        for c in comparisons:
            lines.append(
                f"- **{c['model_name']}**: {c['token_count']} tokens, "
                f"${c['cost_usd']:.6f} (₹{c['cost_inr']:.4f}), "
                f"fits: {'✅' if c['fits_in_context'] else '❌'}"
            )
        return "\n".join(lines)

    @mcp.tool()
    def set_model_preference(project_slug: str, model: str) -> str:
        """
        Set the preferred Claude model for a project (affects token budget alerts).

        Args:
            project_slug: Project slug
            model: One of: claude-sonnet-4-6, claude-opus-4-6, claude-haiku-4-5
        """
        try:
            token_service.update_model_preference(project_slug, model)
            info = CLAUDE_MODELS[model]
            return (
                f"Model preference set to **{info['display_name']}** for `{project_slug}`.\n"
                f"Input: ${info['input_price_per_mtok']}/Mtok, "
                f"Output: ${info['output_price_per_mtok']}/Mtok"
            )
        except ValueError as e:
            models_list = ", ".join(CLAUDE_MODELS.keys())
            return f"Invalid model. Available: {models_list}"
