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
from hamcrest import all_of, any_of, assert_that, contains_string, not_

from codemie_sdk.models.integration import (
    CredentialTypes,
    CredentialValues,
    IntegrationType,
)
from codemie_test_harness.tests.integrations import integrations
from codemie_test_harness.tests.enums.tools import Toolkit, GitTool
from codemie_test_harness.tests.test_data.git_tools_test_data import (
    list_branches_set_active_branch_test_data,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.base_utils import (
    assert_tool_triggered,
    get_random_name,
)
from codemie_test_harness.tests.utils.gitlab_seed import (
    SEED_BRANCH_NAMES,
    SEED_TARGET_BRANCH,
)


git_tool_prompt = list_branches_set_active_branch_test_data[0].values[2]
git_tool_answer = list_branches_set_active_branch_test_data[0].values[3]

# Each test sets up its own precedence on the module's isolated_user; one worker, one user.
pytestmark = pytest.mark.xdist_group("default_integrations_assistant_datasource")

GITLAB_SEED_BRANCHES = (SEED_TARGET_BRANCH, *SEED_BRANCH_NAMES)
# assumed: the GitHub test repository has the branch `main`
GITHUB_SEED_BRANCHES = (SEED_TARGET_BRANCH,)


def _list_branches_prompt(repo_link: str, datasource_name: str | None = None) -> str:
    # With several repositories attached, each Git tool is named after its data source
    # (list_branches_in_repo_<data source name>), so the question names that tool.
    tool_hint = (
        f"the list_branches_in_repo_{datasource_name} tool"
        if datasource_name
        else "the tool of that repository"
    )
    return (
        f"List the branches of the repository {repo_link}, using {tool_hint}. "
        "Do not pass any parameters to the tool, like: {}"
    )


def _url_without_trailing_slash(
    credentials: list[CredentialValues],
) -> list[CredentialValues]:
    """The credentials with the url saved without a trailing slash.

    The platform matches an unpinned repository lookup against the stored url by equality,
    so a stored `https://host/` matches no repository on that host.
    """
    return [
        CredentialValues(key=credential.key, value=str(credential.value).rstrip("/"))
        if credential.key == "url"
        else credential
        for credential in credentials
    ]


@pytest.fixture
def user_git_integrations(isolated_integration):
    """The GitLab and the GitHub USER Git integrations of isolated_user, as (gitlab, github)."""
    gitlab_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        _url_without_trailing_slash(CredentialsManager.gitlab_credentials()),
    )
    github_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        _url_without_trailing_slash(CredentialsManager.github_credentials()),
    )
    return gitlab_integration, github_integration


@pytest.mark.gitlab
@pytest.mark.requires_capability("retrieval")
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
@pytest.mark.parametrize(
    "user_integration, is_global, project_integration",
    integrations,
    ids=[
        f"{row[0].value}-{'global' if row[1] else 'None'}-{row[2].value if row[2] else 'None'}"
        for row in integrations
    ],
)
def test_assistant_should_use_user_integration_by_default(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_tool_assistant,
    default_embedding_llm,
    code_context,
    similarity_check,
    user_integration,
    is_global,
    project_integration,
):
    """
    Test to verify that an assistant should use USER integration by default
    if integration of all types [USER, GLOBAL, PROJECT] are available.
    """
    git_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
    )

    # create a new datasource
    git_datasource = isolated_user.datasource_utils.create_gitlab_datasource(
        setting_id=git_integration.id,
        embeddings_model=default_embedding_llm.base_name,
        project_name=isolated_user.project_a,
    )
    isolated_datasources.append(git_datasource)

    if is_global:
        isolated_integration(
            IntegrationType.USER,
            CredentialTypes.GIT,
            CredentialsManager.invalid_git_credentials(),
            is_global=True,
        )

    if project_integration:
        isolated_integration(
            IntegrationType.PROJECT,
            CredentialTypes.GIT,
            CredentialsManager.invalid_git_credentials(),
        )

    git_assistant = isolated_tool_assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        context=code_context(git_datasource),
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        git_assistant, git_tool_prompt, minimal_response=False
    )

    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)
    similarity_check.check_similarity(response, git_tool_answer)


@pytest.mark.gitlab
@pytest.mark.requires_capability("retrieval")
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_with_global_and_project_integration(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_tool_assistant,
    default_embedding_llm,
    code_context,
    similarity_check,
):
    """
    Test to verify that an assistant should use GLOBAL integration if USER integration is not available,
    and both GLOBAL and PROJECT integrations exist.
    GLOBAL integration has valid credentials, PROJECT has invalid.
    """
    # Create datasource
    datasource_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
        is_global=True,
    )
    git_datasource = isolated_user.datasource_utils.create_gitlab_datasource(
        setting_id=datasource_integration.id,
        embeddings_model=default_embedding_llm.base_name,
        project_name=isolated_user.project_a,
    )
    isolated_datasources.append(git_datasource)

    # Delete the datasource's integration, so the tool has to resolve one by default.
    isolated_user.integration_utils.delete_integration(datasource_integration)

    # Create only global (valid) and project (invalid) integrations.
    # The global integration is in the user's other project, not the assistant's.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
        project_name=isolated_user.project_b,
        is_global=True,
    )
    isolated_integration(
        IntegrationType.PROJECT,
        CredentialTypes.GIT,
        CredentialsManager.invalid_git_credentials(),
    )

    git_assistant = isolated_tool_assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        context=code_context(git_datasource),
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        git_assistant, git_tool_prompt, minimal_response=False
    )

    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)
    similarity_check.check_similarity(response, git_tool_answer)


@pytest.mark.gitlab
@pytest.mark.requires_capability("retrieval")
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_with_project_integration_only(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_tool_assistant,
    default_embedding_llm,
    code_context,
    similarity_check,
):
    """
    Test to verify that an assistant should use PROJECT integration if it is the only one available.
    """
    # Create project integration only
    git_integration = isolated_integration(
        IntegrationType.PROJECT,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
    )

    # create a new datasource
    git_datasource = isolated_user.datasource_utils.create_gitlab_datasource(
        setting_id=git_integration.id,
        embeddings_model=default_embedding_llm.base_name,
        project_name=isolated_user.project_a,
    )
    isolated_datasources.append(git_datasource)

    git_assistant = isolated_tool_assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        context=code_context(git_datasource),
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        git_assistant, git_tool_prompt, minimal_response=False
    )

    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)
    similarity_check.check_similarity(response, git_tool_answer)


@pytest.mark.gitlab
@pytest.mark.requires_capability("retrieval")
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_with_global_valid_and_user_invalid_integration(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_tool_assistant,
    default_embedding_llm,
    code_context,
    similarity_check,
):
    """
    Test to verify that an assistant should use GLOBAL integration if USER integration is not valid,
    and both GLOBAL and USER integrations exist.
    GLOBAL integration has valid credentials, USER has invalid.
    """
    # Create datasource
    datasource_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
        is_global=True,
    )
    git_datasource = isolated_user.datasource_utils.create_gitlab_datasource(
        setting_id=datasource_integration.id,
        embeddings_model=default_embedding_llm.base_name,
        project_name=isolated_user.project_a,
    )
    isolated_datasources.append(git_datasource)

    # Delete the datasource's integration, so the tool has to resolve one by default.
    isolated_user.integration_utils.delete_integration(datasource_integration)

    # Create global valid integration, in the user's other project.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
        project_name=isolated_user.project_b,
        is_global=True,
    )

    # Create user invalid integration, in the user's other project.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.invalid_git_credentials(),
        project_name=isolated_user.project_b,
    )

    git_assistant = isolated_tool_assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        context=code_context(git_datasource),
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        git_assistant, git_tool_prompt, minimal_response=False
    )

    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)
    similarity_check.check_similarity(response, git_tool_answer)


@pytest.mark.gitlab
@pytest.mark.requires_capability("retrieval")
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_with_project_valid_and_user_invalid_integration(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_tool_assistant,
    default_embedding_llm,
    code_context,
    similarity_check,
):
    """
    Test to verify that an assistant should use PROJECT integration if USER integration is not valid,
    and both PROJECT and USER integrations exist.
    PROJECT integration has valid credentials, USER has invalid.
    """
    # Create datasource
    datasource_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
        is_global=True,
    )
    git_datasource = isolated_user.datasource_utils.create_gitlab_datasource(
        setting_id=datasource_integration.id,
        embeddings_model=default_embedding_llm.base_name,
        project_name=isolated_user.project_a,
    )
    isolated_datasources.append(git_datasource)

    # Delete the datasource's integration, so the tool has to resolve one by default.
    isolated_user.integration_utils.delete_integration(datasource_integration)

    # Create project valid integration
    isolated_integration(
        IntegrationType.PROJECT,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
    )

    # Create user invalid integration, in the user's other project.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.invalid_git_credentials(),
        project_name=isolated_user.project_b,
    )

    git_assistant = isolated_tool_assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        context=code_context(git_datasource),
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        git_assistant, git_tool_prompt, minimal_response=False
    )

    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)
    similarity_check.check_similarity(response, git_tool_answer)


@pytest.mark.gitlab
@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.parametrize(
    "data_source_order",
    [("gitlab", "github"), ("github", "gitlab")],
    ids=["gitlab_first", "github_first"],
)
@pytest.mark.api
def test_assistant_pinned_to_github_reads_gitlab_and_github_data_sources_with_their_own_integrations(
    isolated_user,
    isolated_datasources,
    isolated_tool_assistant,
    user_git_integrations,
    default_embedding_llm,
    code_context,
    gitlab_repo_link,
    github_repo_link,
    data_source_order,
):
    # @case git-tools-integration-context-leakage_TC_002
    # GitHub is pinned on the toolkit, so its integration must serve the GitHub repository
    # only. Without a pin each repository is matched by its url, and nothing could leak.
    gitlab_integration, github_integration = user_git_integrations

    # Provider-bearing names make the two list_branches_in_repo_<name> tools tell which
    # repository each serves; nothing else in a tool ties it to its repository link. The
    # platform replaces the name with a hash when the tool name exceeds 64 characters.
    gitlab_datasource = isolated_user.datasource_utils.create_gitlab_datasource(
        name=f"{get_random_name()}-gitlab",
        setting_id=gitlab_integration.id,
        embeddings_model=default_embedding_llm.base_name,
        project_name=isolated_user.project_a,
    )
    isolated_datasources.append(gitlab_datasource)
    github_datasource = isolated_user.datasource_utils.create_github_datasource(
        name=f"{get_random_name()}-github",
        setting_id=github_integration.id,
        embeddings_model=default_embedding_llm.base_name,
        project_name=isolated_user.project_a,
    )
    isolated_datasources.append(github_datasource)

    contexts = {
        "gitlab": code_context(gitlab_datasource),
        "github": code_context(github_datasource),
    }
    git_assistant = isolated_tool_assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        context=[contexts[provider] for provider in data_source_order],
        settings=github_integration,
    )

    gitlab_response, gitlab_triggered_tools = (
        isolated_user.assistant_utils.ask_assistant(
            git_assistant,
            _list_branches_prompt(gitlab_repo_link, gitlab_datasource.name),
            minimal_response=False,
        )
    )
    github_response, github_triggered_tools = (
        isolated_user.assistant_utils.ask_assistant(
            git_assistant,
            _list_branches_prompt(github_repo_link, github_datasource.name),
            minimal_response=False,
        )
    )

    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, gitlab_triggered_tools)
    assert_that(
        gitlab_response,
        all_of(*[contains_string(branch) for branch in GITLAB_SEED_BRANCHES]),
        "The reply for the GitLab repository does not list its branches",
    )
    assert_that(
        gitlab_response,
        not_(contains_string("Bad credentials")),
        "The GitLab repository was read with another provider's integration",
    )
    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, github_triggered_tools)
    assert_that(
        github_response,
        all_of(*[contains_string(branch) for branch in GITHUB_SEED_BRANCHES]),
        "The reply for the GitHub repository does not list its branches",
    )
    assert_that(
        github_response,
        not_(any_of(*[contains_string(branch) for branch in SEED_BRANCH_NAMES])),
        "The reply for the GitHub repository lists the branches of the GitLab repository",
    )
    assert_that(
        github_response,
        not_(contains_string("Bad credentials")),
        "The GitHub repository was read with another provider's integration",
    )


@pytest.mark.gitlab
@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_pinned_to_github_integration_reads_gitlab_data_source_with_gitlab_integration(
    isolated_user,
    isolated_datasources,
    isolated_tool_assistant,
    user_git_integrations,
    default_embedding_llm,
    code_context,
    gitlab_repo_link,
):
    # @case git-tools-integration-context-leakage_TC_005
    gitlab_integration, github_integration = user_git_integrations

    gitlab_datasource = isolated_user.datasource_utils.create_gitlab_datasource(
        setting_id=gitlab_integration.id,
        embeddings_model=default_embedding_llm.base_name,
        project_name=isolated_user.project_a,
    )
    isolated_datasources.append(gitlab_datasource)

    git_assistant = isolated_tool_assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        context=code_context(gitlab_datasource),
        settings=github_integration,
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        git_assistant,
        _list_branches_prompt(gitlab_repo_link),
        minimal_response=False,
    )

    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)
    assert_that(
        response,
        all_of(*[contains_string(branch) for branch in GITLAB_SEED_BRANCHES]),
        "The reply does not list the branches of the GitLab repository",
    )
    assert_that(
        response,
        not_(contains_string("Bad credentials")),
        "The GitHub pin was used for the GitLab repository",
    )
