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

"""Test data for the LLM proxy endpoint tests (/v1/messages and friends)."""

from dataclasses import dataclass

import pytest

# Proxy answers when the integration in X-CodeMie-Integration is missing, is not a
# user-level LiteLLM integration, or belongs to another user (admins included).
INTEGRATION_ACCESS_DENIED_MESSAGE = "Access to the integration is denied"
# Proxy answers when the caller's own integration is bound to a project other than the
# one the request names in X-CodeMie-Project.
INTEGRATION_OTHER_PROJECT_MESSAGE = "The integration belongs to another project"

PROJECT_HEADER = "X-CodeMie-Project"


@dataclass(frozen=True)
class RejectedIntegrationRow:
    """One integration the proxy must refuse.

    integration_fixture: fixture that yields the integration (anything with an ``id``).
    send_project_header: send X-CodeMie-Project with the default test project.
    expected_message: ``error.message`` of the 403 response.
    """

    integration_fixture: str
    send_project_header: bool
    expected_message: str


REJECTED_INTEGRATION_ROWS = [
    pytest.param(
        RejectedIntegrationRow(
            integration_fixture="foreign_lite_llm_integration",
            send_project_header=False,
            expected_message=INTEGRATION_ACCESS_DENIED_MESSAGE,
        ),
        id="another_users_personal_integration",
    ),
    pytest.param(
        RejectedIntegrationRow(
            integration_fixture="lite_llm_integration",
            send_project_header=False,
            expected_message=INTEGRATION_ACCESS_DENIED_MESSAGE,
        ),
        id="project_scope_integration",
    ),
    pytest.param(
        RejectedIntegrationRow(
            integration_fixture="missing_lite_llm_integration",
            send_project_header=False,
            expected_message=INTEGRATION_ACCESS_DENIED_MESSAGE,
        ),
        id="nonexistent_integration",
    ),
    pytest.param(
        RejectedIntegrationRow(
            integration_fixture="own_lite_llm_integration",
            send_project_header=True,
            expected_message=INTEGRATION_OTHER_PROJECT_MESSAGE,
        ),
        id="own_integration_of_another_project",
    ),
]
