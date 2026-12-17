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

from codemie_test_harness.tests.enums.tools import GitTool

# Names of the Git pull-request tools an inline workflow assistant uses in the save-time integration check.
GIT_PR_TOOL_NAMES = (
    GitTool.GET_PR_CHANGES.value,
    GitTool.CREATE_PR_CHANGE_COMMENT.value,
)

# A save that fails the integration check is a 400 with this message; the details start with the
# title below and list the tools that have no integration.
WORKFLOW_CONFIGURATION_ERROR = "Workflow Configuration error"
MISSING_INTEGRATIONS_TITLE = (
    "Tools (referenced in assistant definitions) require missing integrations"
)
