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

"""Workflow tool steps that call a Git tool with the repository named in the tool arguments.

No Code data source is attached: the selected Git integration supplies the credentials and
the step names the repository on every call (`repo_link`, `branch`).
"""

import pytest
from codemie_sdk.exceptions import ApiError
from hamcrest import all_of, assert_that, contains_string, not_

from codemie_test_harness.tests.enums.tools import GitTool
from codemie_test_harness.tests.test_data.direct_tools.git_per_call_tools_test_data import (
    FailedGitCall,
    GitLinks,
    RejectedLink,
    bad_repo_link_test_data,
    failed_git_call_test_data,
    unsafe_repo_link_test_data,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.gitlab_seed import (
    SEED_BRANCH_NAMES,
    SEED_TARGET_BRANCH,
)


@pytest.fixture
def git_links(gitlab_server_url, gitlab_repo_link):
    """Seeded repository and server link values for rendering test-data templates."""
    return GitLinks.of(gitlab_server_url, gitlab_repo_link)


@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.gitlab
@pytest.mark.api
def test_workflow_tool_lists_branches_of_repository_named_in_arguments(
    workflow_with_tool,
    workflow_utils,
    gitlab_integration,
    gitlab_repo_link,
):
    # @case git-tools-without-data-source_TC_002
    tool_and_state_name = get_random_name()
    test_workflow = workflow_with_tool(
        tool_and_state_name,
        GitTool.LIST_BRANCHES_IN_REPO,
        integration=gitlab_integration,
        tool_args={"repo_link": gitlab_repo_link},
    )

    response = workflow_utils.execute_workflow_without_prompt_modification(
        test_workflow.id, tool_and_state_name
    )

    assert_that(
        response,
        all_of(
            *[
                contains_string(branch)
                for branch in (SEED_TARGET_BRANCH, *SEED_BRANCH_NAMES)
            ]
        ),
        "The tool output does not list the branches of the repository named in the arguments",
    )


@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize("rejected", bad_repo_link_test_data)
def test_workflow_git_tool_rejects_bad_or_foreign_repo_link(
    workflow_with_tool,
    workflow_utils,
    gitlab_integration,
    git_links,
    rejected: RejectedLink,
):
    # @case git-tools-without-data-source_TC_004
    tool_and_state_name = get_random_name()
    test_workflow = workflow_with_tool(
        tool_and_state_name,
        GitTool.LIST_BRANCHES_IN_REPO,
        integration=gitlab_integration,
        tool_args={"repo_link": git_links.render(rejected.link)},
    )

    with pytest.raises(ApiError) as failure:
        workflow_utils.execute_workflow_without_prompt_modification(
            test_workflow.id, tool_and_state_name
        )

    assert_that(
        str(failure.value),
        contains_string(git_links.render(rejected.expected)),
        "The rejected repository link did not fail with the documented message",
    )


@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize("rejected", unsafe_repo_link_test_data)
def test_workflow_git_tool_rejects_unsafe_repo_link_without_echoing_secrets(
    workflow_with_tool,
    workflow_utils,
    gitlab_integration,
    git_links,
    rejected: RejectedLink,
):
    # @case git-tools-without-data-source_TC_005
    tool_and_state_name = get_random_name()
    test_workflow = workflow_with_tool(
        tool_and_state_name,
        GitTool.LIST_BRANCHES_IN_REPO,
        integration=gitlab_integration,
        tool_args={"repo_link": git_links.render(rejected.link)},
    )

    with pytest.raises(ApiError) as failure:
        workflow_utils.execute_workflow_without_prompt_modification(
            test_workflow.id, tool_and_state_name
        )

    assert_that(
        str(failure.value),
        all_of(
            contains_string(git_links.render(rejected.expected)),
            *[not_(contains_string(value)) for value in rejected.leaked],
        ),
        "The unsafe repository link was not refused with the documented message, "
        "or its credentials, query or fragment were echoed",
    )


@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize("failed_call", failed_git_call_test_data)
def test_workflow_git_tool_failure_names_repository_and_branch(
    workflow_with_tool,
    workflow_utils,
    gitlab_integration,
    git_links,
    failed_call: FailedGitCall,
):
    # @case git-tools-without-data-source_TC_006
    tool_and_state_name = get_random_name()
    test_workflow = workflow_with_tool(
        tool_and_state_name,
        failed_call.tool,
        integration=gitlab_integration,
        tool_args={
            name: git_links.render(value) for name, value in failed_call.args.items()
        },
    )

    with pytest.raises(ApiError) as failure:
        workflow_utils.execute_workflow_without_prompt_modification(
            test_workflow.id, tool_and_state_name
        )

    assert_that(
        str(failure.value),
        all_of(
            contains_string(git_links.render(failed_call.expected)),
            *[not_(contains_string(text)) for text in failed_call.forbidden],
        ),
        "The failed Git call did not name the repository and the branch it tried",
    )
