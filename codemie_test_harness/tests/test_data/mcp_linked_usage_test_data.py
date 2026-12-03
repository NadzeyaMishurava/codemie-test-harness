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

"""Test data for MCP linked-usage counts, the delete guard, the mcp_config_ids list filter
and the location-aware unavailable-MCP messages.

An entry "uses" a catalogue config when it is enabled and carries the config's id; a custom
copy (``use_custom_config``) uses it too, a disabled entry never does. Counts, the list filter,
the usage sort and the delete guard all follow that rule.
"""

import uuid

from codemie_test_harness.tests.test_data.mcp_link_test_data import (
    catalog_unavailable_message,
    link_server,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name

LINKED_COUNT_FIELDS = (
    "linked_assistants_count",
    "linked_skills_count",
    "linked_workflows_count",
)

# DELETE /v1/mcp-configs/{id} on a config an enabled entry still uses (409, error.message).
DELETE_IN_USE_TEMPLATE = (
    "Cannot delete MCP configuration in use: "
    "Assistants {assistants}, Skills {skills}, Workflows {workflows}"
)

# A bad mcp_config_ids list filter (400, error.message / error.details).
INVALID_MCP_CONFIG_IDS_MESSAGE = "Invalid mcp_config_ids format"
INVALID_MCP_CONFIG_IDS_DETAILS = "mcp_config_ids must be a list of strings"
MAX_MCP_CONFIG_IDS = 400

# Appended to the assistant catalogue refusal so the user knows where to look.
ASSISTANT_MCP_LOCATION_HINT = (
    "Open the assistant's MCP servers section and remove the server or switch it off."
)

# One workflow validation issue per unavailable MCP occurrence (error_format=json).
UNAVAILABLE_WORKFLOW_MCP_TEMPLATE = (
    "MCP server '{name}' is not available. "
    "Remove it, choose another server, or set `enabled: false`."
)

# A tool-node server the catalogue accepts but that did not answer the tool probe:
# transient, so the issue never advises removing it.
UNREACHABLE_WORKFLOW_MCP_TEMPLATE = (
    "MCP server '{name}' could not be reached. Try again or check its address."
)

# Rollback responses list the links they disabled after the base message.
DISABLED_ON_RESTORE_SUFFIX = " Disabled MCP servers that are unavailable: {labels}."

# The address a workflow rollback reports for each node kind.
ASSISTANT_NODE_ADDRESS = "assistants[0].mcp_servers[0]"
TOOL_NODE_ADDRESS = "tools[0].mcp_server"


def delete_in_use_message(assistants: int = 0, skills: int = 0, workflows: int = 0):
    return DELETE_IN_USE_TEMPLATE.format(
        assistants=assistants, skills=skills, workflows=workflows
    )


def linked_counts(assistants: int = 0, skills: int = 0, workflows: int = 0) -> dict:
    """The three per-type counts keyed by their response field."""
    return dict(zip(LINKED_COUNT_FIELDS, (assistants, skills, workflows)))


def counts_of(config) -> dict:
    """The three linked_*_count values of an MCPConfigResponse, keyed by field."""
    return {field: getattr(config, field) for field in LINKED_COUNT_FIELDS}


NULL_COUNTS = dict.fromkeys(LINKED_COUNT_FIELDS)


def unavailable_workflow_mcp_message(name: str) -> str:
    return UNAVAILABLE_WORKFLOW_MCP_TEMPLATE.format(name=name)


def unreachable_workflow_mcp_message(name: str) -> str:
    return UNREACHABLE_WORKFLOW_MCP_TEMPLATE.format(name=name)


def assistant_rollback_message(target: int, created: int, labels: str = "") -> str:
    """The assistant rollback message, with the disabled-server suffix when ``labels``."""
    base = f"Rolled back to version {target}. Created new version {created}."
    return base + (DISABLED_ON_RESTORE_SUFFIX.format(labels=labels) if labels else "")


def workflow_rollback_message(workflow_id: str, revision: int, labels: str = "") -> str:
    """The workflow rollback message, with the disabled-server suffix when ``labels``."""
    base = f"Workflow {workflow_id} rolled back to revision {revision}."
    return base + (DISABLED_ON_RESTORE_SUFFIX.format(labels=labels) if labels else "")


def unique_prefix() -> str:
    """A name prefix no other asset on the stand carries, for search-narrowed lists.

    Kebab-case, so it is also a valid skill name prefix.
    """
    return get_random_name().replace("_", "-")


def unknown_config_id() -> str:
    """A well-formed id that names no catalogue config."""
    return str(uuid.uuid4())


# The entry kinds a catalogue config can appear as in an asset's mcp_servers.
ENTRY_LINK = "link"
ENTRY_CUSTOM_COPY = "custom_copy"
ENTRY_DISABLED = "disabled"


def entry_of(
    kind: str,
    config_id: str | None,
    name: str | None = None,
    enabled: bool | None = None,
):
    """An mcp_servers entry of ``kind`` pointing at ``config_id``.

    ``enabled`` overrides the kind's default (e.g. a disabled custom copy).
    """
    return link_server(
        name=name,
        mcp_config_id=config_id,
        enabled=(kind != ENTRY_DISABLED) if enabled is None else enabled,
        use_custom_config=kind == ENTRY_CUSTOM_COPY,
    )


def too_many_config_ids() -> list[str]:
    """One more distinct id than the filter accepts.

    The filter checks the count, not the id format, so the ids are short: the list goes
    into the GET query string, and 401 UUIDs (about 15 KB) can exceed a proxy's
    request-line limit and be refused before the app's own 400.
    """
    return [str(index) for index in range(MAX_MCP_CONFIG_IDS + 1)]


def assistant_catalog_unavailable_message(server_name: str) -> str:
    """The assistant save refusal for one unavailable link, with the location hint."""
    return f"{catalog_unavailable_message(server_name)} {ASSISTANT_MCP_LOCATION_HINT}"


# Hand-authored workflow YAML for rollback tests: comments and spacing must survive.
_ROLLBACK_ENTRY_MARKER = "  # entry under test"


def rollback_assistant_node_yaml(
    llm_model: str, server_name: str, config_id: str, enabled: bool, custom: bool
) -> str:
    """One assistant node holding one MCP entry, with comments to keep byte-identical."""
    return (
        "assistants:\n"
        "- id: mcp_rollback_node\n"
        f"  model: {llm_model}\n"
        "  system_prompt: Rollback revision marker\n"
        "  # Catalog entry kept across rollbacks.\n"
        "  mcp_servers:\n"
        f"  - name: {server_name}\n"
        f"    enabled: {str(enabled).lower()}{_ROLLBACK_ENTRY_MARKER}\n"
        f"    mcp_config_id: {config_id}\n"
        f"    use_custom_config: {str(custom).lower()}\n"
        "states:\n"
        "- id: mcp_rollback_node\n"
        "  assistant_id: mcp_rollback_node\n"
        "  next:\n"
        "    state_id: end\n"
    )


def rollback_tool_node_yaml(server_name: str, config_id: str) -> str:
    """One tool node whose mcp_server links the catalogue config.

    ``resolve_dynamic_values_in_arguments`` keeps save-time validation from asking the
    (unreachable) test server for its tools.
    """
    return (
        "tools:\n"
        "- id: mcp_tool_node\n"
        "  tool: mcp_probe_tool\n"
        "  # Catalog server of this tool.\n"
        "  mcp_server:\n"
        f"    name: {server_name}\n"
        f"    enabled: true{_ROLLBACK_ENTRY_MARKER}\n"
        f"    mcp_config_id: {config_id}\n"
        "    use_custom_config: false\n"
        "    resolve_dynamic_values_in_arguments: true\n"
        "states:\n"
        "- id: mcp_tool_node\n"
        "  tool_id: mcp_tool_node\n"
        "  next:\n"
        "    state_id: end\n"
    )


def with_entry_disabled(yaml_text: str) -> str:
    """``yaml_text`` with only the entry under test switched to ``enabled: false``."""
    return yaml_text.replace(
        f"enabled: true{_ROLLBACK_ENTRY_MARKER}",
        f"enabled: false{_ROLLBACK_ENTRY_MARKER}",
        1,
    )


def unavailable_mcp_validation_yaml(
    llm_model: str, config_id: str, names: dict, unknown_assistant_id: str
) -> str:
    """Workflow YAML using ``config_id`` as a link in two assistant nodes and one tool node,
    plus a disabled entry and a custom copy of it, and one node naming an assistant that
    does not exist. ``names`` holds the server names under the keys ``link_one``,
    ``link_two``, ``tool_link``, ``disabled`` and ``custom_copy``.
    """
    return (
        "assistants:\n"
        "- id: mcp_node_one\n"
        f"  model: {llm_model}\n"
        "  system_prompt: First node linking the catalogue entry\n"
        "  mcp_servers:\n"
        f"  - name: {names['link_one']}\n"
        "    enabled: true\n"
        f"    mcp_config_id: {config_id}\n"
        f"  - name: {names['disabled']}\n"
        "    enabled: false\n"
        f"    mcp_config_id: {config_id}\n"
        f"  - name: {names['custom_copy']}\n"
        "    enabled: true\n"
        f"    mcp_config_id: {config_id}\n"
        "    use_custom_config: true\n"
        "- id: mcp_node_two\n"
        f"  model: {llm_model}\n"
        "  system_prompt: Second node linking the catalogue entry\n"
        "  mcp_servers:\n"
        f"  - name: {names['link_two']}\n"
        "    enabled: true\n"
        f"    mcp_config_id: {config_id}\n"
        "- id: unknown_node\n"
        f"  assistant_id: {unknown_assistant_id}\n"
        "tools:\n"
        "- id: mcp_tool_node\n"
        "  tool: mcp_probe_tool\n"
        "  mcp_server:\n"
        f"    name: {names['tool_link']}\n"
        "    enabled: true\n"
        f"    mcp_config_id: {config_id}\n"
        "states:\n"
        "- id: mcp_node_one\n"
        "  assistant_id: mcp_node_one\n"
        "  next:\n"
        "    state_id: mcp_node_two\n"
        "- id: mcp_node_two\n"
        "  assistant_id: mcp_node_two\n"
        "  next:\n"
        "    state_id: mcp_tool_node\n"
        "- id: mcp_tool_node\n"
        "  tool_id: mcp_tool_node\n"
        "  next:\n"
        "    state_id: unknown_node\n"
        "- id: unknown_node\n"
        "  assistant_id: unknown_node\n"
        "  next:\n"
        "    state_id: end\n"
    )


def line_of(yaml_text: str, fragment: str) -> int:
    """1-based number of the first line of ``yaml_text`` containing ``fragment``."""
    return next(
        number
        for number, line in enumerate(yaml_text.splitlines(), start=1)
        if fragment in line
    )


def catalog_unavailable_labels_message(server_names: list[str]) -> str:
    """The plain-text catalogue refusal naming several unavailable links, in order."""
    labels = ", ".join(f"'{name}'" for name in server_names)
    return (
        f"MCP server not available in the catalogue: {labels}. "
        f"Choose another MCP server or ask your administrator."
    )
