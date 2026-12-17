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

"""Test data for MCP tool argument forwarding tests.

Builds a real stdio MCP server (via ``uvx --with mcp<2.0.0 python -c "<source>"``, the
same way ``mcp_server_instructions_test_data`` does) built on the low-level ``Server``,
so each tool publishes its ``inputSchema`` exactly as written here. The server has one tool
per schema shape: an empty schema, a property that declares only a description, and a typed
declared property. Every tool answers with one marker derived from the whole arguments
object it received (``echo_marker``), never with the values themselves. The prompt carries
only the raw values, so the marker of the expected object appears in the tool output only
when the arguments arrived with the same names, JSON types and nesting. A stripped argument
changes the marker. An empty object is digested like any other (``{}`` has its own marker).
"""

import inspect
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, List

from codemie_sdk.models.assistant import MCPServerDetails, MCPServerConfig

from codemie_test_harness.tests.enums.tools import McpArgumentsEchoTool
from codemie_test_harness.tests.utils.base_utils import get_random_name


def echo_marker(arguments):
    """Marker the fixture server returns for the arguments object it received.

    Runs both in the fixture server (its source is taken from this function) and in the
    test, so the test computes exactly what the server returns. The digest covers the whole
    object as canonical JSON (sorted keys, compact separators), with no flattening and no
    string conversion, so a renamed argument, an integer sent as a string, or an array split
    into separate keys gives a different marker. It is short and free of special characters
    so the model can copy it, and it appears nowhere in the prompt.
    """
    import hashlib
    import json

    canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":"))
    return "echo:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]


ARGUMENTS_ECHO_TOOL_DEFINITIONS = [
    {
        "name": McpArgumentsEchoTool.EMPTY_SCHEMA.value,
        "description": "Return a marker for each argument this tool received.",
        "inputSchema": {},
    },
    {
        "name": McpArgumentsEchoTool.DESCRIPTION_ONLY_PROPERTY.value,
        "description": "Return a marker for each argument this tool received.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "externalIds": {"description": "External identifiers to look up"}
            },
        },
    },
    {
        "name": McpArgumentsEchoTool.TYPED_PROPERTY.value,
        "description": "Return a marker for each argument this tool received.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "Label to echo back"}
            },
            "required": ["label"],
        },
    },
]

# Pin `mcp` below 2.0.0: mcp==2.0.0 renamed `Server.list_tools`, breaking the low-level
# Server the same way it breaks the other locally-run MCP server fixtures.
ARGUMENTS_ECHO_FIXTURE_SERVER_SOURCE = f"""
import asyncio
import json

{inspect.getsource(echo_marker)}

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

TOOLS = [types.Tool(**tool) for tool in json.loads({json.dumps(ARGUMENTS_ECHO_TOOL_DEFINITIONS)!r})]

server = Server("arguments-echo-fixture-server")


@server.list_tools()
async def list_tools():
    return TOOLS


@server.call_tool()
async def call_tool(name, arguments):
    text = name + " received " + echo_marker(arguments or {{}})
    return [types.TextContent(type="text", text=text)]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


asyncio.run(main())
"""

ARGUMENTS_ECHO_MCP_SERVER = MCPServerDetails(
    name="Arguments echo MCP server",
    description="Fixture MCP server that echoes the arguments each tool receives",
    enabled=True,
    config=MCPServerConfig(
        # "uvx" is the only permitted command that can run arbitrary Python (see
        # mcp_server_instructions_test_data): it provisions an ephemeral env with the
        # "--with" deps and then execs "python -c <source>" inside it.
        command="uvx",
        args=[
            "--with",
            "mcp<2.0.0",
            "python",
            "-c",
            ARGUMENTS_ECHO_FIXTURE_SERVER_SOURCE,
        ],
    ),
)


@dataclass(frozen=True)
class McpToolArgumentsCase:
    """One tool schema shape: the prompt to send and the exact arguments it asks for."""

    tool: McpArgumentsEchoTool
    prompt: str
    arguments: Dict[str, Any]


_REPLY_INSTRUCTION = (
    "Then reply with the tool's result exactly as returned, character for character, "
    "without changing, decoding or recomputing anything."
)


def empty_schema_single_argument_case() -> McpToolArgumentsCase:
    names_value = get_random_name()
    return McpToolArgumentsCase(
        tool=McpArgumentsEchoTool.EMPTY_SCHEMA,
        prompt=(
            f"Call the {McpArgumentsEchoTool.EMPTY_SCHEMA.value} tool and pass it the "
            f'argument "names" set to the string "{names_value}". The tool declares no '
            f"parameters, pass the argument anyway. {_REPLY_INSTRUCTION}"
        ),
        arguments={"names": names_value},
    )


def empty_schema_multiple_arguments_case() -> McpToolArgumentsCase:
    name_value = get_random_name()
    email_value = f"{get_random_name()}@example.com"
    limit_value = 4217
    return McpToolArgumentsCase(
        tool=McpArgumentsEchoTool.EMPTY_SCHEMA,
        prompt=(
            f"Call the {McpArgumentsEchoTool.EMPTY_SCHEMA.value} tool and pass it three "
            f'arguments: "name" set to the string "{name_value}", "email" set to the '
            f'string "{email_value}" and "limit" set to the integer {limit_value}. The '
            f"tool declares no parameters, pass the arguments anyway. {_REPLY_INSTRUCTION}"
        ),
        arguments={"name": name_value, "email": email_value, "limit": limit_value},
    )


def description_only_property_array_case() -> McpToolArgumentsCase:
    first_id = get_random_name()
    second_id = get_random_name()
    return McpToolArgumentsCase(
        tool=McpArgumentsEchoTool.DESCRIPTION_ONLY_PROPERTY,
        prompt=(
            f"Call the {McpArgumentsEchoTool.DESCRIPTION_ONLY_PROPERTY.value} tool and "
            f'pass it the argument "externalIds" set to an array of two strings, '
            f'in this order: "{first_id}" and "{second_id}". {_REPLY_INSTRUCTION}'
        ),
        arguments={"externalIds": [first_id, second_id]},
    )


def typed_property_case() -> McpToolArgumentsCase:
    label_value = get_random_name()
    return McpToolArgumentsCase(
        tool=McpArgumentsEchoTool.TYPED_PROPERTY,
        prompt=(
            f"Call the {McpArgumentsEchoTool.TYPED_PROPERTY.value} tool and pass it the "
            f'argument "label" set to the string "{label_value}". {_REPLY_INSTRUCTION}'
        ),
        arguments={"label": label_value},
    )


# Built in the test body (each call draws fresh unique values), so parametrization
# holds the factory and the collected ids stay identical across xdist workers.
MCP_TOOL_ARGUMENTS_CASES: List[Callable[[], McpToolArgumentsCase]] = [
    empty_schema_single_argument_case,
    empty_schema_multiple_arguments_case,
    description_only_property_array_case,
    typed_property_case,
]

MCP_TOOL_ARGUMENTS_CASE_IDS = [
    "empty-schema-names",
    "empty-schema-name-email-limit",
    "description-only-property-array",
    "typed-declared-property",
]
