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

import uuid

import pytest
from hamcrest import assert_that, contains_string, has_item, not_

from codemie_sdk.models.assistant import (
    AssistantChatRequest,
    ToolDetails,
    ToolKitDetails,
)
from codemie_test_harness.tests import LANGFUSE_TRACES_ENABLED
from codemie_test_harness.tests.enums.tools import (
    Toolkit,
    VcsTool,
)
from codemie_test_harness.tests.test_data.user_mapping_test_data import SlotAssignment
from codemie_test_harness.tests.test_data.vcs_tools_test_data import (
    GITHUB_TOOL_TASK,
    GITLAB_TOOL_TASK,
    RESPONSE_FOR_GITHUB,
    RESPONSE_FOR_GITLAB,
    vcs_tools_test_data,
)
from codemie_test_harness.tests.utils.base_utils import assert_tool_triggered
from codemie_test_harness.tests.utils.constants import vcs_integrations


@pytest.mark.assistant
@pytest.mark.vcs
@pytest.mark.api
@pytest.mark.smokes
@pytest.mark.parametrize(
    "tool_name,prompt,expected_response",
    vcs_tools_test_data,
    ids=[f"{getattr(row, 'values', row)[0]}" for row in vcs_tools_test_data],
)
def test_create_assistant_with_vcs_tool(
    request,
    assistant_utils,
    assistant,
    similarity_check,
    tool_name,
    prompt,
    expected_response,
    seeded,
):
    prompt = seeded(prompt)
    expected_response = seeded(expected_response)

    _integration = request.getfixturevalue(vcs_integrations[tool_name])

    assistant = assistant(Toolkit.VCS, tool_name, settings=_integration)

    response, triggered_tools = assistant_utils.ask_assistant(
        assistant, prompt, minimal_response=False
    )

    assert_tool_triggered(tool_name, triggered_tools)

    similarity_check.check_similarity(response, expected_response)


tool_inclusion_orders = [
    pytest.param((VcsTool.GITHUB, VcsTool.GITLAB), id="github_first"),
    pytest.param((VcsTool.GITLAB, VcsTool.GITHUB), id="gitlab_first"),
]


def _name_the_tool(task: str, tool_name: VcsTool, other_tool_name: VcsTool) -> str:
    """Tell the model which of the two VCS tools serves this request, and to really call it."""
    return (
        f"{task}. This assistant has two tools, '{tool_name.value}' and "
        f"'{other_tool_name.value}'. Call the '{tool_name.value}' tool for this request "
        f"and answer only from its result; do not use the '{other_tool_name.value}' tool "
        "and do not answer without calling a tool."
    )


def _describe_reply(response, limit: int = 300) -> str:
    """The start of the reply and of every tool thought, failed ones included."""
    thoughts = [
        f"{thought.get('author_name')} (error={bool(thought.get('error'))}): "
        f"{str(thought.get('message') or '')[:limit]}"
        for thought in response.thoughts or []
        if thought.get("author_name") != "Codemie Thoughts"
    ]
    return f"reply: {str(response.generated)[:limit]!r}; tool thoughts: {thoughts or 'none'}"


def _ask_and_assert_tool_triggered(
    assistant_utils, assistant, task, tool_name: VcsTool, other_tool_name: VcsTool
):
    """Ask for ``task`` through ``tool_name``, assert that tool succeeded, return the reply.

    When it did not, the failure carries the reply and the tool thoughts, which show
    whether the tool failed or the model never called it.
    """
    prompt = _name_the_tool(task, tool_name, other_tool_name)
    response = assistant_utils.send_chat_request(
        assistant,
        # The unique suffix keeps the model from answering out of the prompt cache.
        AssistantChatRequest(
            text=f"{prompt}; REQUEST_UUID: {uuid.uuid4()};",
            stream=False,
            metadata={"langfuse_traces_enabled": LANGFUSE_TRACES_ENABLED},
        ),
    )
    assert_that(
        assistant_utils.get_triggered_tools(response),
        has_item(contains_string(tool_name.value)),
        f"The '{tool_name.value}' tool did not answer. {_describe_reply(response)}",
    )
    return response.generated


def _ask_github_then_gitlab_tool(
    assistant_utils, assistant, similarity_check, seeded
) -> None:
    """Ask for the seeded GitHub issue, then for the seeded GitLab merge request.

    Each answer must come from its own tool and its own seed, with no authentication failure.
    """
    github_response = _ask_and_assert_tool_triggered(
        assistant_utils,
        assistant,
        seeded(GITHUB_TOOL_TASK),
        VcsTool.GITHUB,
        VcsTool.GITLAB,
    )
    assert_that(
        github_response,
        not_(contains_string("Bad credentials")),
        "The github tool failed to authenticate",
    )
    similarity_check.check_similarity(github_response, seeded(RESPONSE_FOR_GITHUB))

    gitlab_response = _ask_and_assert_tool_triggered(
        assistant_utils,
        assistant,
        seeded(GITLAB_TOOL_TASK),
        VcsTool.GITLAB,
        VcsTool.GITHUB,
    )
    assert_that(
        gitlab_response,
        not_(contains_string("Bad credentials")),
        "The gitlab tool failed to authenticate",
    )
    similarity_check.check_similarity(gitlab_response, seeded(RESPONSE_FOR_GITLAB))


@pytest.mark.assistant
@pytest.mark.vcs
@pytest.mark.github
@pytest.mark.gitlab
@pytest.mark.parametrize("tool_order", tool_inclusion_orders)
@pytest.mark.api
def test_assistant_with_github_and_gitlab_tools_uses_each_tools_pinned_integration(
    assistant_utils,
    assistant_factory,
    default_llm,
    similarity_check,
    seeded,
    github_integration,
    gitlab_integration,
    tool_order,
):
    # @case git-tools-integration-context-leakage_TC_001
    integrations = {
        VcsTool.GITHUB: github_integration,
        VcsTool.GITLAB: gitlab_integration,
    }
    tools = [
        ToolDetails(name=tool_name, settings=integrations[tool_name])
        for tool_name in tool_order
    ]

    vcs_assistant = assistant_factory.create(
        llm_model_type=default_llm.base_name,
        toolkits=[ToolKitDetails(toolkit=Toolkit.VCS, tools=tools)],
    )

    _ask_github_then_gitlab_tool(
        assistant_utils, vcs_assistant, similarity_check, seeded
    )


@pytest.mark.assistant
@pytest.mark.vcs
@pytest.mark.github
@pytest.mark.gitlab
@pytest.mark.parametrize("tool_order", tool_inclusion_orders)
@pytest.mark.api
def test_assistant_with_github_and_gitlab_tools_uses_each_tools_mapped_integration(
    client,
    assistant_utils,
    assistant_factory,
    default_llm,
    similarity_check,
    seeded,
    github_integration,
    gitlab_integration,
    tool_order,
):
    # @case git-tools-integration-context-leakage_TC_001
    # No integration is pinned on the tools: the user's mapping holds one slot per tool,
    # saved under the tool's own name, and the platform picks the slot by that name.
    mapping = {
        VcsTool.GITHUB: github_integration,
        VcsTool.GITLAB: gitlab_integration,
    }
    tools = [ToolDetails(name=tool_name) for tool_name in tool_order]

    vcs_assistant = assistant_factory.create(
        llm_model_type=default_llm.base_name,
        toolkits=[ToolKitDetails(toolkit=Toolkit.VCS, tools=tools)],
    )
    client.assistants.save_user_mapping(
        assistant_id=vcs_assistant.id,
        tools_config=[
            SlotAssignment(
                name=tool_name.value, integration_id=mapping[tool_name].id
            ).to_dict()
            for tool_name in tool_order
        ],
    )

    _ask_github_then_gitlab_tool(
        assistant_utils, vcs_assistant, similarity_check, seeded
    )
