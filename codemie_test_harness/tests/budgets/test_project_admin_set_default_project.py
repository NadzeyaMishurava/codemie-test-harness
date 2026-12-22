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

"""Project administrators make a project the default project of its members.

Route under test: POST /v1/projects/{projectName}/assignments/default (body user_ids, 1-100,
all-or-nothing). The default is read back through the platform admin's view of each member
(and the member's own profile for the sign-in check).

Covers:
    TC-001  One member and several members get the project as default, replacing the previous one
    TC-002  A non-member or unknown user in the list rejects the whole request
    TC-003  A requester who does not administer the project gets a 404 that hides existence
    TC-004  A project without a budget and a personal project are rejected
    TC-005  An empty list and a list of 101 ids are rejected
    TC-006  Success leaves the budget allocation unchanged and the default visible to the member
    TC-008  The platform default endpoint stays admin-only with free project choice
"""

import secrets
from uuid import uuid4

import pytest
from hamcrest import assert_that, contains_string, equal_to
from requests import HTTPError

from codemie_test_harness.tests.test_data.project_default_for_members_test_data import (
    INVALID_SIZE_USER_ID_LISTS,
    NO_ACTIVE_BUDGET_MESSAGE,
    NOT_A_MEMBER_MESSAGE,
    PERSONAL_PROJECT_MESSAGE,
)
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    new_logged_in_user,
    user_email,
)
from codemie_test_harness.tests.utils.user_utils import UserUtils


def _new_project_name(label: str) -> str:
    return f"autotest-{label}-{secrets.token_hex(4)}"


def _default_names(user_utils, users) -> list[list[str]]:
    """Default project names of each user, as the platform admin sees them."""
    return [user_utils.get_default_project_names(user.user_id) for user in users]


@pytest.fixture
def budget_project(admin_project_utils, project_budget_groups):
    """A shared project with an active platform budget; yields its ProjectBudget."""
    project_name = _new_project_name("sdp")
    admin_project_utils.create_project(
        name=project_name, description="Autotest set default project for members"
    )
    budget = project_budget_groups.create(project_name)
    yield budget
    admin_project_utils.delete_project_cascade_quietly(project_name)


@pytest.fixture
def other_project(admin_project_utils):
    """A second project the members belong to; it is their default before the action."""
    project_name = _new_project_name("sdp-other")
    admin_project_utils.create_project(
        name=project_name, description="Autotest previous default project"
    )
    yield project_name
    admin_project_utils.delete_project_cascade_quietly(project_name)


@pytest.fixture
def project_admin(keycloak_utils, admin_project_utils, budget_project):
    """A developer-only user (no platform admin role) who administers the budget project."""
    project_name = budget_project.project_name
    with new_logged_in_user(keycloak_utils, user_email("pa_dev"), admin=False) as user:
        admin_project_utils.assign_user_to_project(
            project_name, user.user_id, is_project_admin=True
        )
        # The backend caches the user snapshot per token for a short time; sign in again
        # so the new token sees the project-admin rights granted above.
        user = user._replace(
            client=get_client(username=user.email, password=user.password)
        )
        yield user
        try:
            admin_project_utils.remove_user_from_project(project_name, user.user_id)
        except HTTPError:
            pass


@pytest.fixture
def project_admin_utils(project_admin):
    return ProjectUtils(project_admin.client)


@pytest.fixture
def members(
    platform_user,
    second_platform_user,
    budget_project,
    other_project,
    admin_project_utils,
    user_utils,
):
    """Two plain members of both projects whose default is the other project."""
    users = [platform_user, second_platform_user]
    for user in users:
        for project_name in (budget_project.project_name, other_project):
            admin_project_utils.assign_user_to_project(
                project_name, user.user_id, is_project_admin=False
            )
        user_utils.set_default_project(user.user_id, other_project)
    return users


@pytest.fixture
def outsider(keycloak_utils):
    """A user who belongs to none of the test projects."""
    with new_logged_in_user(
        keycloak_utils, user_email("outsider"), admin=False
    ) as user:
        yield user


@pytest.fixture(params=["non_member", "unknown_user"])
def foreign_user_id(request, outsider):
    if request.param == "non_member":
        return outsider.user_id
    return str(uuid4())


@pytest.fixture(params=["plain_member", "outsider"])
def non_administrator(request, members, outsider):
    """Requester who does not administer the budget project."""
    if request.param == "plain_member":
        return members[0]
    return outsider


# @case project-admin-set-default-project_TC_001
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.parametrize("target_count", [1, 2], ids=["one_member", "several_members"])
@pytest.mark.api
def test_project_admin_sets_project_as_default_replacing_previous(
    target_count,
    budget_project,
    other_project,
    members,
    project_admin_utils,
    user_utils,
):
    project_name = budget_project.project_name
    targets, untouched = members[:target_count], members[target_count:]
    assert_that(
        _default_names(user_utils, members),
        equal_to([[other_project]] * len(members)),
        "Precondition: every member's default is the other project",
    )

    response = project_admin_utils.set_default_for_members(
        project_name, [user.user_id for user in targets]
    )

    assert_that(response.project, equal_to(project_name), "Response names the project")
    assert_that(
        response.updated, equal_to(target_count), "Response counts the members changed"
    )
    assert_that(
        _default_names(user_utils, targets),
        equal_to([[project_name]] * len(targets)),
        "Each listed member has the project as their only default",
    )
    assert_that(
        _default_names(user_utils, untouched),
        equal_to([[other_project]] * len(untouched)),
        "Members not listed keep their previous default",
    )


# @case project-admin-set-default-project_TC_002
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.api
def test_non_member_in_list_rejects_whole_request(
    budget_project,
    other_project,
    members,
    foreign_user_id,
    project_admin_utils,
    user_utils,
):
    valid_member = members[0]

    with pytest.raises(HTTPError) as exc_info:
        project_admin_utils.set_default_for_members(
            budget_project.project_name, [valid_member.user_id, foreign_user_id]
        )

    assert_that(exc_info.value.response.status_code, equal_to(404))
    assert_that(exc_info.value.response.text, contains_string(NOT_A_MEMBER_MESSAGE))
    assert_that(
        _default_names(user_utils, [valid_member]),
        equal_to([[other_project]]),
        "The valid member's default stays unchanged",
    )


# @case project-admin-set-default-project_TC_003
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.api
def test_requester_who_does_not_administer_project_gets_404(
    budget_project, other_project, members, non_administrator, user_utils
):
    target = members[1]

    with pytest.raises(HTTPError) as exc_info:
        ProjectUtils(non_administrator.client).set_default_for_members(
            budget_project.project_name, [target.user_id]
        )

    assert_that(exc_info.value.response.status_code, equal_to(404))
    assert_that(
        _default_names(user_utils, [target]),
        equal_to([[other_project]]),
        "The refused request changes no default",
    )


# @case project-admin-set-default-project_TC_003
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.api
def test_unknown_project_gets_same_404_as_unadministered_project(
    budget_project, members, outsider
):
    outsider_utils = ProjectUtils(outsider.client)
    target_ids = [members[0].user_id]

    with pytest.raises(HTTPError) as existing:
        outsider_utils.set_default_for_members(budget_project.project_name, target_ids)
    with pytest.raises(HTTPError) as unknown:
        outsider_utils.set_default_for_members(_new_project_name("missing"), target_ids)

    assert_that(existing.value.response.status_code, equal_to(404))
    assert_that(
        unknown.value.response.status_code,
        equal_to(existing.value.response.status_code),
        "An unknown project answers like an existing project the requester cannot administer",
    )


# @case project-admin-set-default-project_TC_004
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.api
def test_project_without_budget_is_rejected(
    admin_project_utils,
    project_admin,
    project_admin_utils,
    members,
    other_project,
    user_utils,
):
    unbudgeted = _new_project_name("sdp-nobudget")
    admin_project_utils.create_project(
        name=unbudgeted, description="Autotest project without a budget"
    )
    try:
        admin_project_utils.assign_user_to_project(
            unbudgeted, project_admin.user_id, is_project_admin=True
        )
        admin_project_utils.assign_user_to_project(
            unbudgeted, members[0].user_id, is_project_admin=False
        )

        with pytest.raises(HTTPError) as exc_info:
            project_admin_utils.set_default_for_members(
                unbudgeted, [members[0].user_id]
            )

        assert_that(exc_info.value.response.status_code, equal_to(400))
        assert_that(
            exc_info.value.response.text, contains_string(NO_ACTIVE_BUDGET_MESSAGE)
        )
        assert_that(
            _default_names(user_utils, [members[0]]),
            equal_to([[other_project]]),
            "The rejected request changes no default",
        )
    finally:
        admin_project_utils.delete_project_cascade_quietly(unbudgeted)


# @case project-admin-set-default-project_TC_004
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.api
def test_personal_project_is_rejected(
    admin_project_utils, members, other_project, user_utils
):
    member = members[0]

    with pytest.raises(HTTPError) as exc_info:
        admin_project_utils.set_default_for_members(member.email, [member.user_id])

    assert_that(exc_info.value.response.status_code, equal_to(400))
    assert_that(exc_info.value.response.text, contains_string(PERSONAL_PROJECT_MESSAGE))
    assert_that(
        _default_names(user_utils, [member]),
        equal_to([[other_project]]),
        "The rejected request changes no default",
    )


# @case project-admin-set-default-project_TC_005
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.parametrize("user_ids", INVALID_SIZE_USER_ID_LISTS)
@pytest.mark.api
def test_list_of_wrong_size_is_rejected(
    user_ids, budget_project, other_project, members, project_admin_utils, user_utils
):
    with pytest.raises(HTTPError) as exc_info:
        project_admin_utils.set_default_for_members(
            budget_project.project_name, user_ids
        )

    assert_that(exc_info.value.response.status_code, equal_to(422))
    assert_that(exc_info.value.response.text, contains_string("user_ids"))
    assert_that(
        _default_names(user_utils, members),
        equal_to([[other_project]] * len(members)),
        "The rejected request changes no default",
    )


# @case project-admin-set-default-project_TC_006
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.api
def test_success_keeps_budget_allocation_and_member_sees_default(
    budget_project, members, project_admin_utils, admin_project_budget_utils
):
    member = members[0]
    budget_id = budget_project.budget_ids["platform"]
    budget_before = admin_project_budget_utils.get_budget(budget_id)

    project_admin_utils.set_default_for_members(
        budget_project.project_name, [member.user_id]
    )

    budget_after = admin_project_budget_utils.get_budget(budget_id)
    assert_that(
        budget_after["max_budget"],
        equal_to(budget_before["max_budget"]),
        "The project budget limit is unchanged",
    )
    assert_that(
        budget_after["member_allocations"],
        equal_to(budget_before["member_allocations"]),
        "The members' allocations are unchanged",
    )
    assert_that(
        UserUtils(member.client).get_default_project_names_from_profile(),
        equal_to([budget_project.project_name]),
        "The member's own profile shows the new default",
    )


# @case project-admin-set-default-project_TC_008
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.api
def test_platform_default_endpoint_stays_admin_only_with_free_project_choice(
    budget_project, other_project, members, project_admin, user_utils
):
    member = members[0]
    project_name = budget_project.project_name
    assert_that(
        _default_names(user_utils, [member]),
        equal_to([[other_project]]),
        "Precondition: the member's default is the other project",
    )

    user_utils.set_default_project(member.user_id, project_name)
    assert_that(
        _default_names(user_utils, [member]),
        equal_to([[project_name]]),
        "A platform admin chooses any project of the member",
    )
    status_code = UserUtils(project_admin.client).set_default_project_status_code(
        member.user_id, other_project
    )

    assert_that(status_code, equal_to(403), "A project admin is still refused")
    assert_that(
        _default_names(user_utils, [member]),
        equal_to([[project_name]]),
        "The refused request changes no default",
    )
