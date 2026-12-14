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

"""Scheduler rows of each ownership and access kind, shared by the scheduler API tests.

Each fixture creates its row through the API as the client named in its docstring and
``scoped_integrations`` deletes it after the test.
"""

import pytest
from codemie_sdk.models.integration import CredentialTypes, IntegrationType

from codemie_test_harness.tests.test_data.scheduler_patch_test_data import (
    enabled_scheduler_credential_values,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.cli_classification_utils import (
    wait_until_profile,
)
from codemie_test_harness.tests.utils.integration_utils import IntegrationUtils
from codemie_test_harness.tests.utils.scheduler_utils import OwnedScheduler


def _wait_until_member(user, project_name):
    """Wait until every replica's cached profile of ``user`` lists ``project_name``.

    Settings calls check project access against that cached profile, not the database,
    so a grant that GET /v1/projects already shows can still be rejected with 403.
    """
    wait_until_profile(
        user.client,
        lambda profile: project_name in profile["applications"],
        f"membership of {project_name}",
    )


@pytest.fixture
def shared_project(platform_user, second_platform_user, project, user_utils):
    """A project both plain members belong to, without project admin rights.

    The users are requested before ``project`` so they outlive its teardown, which
    unassigns every member before deleting the project. The grants are waited for on
    every replica, so the members' own settings calls are not rejected with 403.
    """
    shared = project()
    for member in (platform_user, second_platform_user):
        user_utils.assign_user_to_project(
            member.user_id, shared.name, is_project_admin=False
        )
    for member in (platform_user, second_platform_user):
        _wait_until_member(member, shared.name)
    return shared


@pytest.fixture
def member_project(platform_user, project, user_utils):
    """A project platform_user belongs to as a plain member, effective on every replica."""
    member = project()
    user_utils.assign_user_to_project(
        platform_user.user_id, member.name, is_project_admin=False
    )
    _wait_until_member(platform_user, member.name)
    return member


@pytest.fixture
def other_member_user_scheduler(
    second_platform_user, shared_project, assistant_factory, scoped_integrations
):
    """An enabled USER scheduler of second_platform_user in the shared project."""
    assistant = assistant_factory.create(project_name=shared_project.name)
    scheduler = scoped_integrations.create(
        IntegrationUtils(second_platform_user.client),
        IntegrationType.USER,
        shared_project.name,
        get_random_name(),
        credential_type=CredentialTypes.SCHEDULER,
        credential_values=enabled_scheduler_credential_values(
            assistant.id, "Other member personal scheduler"
        ),
    )
    return OwnedScheduler(scheduler.id, second_platform_user.client)


@pytest.fixture
def shared_project_scheduler(
    client, shared_project, assistant_factory, scoped_integrations
):
    """An enabled PROJECT scheduler of the shared project, created by the admin client."""
    assistant = assistant_factory.create(project_name=shared_project.name)
    scheduler = scoped_integrations.create(
        IntegrationUtils(client),
        IntegrationType.PROJECT,
        shared_project.name,
        get_random_name(),
        credential_type=CredentialTypes.SCHEDULER,
        credential_values=enabled_scheduler_credential_values(
            assistant.id, "Shared project scheduler"
        ),
    )
    return OwnedScheduler(scheduler.id, client)


@pytest.fixture
def own_user_scheduler(
    platform_user, member_project, assistant_factory, scoped_integrations
):
    """An enabled USER scheduler of platform_user in a project they belong to."""
    assistant = assistant_factory.create(project_name=member_project.name)
    scheduler = scoped_integrations.create(
        IntegrationUtils(platform_user.client),
        IntegrationType.USER,
        member_project.name,
        get_random_name(),
        credential_type=CredentialTypes.SCHEDULER,
        credential_values=enabled_scheduler_credential_values(
            assistant.id, "Own personal scheduler"
        ),
    )
    return OwnedScheduler(scheduler.id, platform_user.client)


@pytest.fixture
def project_a_scheduler(
    client, default_project_member, assistant_factory, scoped_integrations
):
    """An enabled PROJECT scheduler of default_project_member.project_a, created by the admin client."""
    assistant = assistant_factory.create(project_name=default_project_member.project_a)
    scheduler = scoped_integrations.create(
        IntegrationUtils(client),
        IntegrationType.PROJECT,
        default_project_member.project_a,
        get_random_name(),
        credential_type=CredentialTypes.SCHEDULER,
        credential_values=enabled_scheduler_credential_values(
            assistant.id, "Project A scheduler"
        ),
    )
    return OwnedScheduler(scheduler.id, client)


@pytest.fixture
def platform_user_client(platform_user):
    """platform_user's client."""
    return platform_user.client


@pytest.fixture
def personal_jira_integration(platform_user, scoped_integrations):
    """A JIRA USER integration of platform_user with placeholder credentials."""
    return scoped_integrations.create(
        IntegrationUtils(platform_user.client),
        IntegrationType.USER,
        platform_user.email,
        get_random_name(),
    )
