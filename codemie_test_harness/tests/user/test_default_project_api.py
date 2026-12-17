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

"""API tests for the per-user default project (foundation).

Without a stored default the backend REPORTS the personal project (else the first
project by name) as the default everywhere; the fallback is never persisted. So "no default" in
these tests means "the personal project is reported", and exactly one project is always marked.

Covers:
    TC-01  Set default on a member project; exactly one default; repeat call is idempotent
    TC-02  Switching the default replaces the previous one, which stays an ordinary membership
    TC-03  The personal project can be the default
    TC-04  Setting a default for a non-member / unknown project is rejected (404)
    TC-05  Removing the default membership falls back to the reported (personal) default
    TC-06  Bulk-removing the default membership falls back to the reported (personal) default
    TC-07  Removing a non-default membership keeps the default
    TC-08  Clearing a default; clearing a non-default is a no-op; clearing a non-member is 404
    TC-09  Admin and maintainer can set and clear the default
    TC-10  Project admin, auditor and plain user cannot set or clear the default
    TC-11  Auditor can read default-project markers
    TC-12  Admin user detail and users list expose the marker per project
    TC-13  The member's own profile shows the default and follows its changes
    TC-14  The user's project list keeps its order when defaults change
    TC-15  Defaults of different users in the same project are independent
    TC-16  A new default can be set after the previous default membership was removed
    TC-17  Setting a default for an unknown user is rejected (404)

The bulk add with 'Set as default' (POST /v1/projects/{name}/assignments) is covered by the
tests marked with an `@case` comment at the end of the module.
"""

import pytest
from codemie_sdk.models.project import BulkAssignmentUserItem
from hamcrest import (
    assert_that,
    contains_exactly,
    contains_string,
    equal_to,
    greater_than_or_equal_to,
    has_item,
    is_in,
    not_,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.bulk_assign_default_project_test_data import (
    ACCESS_DENIED_MESSAGE,
    INVALID_BULK_BATCHES,
)
from codemie_test_harness.tests.utils.activity_utils import ActivityUtils
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.user_utils import UserUtils


@pytest.mark.user
@pytest.mark.api
@pytest.mark.smoke
@pytest.mark.oss_standalone
def test_set_default_project_marks_exactly_one_default(
    user_utils, default_project_member
):
    """TC-01: setting a default marks that project only; repeating the call changes nothing."""
    member = default_project_member
    memberships_before = sorted(user_utils.get_user_project_names(member.user_id))

    user_utils.set_default_project(member.user_id, member.project_a)
    user_utils.set_default_project(member.user_id, member.project_a)

    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "Exactly the selected project must be the user's default",
    )
    assert_that(
        sorted(user_utils.get_user_project_names(member.user_id)),
        equal_to(memberships_before),
        "Setting a default must not change memberships",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_switching_default_project_replaces_previous_default(
    user_utils, default_project_member
):
    """TC-02: the new default replaces the old one; the old one stays an ordinary membership."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)

    user_utils.set_default_project(member.user_id, member.project_b)

    projects = {p.project_name: p for p in user_utils.get_user_projects(member.user_id)}
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_b),
        "The user must have exactly one default, the newly selected project",
    )
    assert_that(
        member.project_a,
        is_in(projects),
        "The previous default must remain a membership",
    )
    assert_that(
        projects[member.project_a].is_default,
        equal_to(False),
        "The previous default must lose the default flag",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_personal_project_can_be_set_as_default(user_utils, default_project_member):
    """TC-03: the user's own personal project is a valid explicit default."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)

    user_utils.set_default_project(member.user_id, member.personal_project)

    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.personal_project),
        "The personal project must be accepted as the default",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.parametrize("case", ["non_member_project", "unknown_project"])
@pytest.mark.oss_standalone
def test_set_default_project_rejected_for_invalid_project(
    request, user_utils, default_project_member, case
):
    """TC-04: a default that is not one of the user's memberships is rejected and nothing changes."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)
    if case == "non_member_project":
        project = request.getfixturevalue("temp_project")
    else:
        project = "autotest-unknown-project"

    status_code = user_utils.set_default_project_status_code(member.user_id, project)

    assert_that(status_code, equal_to(404), f"Request must be rejected ({case})")
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "A rejected request must leave the existing default untouched",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_removing_default_membership_falls_back_to_personal_project(
    user_utils, default_project_member
):
    """TC-05: deleting the membership that is the default falls back to the reported default."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)

    user_utils.remove_user_from_project(member.user_id, member.project_a)

    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.personal_project),
        "Without a stored default the personal project is reported as the default",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_bulk_removing_default_membership_falls_back_to_personal_project(
    user_utils, project_utils, default_project_member
):
    """TC-06: bulk removal of the default membership also falls back to the reported default."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)

    project_utils.bulk_remove_users_from_project(member.project_a, [member.user_id])

    assert_that(
        user_utils.get_user_project_names(member.user_id),
        not_(has_item(member.project_a)),
        "The user must be removed from the project",
    )
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.personal_project),
        "Without a stored default the personal project is reported as the default",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_removing_non_default_membership_keeps_default(
    user_utils, default_project_member
):
    """TC-07: removing some other membership does not affect the default."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)

    user_utils.remove_user_from_project(member.user_id, member.project_b)

    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "The default must survive removal of a different project",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_clear_default_project(user_utils, default_project_member):
    """TC-08a: clearing unsets the default; clearing again, or a non-default project, is a no-op."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)

    user_utils.clear_default_project(member.user_id, member.project_a)
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.personal_project),
        "Clearing must fall back to the reported (personal) default",
    )

    user_utils.clear_default_project(member.user_id, member.project_a)
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.personal_project),
        "Clearing an already cleared default must be a no-op",
    )

    user_utils.set_default_project(member.user_id, member.project_a)
    user_utils.clear_default_project(member.user_id, member.project_b)
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "Clearing a project that is not the default must not touch the real default",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_clear_default_project_for_non_member_returns_404(
    user_utils, default_project_member, temp_project
):
    """TC-08b: clearing a project the user does not belong to is rejected."""
    status_code = user_utils.clear_default_project_status_code(
        default_project_member.user_id, temp_project
    )

    assert_that(status_code, equal_to(404), "Non-member project must be rejected")


@pytest.mark.user
@pytest.mark.api
@pytest.mark.parametrize("actor_utils", ["admin", "maintainer"], indirect=True)
@pytest.mark.oss_standalone
def test_admin_and_maintainer_can_set_and_clear_default_project(
    user_utils, actor_utils, default_project_member
):
    """TC-09: roles that manage users can set and clear another user's default."""
    member = default_project_member

    actor_utils.set_default_project(member.user_id, member.project_a)
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "Actor must be able to set the default",
    )

    actor_utils.clear_default_project(member.user_id, member.project_a)
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.personal_project),
        "Actor must be able to clear the default",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.parametrize(
    "actor_utils", ["project_admin", "auditor", "plain_user"], indirect=True
)
@pytest.mark.oss_standalone
def test_roles_without_user_management_cannot_change_default_project(
    user_utils, actor_utils, default_project_member
):
    """TC-10: other roles are rejected for both set and clear, and the stored default is unchanged."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)

    set_status = actor_utils.set_default_project_status_code(
        member.user_id, member.project_b
    )
    clear_status = actor_utils.clear_default_project_status_code(
        member.user_id, member.project_a
    )

    assert_that(set_status, equal_to(403), "Setting the default must be forbidden")
    assert_that(clear_status, equal_to(403), "Clearing the default must be forbidden")
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "Rejected requests must not change the stored default",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_auditor_can_see_default_project_marker(
    user_utils, auditor_client, default_project_member
):
    """TC-11: auditors can read the marker in projects, detail and list, though they cannot change it."""
    member = default_project_member
    auditor_utils = UserUtils(auditor_client)
    user_utils.set_default_project(member.user_id, member.project_a)

    assert_that(
        auditor_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "Auditor must see the default in the user's projects",
    )
    assert_that(
        auditor_utils.get_default_project_names_from_detail(member.user_id),
        contains_exactly(member.project_a),
        "Auditor must see the default in the user details",
    )
    assert_that(
        auditor_utils.get_default_project_names_from_list(member.user_id, member.email),
        contains_exactly(member.project_a),
        "Auditor must see the default in the users list",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_admin_user_detail_and_list_expose_default_project_marker(
    user_utils, default_project_member
):
    """TC-12: detail and list show the marker on the default project only; none when no default."""
    member = default_project_member

    assert_that(
        user_utils.get_default_project_names_from_detail(member.user_id),
        contains_exactly(member.personal_project),
        "No stored default: the personal project is marked in detail",
    )
    assert_that(
        user_utils.get_default_project_names_from_list(member.user_id, member.email),
        contains_exactly(member.personal_project),
        "No stored default: the personal project is marked in the list",
    )

    user_utils.set_default_project(member.user_id, member.project_a)

    assert_that(
        user_utils.get_default_project_names_from_detail(member.user_id),
        contains_exactly(member.project_a),
        "Default set: marker on that project in detail",
    )
    assert_that(
        user_utils.get_default_project_names_from_list(member.user_id, member.email),
        contains_exactly(member.project_a),
        "Default set: marker on that project in list",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_member_profile_shows_default_project_and_follows_changes(
    user_utils, default_project_member
):
    """TC-13: the user's own /user profile shows the default and follows set, switch and removal."""
    member = default_project_member
    member_utils = UserUtils(member.client)

    assert_that(
        member_utils.get_default_project_names_from_profile(),
        contains_exactly(member.personal_project),
        "No stored default: the profile reports the personal project",
    )

    user_utils.set_default_project(member.user_id, member.project_a)
    assert_that(
        member_utils.get_default_project_names_from_profile(),
        contains_exactly(member.project_a),
        "Profile must show the new default",
    )

    user_utils.set_default_project(member.user_id, member.project_b)
    assert_that(
        member_utils.get_default_project_names_from_profile(),
        contains_exactly(member.project_b),
        "Profile must follow the switch",
    )

    user_utils.remove_user_from_project(member.user_id, member.project_b)
    assert_that(
        member_utils.get_default_project_names_from_profile(),
        contains_exactly(member.personal_project),
        "The default must fall back to the personal project with its membership",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_user_projects_keep_their_order_when_defaults_change(
    user_utils, default_project_member
):
    """TC-14: the order of a multi-project user's projects is stable, also after rows are rewritten."""
    member = default_project_member
    order_before = user_utils.get_user_project_names(member.user_id)

    user_utils.set_default_project(member.user_id, member.project_b)
    user_utils.set_default_project(member.user_id, member.project_a)
    user_utils.clear_default_project(member.user_id, member.project_a)
    order_after = user_utils.get_user_project_names(member.user_id)

    assert_that(
        order_after,
        equal_to(order_before),
        "Rewriting default flags must not reorder the projects",
    )
    first, second = sorted([member.project_a, member.project_b])
    assert_that(
        order_after.index(first) < order_after.index(second),
        equal_to(True),
        "Projects must be listed in name order relative to each other",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_defaults_of_different_users_in_one_project_are_independent(
    user_utils, default_project_member, admin_user
):
    """TC-15: two users can both have the same project as default."""
    member = default_project_member
    other_user_id = admin_user.user_id
    user_utils.assign_user_to_project(other_user_id, member.project_a)

    user_utils.set_default_project(member.user_id, member.project_a)
    user_utils.set_default_project(other_user_id, member.project_a)

    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "First user must keep the default",
    )
    assert_that(
        user_utils.get_default_project_names(other_user_id),
        contains_exactly(member.project_a),
        "Second user must have the same project as default",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_default_project_can_be_set_again_after_default_membership_removed(
    user_utils, default_project_member
):
    """TC-16: after the default membership is removed, another project can become the default."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)
    user_utils.remove_user_from_project(member.user_id, member.project_a)

    user_utils.set_default_project(member.user_id, member.project_b)

    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_b),
        "A new default must be accepted after the old one disappeared",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_set_default_project_for_unknown_user_returns_404(
    user_utils, default_project_member
):
    """TC-17: an unknown user id is rejected."""
    status_code = user_utils.set_default_project_status_code(
        "nonexistent-user-id-000000", default_project_member.project_a
    )

    assert_that(status_code, equal_to(404), "Unknown user must be rejected")


@pytest.mark.user
@pytest.mark.api
def test_mixed_case_email_user_gets_one_membership_and_one_default_project(
    user_utils, maintainer_client, mixed_case_personal_user
):
    """@case user-management-shows-no-default_TC_001

    A user whose email contains uppercase letters must end up with exactly one
    personal membership and exactly one default project, both under the
    application's real (mixed-case) name rather than a lowercase orphan, and the
    project.created activity event for it must carry that same canonical name.
    """
    email, user_id, _ = mixed_case_personal_user
    activity_utils = ActivityUtils(maintainer_client)

    assert_that(
        user_utils.get_user_project_names(user_id),
        contains_exactly(email),
        "Exactly one membership must exist, named after the real mixed-case project",
    )
    assert_that(
        user_utils.get_default_project_names_from_detail(user_id),
        contains_exactly(email),
        "The real mixed-case personal project must be the only one marked default (detail)",
    )
    assert_that(
        user_utils.get_default_project_names_from_list(user_id, email),
        contains_exactly(email),
        "The real mixed-case personal project must be the only one marked default (list)",
    )

    events = activity_utils.list_activity_events(
        event_type=["project.created"], entity_id=email
    )
    assert_that(
        len(events.data),
        greater_than_or_equal_to(1),
        "A project.created event must exist for the real mixed-case project name",
    )
    assert_that(
        events.data[0].entity_id,
        equal_to(email),
        "project.created must carry the application's real (mixed-case) name as entity_id",
    )


def _results(response):
    """(user_id, action, is_project_admin, is_default) of every bulk result, in response order."""
    return [
        (r.user_id, r.action, r.is_project_admin, r.is_default)
        for r in response.results
    ]


# @case allow-setting-the-default-project_TC_001
@pytest.mark.user
@pytest.mark.parametrize(
    "stored_role", [False, True], ids=["existing member", "existing project admin"]
)
@pytest.mark.oss_standalone
@pytest.mark.api
def test_bulk_add_with_set_as_default_sets_default_for_new_and_existing_members(
    user_utils, project_utils, second_platform_user, default_project_member, stored_role
):
    """One bulk request with 'Set as default' adds the new user with the requested role,
    keeps the existing member's stored role, and makes the project the only default of both;
    the previous default stays an ordinary membership. Repeating it changes nothing."""
    member = default_project_member
    new_user_id = second_platform_user.user_id
    user_utils.update_user_project_role(member.user_id, member.project_a, stored_role)
    user_utils.set_default_project(member.user_id, member.project_b)
    users = [
        BulkAssignmentUserItem(user_id=new_user_id, is_project_admin=stored_role),
        BulkAssignmentUserItem(
            user_id=member.user_id, is_project_admin=not stored_role
        ),
    ]

    response = project_utils.bulk_assign_users_to_project(
        member.project_a, users, set_as_default=True
    )

    assert_that(
        _results(response),
        contains_exactly(
            (new_user_id, "assigned", stored_role, True),
            (member.user_id, "updated", stored_role, True),
        ),
        "New user is assigned with the requested role, the existing member keeps its role; "
        "both are marked default, in request order",
    )
    assert_that(
        user_utils.get_default_project_names(new_user_id),
        contains_exactly(member.project_a),
        "The target project must be the new user's only default",
    )
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "The target project must replace the member's previous default",
    )
    member_projects = {
        p.project_name: p for p in user_utils.get_user_projects(member.user_id)
    }
    assert_that(
        member.project_b,
        is_in(member_projects),
        "The previous default must remain a membership",
    )
    assert_that(
        member_projects[member.project_b].is_default,
        equal_to(False),
        "The previous default must lose the default flag",
    )

    repeated = project_utils.bulk_assign_users_to_project(
        member.project_a, users, set_as_default=True
    )

    assert_that(
        _results(repeated),
        contains_exactly(
            (new_user_id, "updated", stored_role, True),
            (member.user_id, "updated", stored_role, True),
        ),
        "A repeated request only reports both users as updated defaults",
    )
    assert_that(
        user_utils.get_user_project_names(new_user_id).count(member.project_a),
        equal_to(1),
        "The repeat must not duplicate the new user's membership",
    )
    assert_that(
        user_utils.get_user_project_names(member.user_id).count(member.project_a),
        equal_to(1),
        "The repeat must not duplicate the member's membership",
    )
    assert_that(
        user_utils.get_default_project_names(new_user_id),
        contains_exactly(member.project_a),
        "The repeat must leave the new user with one default",
    )
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "The repeat must leave the member with one default",
    )
    assert_that(
        UserUtils(member.client).get_default_project_names_from_profile(),
        contains_exactly(member.project_a),
        "The member's own profile must show the new default",
    )
    assert_that(
        UserUtils(second_platform_user.client).get_default_project_names_from_profile(),
        contains_exactly(member.project_a),
        "The new user's own profile must show the new default",
    )


# @case allow-setting-the-default-project_TC_002
@pytest.mark.user
@pytest.mark.oss_standalone
@pytest.mark.api
def test_bulk_add_without_set_as_default_keeps_defaults(
    user_utils, project_utils, second_platform_user, default_project_member
):
    """Without 'Set as default' the bulk add upserts as before: the new user is assigned, the
    existing member gets the requested role, nobody is marked default and the stored
    default stays."""
    member = default_project_member
    new_user_id = second_platform_user.user_id
    user_utils.set_default_project(member.user_id, member.project_b)

    response = project_utils.bulk_assign_users_to_project(
        member.project_a,
        [
            BulkAssignmentUserItem(user_id=new_user_id, is_project_admin=False),
            BulkAssignmentUserItem(user_id=member.user_id, is_project_admin=True),
        ],
    )

    assert_that(
        _results(response),
        contains_exactly(
            (new_user_id, "assigned", False, False),
            (member.user_id, "updated", True, False),
        ),
        "Without the flag no result is a default and the existing member's role is overwritten",
    )
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_b),
        "The member's stored default must not change",
    )
    assert_that(
        user_utils.get_default_project_names(new_user_id),
        contains_exactly(second_platform_user.email),
        "The new user must keep the reported (personal) default",
    )


# @case allow-setting-the-default-project_TC_003
@pytest.mark.user
@pytest.mark.parametrize(
    "invalid_bulk_batch",
    [batch.kind for batch in INVALID_BULK_BATCHES],
    indirect=True,
)
@pytest.mark.oss_standalone
@pytest.mark.api
def test_invalid_bulk_add_with_set_as_default_writes_nothing(
    user_utils,
    project_utils,
    second_platform_user,
    default_project_member,
    invalid_bulk_batch,
):
    """A rejected bulk add with 'Set as default' adds no membership and changes no default,
    also for the valid user in the same batch."""
    member = default_project_member
    batch = invalid_bulk_batch
    batch_user_id = second_platform_user.user_id
    # Give the batch user a stored default outside the batch target, so a rejection that
    # cleared it would show (the fallback would report the personal project instead).
    user_utils.assign_user_to_project(batch_user_id, member.project_b)
    user_utils.set_default_project(batch_user_id, member.project_b)
    assert_that(
        user_utils.get_default_project_names(batch_user_id),
        contains_exactly(member.project_b),
        "Precondition: the batch user's stored default is set",
    )

    with pytest.raises(HTTPError) as error:
        project_utils.bulk_assign_users_to_project(
            batch.project_name, batch.users, set_as_default=True
        )

    assert_that(
        error.value.response.status_code,
        equal_to(batch.expected.expected_status),
        f"Status of the rejected batch ({batch.expected.kind})",
    )
    assert_that(
        UserUtils.error_text(error.value),
        contains_string(batch.expected.message),
        f"Error message of the rejected batch ({batch.expected.kind})",
    )
    assert_that(
        user_utils.get_user_project_names(batch_user_id),
        not_(has_item(batch.project_name)),
        "The valid user of the batch must not be added",
    )
    assert_that(
        user_utils.get_default_project_names(batch_user_id),
        contains_exactly(member.project_b),
        "The batch user's stored default must survive the rejection",
    )


# @case allow-setting-the-default-project_TC_004
@pytest.mark.user
@pytest.mark.oss_standalone
@pytest.mark.api
def test_project_admin_cannot_bulk_add_with_set_as_default(
    user_utils, second_platform_user, default_project_member, fresh_project_admin_client
):
    """A project admin is refused 'Set as default' with 403 'Access denied' and nothing is
    written; the same bulk add without the flag still works for them."""
    member = default_project_member
    new_user_id = second_platform_user.user_id
    project_admin_utils = ProjectUtils(fresh_project_admin_client)
    users = [BulkAssignmentUserItem(user_id=new_user_id, is_project_admin=False)]

    with pytest.raises(HTTPError) as error:
        project_admin_utils.bulk_assign_users_to_project(
            member.project_a, users, set_as_default=True
        )

    assert_that(
        error.value.response.status_code,
        equal_to(403),
        "'Set as default' must be forbidden for a project admin",
    )
    assert_that(
        UserUtils.error_text(error.value),
        contains_string(ACCESS_DENIED_MESSAGE),
        "The refusal must be the access-denied error",
    )
    assert_that(
        user_utils.get_user_project_names(new_user_id),
        not_(has_item(member.project_a)),
        "A refused request must not add the user",
    )
    assert_that(
        user_utils.get_default_project_names(new_user_id),
        contains_exactly(second_platform_user.email),
        "A refused request must not change the user's default",
    )

    response = project_admin_utils.bulk_assign_users_to_project(member.project_a, users)

    assert_that(
        _results(response),
        contains_exactly((new_user_id, "assigned", False, False)),
        "The regular bulk add must keep working for a project admin",
    )
    assert_that(
        user_utils.get_default_project_names(new_user_id),
        contains_exactly(second_platform_user.email),
        "The regular bulk add must not change the user's default",
    )


# @case allow-setting-the-default-project_TC_004
@pytest.mark.user
@pytest.mark.parametrize("actor_project_utils", ["admin", "maintainer"], indirect=True)
@pytest.mark.oss_standalone
@pytest.mark.api
def test_admin_and_maintainer_can_bulk_add_with_set_as_default(
    user_utils, second_platform_user, default_project_member, actor_project_utils
):
    """Platform admin and maintainer may use 'Set as default': the user is assigned and the
    project becomes their default."""
    member = default_project_member
    new_user_id = second_platform_user.user_id

    response = actor_project_utils.bulk_assign_users_to_project(
        member.project_a,
        [BulkAssignmentUserItem(user_id=new_user_id, is_project_admin=False)],
        set_as_default=True,
    )

    assert_that(
        _results(response),
        contains_exactly((new_user_id, "assigned", False, True)),
        "The actor's request must assign the user and mark the project default",
    )
    assert_that(
        user_utils.get_default_project_names(new_user_id),
        contains_exactly(member.project_a),
        "The target project must become the user's default",
    )
