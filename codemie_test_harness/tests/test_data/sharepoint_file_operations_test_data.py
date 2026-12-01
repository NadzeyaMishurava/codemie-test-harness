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

"""Test data for the SharePoint tool's file operations (analyze_file, download_to_workspace).

The expected messages are the tool's own errors (codemie-tools ``sharepoint/tools.py``), which
the tool returns in the chat thoughts. Both are raised before any Microsoft Graph call, so an
integration with dummy app-registration values reaches them.
"""

import json
import uuid
from dataclasses import dataclass
from typing import Optional

from codemie_sdk.models.integration import CredentialValues, IntegrationType

from codemie_test_harness.tests.utils.base_utils import get_random_name

# sharepoint/tools.py, _execute_file_operation: the integration is not the requesting
# user's own delegated ("Sign in with Microsoft") integration.
PERSONAL_INTEGRATION_REQUIRED_MESSAGE = (
    "SharePoint file analysis and workspace downloads require your own personal SharePoint integration "
    "using Sign in with Microsoft. Project/shared integrations and app registrations support only "
    "ordinary Graph requests."
)
# sharepoint/tools.py, execute: a file operation with a non-GET method or query/upload arguments.
GET_WITHOUT_ARGUMENTS_MESSAGE = (
    "SharePoint file operations require GET without query or upload arguments."
)

ANALYZE_FILE = "analyze_file"
# A Graph drive-item path, the only path form file operations accept. Never sent to Graph:
# both checks under test raise before any request.
DRIVE_ITEM_PATH = "/drives/{drive_id}/items/{item_id}"
QUERY_PARAMS = {"select": "id,name"}


def app_registration_credentials() -> list[CredentialValues]:
    """SharePoint credentials of an Azure app registration with dummy, never-validated values."""
    return [
        CredentialValues(key="url", value="https://example.sharepoint.com"),
        CredentialValues(key="auth_type", value="app"),
        CredentialValues(key="tenant_id", value=str(uuid.uuid4())),
        CredentialValues(key="client_id", value=str(uuid.uuid4())),
        CredentialValues(key="client_secret", value=get_random_name()),
    ]


def drive_item_path() -> str:
    return DRIVE_ITEM_PATH.format(
        drive_id=f"b!{uuid.uuid4().hex}", item_id=uuid.uuid4().hex.upper()
    )


def file_operation_prompt(
    relative_url: str, operation: str, params: Optional[dict]
) -> str:
    """Ask for exactly one SharePoint tool call with these arguments, no retry, output verbatim."""
    params_text = (
        f"params {json.dumps(params)}" if params else "no params at all (omit params)"
    )
    return (
        'Call the SharePoint tool exactly once with method "GET", relative_url '
        f'"{relative_url}", operation "{operation}" and {params_text}. Do not set '
        "raw_content or file_name. Do not call any other tool, do not call the tool a "
        "second time even if it fails, and reply with the tool output verbatim."
    )


@dataclass
class RefusedFileOperation:
    """One refused file-operation call: the integration scope, the arguments, the expected error."""

    setting_type: IntegrationType
    params: Optional[dict]
    expected_message: str


REFUSED_FILE_OPERATIONS = [
    RefusedFileOperation(
        IntegrationType.PROJECT, None, PERSONAL_INTEGRATION_REQUIRED_MESSAGE
    ),
    RefusedFileOperation(
        IntegrationType.USER, None, PERSONAL_INTEGRATION_REQUIRED_MESSAGE
    ),
    RefusedFileOperation(
        IntegrationType.PROJECT, QUERY_PARAMS, GET_WITHOUT_ARGUMENTS_MESSAGE
    ),
]
REFUSED_FILE_OPERATION_IDS = [
    "project_app_integration",
    "user_app_integration",
    "get_with_query_params",
]
