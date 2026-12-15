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

"""Tests for integration validation with multiple integrations."""

import pytest
from codemie_sdk.models.assistant import (
    AssistantUpdateRequest,
    ToolDetails,
    ToolKitDetails,
)
from codemie_sdk.models.integration import IntegrationType, CredentialTypes
from hamcrest import assert_that, equal_to, has_item, is_not, none, not_none

from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.enums.tools import Toolkit, GitTool
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager


@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.api
def test_assistant_creation_with_valid_integration_among_multiple_git_integrations(
    isolated_user, isolated_integration, isolated_assistant
):
    """
    Test that assistant can be created with a valid Git integration
    when user has both valid and invalid Git integrations.

    This test verifies the fix where integration validation
    failed during Assistant creation when user had multiple Git integrations
    (some valid, some invalid). The fix ensures validation only checks the
    selected integration, not all user integrations.

    Runs as isolated_user, whose project_a holds exactly these two Git integrations.

    Steps:
    1. Create a valid Git integration
    2. Create an invalid Git integration (empty token)
    3. Create an Assistant with Git tool and valid integration attached
    4. Verify assistant is created without errors
    """
    # Step 1: Create a valid Git integration
    valid_git_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
    )

    # Step 2: Create an invalid Git integration (wrong token)
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.invalid_gitlab_credentials(),
    )

    # Step 3: Create an Assistant with Git tool and valid integration attached
    assistant_name = get_random_name()
    isolated_assistant(
        assistant_name=assistant_name,
        toolkits=[
            ToolKitDetails(
                toolkit=Toolkit.GIT,
                tools=[
                    ToolDetails(
                        name=GitTool.LIST_BRANCHES_IN_REPO,
                        settings=valid_git_integration,
                    ),
                ],
            )
        ],
    )

    # Step 4: Verify assistant is created without errors
    git_assistant = isolated_user.assistant_utils.get_assistant_by_name(assistant_name)
    assert_that(git_assistant, not_none())


@pytest.fixture
def saved_assistant_ids(assistant_utils):
    """Ids of assistants a save request created; deleted after the test, also when it fails."""
    ids = []
    yield ids
    for assistant_id in ids:
        try:
            assistant_utils.delete_assistant_by_id(assistant_id)
        except Exception:
            pass


def _credential_types_missing_in(validation_response):
    """Credential types the save response lists as missing an integration."""
    validation = validation_response.validation
    if validation is None:
        return []
    return [entry.credential_type for entry in validation.missing_by_credential_type]


def _git_toolkit(integration=None):
    """Git toolkit with one tool; `integration` is selected on the tool when given."""
    return ToolKitDetails(
        toolkit=Toolkit.GIT,
        tools=[ToolDetails(name=GitTool.LIST_BRANCHES_IN_REPO, settings=integration)],
    )


@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.api
def test_assistant_create_flags_git_toolkit_without_integration_or_code_context(
    assistant_utils, default_llm
):
    # @case git-tools-without-data-source_TC_007
    response, _ = assistant_utils.send_create_assistant_request(
        llm_model_type=default_llm.base_name,
        toolkits=[_git_toolkit()],
        context=[],
    )

    assert_that(
        response.validation.has_missing_integrations,
        equal_to(True),
        "The save did not report a missing integration for the Git toolkit",
    )
    assert_that(
        _credential_types_missing_in(response),
        has_item("Git"),
        "No missing_by_credential_type entry for credential type Git",
    )
    assert_that(
        response.assistant_id, none(), "The assistant was saved despite the flag"
    )


@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.api
def test_assistant_update_flags_git_toolkit_without_integration_or_code_context(
    assistant, assistant_utils, default_llm, gitlab_integration
):
    # @case git-tools-without-data-source_TC_007
    created = assistant(
        Toolkit.GIT, GitTool.LIST_BRANCHES_IN_REPO, settings=gitlab_integration
    )
    stored = assistant_utils.get_assistant_by_id(created.id)
    update_request = AssistantUpdateRequest(
        name=stored.name,
        description="Description that must not be saved",
        system_prompt=stored.system_prompt,
        project=PROJECT,
        llm_model_type=default_llm.base_name,
        toolkits=[_git_toolkit()],
        context=[],
    )

    response = assistant_utils.update_assistant(created.id, update_request)

    assert_that(
        response.validation.has_missing_integrations,
        equal_to(True),
        "The update did not report a missing integration for the Git toolkit",
    )
    assert_that(
        _credential_types_missing_in(response),
        has_item("Git"),
        "No missing_by_credential_type entry for credential type Git",
    )
    assert_that(
        assistant_utils.get_assistant_by_id(created.id).description,
        equal_to(stored.description),
        "The update was saved despite the flag",
    )


@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.api
def test_assistant_create_accepts_git_toolkit_with_one_git_integration(
    assistant_utils, default_llm, gitlab_integration, saved_assistant_ids
):
    # @case git-tools-without-data-source_TC_007
    response, _ = assistant_utils.send_create_assistant_request(
        llm_model_type=default_llm.base_name,
        toolkits=[_git_toolkit(gitlab_integration)],
        context=[],
    )
    saved_assistant_ids.append(response.assistant_id)

    assert_that(
        _credential_types_missing_in(response),
        is_not(has_item("Git")),
        "The Git toolkit with one Git integration was flagged as missing an integration",
    )
    assert_that(response.assistant_id, not_none(), "The assistant was not saved")


@pytest.mark.github
@pytest.mark.requires_capability("retrieval")
@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.api
def test_assistant_create_accepts_git_toolkit_with_code_context_and_no_integration(
    assistant_utils, default_llm, code_datasource, code_context, saved_assistant_ids
):
    # @case git-tools-without-data-source_TC_007
    response, _ = assistant_utils.send_create_assistant_request(
        llm_model_type=default_llm.base_name,
        toolkits=[_git_toolkit()],
        context=[code_context(code_datasource)],
    )
    saved_assistant_ids.append(response.assistant_id)

    assert_that(
        _credential_types_missing_in(response),
        is_not(has_item("Git")),
        "The Git toolkit with a Code context was flagged as missing a Git integration",
    )
    assert_that(response.assistant_id, not_none(), "The assistant was not saved")


@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.api
def test_assistant_create_flags_several_different_git_integrations_on_git_toolkit(
    isolated_user, isolated_integration, default_llm
):
    """An isolated user's project_a holds two distinct Git integrations, one per tool."""
    # @case git-tools-without-data-source_TC_008
    first_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
    )
    second_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.invalid_gitlab_credentials(),
    )

    response, _ = isolated_user.assistant_utils.send_create_assistant_request(
        llm_model_type=default_llm.base_name,
        project_name=isolated_user.project_a,
        toolkits=[
            ToolKitDetails(
                toolkit=Toolkit.GIT,
                tools=[
                    ToolDetails(
                        name=GitTool.LIST_BRANCHES_IN_REPO, settings=first_integration
                    ),
                    ToolDetails(
                        name=GitTool.CREATE_BRANCH, settings=second_integration
                    ),
                ],
            )
        ],
        context=[],
    )

    assert_that(
        response.validation.has_missing_integrations,
        equal_to(True),
        "The save did not flag the Git toolkit with two different Git integrations",
    )
    assert_that(
        _credential_types_missing_in(response),
        has_item("Git"),
        "No missing_by_credential_type entry for credential type Git",
    )
