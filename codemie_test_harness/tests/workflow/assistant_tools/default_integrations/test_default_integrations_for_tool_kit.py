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
from codemie_test_harness.tests.enums.tools import Toolkit, AzureDevOpsWikiTool
from codemie_test_harness.tests.test_data.ado_wiki_tools_test_data import (
    ado_wiki_get_test_data,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.base_utils import assert_tool_triggered


ado_wiki_prompt = ado_wiki_get_test_data[1][2]
ado_wiki_answer = ado_wiki_get_test_data[1][3]

# Each test sets up its own precedence on the module's isolated_user; one worker, one user.
pytestmark = pytest.mark.xdist_group("default_integrations_workflow_assistant_tool_kit")


@pytest.mark.ado
@pytest.mark.workflow
@pytest.mark.workflow_with_assistant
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
    isolated_tool_assistant,
    isolated_workflow_with_assistant,
    similarity_check,
    user_integration,
    is_global,
    project_integration,
    seeded,
):
    """
    Test to verify that an assistant should use USER integration by default
    if integration of all types [USER, GLOBAL, PROJECT] are available.
    """
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.AZURE_DEVOPS,
        CredentialsManager.azure_devops_credentials(),
    )

    if is_global:
        isolated_integration(
            IntegrationType.USER,
            CredentialTypes.AZURE_DEVOPS,
            CredentialsManager.invalid_ado_credentials(),
            is_global=True,
        )

    if project_integration:
        isolated_integration(
            IntegrationType.PROJECT,
            CredentialTypes.AZURE_DEVOPS,
            CredentialsManager.invalid_ado_credentials(),
        )

    ado_assistant = isolated_tool_assistant(
        Toolkit.AZURE_DEVOPS_WIKI, AzureDevOpsWikiTool.GET_WIKI
    )

    test_workflow = isolated_workflow_with_assistant(
        ado_assistant, seeded(ado_wiki_prompt), project_name=isolated_user.project_b
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, ado_assistant.name
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(AzureDevOpsWikiTool.GET_WIKI, triggered_tools)

    similarity_check.check_similarity(response, seeded(ado_wiki_answer))


@pytest.mark.ado
@pytest.mark.workflow
@pytest.mark.workflow_with_assistant
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_in_workflow_with_global_and_project_integration(
    isolated_user,
    isolated_integration,
    isolated_tool_assistant,
    isolated_workflow_with_assistant,
    similarity_check,
    seeded,
):
    """
    Test to verify that an assistant should use GLOBAL integration if USER integration is not available,
    and both GLOBAL and PROJECT integrations exist.
    GLOBAL integration has valid credentials, PROJECT has invalid.
    """
    # Create only global (valid) and project (invalid) integrations.
    # The global integration is in the user's other project, not the assistant's.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.AZURE_DEVOPS,
        CredentialsManager.azure_devops_credentials(),
        project_name=isolated_user.project_b,
        is_global=True,
    )
    isolated_integration(
        IntegrationType.PROJECT,
        CredentialTypes.AZURE_DEVOPS,
        CredentialsManager.invalid_ado_credentials(),
    )

    ado_assistant = isolated_tool_assistant(
        Toolkit.AZURE_DEVOPS_WIKI, AzureDevOpsWikiTool.GET_WIKI
    )

    test_workflow = isolated_workflow_with_assistant(
        ado_assistant, seeded(ado_wiki_prompt), project_name=isolated_user.project_b
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, ado_assistant.name
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(AzureDevOpsWikiTool.GET_WIKI, triggered_tools)

    similarity_check.check_similarity(response, seeded(ado_wiki_answer))


@pytest.mark.ado
@pytest.mark.workflow
@pytest.mark.workflow_with_assistant
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_in_workflow_with_project_integration_only(
    isolated_user,
    isolated_integration,
    isolated_tool_assistant,
    isolated_workflow_with_assistant,
    similarity_check,
    seeded,
):
    """
    Test to verify that an assistant should use PROJECT integration if it is the only one available.
    """
    # Create project integration only
    isolated_integration(
        IntegrationType.PROJECT,
        CredentialTypes.AZURE_DEVOPS,
        CredentialsManager.azure_devops_credentials(),
    )

    ado_assistant = isolated_tool_assistant(
        Toolkit.AZURE_DEVOPS_WIKI, AzureDevOpsWikiTool.GET_WIKI
    )

    test_workflow = isolated_workflow_with_assistant(
        ado_assistant, seeded(ado_wiki_prompt), project_name=isolated_user.project_b
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, ado_assistant.name
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(AzureDevOpsWikiTool.GET_WIKI, triggered_tools)

    similarity_check.check_similarity(response, seeded(ado_wiki_answer))


@pytest.mark.ado
@pytest.mark.workflow
@pytest.mark.workflow_with_assistant
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_in_workflow_with_global_valid_and_user_invalid_integration(
    isolated_user,
    isolated_integration,
    isolated_tool_assistant,
    isolated_workflow_with_assistant,
    similarity_check,
    seeded,
):
    """
    Test to verify that an assistant should use GLOBAL integration if USER integration is not valid,
    and both GLOBAL and USER integrations exist.
    GLOBAL integration has valid credentials, USER has invalid.
    """
    # Global valid integration, created in the user's other project.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.AZURE_DEVOPS,
        CredentialsManager.azure_devops_credentials(),
        project_name=isolated_user.project_b,
        is_global=True,
    )

    # User invalid integration, in the user's other project.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.AZURE_DEVOPS,
        CredentialsManager.invalid_ado_credentials(),
        project_name=isolated_user.project_b,
    )

    ado_assistant = isolated_tool_assistant(
        Toolkit.AZURE_DEVOPS_WIKI, AzureDevOpsWikiTool.GET_WIKI
    )

    test_workflow = isolated_workflow_with_assistant(
        ado_assistant, seeded(ado_wiki_prompt), project_name=isolated_user.project_b
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, ado_assistant.name
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(AzureDevOpsWikiTool.GET_WIKI, triggered_tools)

    similarity_check.check_similarity(response, seeded(ado_wiki_answer))


@pytest.mark.ado
@pytest.mark.workflow
@pytest.mark.workflow_with_assistant
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_in_workflow_with_project_valid_and_user_invalid_integration(
    isolated_user,
    isolated_integration,
    isolated_tool_assistant,
    isolated_workflow_with_assistant,
    similarity_check,
    seeded,
):
    """
    Test to verify that an assistant should use PROJECT integration if USER integration is not valid,
    and both PROJECT and USER integrations exist.
    PROJECT integration has valid credentials, USER has invalid.
    """
    # Project valid integration.
    isolated_integration(
        IntegrationType.PROJECT,
        CredentialTypes.AZURE_DEVOPS,
        CredentialsManager.azure_devops_credentials(),
    )

    # User invalid integration, in the user's other project.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.AZURE_DEVOPS,
        CredentialsManager.invalid_ado_credentials(),
        project_name=isolated_user.project_b,
    )

    ado_assistant = isolated_tool_assistant(
        Toolkit.AZURE_DEVOPS_WIKI, AzureDevOpsWikiTool.GET_WIKI
    )

    test_workflow = isolated_workflow_with_assistant(
        ado_assistant, seeded(ado_wiki_prompt), project_name=isolated_user.project_b
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, ado_assistant.name
    )

    triggered_tools = (
        isolated_user.workflow_utils.extract_triggered_tools_from_execution(
            test_workflow
        )
    )
    assert_tool_triggered(AzureDevOpsWikiTool.GET_WIKI, triggered_tools)

    similarity_check.check_similarity(response, seeded(ado_wiki_answer))
