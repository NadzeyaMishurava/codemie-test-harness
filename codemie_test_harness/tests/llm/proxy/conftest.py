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

"""Fixtures for the LLM proxy endpoint tests: LiteLLM integrations named in X-CodeMie-Integration."""

import logging
import uuid
from types import SimpleNamespace

import pytest
from codemie_sdk.models.integration import CredentialTypes

from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.integration_utils import IntegrationUtils
from codemie_test_harness.tests.utils.marketplace_management_utils import (
    personal_project_of,
)

logger = logging.getLogger(__name__)


def _delete_integration_quietly(integration_utils, integration):
    try:
        integration_utils.delete_integration(integration)
    except Exception as e:  # noqa: BLE001 - never mask the test's own result
        logger.warning(f"Failed to delete integration {integration.id}: {e}")


@pytest.fixture(scope="module")
def own_lite_llm_project(client, project_utils):
    """A project of the default client other than the shared test project, to hold its personal
    LiteLLM integration.

    Keeping the integration out of the shared test project leaves the default credential
    resolution of every other test in that project untouched. The client's personal project is
    used when it has one, so production checks create no project; a fresh project is created
    (and cascade-deleted) only when there is no personal project or it is the shared one.
    """
    personal = personal_project_of(client.users.about_me())
    if personal and personal != PROJECT:
        yield personal
        return
    name = get_random_name()
    project_utils.create_project(name)
    yield name
    project_utils.delete_project_cascade_quietly(name)


@pytest.fixture(scope="module")
def own_lite_llm_integration(integration_utils, own_lite_llm_project):
    """The default client's own personal (USER-scope) LiteLLM integration, bound to a fresh project."""
    integration = integration_utils.create_user_integration(
        CredentialTypes.LITE_LLM,
        CredentialsManager.lite_llm_credentials(),
        project_name=own_lite_llm_project,
    )
    yield integration
    _delete_integration_quietly(integration_utils, integration)


@pytest.fixture
def fresh_project_lite_llm_project(project_utils):
    """A fresh project created for one test and cascade-deleted after it.

    It is never the caller's default project, so a request naming another project in
    X-CodeMie-Project cannot fall back to this one.
    """
    name = get_random_name()
    project_utils.create_project(name)
    yield name
    project_utils.delete_project_cascade_quietly(name)


@pytest.fixture
def fresh_project_lite_llm_integration(
    integration_utils, fresh_project_lite_llm_project
):
    """The default client's own personal (USER-scope) LiteLLM integration, bound to a fresh
    project that is not the client's default project."""
    integration = integration_utils.create_user_integration(
        CredentialTypes.LITE_LLM,
        CredentialsManager.lite_llm_credentials(),
        project_name=fresh_project_lite_llm_project,
    )
    yield integration
    _delete_integration_quietly(integration_utils, integration)


@pytest.fixture
def caller_member_project(client, fresh_project_lite_llm_project):
    """A project the default client is a member of, other than the fresh integration project.

    The backend drops an X-CodeMie-Project the caller is not a member of and falls back to
    the caller's default project, so a header meant to be checked must name a member project.
    The client's personal project is used (it is also its default project when one exists).
    """
    personal = personal_project_of(client.users.about_me())
    if not personal or personal == fresh_project_lite_llm_project:
        pytest.fail(
            "The default client has no personal or default project to name in "
            "X-CodeMie-Project; the project-mismatch check cannot be reached."
        )
    return personal


@pytest.fixture
def foreign_lite_llm_integration(platform_user):
    """A personal (USER-scope) LiteLLM integration owned by another user (a platform_user)."""
    owner_utils = IntegrationUtils(platform_user.client)
    integration = owner_utils.create_user_integration(
        CredentialTypes.LITE_LLM,
        CredentialsManager.lite_llm_credentials(),
        project_name=platform_user.email,
    )
    yield integration
    _delete_integration_quietly(owner_utils, integration)


@pytest.fixture
def missing_lite_llm_integration():
    """An integration id that matches no stored integration."""
    return SimpleNamespace(id=str(uuid.uuid4()))
