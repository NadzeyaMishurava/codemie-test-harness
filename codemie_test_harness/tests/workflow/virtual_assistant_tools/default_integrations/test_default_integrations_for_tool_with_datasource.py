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

from codemie_sdk.models.integration import (
    CredentialTypes,
    IntegrationType,
)
from codemie_test_harness.tests.integrations import integrations
from codemie_test_harness.tests.enums.tools import GitTool
from codemie_test_harness.tests.test_data.git_tools_test_data import (
    list_branches_set_active_branch_test_data,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.base_utils import (
    get_random_name,
    assert_tool_triggered,
)

git_tool_prompt = list_branches_set_active_branch_test_data[0].values[2]
git_tool_answer = list_branches_set_active_branch_test_data[0].values[3]

# Each test sets up its own precedence on the module's isolated_user; one worker, one user.
pytestmark = pytest.mark.xdist_group(
    "default_integrations_virtual_assistant_datasource"
)


@pytest.mark.gitlab
@pytest.mark.workflow
@pytest.mark.virtual_workflow
@pytest.mark.datasource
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
def test_assistant_in_workflow_should_use_user_integration_by_default(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_workflow_with_virtual_assistant,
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

    assistant_and_state_name = get_random_name()
    test_workflow = isolated_workflow_with_virtual_assistant(
        assistant_and_state_name,
        GitTool.LIST_BRANCHES_IN_REPO,
        datasource_ids=[git_datasource.id],
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, assistant_and_state_name, user_input=git_tool_prompt
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)

    similarity_check.check_similarity(response, git_tool_answer)


@pytest.mark.gitlab
@pytest.mark.workflow
@pytest.mark.virtual_workflow
@pytest.mark.datasource
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_in_workflow_with_global_and_project_integration(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_workflow_with_virtual_assistant,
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

    assistant_and_state_name = get_random_name()
    test_workflow = isolated_workflow_with_virtual_assistant(
        assistant_and_state_name,
        GitTool.LIST_BRANCHES_IN_REPO,
        datasource_ids=[git_datasource.id],
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, assistant_and_state_name, user_input=git_tool_prompt
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)

    similarity_check.check_similarity(response, git_tool_answer)


@pytest.mark.gitlab
@pytest.mark.workflow
@pytest.mark.virtual_workflow
@pytest.mark.datasource
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_in_workflow_with_project_integration_only(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_workflow_with_virtual_assistant,
    default_embedding_llm,
    code_context,
    similarity_check,
):
    """
    Test to verify that an assistant should use PROJECT integration if it is the only one available.
    """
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

    assistant_and_state_name = get_random_name()
    test_workflow = isolated_workflow_with_virtual_assistant(
        assistant_and_state_name,
        GitTool.LIST_BRANCHES_IN_REPO,
        datasource_ids=[git_datasource.id],
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, assistant_and_state_name, user_input=git_tool_prompt
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)

    similarity_check.check_similarity(response, git_tool_answer)


@pytest.mark.gitlab
@pytest.mark.workflow
@pytest.mark.virtual_workflow
@pytest.mark.datasource
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_in_workflow_with_global_valid_and_user_invalid_integration(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_workflow_with_virtual_assistant,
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

    assistant_and_state_name = get_random_name()
    test_workflow = isolated_workflow_with_virtual_assistant(
        assistant_and_state_name,
        GitTool.LIST_BRANCHES_IN_REPO,
        datasource_ids=[git_datasource.id],
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, assistant_and_state_name, user_input=git_tool_prompt
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)

    similarity_check.check_similarity(response, git_tool_answer)


@pytest.mark.gitlab
@pytest.mark.workflow
@pytest.mark.virtual_workflow
@pytest.mark.datasource
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_in_workflow_with_project_valid_and_user_invalid_integration(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_workflow_with_virtual_assistant,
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

    assistant_and_state_name = get_random_name()
    test_workflow = isolated_workflow_with_virtual_assistant(
        assistant_and_state_name,
        GitTool.LIST_BRANCHES_IN_REPO,
        datasource_ids=[git_datasource.id],
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, assistant_and_state_name, user_input=git_tool_prompt
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)

    similarity_check.check_similarity(response, git_tool_answer)
