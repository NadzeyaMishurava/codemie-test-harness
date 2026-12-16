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

from dataclasses import dataclass

from codemie_test_harness.tests.utils.base_utils import get_random_name

# Warning badge the Tools configuration header showed for a Git toolkit without a data
# source before it was replaced by the 'Select a Git integration' hint
OLD_GIT_DATASOURCE_REQUIRED_TEXT = "Git datasource required"


@dataclass
class IntegrationVerificationAssistantData:
    """Test data for integration verification test."""

    name: str
    description: str
    system_instructions: str
    toolkit_category: str
    tool_name: str


def get_integration_verification_assistant_data() -> (
    IntegrationVerificationAssistantData
):
    """Get test data for missing integrations validation dialog test.

    Returns:
        IntegrationVerificationAssistantData with test assistant configuration
    """
    return IntegrationVerificationAssistantData(
        name=f"Test Integration Validation {get_random_name()}",
        description="Assistant for testing integration validation dialog",
        system_instructions="You are a test assistant for integration validation",
        toolkit_category="Quality Assurance",
        tool_name="Xray Get Tests",
    )


def get_git_toolkit_assistant_data() -> IntegrationVerificationAssistantData:
    """Get test data for the Git toolkit cases: no integration, no Code data source.

    Returns:
        IntegrationVerificationAssistantData with the Git toolkit and one of its tools
    """
    return IntegrationVerificationAssistantData(
        name=f"Test Git Toolkit {get_random_name()}",
        description="Assistant for testing the Git toolkit integration hint",
        system_instructions="You are a test assistant for the Git toolkit",
        toolkit_category="Git",
        tool_name="Create Branch",
    )
