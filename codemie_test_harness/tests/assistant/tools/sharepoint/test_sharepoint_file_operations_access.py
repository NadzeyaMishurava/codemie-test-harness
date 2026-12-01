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

"""The SharePoint tool refuses file operations it cannot run for the caller.

File analysis and workspace downloads need the requesting user's own "Sign in with Microsoft"
integration, and a GET without query or upload arguments. Both checks raise before any Microsoft
Graph call, so an app-registration integration with dummy values reaches them. The tool error is
read from the conversation thoughts.
"""

import logging

import pytest
from codemie_sdk.models.integration import CredentialTypes, IntegrationType
from hamcrest import assert_that, contains_string

from codemie_test_harness.tests.enums.tools import SharePointTool, Toolkit
from codemie_test_harness.tests.test_data.sharepoint_file_operations_test_data import (
    ANALYZE_FILE,
    REFUSED_FILE_OPERATION_IDS,
    REFUSED_FILE_OPERATIONS,
    RefusedFileOperation,
    app_registration_credentials,
    drive_item_path,
    file_operation_prompt,
)
from codemie_test_harness.tests.utils.base_utils import assert_tool_triggered

logger = logging.getLogger(__name__)


@pytest.fixture
def sharepoint_app_integration(integration_utils):
    """Factory ``(setting_type) -> Integration``: a SharePoint app-registration integration.

    Every integration is deleted at teardown."""
    created = []

    def _create(setting_type: IntegrationType):
        integration = integration_utils.create_integration(
            CredentialTypes.SHAREPOINT,
            app_registration_credentials(),
            setting_type=setting_type,
        )
        created.append(integration)
        return integration

    yield _create
    for integration in created:
        try:
            integration_utils.delete_integration(integration)
        except Exception as e:
            logger.warning(f"Failed to delete integration '{integration.alias}': {e}")


@pytest.fixture
def conversation(conversation_utils):
    """Factory ``(assistant_id) -> conversation id``; every conversation is deleted at teardown."""
    created = []

    def _create(assistant_id: str) -> str:
        conversation_id = conversation_utils.create_conversation(
            initial_assistant_id=assistant_id, folder=""
        ).get("id")
        created.append(conversation_id)
        return conversation_id

    yield _create
    for conversation_id in created:
        try:
            conversation_utils.delete_conversation(conversation_id)
        except Exception as e:
            logger.warning(f"Failed to delete conversation '{conversation_id}': {e}")


def sharepoint_tool_output(conversation_utils, conversation_id: str) -> str:
    """Every message the SharePoint tool left in the saved conversation thoughts, joined."""
    history = conversation_utils.get_conversation_by_id(conversation_id).history
    return "\n".join(
        thought.message or ""
        for item in history
        for thought in item.thoughts or []
        if "sharepoint" in (thought.author_name or "").lower()
    )


@pytest.mark.assistant
@pytest.mark.sharepoint
@pytest.mark.api
@pytest.mark.parametrize(
    "refused", REFUSED_FILE_OPERATIONS, ids=REFUSED_FILE_OPERATION_IDS
)
def test_sharepoint_file_operation_refused_for_app_integration_or_query_arguments(
    assistant,
    assistant_utils,
    conversation_utils,
    sharepoint_app_integration,
    conversation,
    refused: RefusedFileOperation,
):
    # @case sharepoint-tool-analyze-download-files_TC_007
    integration = sharepoint_app_integration(refused.setting_type)
    sharepoint_assistant = assistant(
        Toolkit.SHAREPOINT, SharePointTool.SHAREPOINT, settings=integration
    )
    conversation_id = conversation(sharepoint_assistant.id)

    _, triggered_tools = assistant_utils.ask_assistant(
        sharepoint_assistant,
        file_operation_prompt(drive_item_path(), ANALYZE_FILE, refused.params),
        minimal_response=False,
        conversation_id=conversation_id,
        extract_failed_tools=True,
    )

    assert_tool_triggered(SharePointTool.SHAREPOINT, triggered_tools)
    assert_that(
        sharepoint_tool_output(conversation_utils, conversation_id),
        contains_string(refused.expected_message),
        "the SharePoint tool refused the file operation with the expected error",
    )
