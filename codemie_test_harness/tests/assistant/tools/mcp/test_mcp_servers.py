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

from copy import deepcopy

from codemie_test_harness.tests.conftest import COMMON_ASSISTANT_SYSTEM_PROMPT
from codemie_test_harness.tests.utils.base_utils import assert_tool_triggered
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.enums.tools import (
    McpServerTime,
    McpServerFetch,
)

import pytest
from hamcrest import assert_that, contains_string, equal_to

from codemie_test_harness.tests.test_data.mcp_tool_arguments_test_data import (
    ARGUMENTS_ECHO_MCP_SERVER,
    echo_marker,
    MCP_TOOL_ARGUMENTS_CASES,
    MCP_TOOL_ARGUMENTS_CASE_IDS,
)
from codemie_test_harness.tests.test_data.mcp_server_test_data import (
    time_mcp_server_test_data,
    time_expected_response,
    FETCH_MCP_SERVER,
    fetch_expected_response,
    time_server_prompt,
    fetch_server_prompt,
    mcp_server_assistant_test_data,
)


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize(
    "mcp_server",
    time_mcp_server_test_data,
    ids=[
        f"With config: {data.config is not None}" for data in time_mcp_server_test_data
    ],
)
def test_creation_mcp_server_with_form_configuration(
    assistant_utils, assistant, similarity_check, mcp_server
):
    assistant = assistant(mcp_server=mcp_server)

    response, triggered_tools = assistant_utils.ask_assistant(
        assistant,
        time_server_prompt,
        minimal_response=False,
    )

    assert_tool_triggered(McpServerTime.CONVERT_TIME, triggered_tools)
    similarity_check.check_similarity(response, time_expected_response)


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_fetch_mcp_server(assistant_utils, assistant, similarity_check):
    assistant = assistant(mcp_server=FETCH_MCP_SERVER)

    response, triggered_tools = assistant_utils.ask_assistant(
        assistant, fetch_server_prompt, minimal_response=False
    )

    assert_tool_triggered(McpServerFetch.FETCH, triggered_tools)
    similarity_check.check_similarity(response, fetch_expected_response)


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize(
    "test_case",
    mcp_server_assistant_test_data,
    ids=[test_case.mcp_server.name for test_case in mcp_server_assistant_test_data],
)
def test_assistant_with_mcp_server(
    assistant_utils, assistant, similarity_check, test_case, request, seeded
):
    """
    Test assistant with various MCP servers.

    Flow:
    - Create an Assistant with specific MCP server (add credentials if required)
    - Send a message to the assistant
    - Verify the response from the assistant
    - Verify appropriate MCP server tool was used (if applicable)
    """
    user_message = seeded(test_case.user_message)
    expected_response = seeded(test_case.expected_response)

    # Get integration fixture if specified
    if test_case.integration_fixture:
        integration = request.getfixturevalue(test_case.integration_fixture)
        mcp_server_with_integration = deepcopy(test_case.mcp_server)
        mcp_server_with_integration.settings = integration
        assistant_obj = assistant(mcp_server=mcp_server_with_integration)
    else:
        assistant_obj = assistant(mcp_server=test_case.mcp_server)

    # Send message to assistant
    response, triggered_tools = assistant_utils.ask_assistant(
        assistant_obj,
        user_message,
        minimal_response=False,
    )

    # Verify expected tools were used
    for expected_tool in test_case.expected_tools:
        assert_tool_triggered(expected_tool, triggered_tools)

    # Verify response matches expected
    similarity_check.check_similarity(response, expected_response)


def keycloak_provisioning_keys() -> tuple:
    """Settings isolated_user needs to create its user, none on a local-auth stand.

    An external identity provider creates the user through KeycloakUtils, which raises
    without these two settings (tests/utils/keycloak_utils.py, ``_admin_credentials``); a
    local-auth stand creates it through the platform admin API. When the stand cannot be
    resolved yet, the settings are required, so the gate names them instead of a setup
    error."""
    try:
        if EnvironmentResolver.uses_local_auth():
            return ()
    except ValueError:
        pass
    return ("KEYCLOAK_ADMIN_USERNAME", "KEYCLOAK_KEY")


@pytest.mark.requires_setting(*keycloak_provisioning_keys())
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize(
    "build_case",
    MCP_TOOL_ARGUMENTS_CASES,
    ids=MCP_TOOL_ARGUMENTS_CASE_IDS,
)
def test_mcp_tool_arguments_reach_the_server(
    isolated_user, isolated_assistant, isolated_conversation, build_case
):
    """
    Arguments the model sends to an MCP tool reach the server, whatever the tool's
    published input schema looks like.

    # @case assistant-strips-mcp-tool-arguments_TC_001

    Flow:
    - Attach a fixture MCP server whose tools publish an empty schema, a property with
      only a description, and a typed declared property; each tool answers with one marker
      derived from the whole arguments object it received (never the values themselves)
    - As a fresh isolated user, ask its assistant, in a saved conversation, to call one
      tool with unique typed arguments
    - Verify the tool was triggered
    - Forwarding layer: the tool's recorded output contains the marker of the arguments
      object the model supplied (read from the tool call's saved thought). The marker is
      not in the prompt, and it changes if an argument is stripped, renamed, retyped or
      split on the way, so it fails only when forwarding changed the payload
    - Model layer, asserted separately: the arguments the model supplied equal the
      requested ones by canonical-JSON digest (names, JSON types, nesting; 4217.0 or "4217"
      is not 4217, True is not 1), so a model or prompt change is not
      mistaken for a forwarding fault
    """
    arguments_case = build_case()
    assistant = isolated_assistant(
        mcp_servers=[ARGUMENTS_ECHO_MCP_SERVER],
        system_prompt=COMMON_ASSISTANT_SYSTEM_PROMPT,
    )
    conversation_id = isolated_conversation(assistant.id)

    _, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        assistant,
        arguments_case.prompt,
        minimal_response=False,
        conversation_id=conversation_id,
    )

    assert_tool_triggered(arguments_case.tool, triggered_tools)
    conversation_utils = isolated_user.conversation_utils
    supplied_arguments = conversation_utils.get_tool_call_arguments(
        conversation_id, arguments_case.tool
    )
    assert_that(
        conversation_utils.get_tool_output(conversation_id, arguments_case.tool),
        contains_string(echo_marker(supplied_arguments)),
        "The fixture MCP server did not receive the arguments object the model supplied "
        "(an argument was stripped, renamed, retyped or split in forwarding)",
    )
    # Compared as canonical-JSON digests, not with Python equality, so 4217.0 or "4217"
    # for 4217, and True for 1, are different objects.
    assert_that(
        echo_marker(supplied_arguments),
        equal_to(echo_marker(arguments_case.arguments)),
        "The model sent a different arguments object than requested (a model or prompt "
        "change, not a forwarding fault): "
        f"expected {arguments_case.arguments!r}, actual {supplied_arguments!r}",
    )
