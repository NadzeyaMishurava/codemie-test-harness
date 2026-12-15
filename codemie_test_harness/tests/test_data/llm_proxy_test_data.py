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

import re
from dataclasses import dataclass
from typing import Optional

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
    project_header_fixture: fixture that yields the project to send in X-CodeMie-Project;
        None sends no header. The backend drops a project the caller is not a member of
        (and uses the caller's default project instead), so it must name a member project.
    expected_message: ``error.message`` of the 403 response.
    """

    integration_fixture: str
    project_header_fixture: Optional[str]
    expected_message: str


REJECTED_INTEGRATION_ROWS = [
    pytest.param(
        RejectedIntegrationRow(
            integration_fixture="foreign_lite_llm_integration",
            project_header_fixture=None,
            expected_message=INTEGRATION_ACCESS_DENIED_MESSAGE,
        ),
        id="another_users_personal_integration",
    ),
    pytest.param(
        RejectedIntegrationRow(
            integration_fixture="lite_llm_integration",
            project_header_fixture=None,
            expected_message=INTEGRATION_ACCESS_DENIED_MESSAGE,
        ),
        id="project_scope_integration",
    ),
    pytest.param(
        RejectedIntegrationRow(
            integration_fixture="missing_lite_llm_integration",
            project_header_fixture=None,
            expected_message=INTEGRATION_ACCESS_DENIED_MESSAGE,
        ),
        id="nonexistent_integration",
    ),
    pytest.param(
        RejectedIntegrationRow(
            # Integration in a fresh project; the header names the caller's personal project,
            # which the caller is a member of, so the backend keeps it and checks it.
            integration_fixture="fresh_project_lite_llm_integration",
            project_header_fixture="caller_member_project",
            expected_message=INTEGRATION_OTHER_PROJECT_MESSAGE,
        ),
        id="own_integration_of_another_project",
    ),
]

# Request header that carries the CodeMie CLI version; the proxy rejects a version below
# the backend's CODEMIE_MIN_CLI_VERSION (or one it cannot parse) with HTTP 426.
CLI_VERSION_HEADER = "X-CodeMie-CLI"
UNSUPPORTED_CLI_VERSION_STATUS = 426
# Recovery hint that closes every 426 unsupported-CLI-version message.
CLI_SELF_UPDATE_HINT = "Run: codemie self-update"
# Install command the 426 message recommended before the self-update hint replaced it.
LEGACY_CLI_INSTALL_HINT = "npm install"
# The minimum version is deployment config, so it is matched by pattern, not as a literal.
MIN_CLI_VERSION_SENTENCE_PATTERN = r"Please upgrade to CodeMie CLI \S+ or higher\."


@dataclass(frozen=True)
class UnsupportedCliVersionRow:
    """One X-CodeMie-CLI value the proxy must reject with HTTP 426.

    header: value sent in X-CodeMie-CLI.
    installed_in_detail: version the 426 detail quotes as installed. The proxy quotes the
        parsed version for a valid one and the raw header for one it cannot parse.
    """

    header: str
    installed_in_detail: str


def unsupported_cli_version_detail_pattern(installed: str) -> str:
    """Full 426 detail: installed version, minimum-version sentence, self-update hint."""
    return (
        rf"^Unsupported CodeMie CLI version '{re.escape(installed)}'\. "
        rf"{MIN_CLI_VERSION_SENTENCE_PATTERN} "
        rf"{re.escape(CLI_SELF_UPDATE_HINT)}$"
    )


UNSUPPORTED_CLI_VERSION_ROWS = [
    pytest.param(
        UnsupportedCliVersionRow(
            header="codemie-cli/0.0.1", installed_in_detail="0.0.1"
        ),
        id="prefixed_version_below_minimum",
    ),
    pytest.param(
        UnsupportedCliVersionRow(header="0.0.1", installed_in_detail="0.0.1"),
        id="plain_version_below_minimum",
    ),
    pytest.param(
        UnsupportedCliVersionRow(
            header="codemie-cli/not-a-version",
            installed_in_detail="codemie-cli/not-a-version",
        ),
        id="unparseable_version",
    ),
]
