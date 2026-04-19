from mcp.server.fastmcp import FastMCP

from server.services import project_service


def register_resources(mcp: FastMCP) -> None:

    @mcp.resource("projects://list")
    def projects_list_resource() -> str:
        """All Prompt Manager projects."""
        projects = project_service.list_projects()
        if not projects:
            return "No projects found."
        lines = ["# Prompt Manager Projects\n"]
        for p in projects:
            lines.append(
                f"## {p.name} (`{p.slug}`)\n"
                f"- Description: {p.description}\n"
                f"- Phases: {p.completed_phases}/{p.phase_count} completed\n"
                f"- Updated: {p.updated_at}"
            )
        return "\n\n".join(lines)

    @mcp.resource("project://{slug}")
    def project_detail_resource(slug: str) -> str:
        """Full project details including all phases."""
        try:
            project = project_service.get_project(slug)
        except FileNotFoundError:
            return f"Project `{slug}` not found."
        lines = [
            f"# {project.project_name}",
            f"**Description:** {project.description}",
            f"**Tech Stack:** {', '.join(project.tech_stack)}",
        ]
        colors = project.design_system.colors
        if colors:
            lines.append("\n**Colors:**")
            for k, v in colors.items():
                lines.append(f"  - {k}: {v}")
        lines.append(f"\n## Phases ({len(project.phases)})")
        for ph in project.phases:
            icon = {"completed": "✅", "in_progress": "🔄", "locked": "🔒"}.get(ph.status, "❓")
            deps = f" (deps: {', '.join(ph.depends_on)})" if ph.depends_on else ""
            tok = f" [{ph.token_estimate} tk]" if ph.token_estimate else ""
            lines.append(f"- {icon} **{ph.id}: {ph.name}** [{ph.status}]{deps}{tok}")
        return "\n".join(lines)
