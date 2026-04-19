from mcp.server.fastmcp import FastMCP

from server.services import handoff_service


def register_handoff_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def generate_handoff(
        project_slug: str,
        trigger_reason: str = "manual",
        active_phase_id: str = "",
        active_task: str = "",
        notes: str = "",
        model: str = "claude-sonnet-4-6",
    ) -> str:
        """
        Generate a handoff document to transfer context to another agent session.
        Creates a transition document and resumable prompt, saves to DB.

        Args:
            project_slug: Project slug
            trigger_reason: "manual" | "token_limit" | "agent_switch" | "session_end"
            active_phase_id: Currently active phase (e.g., "phase_03")
            active_task: What you were working on (e.g., "Implementing login screen")
            notes: Extra context for the next agent
            model: Target model for cost estimates
        """
        result = handoff_service.create_handoff(
            project_slug,
            trigger_reason=trigger_reason,
            active_phase_id=active_phase_id or None,
            active_task=active_task or None,
            notes=notes or None,
            model=model,
        )
        handoff_id = result.get("id", "?")
        return (
            f"Handoff generated! (ID: {handoff_id})\n\n"
            f"**Transition doc:** {result.get('transition_tokens', 0)} tokens\n"
            f"**Resumable prompt:** {result.get('resumable_tokens', 0)} tokens\n\n"
            f"Use get_resumable_prompt to get the prompt to paste into the next session.\n"
            f"View in web UI: http://localhost:8000/project/{project_slug}/handoff/{handoff_id}"
        )

    @mcp.tool()
    def get_resumable_prompt(
        project_slug: str,
        phase_id: str = "",
        compact: bool = False,
        model: str = "claude-sonnet-4-6",
    ) -> str:
        """
        Get a self-contained resumable prompt to paste into a new agent session.
        Does NOT save a handoff record — use generate_handoff for that.

        Args:
            project_slug: Project slug
            phase_id: Active phase (leave empty for full project context)
            compact: Return minimal token-optimized version
            model: Target model
        """
        if compact and phase_id:
            result = handoff_service.generate_compact_resumable(project_slug, phase_id, model)
            prompt_text = result.get("prompt", "")
            tokens = result.get("token_count", 0)
        else:
            result = handoff_service.generate_resumable_prompt(
                project_slug, phase_id or None, None, True, model
            )
            prompt_text = result.get("prompt", "")
            tokens = result.get("token_count", 0)

        return (
            f"# Resumable Prompt ({tokens} tokens)\n"
            f"*Paste this into your next agent session to continue work.*\n\n"
            f"---\n\n{prompt_text}"
        )

    @mcp.tool()
    def list_handoffs(project_slug: str) -> str:
        """
        List all saved handoffs for a project.

        Args:
            project_slug: Project slug
        """
        handoffs = handoff_service.list_handoffs(project_slug)
        if not handoffs:
            return f"No handoffs found for `{project_slug}`. Use generate_handoff to create one."
        lines = [f"# Handoffs for `{project_slug}`\n"]
        for h in handoffs:
            active = f" (active phase: {h.get('active_phase_str', '?')})" if h.get("active_phase_str") else ""
            lines.append(
                f"- **#{h['id']}** {h['trigger_reason']} {h['created_at']}{active} "
                f"— {h.get('transition_tokens', 0)} + {h.get('resumable_tokens', 0)} tokens"
            )
        return "\n".join(lines)

    @mcp.tool()
    def get_active_session(project_slug: str) -> str:
        """
        Get the currently active agent session for a project.

        Args:
            project_slug: Project slug
        """
        session = handoff_service.get_active_session(project_slug)
        if not session:
            return f"No active session for `{project_slug}`. Use start_session to begin one."
        return (
            f"# Active Session\n\n"
            f"**ID:** {session['id']}\n"
            f"**Name:** {session.get('session_name') or 'Unnamed'}\n"
            f"**Agent:** {session.get('agent_type', 'unknown')}\n"
            f"**Model:** {session.get('model_used') or 'unknown'}\n"
            f"**Started:** {session['started_at']}\n"
            f"**Status:** {session.get('status', 'active')}"
        )

    @mcp.tool()
    def start_session(
        project_slug: str,
        session_name: str = "",
        agent_type: str = "claude_code",
        model_used: str = "",
    ) -> str:
        """
        Start a new agent session for tracking work on a project.

        Args:
            project_slug: Project slug
            session_name: Optional name for this session
            agent_type: e.g. "claude_code", "claude_desktop", "api"
            model_used: Model being used (e.g., "claude-sonnet-4-6")
        """
        session = handoff_service.start_agent_session(
            project_slug,
            session_name=session_name or None,
            agent_type=agent_type,
            model_used=model_used or None,
        )
        return (
            f"Session started (ID: {session['id']})\n"
            f"**Name:** {session.get('session_name') or 'Unnamed'}\n"
            f"**Agent:** {agent_type}\n"
            f"**Started:** {session['started_at']}"
        )

    @mcp.tool()
    def list_sessions(project_slug: str, limit: int = 10) -> str:
        """
        List recent agent sessions for a project.

        Args:
            project_slug: Project slug
            limit: Max sessions to return
        """
        sessions = handoff_service.get_agent_sessions(project_slug, limit)
        if not sessions:
            return f"No sessions found for `{project_slug}`."
        lines = [f"# Sessions for `{project_slug}`\n"]
        for s in sessions:
            status_icon = "🟢" if s.get("status") == "active" else "⚫"
            ended = f" → {s['ended_at']}" if s.get("ended_at") else " (ongoing)"
            lines.append(
                f"- {status_icon} **#{s['id']}** "
                f"{s.get('session_name') or 'Unnamed'} "
                f"({s.get('agent_type', '?')}): "
                f"{s['started_at']}{ended}"
            )
        return "\n".join(lines)
