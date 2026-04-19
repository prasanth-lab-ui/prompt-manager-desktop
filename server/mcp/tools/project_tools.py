import json
from mcp.server.fastmcp import FastMCP

from server.models.schemas import ProjectCreate, DesignSystem
from server.services import project_service
from server.services.autogen_service import parse_color_string


def register_project_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def list_projects() -> str:
        """List all projects in Prompt Manager with name, slug, phase counts."""
        projects = project_service.list_projects()
        if not projects:
            return "No projects found. Use create_project to create one."
        lines = ["# Projects\n"]
        for p in projects:
            progress = f"{p.completed_phases}/{p.phase_count} phases"
            lines.append(f"- **{p.name}** (`{p.slug}`): {p.description} [{progress}]")
        return "\n".join(lines)

    @mcp.tool()
    def create_project(
        name: str,
        description: str,
        tech_stack: str,
        colors: str = "",
        icons: str = "",
    ) -> str:
        """
        Create a new project in Prompt Manager.

        Args:
            name: Project name (e.g., "Workout Tracker")
            description: Brief project description
            tech_stack: Comma-separated tech stack (e.g., "Kotlin, Jetpack Compose, Room DB")
            colors: Optional comma-separated colors (e.g., "primary:#6200EE, background:#121212")
            icons: Optional icon definitions (e.g., "home:home_filled:#FFFFFF")
        """
        stack_list = [s.strip() for s in tech_stack.split(",") if s.strip()]
        project = project_service.create_project(
            ProjectCreate(name=name, description=description, tech_stack=stack_list)
        )
        slug = project.project_name.lower().replace(" ", "-")

        # Apply design system if provided
        color_dict = parse_color_string(colors) if colors else {}
        icon_dict: dict = {}
        if icons:
            for item in icons.split(","):
                parts = [p.strip() for p in item.strip().split(":")]
                if len(parts) >= 3:
                    icon_dict[parts[0]] = {"name": parts[1], "color": parts[2]}

        if color_dict or icon_dict:
            # fetch slug from DB — slugify mirrors what project_service does
            projects = project_service.list_projects()
            created = next((p for p in projects if p.name == name), None)
            if created:
                project_service.update_project(
                    created.slug,
                    {"design_system": {"colors": color_dict, "icons": icon_dict}},
                )
                slug = created.slug

        return (
            f"Project created!\n\n"
            f"**Name:** {name}\n"
            f"**Slug:** `{slug}`\n"
            f"**Tech Stack:** {', '.join(stack_list)}\n"
            f"**Colors:** {json.dumps(color_dict) if color_dict else 'None'}\n\n"
            f"Next: use add_phase or auto_generate_project_plan."
        )

    @mcp.tool()
    def get_project(slug: str) -> str:
        """
        Get full project details including all phases and design system.

        Args:
            slug: Project slug (from list_projects)
        """
        project = project_service.get_project(slug)
        lines = [f"# {project.project_name}\n"]
        lines.append(f"**Description:** {project.description}")
        lines.append(f"**Tech Stack:** {', '.join(project.tech_stack)}")
        colors = project.design_system.colors
        if colors:
            lines.append("\n**Colors:**")
            for k, v in colors.items():
                lines.append(f"  - {k}: {v}")
        lines.append(f"\n## Phases ({len(project.phases)} total)\n")
        for ph in project.phases:
            icon = {"completed": "✅", "in_progress": "🔄", "locked": "🔒"}.get(ph.status, "❓")
            lines.append(f"- {icon} **{ph.id}: {ph.name}** [{ph.status}]")
        return "\n".join(lines)

    @mcp.tool()
    def update_project(
        slug: str,
        description: str = "",
        tech_stack: str = "",
        colors: str = "",
    ) -> str:
        """
        Update project details.

        Args:
            slug: Project slug
            description: New description (leave empty to keep current)
            tech_stack: New comma-separated tech stack (leave empty to keep current)
            colors: New comma-separated colors e.g. "primary:#HEX, bg:#HEX" (leave empty to keep)
        """
        updates: dict = {}
        if description:
            updates["description"] = description
        if tech_stack:
            updates["tech_stack"] = [s.strip() for s in tech_stack.split(",") if s.strip()]
        if colors:
            updates["design_system"] = {"colors": parse_color_string(colors), "icons": {}}
        if not updates:
            return "No updates provided."
        project_service.update_project(slug, updates)
        return f"Project `{slug}` updated."

    @mcp.tool()
    def delete_project(slug: str, confirm: bool = False) -> str:
        """
        Delete a project and ALL its data. IRREVERSIBLE.

        Args:
            slug: Project slug
            confirm: Must be True to actually delete
        """
        if not confirm:
            project = project_service.get_project(slug)
            return (
                f"WARNING: About to delete **{project.project_name}** "
                f"with {len(project.phases)} phases. CANNOT be undone.\n\n"
                f"Call delete_project again with confirm=True to proceed."
            )
        project_service.delete_project(slug)
        return f"Project `{slug}` deleted permanently."
