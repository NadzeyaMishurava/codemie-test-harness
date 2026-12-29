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

import pytest
from hamcrest import (
    all_of,
    any_of,
    assert_that,
    contains_string,
    equal_to,
    not_,
    not_none,
)

from codemie_sdk.models.assistant import ToolDetails, ToolKitDetails
from codemie_test_harness.tests.conftest import COMMON_ASSISTANT_SYSTEM_PROMPT
from codemie_test_harness.tests.enums.tools import GitTool, Toolkit
from codemie_test_harness.tests.test_data.git_tools_test_data import (
    list_branches_set_active_branch_test_data,
    create_branch_test_data,
    create_file_test_data,
    create_merge_request_test_data,
    delete_file_test_data,
    get_merge_request_changes_test_data,
    update_file_test_data,
)
from codemie_test_harness.tests.utils.base_utils import (
    get_random_name,
    to_camel_case,
    assert_tool_triggered,
    assert_tool_not_triggered,
)
from codemie_test_harness.tests.utils.gitlab_seed import (
    SEED_BRANCH_NAMES,
    SEED_TARGET_BRANCH,
)


@pytest.fixture
def branches_to_delete(git_utils):
    """Names of branches a test creates through the assistant; deleted after the test, also when it fails."""
    names = []
    yield names
    for name in names:
        if git_utils.branch_exists(name):
            git_utils.delete_branch(name)


@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize(
    "toolkit,tool_name,prompt,expected_response",
    list_branches_set_active_branch_test_data,
    ids=[
        f"{getattr(row, 'values', row)[0]}_{getattr(row, 'values', row)[1]}"
        for row in list_branches_set_active_branch_test_data
    ],
)
def test_assistant_with_list_branch_set_active_branch_tools(
    assistant_utils,
    assistant,
    code_datasource,
    code_context,
    git_utils,
    gitlab_integration,
    similarity_check,
    toolkit,
    tool_name,
    prompt,
    expected_response,
):
    assistant = assistant(
        toolkit,
        tool_name,
        context=code_context(code_datasource),
        settings=gitlab_integration,
    )
    response, triggered_tools = assistant_utils.ask_assistant(
        assistant, prompt, minimal_response=False
    )
    assert_tool_triggered(tool_name, triggered_tools)
    similarity_check.check_similarity(response, expected_response)


@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize(
    "toolkit,tool_name,prompt_template,expected_template",
    create_branch_test_data,
    ids=[
        f"{getattr(row, 'values', row)[0]}_{getattr(row, 'values', row)[1]}"
        for row in create_branch_test_data
    ],
)
def test_assistant_with_create_branch_tool(
    assistant_utils,
    assistant,
    code_datasource,
    code_context,
    git_utils,
    gitlab_integration,
    similarity_check,
    toolkit,
    tool_name,
    prompt_template,
    expected_template,
):
    branch_name = get_random_name()
    try:
        prompt = prompt_template(branch_name)
        expected = expected_template(branch_name)

        assistant = assistant(
            toolkit,
            tool_name,
            context=code_context(code_datasource),
            settings=gitlab_integration,
        )
        response, triggered_tools = assistant_utils.ask_assistant(
            assistant, prompt, minimal_response=False
        )
        assert_tool_triggered(tool_name, triggered_tools)

        assert_that(
            git_utils.branch_exists(branch_name),
            equal_to(True),
            f"Branch {branch_name} was not created",
        )
        similarity_check.check_similarity(response, expected)

    finally:
        if git_utils.branch_exists(branch_name):
            git_utils.delete_branch(branch_name)


@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize(
    "toolkit,tool_name,prompt_template,expected_template,expected_content_template",
    create_file_test_data,
    ids=[
        f"{getattr(row, 'values', row)[0]}_{getattr(row, 'values', row)[1]}"
        for row in create_file_test_data
    ],
)
def test_assistant_with_create_file_tool(
    assistant_utils,
    assistant,
    code_context,
    code_datasource,
    git_utils,
    gitlab_integration,
    similarity_check,
    toolkit,
    tool_name,
    prompt_template,
    expected_template,
    expected_content_template,
):
    class_name = to_camel_case(get_random_name())
    file_name = f"{class_name}.java"

    try:
        prompt = prompt_template(class_name)
        expected = expected_template(class_name)
        expected_content = expected_content_template(class_name)

        assistant = assistant(
            toolkit,
            tool_name,
            context=code_context(code_datasource),
            settings=gitlab_integration,
        )
        response, triggered_tools = assistant_utils.ask_assistant(
            assistant, prompt, minimal_response=False
        )
        assert_tool_triggered(tool_name, triggered_tools)

        file_content = git_utils.get_file_content(file_name, "main")

        similarity_check.check_similarity(response, expected)
        similarity_check.check_similarity(file_content, expected_content)

    finally:
        if git_utils.file_exists(file_name, "main"):
            git_utils.delete_file(file_name, "main")


@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize(
    "toolkit,tool_name,prompt_template,expected_template",
    create_merge_request_test_data,
    ids=[
        f"{getattr(row, 'values', row)[0]}_{getattr(row, 'values', row)[1]}"
        for row in create_merge_request_test_data
    ],
)
def test_assistant_with_create_merge_request_tool(
    assistant_utils,
    assistant,
    code_context,
    code_datasource,
    git_utils,
    gitlab_integration,
    similarity_check,
    toolkit,
    tool_name,
    prompt_template,
    expected_template,
):
    source_branch = get_random_name()
    class_name = to_camel_case(get_random_name())
    mr_name = get_random_name()

    try:
        prompt = prompt_template(source_branch, class_name, mr_name)

        assistant = assistant(
            toolkit,
            tool_name,
            context=code_context(code_datasource),
            settings=gitlab_integration,
        )
        response, triggered_tools = assistant_utils.ask_assistant(
            assistant, prompt, minimal_response=False
        )
        assert_tool_triggered(tool_name, triggered_tools)
        mr_id = git_utils.get_merge_request_id_by_title(mr_name)

        expected = expected_template(source_branch, mr_name, mr_id)
        similarity_check.check_similarity(response, expected)
    finally:
        if git_utils.branch_exists(source_branch):
            git_utils.delete_branch(source_branch)


@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize(
    "toolkit,tool_name,prompt_template,expected_template,file_content_template",
    delete_file_test_data,
    ids=[
        f"{getattr(row, 'values', row)[0]}_{getattr(row, 'values', row)[1]}"
        for row in delete_file_test_data
    ],
)
def test_assistant_with_delete_file_tool(
    assistant,
    code_context,
    code_datasource,
    git_utils,
    gitlab_integration,
    datasource_utils,
    assistant_utils,
    similarity_check,
    toolkit,
    tool_name,
    prompt_template,
    expected_template,
    file_content_template,
):
    class_name = to_camel_case(get_random_name())
    file_name = f"{class_name}.java"
    file_content = file_content_template(class_name)

    try:
        git_utils.create_file(file_name, "main", file_content)

        assert_that(
            git_utils.file_exists(file_name, "main"),
            equal_to(True),
            f"File {file_name} was not created",
        )

        datasource_utils.update_code_datasource(
            code_datasource.id, full_reindex=True, skip_reindex=False
        )

        prompt = prompt_template(class_name)
        expected = expected_template(class_name)

        assistant = assistant(
            toolkit,
            tool_name,
            context=code_context(code_datasource),
            settings=gitlab_integration,
        )
        response, triggered_tools = assistant_utils.ask_assistant(
            assistant, prompt, minimal_response=False
        )
        assert_tool_triggered(tool_name, triggered_tools)

        assert_that(
            git_utils.file_exists(file_name, "main"),
            equal_to(False),
            f"File {file_name} was not deleted",
        )

        similarity_check.check_similarity(response, expected)
    finally:
        if git_utils.file_exists(file_name, "main"):
            git_utils.delete_file(file_name, "main")


@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize(
    "toolkit,tool_name,create_mr_prompt_template,create_mr_expected_template,get_mr_changes_prompt_template,get_mr_changes_expected_template",
    get_merge_request_changes_test_data,
    ids=[
        f"{getattr(row, 'values', row)[0]}_{getattr(row, 'values', row)[1]}"
        for row in get_merge_request_changes_test_data
    ],
)
def test_assistant_with_get_merge_request_changes_tool(
    assistant_utils,
    assistant,
    code_context,
    code_datasource,
    git_utils,
    gitlab_integration,
    similarity_check,
    toolkit,
    tool_name,
    create_mr_prompt_template,
    create_mr_expected_template,
    get_mr_changes_prompt_template,
    get_mr_changes_expected_template,
):
    source_branch = get_random_name()
    class_name = to_camel_case(get_random_name())
    mr_name = get_random_name()

    try:
        assistant = assistant(
            toolkit,
            tool_name,
            context=code_context(code_datasource),
            settings=gitlab_integration,
        )

        create_mr_prompt = create_mr_prompt_template(source_branch, class_name, mr_name)

        response, triggered_tools = assistant_utils.ask_assistant(
            assistant, create_mr_prompt, minimal_response=False
        )
        assert_tool_triggered(tool_name[:-1], triggered_tools)
        mr_id = git_utils.get_merge_request_id_by_title(mr_name)

        create_mr_expected = create_mr_expected_template(source_branch, mr_name, mr_id)
        similarity_check.check_similarity(response, create_mr_expected)

        assert_that(
            mr_id, not_none(), f"Merge request with title {mr_name} was not found"
        )

        get_changes_prompt = get_mr_changes_prompt_template(mr_id)
        get_changes_expected = get_mr_changes_expected_template(class_name)

        response, triggered_tools = assistant_utils.ask_assistant(
            assistant, get_changes_prompt, minimal_response=False
        )
        assert_tool_triggered(tool_name[-1], triggered_tools)
        similarity_check.check_similarity(response, get_changes_expected)
    finally:
        if git_utils.branch_exists(source_branch):
            git_utils.delete_branch(source_branch)


@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.api
@pytest.mark.parametrize(
    "toolkit,tool_name,create_prompt_template,create_expected_template,created_content_template,update_prompt_template,update_expected_template,updated_content_template",
    update_file_test_data,
    ids=[
        f"{getattr(row, 'values', row)[0]}_{getattr(row, 'values', row)[1]}"
        for row in update_file_test_data
    ],
)
def test_assistant_with_update_file_tools(
    assistant_utils,
    assistant,
    code_context,
    code_datasource,
    git_utils,
    gitlab_integration,
    datasource_utils,
    similarity_check,
    toolkit,
    tool_name,
    create_prompt_template,
    create_expected_template,
    created_content_template,
    update_prompt_template,
    update_expected_template,
    updated_content_template,
):
    class_name = to_camel_case(get_random_name())
    file_name = f"{class_name}.java"

    try:
        assistant = assistant(
            toolkit,
            tool_name,
            context=code_context(code_datasource),
            settings=gitlab_integration,
        )

        create_prompt = create_prompt_template(class_name)
        response, create_triggered_tools = assistant_utils.ask_assistant(
            assistant, create_prompt, minimal_response=False
        )
        assert_tool_triggered(tool_name[0], create_triggered_tools)

        create_expected = create_expected_template(class_name)
        similarity_check.check_similarity(response, create_expected)

        actual_file_content = git_utils.get_file_content(file_name)
        similarity_check.check_similarity(
            actual_file_content, created_content_template(class_name), 80
        )

        datasource_utils.update_code_datasource(
            code_datasource.id, full_reindex=True, skip_reindex=False
        )

        update_prompt = update_prompt_template(class_name)
        response, update_triggered_tools = assistant_utils.ask_assistant(
            assistant, update_prompt, minimal_response=False
        )
        assert_tool_triggered(tool_name[1], update_triggered_tools)

        update_expected = update_expected_template(class_name)
        similarity_check.check_similarity(response, update_expected)

        actual_file_content = git_utils.get_file_content(file_name)
        similarity_check.check_similarity(
            actual_file_content, updated_content_template(class_name), 80
        )

    finally:
        if git_utils.file_exists(file_name, "main"):
            git_utils.delete_file(file_name, "main")


def _ask_to_list_branches(assistant_utils, git_assistant, repo_link):
    """Ask for the branches of the repository, naming it as the tool's repo_link argument."""
    return assistant_utils.ask_assistant(
        git_assistant,
        f"List the branches of the repository {repo_link}. "
        f"Pass {repo_link} as the repo_link argument of the tool.",
        minimal_response=False,
    )


def _assert_branches_listed(response, triggered_tools, expected_branches):
    # The trace carries the display name ("list branches in repo"); the bare name
    # list_branches_in_repo is only in thought metadata, which the harness does not read.
    # assert_tool_triggered matches the display name, so that is what is asserted here.
    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)
    assert_that(
        response,
        all_of(*[contains_string(branch) for branch in expected_branches]),
        "The reply does not list the branches of the repository named in the chat",
    )


@pytest.mark.gitlab
@pytest.mark.assistant
@pytest.mark.api
def test_assistant_with_git_integration_lists_branches_of_repository_named_in_chat(
    assistant_utils,
    assistant,
    gitlab_integration,
    gitlab_repo_link,
):
    # @case git-tools-without-data-source_TC_001
    git_assistant = assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        settings=gitlab_integration,
    )

    response, triggered_tools = _ask_to_list_branches(
        assistant_utils, git_assistant, gitlab_repo_link
    )

    _assert_branches_listed(
        response, triggered_tools, (SEED_TARGET_BRANCH, *SEED_BRANCH_NAMES)
    )


@pytest.mark.gitlab
@pytest.mark.github
@pytest.mark.assistant
@pytest.mark.parametrize(
    "integration_fixture, repo_link_fixture, expected_branches",
    [
        pytest.param(
            "gitlab_integration",
            "gitlab_repo_link",
            (SEED_TARGET_BRANCH, *SEED_BRANCH_NAMES),
            id="gitlab",
        ),
        # assumed: the GitHub test repository has the branch `main`
        pytest.param(
            "github_integration",
            "github_repo_link",
            (SEED_TARGET_BRANCH,),
            id="github",
        ),
    ],
)
@pytest.mark.api
def test_assistant_with_gitlab_and_github_integrations_uses_the_pinned_one_for_repository_in_chat(
    request,
    assistant_utils,
    assistant,
    gitlab_integration,
    github_integration,
    integration_fixture,
    repo_link_fixture,
    expected_branches,
):
    # @case git-tools-integration-context-leakage_TC_003
    # Both Git integrations exist in the account; the tool is pinned to the one of the
    # repository's own provider, so the sibling integration must not be used.
    git_assistant = assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        settings=request.getfixturevalue(integration_fixture),
    )

    response, triggered_tools = _ask_to_list_branches(
        assistant_utils, git_assistant, request.getfixturevalue(repo_link_fixture)
    )

    _assert_branches_listed(response, triggered_tools, expected_branches)
    assert_that(
        response,
        not_(contains_string("Bad credentials")),
        "The pinned integration was not used for the repository named in the chat",
    )


@pytest.mark.gitlab
@pytest.mark.github
@pytest.mark.assistant
@pytest.mark.api
def test_assistant_with_git_tools_pinned_to_different_integrations_registers_no_git_tool(
    assistant_utils,
    assistant_factory,
    default_llm,
    gitlab_integration,
    github_integration,
    gitlab_repo_link,
):
    # @case git-tools-integration-context-leakage_TC_004
    # Without a data source exactly one distinct Git integration may be selected on the
    # toolkit and its tools; the platform then registers no Git tool. It reports the
    # assistant as missing integrations, so creation has to skip that validation.
    pinned_tools = (GitTool.LIST_BRANCHES_IN_REPO, GitTool.GET_PR_CHANGES)
    git_assistant = assistant_factory.create(
        llm_model_type=default_llm.base_name,
        toolkits=[
            ToolKitDetails(
                toolkit=Toolkit.GIT,
                tools=[
                    ToolDetails(
                        name=GitTool.LIST_BRANCHES_IN_REPO, settings=gitlab_integration
                    ),
                    ToolDetails(
                        name=GitTool.GET_PR_CHANGES, settings=github_integration
                    ),
                ],
            )
        ],
        system_prompt=COMMON_ASSISTANT_SYSTEM_PROMPT,
        skip_integration_validation=True,
    )

    response, triggered_tools = assistant_utils.ask_assistant(
        git_assistant,
        f"List the branches of the repository {gitlab_repo_link}. "
        f"Pass {gitlab_repo_link} as the repo_link argument of the tool.",
        minimal_response=False,
        extract_failed_tools=True,
    )

    # Failed calls count too: a tool registered with the other provider's integration would
    # be called and fail to authenticate.
    assert_tool_not_triggered(pinned_tools, triggered_tools)
    assert_that(
        response,
        not_(any_of(*[contains_string(branch) for branch in SEED_BRANCH_NAMES])),
        "The reply lists the repository's branches although no Git tool should be registered",
    )


@pytest.mark.gitlab
@pytest.mark.assistant
@pytest.mark.api
def test_assistant_branch_created_in_chat_is_reused_for_file_write(
    assistant_utils,
    assistant,
    git_utils,
    gitlab_integration,
    gitlab_repo_link,
    branches_to_delete,
):
    # @case git-tools-without-data-source_TC_003
    branch_name = get_random_name()
    class_name = to_camel_case(get_random_name())
    file_name = f"{class_name}.java"
    branches_to_delete.append(branch_name)
    git_assistant = assistant(
        Toolkit.GIT,
        (GitTool.CREATE_BRANCH, GitTool.CREATE_FILE),
        settings=gitlab_integration,
    )

    _, triggered_tools = assistant_utils.ask_assistant(
        git_assistant,
        f"In the repository {gitlab_repo_link} do two things, in this order. "
        f"First create a branch called {branch_name} and do not name a start branch. "
        f"Then create the file src/main/java/testDirectory/{file_name} with the content "
        f"'// {class_name}' in the same repository, and do not pass any branch to the "
        "create_file tool. Pass the repository URL as repo_link to both tools.",
        minimal_response=False,
    )

    # Both tools must appear in the trace (matched by display name, e.g. "create branch")
    assert_tool_triggered((GitTool.CREATE_BRANCH, GitTool.CREATE_FILE), triggered_tools)
    assert_that(
        git_utils.branch_exists(branch_name),
        equal_to(True),
        f"Branch {branch_name} was not created",
    )
    assert_that(
        git_utils.file_exists(file_name, branch_name),
        equal_to(True),
        f"File {file_name} is not on the branch created in the chat",
    )
    assert_that(
        git_utils.file_exists(file_name, SEED_TARGET_BRANCH),
        equal_to(False),
        f"File {file_name} was written to the default branch",
    )
    assert_that(
        git_utils.changed_files_against(SEED_TARGET_BRANCH, branch_name),
        equal_to([f"src/main/java/testDirectory/{file_name}"]),
        "The new branch holds changes beyond the file, so it did not start from the default branch",
    )
