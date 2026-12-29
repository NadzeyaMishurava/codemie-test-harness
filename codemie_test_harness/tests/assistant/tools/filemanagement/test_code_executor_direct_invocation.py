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

"""API test for POST /v1/tools/{tool_name}/invoke on the Code Executor tool.

The platform blocks direct HTTP invocation of ``code_executor``: the tool runs only
through an assistant or a workflow.
"""

import pytest
from hamcrest import assert_that, equal_to
from requests import HTTPError

from codemie_sdk.models.tool import ToolInvokeRequest
from codemie_test_harness.tests.enums.tools import FileManagementTool
from codemie_test_harness.tests.utils.base_utils import assert_error_details
from codemie_test_harness.tests.utils.marketplace_management_utils import (
    personal_project_of,
)

DIRECT_INVOCATION_DISABLED = (
    f"Direct invocation of '{FileManagementTool.CODE_EXECUTOR.value}' "
    "via this endpoint is disabled."
)


# @case deprecate-remove-sandbox-shared-mode_TC_001
@pytest.mark.assistant
@pytest.mark.code_executor
@pytest.mark.api
def test_direct_invocation_of_code_executor_is_refused_with_403(platform_user):
    """A signed-in user without a platform role cannot call code_executor over HTTP."""
    request = ToolInvokeRequest(
        project=personal_project_of(platform_user.client.users.about_me())
        or platform_user.email,
        tool_args={"code": 'print("hi")'},
    )

    with pytest.raises(HTTPError) as exc_info:
        platform_user.client.tools.invoke(
            FileManagementTool.CODE_EXECUTOR.value, request
        )

    assert_that(
        exc_info.value.response.status_code,
        equal_to(403),
        "Direct invocation of code_executor is not refused with 403.",
    )
    assert_error_details(
        exc_info.value.response, 403, DIRECT_INVOCATION_DISABLED, field="message"
    )
