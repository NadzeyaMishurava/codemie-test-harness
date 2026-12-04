# Copyright 2026 EPAM Systems, Inc. (“EPAM”)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""UI test data for the MCP list counts, their filtered-list links, the delete refusal and
the Assignments sort."""

# Badge tooltip after "<Type>: " (constants/mcp.ts, MCP_COUNT_VISIBILITY_NOTE).
COUNT_VISIBILITY_NOTE = (
    "Counts every assistant, skill and workflow with this server enabled, including "
    "custom copies and ones you cannot see. The filtered list shows only what you can see."
)

# Empty state of a list filtered by an MCP id that names no server (constants/mcp.ts).
UNKNOWN_MCP_SERVER_MESSAGE = "This MCP server could not be found."

# Badge label (aria-label prefix) per linked asset type.
BADGE_ASSISTANTS = "Assistants"
BADGE_SKILLS = "Skills"
BADGE_WORKFLOWS = "Workflows"

# The list each badge opens, by the asset type the test creates.
BADGE_BY_ASSET_TYPE = {
    "assistant": BADGE_ASSISTANTS,
    "skill": BADGE_SKILLS,
    "workflow": BADGE_WORKFLOWS,
}

# "Usage Count" row of the details panel that the per-type counts replaced.
REMOVED_USAGE_COUNT_LABEL = "Usage Count"


def delete_refused_toast(assistants: int, skills: int, workflows: int) -> str:
    """Error toast of a refused delete (formatDeleteError)."""
    return (
        f"Cannot delete: used by {assistants} assistants, "
        f"{skills} skills, {workflows} workflows"
    )


# Workflow editor, MCP section of a node whose server a save reported unavailable
# (MCPToolkit; recon of Go to Issue on an assistant node).
MCP_SECTION_UNAVAILABLE_NOTICE = (
    "Some MCP servers are unavailable. Remove them or contact your administrator."
)
# Text of the marked server card in the 'Configure MCP Servers' popup.
MCP_SERVER_UNAVAILABLE_CARD_TEXT = (
    "This MCP server is no longer available. You can safely delete it."
)

# Canvas state of the node that carries the MCP entry, per node type
# (mcp_linked_assets_utils.mcp_workflow_yaml ids).
MCP_NODE_STATE_ID = {"assistant": "mcp_node_0", "tool": "mcp_tool_0"}
