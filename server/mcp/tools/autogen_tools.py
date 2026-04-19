import json
from mcp.server.fastmcp import FastMCP

from server.models.schemas import ProjectCreate, PhaseCreate
from server.services import project_service, prompt_service, token_service
from server.services import autogen_service
from server.services.autogen_service import sort_by_dependencies, parse_color_string
from server.services.token_service import CLAUDE_MODELS, USD_TO_INR, get_project_settings


def _get_project_model(slug: str) -> str:
    return get_project_settings(slug).get("model_preference", "claude-sonnet-4-6")


def register_autogen_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def auto_generate_project_plan(
        project_slug: str,
        app_description: str,
        target_platform: str = "android",
        complexity: str = "medium",
    ) -> str:
        """
        Auto-generate a complete phase plan for an existing project.
        Analyzes the app description and creates phases with proper ordering and templates.

        Args:
            project_slug: Slug of an already-created project
            app_description: Detailed description of the app (screens, features, data, APIs)
            target_platform: "android" | "ios" | "web" | "cross_platform"
            complexity: "simple" (3-5 phases) | "medium" (5-10) | "complex" (10-15)
        """
        plan = autogen_service.generate_project_plan(
            project_slug, app_description, target_platform, complexity
        )
        created = []
        for i, phase_def in enumerate(plan["phases"]):
            phase = project_service.add_phase(
                project_slug,
                PhaseCreate(
                    name=phase_def["name"],
                    description=phase_def.get("description", ""),
                    depends_on=phase_def.get("depends_on", []),
                ),
            )
            tpl = phase_def.get("template", "custom")
            if tpl != "custom":
                prompt_service.create_prompt_from_template(project_slug, phase.id, tpl)
            dep_str = (
                " deps: " + ", ".join(phase_def.get("depends_on", []))
                if phase_def.get("depends_on")
                else ""
            )
            created.append(f"- `{phase.id}`: {phase.name} (template: {tpl}){dep_str}")

        return (
            f"Project plan generated for `{project_slug}`!\n\n"
            f"**{len(created)} phases created:**\n\n"
            + "\n".join(created)
            + f"\n\n**Strategy:**\n{plan['strategy']}\n\n"
            f"Next: use auto_generate_phase_prompt to fill in prompt content for each phase."
        )

    @mcp.tool()
    def auto_generate_phase_prompt(
        project_slug: str,
        phase_id: str,
        additional_details: str = "",
        ui_style: str = "",
    ) -> str:
        """
        Auto-generate a detailed structured prompt for a specific phase using project context.

        Args:
            project_slug: Project slug
            phase_id: Phase ID to generate prompt for (e.g., "phase_02")
            additional_details: Extra guidance not in the phase description
            ui_style: UI style e.g. "Material 3", "minimal dark", "glassmorphism"
        """
        result = autogen_service.generate_phase_prompt(
            project_slug,
            phase_id,
            additional_details or None,
            ui_style or None,
        )
        prompt_service.save_prompt(
            project_slug,
            phase_id,
            result["prompt"],
            commit_message=f"Auto-generated prompt for {phase_id}",
            should_commit=True,
        )
        tok = token_service.count_tokens(result["prompt"])
        return (
            f"Prompt generated for `{phase_id}`!\n\n"
            f"**Tokens:** {tok['token_count']} | "
            f"**Sections:** {result['section_count']}\n"
            f"**Template:** {result['template_type']}\n"
            f"**Sections:** {', '.join(result['sections'])}\n\n"
            f"Review with read_prompt and refine with write_prompt_section or enhance_prompt."
        )

    @mcp.tool()
    def auto_generate_all_prompts(
        project_slug: str,
        ui_style: str = "",
    ) -> str:
        """
        Auto-generate prompts for ALL phases that don't have content yet.
        Processes in dependency order. May take a moment for large projects.

        Args:
            project_slug: Project slug
            ui_style: Optional UI style applied to all screen phases
        """
        project = project_service.get_project(project_slug)
        sorted_phases = sort_by_dependencies(project.phases)
        generated = []
        skipped = []

        for phase in sorted_phases:
            existing = prompt_service.get_prompt(project_slug, phase.id)
            raw = existing["raw"].strip()
            is_blank = not raw or "<!-- Project context will be injected here -->" in raw
            if not is_blank:
                skipped.append(f"- `{phase.id}`: {phase.name} (has content)")
                continue

            result = autogen_service.generate_phase_prompt(
                project_slug, phase.id, None, ui_style or None
            )
            prompt_service.save_prompt(
                project_slug,
                phase.id,
                result["prompt"],
                commit_message="Auto-generated prompt",
                should_commit=True,
            )
            tok = token_service.count_tokens(result["prompt"])["token_count"]
            generated.append(f"- `{phase.id}`: {phase.name} ({tok} tk)")

        total_tokens = sum(
            token_service.count_tokens(
                prompt_service.get_prompt(project_slug, p.id)["raw"]
            )["token_count"]
            for p in project.phases
        )

        resp = f"Batch generation complete!\n\n"
        resp += f"**Generated ({len(generated)}):**\n" + "\n".join(generated) + "\n\n"
        if skipped:
            resp += f"**Skipped ({len(skipped)}):**\n" + "\n".join(skipped) + "\n\n"
        resp += f"**Total project tokens:** {total_tokens}"
        return resp

    @mcp.tool()
    def create_full_project_from_idea(
        app_name: str,
        app_description: str,
        tech_stack: str,
        target_platform: str = "android",
        complexity: str = "medium",
        colors: str = "",
        ui_style: str = "",
    ) -> str:
        """
        ONE-SHOT: Takes an app idea and creates EVERYTHING — project, phases, and all prompts.
        Use this when a user describes their complete app idea.

        Args:
            app_name: Name of the application
            app_description: Detailed description including screens, features, data, APIs
            tech_stack: Comma-separated tech stack
            target_platform: "android" | "ios" | "web" | "cross_platform"
            complexity: "simple" | "medium" | "complex"
            colors: Optional design colors e.g. "primary:#6200EE, background:#121212"
            ui_style: Optional UI style e.g. "Material 3", "minimal dark theme"
        """
        stack_list = [s.strip() for s in tech_stack.split(",") if s.strip()]
        color_dict = parse_color_string(colors) if colors else {}

        # 1. Create project
        project = project_service.create_project(
            ProjectCreate(name=app_name, description=app_description, tech_stack=stack_list)
        )

        # Get the slug from the project list (slugify mirrors what service does)
        projects_list = project_service.list_projects()
        created_project = next((p for p in projects_list if p.name == app_name), None)
        slug = created_project.slug if created_project else app_name.lower().replace(" ", "-")

        # Apply design system
        if color_dict:
            project_service.update_project(
                slug, {"design_system": {"colors": color_dict, "icons": {}}}
            )

        # 2. Generate plan
        plan = autogen_service.generate_project_plan(
            slug, app_description, target_platform, complexity
        )

        # 3. Create phases
        for phase_def in plan["phases"]:
            project_service.add_phase(
                slug,
                PhaseCreate(
                    name=phase_def["name"],
                    description=phase_def.get("description", ""),
                    depends_on=phase_def.get("depends_on", []),
                ),
            )

        # 4. Generate all prompts
        project_data = project_service.get_project(slug)
        sorted_phases = sort_by_dependencies(project_data.phases)
        total_tokens = 0
        phase_lines = []

        for phase in sorted_phases:
            result = autogen_service.generate_phase_prompt(
                slug, phase.id, None, ui_style or None
            )
            prompt_service.save_prompt(
                slug,
                phase.id,
                result["prompt"],
                commit_message="Auto-generated",
                should_commit=True,
            )
            tok = token_service.count_tokens(result["prompt"])["token_count"]
            total_tokens += tok
            icon = {"completed": "✅", "in_progress": "🔄", "locked": "🔒"}.get(phase.status, "❓")
            phase_lines.append(f"- {icon} `{phase.id}`: {phase.name} ({tok} tk)")

        model = _get_project_model(slug)
        model_info = CLAUDE_MODELS.get(model, CLAUDE_MODELS["claude-sonnet-4-6"])
        cost_usd = (total_tokens / 1_000_000) * model_info["input_price_per_mtok"]
        cost_inr = cost_usd * USD_TO_INR

        return (
            f"🚀 **Project `{app_name}` is ready!**\n\n"
            f"**Slug:** `{slug}`\n"
            f"**Tech Stack:** {tech_stack}\n"
            f"**Platform:** {target_platform}\n\n"
            f"## Phase Plan ({len(sorted_phases)} phases)\n\n"
            + "\n".join(phase_lines)
            + f"\n\n## Tokens\n"
            f"**Total:** {total_tokens} tokens\n"
            f"**Est. cost per full build:** ${cost_usd:.4f} (₹{cost_inr:.2f})\n\n"
            f"## Strategy\n{plan['strategy']}\n\n"
            f"## Next Steps\n"
            f"1. Review prompts: read_prompt for each phase\n"
            f"2. Enhance: enhance_prompt to add edge cases\n"
            f"3. Detail UI: detail_ui_prompt for precise styling\n\n"
            f"Web UI: http://localhost:8000/project/{slug}"
        )
