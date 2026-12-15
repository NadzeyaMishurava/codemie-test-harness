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

from contextlib import ExitStack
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
from codemie_test_harness.tests.utils.cli_classification_utils import (
    wait_until_profile,
)
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.logger_util import setup_logger
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.user_utils import UserUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    LoggedInUser,
    new_logged_in_user,
    new_service_account,
    user_email,
)

logger = setup_logger(__name__)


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


@dataclass
class ServiceAccountScene:
    """Two projects, their members and two service accounts, for the user listing tests."""

    project: str  # administered by project_admin; also holds plain_member, regular_member, service_account
    foreign_project: (
        str  # holds only foreign_service_account; project_admin is not a member
    )
    project_admin: LoggedInUser
    plain_member: LoggedInUser
    regular_member: LoggedInUser
    service_account: LoggedInUser
    foreign_service_account: LoggedInUser


@pytest.fixture(scope="module")
def service_account_scene(keycloak_utils, user_utils, admin_utils, project_utils):
    """Users and projects the tests of one module share; the listings do not change them.

    Created once per module (and per xdist worker): a project administered by a platform
    user, with a plain member, a regular member and a service account, and a second project
    the project admin does not belong to, with another service account. The roles are
    asserted active before the first test. Projects are deleted first, then the users.
    """
    names = [get_random_name() for _ in range(2)]
    with ExitStack() as cleanup:
        project_admin, plain_member, regular_member = (
            cleanup.enter_context(
                new_logged_in_user(
                    keycloak_utils,
                    user_email(label),
                    admin=False,
                    admin_users=user_utils,
                )
            )
            for label in ("svcpa", "svcpm", "svcrm")
        )
        service_account, foreign_service_account = (
            cleanup.enter_context(
                new_service_account(keycloak_utils, user_email(label), user_utils)
            )
            for label in ("svc", "svcfo")
        )
        # Registered after the users, so it runs first: projects, then users.
        for name in names:
            cleanup.callback(
                project_utils.delete_project_with_all_members_quietly, name
            )
        for name in names:
            admin_utils.create_project(name)
        project, foreign_project = names
        user_utils.assign_user_to_project(
            project_admin.user_id, project, is_project_admin=True
        )
        for account in (plain_member, regular_member, service_account):
            user_utils.assign_user_to_project(account.user_id, project)
        user_utils.assign_user_to_project(
            foreign_service_account.user_id, foreign_project
        )
        wait_until_profile(
            project_admin.client,
            lambda profile: project in profile["applications_admin"],
            f"project admin role in {project}",
        )
        wait_until_profile(
            plain_member.client,
            lambda profile: project in profile["applications"]
            and project not in profile["applications_admin"],
            f"plain membership of {project}",
        )
        yield ServiceAccountScene(
            project=project,
            foreign_project=foreign_project,
            project_admin=project_admin,
            plain_member=plain_member,
            regular_member=regular_member,
            service_account=service_account,
            foreign_service_account=foreign_service_account,
        )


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
