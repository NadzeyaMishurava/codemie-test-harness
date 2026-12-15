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
from codemie_sdk.models.assistant import ToolDetails, ToolKitDetails
from codemie_sdk.models.integration import IntegrationType, CredentialTypes
from hamcrest import assert_that, not_none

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
