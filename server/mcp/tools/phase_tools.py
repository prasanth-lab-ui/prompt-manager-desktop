import json
from mcp.server.fastmcp import FastMCP

from server.models.schemas import PhaseCreate
from server.services import project_service
from server.services import prompt_service


def register_phase_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def add_phase(
        project_slug: str,
        name: str,
        description: str = "",
        depends_on: str = "",
        template: str = "custom",
    ) -> str:
        """
        Add a new development phase to a project.

        Args:
            project_slug: Project slug
            name: Phase name (e.g., "Home Screen")
            description: What this phase covers
            depends_on: Comma-separated phase IDs this depends on (e.g., "phase_01,phase_02")
            template: "screen" | "feature" | "architecture" | "api" | "custom"
        """
        deps = [d.strip() for d in depends_on.split(",") if d.strip()]
        phase = project_service.add_phase(
            project_slug,
            PhaseCreate(name=name, description=description, depends_on=deps),
        )
        if template != "custom":
            prompt_service.create_prompt_from_template(project_slug, phase.id, template)
        return (
            f"Phase added!\n\n"
            f"**ID:** `{phase.id}`\n"
            f"**Name:** {phase.name}\n"
            f"**Status:** {phase.status}\n"
            f"**Template:** {template}\n"
            f"**Depends on:** {', '.join(deps) if deps else 'None'}\n\n"
            f"Use write_prompt or auto_generate_phase_prompt to add content."
        )

    @mcp.tool()
    def add_multiple_phases(project_slug: str, phases_json: str) -> str:
        """
        Add multiple phases at once from a JSON array.

        Args:
            project_slug: Project slug
            phases_json: JSON array of objects with keys: name, description (opt),
                         depends_on (opt list), template (opt string)

        Example: '[{"name":"Home Screen","template":"screen","depends_on":["phase_01"]}]'
        """
        try:
            phases_data = json.loads(phases_json)
        except json.JSONDecodeError as e:
            return f"Invalid JSON: {e}"

        created = []
        for pd in phases_data:
            phase = project_service.add_phase(
                project_slug,
                PhaseCreate(
                    name=pd["name"],
                    description=pd.get("description", ""),
                    depends_on=pd.get("depends_on", []),
                ),
            )
            tpl = pd.get("template", "custom")
            if tpl != "custom":
                prompt_service.create_prompt_from_template(project_slug, phase.id, tpl)
            dep_str = (
                " depends on: " + ", ".join(pd.get("depends_on", []))
                if pd.get("depends_on")
                else ""
            )
            created.append(f"- `{phase.id}`: {phase.name} (template: {tpl}){dep_str}")

        return (
            f"{len(created)} phases created!\n\n"
            + "\n".join(created)
            + "\n\nUse write_prompt or auto_generate_phase_prompt to fill content."
        )

    @mcp.tool()
    def list_phases(project_slug: str) -> str:
        """
        List all phases in a project with status and dependencies.

        Args:
            project_slug: Project slug
        """
        project = project_service.get_project(project_slug)
        if not project.phases:
            return f"No phases in project `{project_slug}`. Use add_phase to add one."
        lines = [f"# Phases for `{project_slug}`\n"]
        for ph in project.phases:
            icon = {"completed": "✅", "in_progress": "🔄", "locked": "🔒"}.get(ph.status, "❓")
            dep_str = f" (deps: {', '.join(ph.depends_on)})" if ph.depends_on else ""
            tok = f" [{ph.token_estimate} tk]" if ph.token_estimate else ""
            lines.append(f"- {icon} **{ph.id}: {ph.name}** — {ph.status}{dep_str}{tok}")
        return "\n".join(lines)

    @mcp.tool()
    def update_phase_status(project_slug: str, phase_id: str, status: str) -> str:
        """
        Update a phase's status. Completing a phase unlocks dependent phases.

        Args:
            project_slug: Project slug
            phase_id: Phase ID (e.g., "phase_01")
            status: "locked" | "in_progress" | "completed"
        """
        if status not in ("locked", "in_progress", "completed"):
            return f"Invalid status '{status}'. Use: locked, in_progress, or completed."
        project_service.update_phase_status(project_slug, phase_id, status)
        return f"Phase `{phase_id}` status → **{status}**"

    @mcp.tool()
    def reorder_phases(project_slug: str, phase_ids: str) -> str:
        """
        Reorder phases by providing them in desired order.

        Args:
            project_slug: Project slug
            phase_ids: Comma-separated phase IDs in new order
                       e.g., "phase_01,phase_03,phase_02,phase_04"
        """
        ids = [i.strip() for i in phase_ids.split(",") if i.strip()]
        project_service.reorder_phases(project_slug, ids)
        return f"Phases reordered: {', '.join(ids)}"
