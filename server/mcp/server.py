"""
Prompt Manager MCP Server
Exposes all Prompt Manager features as MCP tools for Claude Desktop.

Run via:
  python server/mcp/server.py

Or configure in claude_desktop_config.json (see README_MCP.md).
"""
import sys
import os

# Add project root to path so service imports resolve correctly
_project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from mcp.server.fastmcp import FastMCP

from server.database.db import init_db
from server.mcp.tools.project_tools import register_project_tools
from server.mcp.tools.phase_tools import register_phase_tools
from server.mcp.tools.prompt_tools import register_prompt_tools
from server.mcp.tools.autogen_tools import register_autogen_tools
from server.mcp.tools.version_tools import register_version_tools
from server.mcp.tools.review_tools import register_review_tools
from server.mcp.tools.token_tools import register_token_tools
from server.mcp.tools.handoff_tools import register_handoff_tools
from server.mcp.tools.story_tools import register_story_tools
from server.mcp.resources.project_resources import register_resources

mcp = FastMCP(
    "prompt-manager",
    instructions=(
        "Prompt Manager is a local-first AI prompt version-control tool. "
        "Use list_projects to see existing projects. "
        "Use create_full_project_from_idea to create a complete project from an app description. "
        "Use read_prompt / write_prompt to view and edit phase prompts. "
        "Use enhance_prompt / optimize_prompt / detail_ui_prompt (with api_key) for AI review. "
        "Use generate_handoff / get_resumable_prompt for agent continuity."
    ),
)

register_project_tools(mcp)
register_phase_tools(mcp)
register_prompt_tools(mcp)
register_autogen_tools(mcp)
register_version_tools(mcp)
register_review_tools(mcp)
register_token_tools(mcp)
register_handoff_tools(mcp)
register_story_tools(mcp)
register_resources(mcp)


def main() -> None:
    init_db()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
