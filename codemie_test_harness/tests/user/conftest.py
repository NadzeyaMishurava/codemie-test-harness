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

import pytest
from codemie_sdk.models.project import BulkAssignmentUserItem

from codemie_test_harness.tests.test_data.bulk_assign_default_project_test_data import (
    INVALID_BULK_BATCHES,
    InvalidBulkBatch,
)
from codemie_test_harness.tests.test_data.user_status_test_data import (
    unknown_user_id,
)
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.user_utils import UserUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    new_logged_in_user,
    user_email,
)


@pytest.fixture
def admin_user_utils(admin_user):
    """UserUtils acting as admin_user (a platform admin who is not a maintainer)."""
    return UserUtils(admin_user.client)


@pytest.fixture(scope="session")
def default_user_utils():
    client = get_client(
        username=CredentialsManager.get_parameter("AUTH_USERNAME_DEFAULT"),
        password=CredentialsManager.get_parameter("AUTH_PASSWORD_DEFAULT"),
    )
    return UserUtils(client)


@pytest.fixture
def updated_user(user_utils, platform_user):
    """(user_id, new_name, updated detail) of a fresh platform_user the harness admin renamed.

    Not the harness admin itself: renaming the shared account races every test that reads
    its name on another xdist worker.
    """
    new_name = get_random_name()
    updated = user_utils.update_admin_user(platform_user.user_id, name=new_name)
    return platform_user.user_id, new_name, updated


@pytest.fixture
def temp_project(admin_utils, project_utils):
    name = get_random_name()
    admin_utils.create_project(name)
    yield name
    project_utils.delete_project_cascade_quietly(name)


@pytest.fixture
def temp_project_with_member(user_utils, platform_user, temp_project):
    """(platform_user, temp_project), with the fresh platform_user a member of the project.

    temp_project is set up after platform_user, so its teardown (which removes every member
    of the admin-created project, then deletes it) runs before the user is deleted.
    """
    user_utils.assign_user_to_project(platform_user.user_id, temp_project)
    return platform_user, temp_project


@pytest.fixture
def deactivated_user(user_utils, admin_user):
    """(email, user_id, client) of an admin_user that the harness admin has already deactivated."""
    user_utils.deactivate_user(admin_user.user_id)
    return admin_user.email, admin_user.user_id, admin_user.client


@pytest.fixture
def platform_project_admin(user_utils, platform_user, temp_project):
    """(email, user_id, client, project) of a platform_user who administers a temporary project."""
    email, user_id, user_client = (
        platform_user.email,
        platform_user.user_id,
        platform_user.client,
    )
    user_utils.assign_user_to_project(user_id, temp_project, is_project_admin=True)
    yield email, user_id, user_client, temp_project
    try:
        user_utils.remove_user_from_project(user_id, temp_project)
    except Exception:
        pass


@pytest.fixture
def second_admin_user(keycloak_utils, user_utils):
    """A second admin_user, for tests that need two distinct ones (e.g. a remap conflict)."""
    with new_logged_in_user(keycloak_utils, user_email("user2"), admin=True) as user:
        user_utils.update_admin_user(user.user_id, is_admin=True)
        yield user


ACTOR_FIXTURES = {
    "admin": "admin_client",
    "maintainer": "maintainer_client",
    "project_admin": "project_admin_client",
    "auditor": "auditor_client",
    "plain_user": "regular_client",
}


@pytest.fixture
def actor_utils(request):
    """UserUtils bound to the platform role named by the indirect parameter (see ACTOR_FIXTURES)."""
    return UserUtils(request.getfixturevalue(ACTOR_FIXTURES[request.param]))


@pytest.fixture
def actor_project_utils(request):
    """ProjectUtils bound to the platform role named by the indirect parameter (see ACTOR_FIXTURES)."""
    return ProjectUtils(request.getfixturevalue(ACTOR_FIXTURES[request.param]))


@dataclass(frozen=True)
class BulkBatchRequest:
    """A bulk add request: target project, users, and the error the backend must answer with."""

    project_name: str
    users: list[BulkAssignmentUserItem]
    expected: InvalidBulkBatch


def _bulk_users(*user_ids: str) -> list[BulkAssignmentUserItem]:
    return [
        BulkAssignmentUserItem(user_id=user_id, is_project_admin=False)
        for user_id in user_ids
    ]


# kind -> (request, member, valid user id) -> (project name, user ids). Each batch holds the
# valid, not-yet-assigned user, so a partial write would be visible on it.
_INVALID_BATCH_BUILDERS = {
    "unknown-user": lambda request, member, user_id: (
        member.project_a,
        [user_id, unknown_user_id()],
    ),
    "duplicate-user": lambda request, member, user_id: (
        member.project_a,
        [user_id, user_id],
    ),
    "deactivated-user": lambda request, member, user_id: (
        member.project_a,
        [user_id, request.getfixturevalue("deactivated_user")[1]],
    ),
    "personal-project": lambda request, member, user_id: (
        member.personal_project,
        [user_id],
    ),
}


@pytest.fixture
def invalid_bulk_batch(request, second_platform_user, default_project_member):
    """BulkBatchRequest for the INVALID_BULK_BATCHES kind named by the indirect parameter.

    second_platform_user is the valid user in every batch and is set up before
    default_project_member, so the member's projects are deleted before that user is.
    """
    expected = next(b for b in INVALID_BULK_BATCHES if b.kind == request.param)
    project_name, user_ids = _INVALID_BATCH_BUILDERS[request.param](
        request, default_project_member, second_platform_user.user_id
    )
    return BulkBatchRequest(project_name, _bulk_users(*user_ids), expected)
