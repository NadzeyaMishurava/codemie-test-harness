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

"""UI tests for the default project in User Management.

Covers:
  TC-21  Admin sets another project as default in the user details table; the list marker follows
  TC-22  'Add project' dialog: with / without 'Set as default'
  TC-23  Users list marks the default project (and only it); without a stored default the personal one
  TC-24  A maintainer (not a platform admin) can set the default
  TC-25  Auditor sees markers but cannot change them; a plain user cannot open the page
  TC-26  With no stored default the details table selects the personal project only
  TC-27  Project column is wide enough for long project names
  TC-28  Unassigning the default project falls back to the personal project as the default
  Bulk 'Assign to Project' dialog with 'Set as default project' (admin, maintainer; project admin
  cannot reach it): see the tests with an `@case` comment at the end of the module

Deployed behaviour: without a stored default the backend reports the personal project (else
the first project by name) as the default everywhere; the fallback is never persisted.

State is seeded and verified through the SDK; the browser only drives what a test is about.
"""

import pytest
from hamcrest import assert_that, contains_exactly, has_item, not_

from codemie_test_harness.tests.ui.pageobject.administration.settings_sidebar_page import (
    SettingsSidebarPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.user_management_page import (
    UserManagementPage,
)
from codemie_test_harness.tests.ui.test_data.auditor_test_data import (
    SIDEBAR_ITEM_PROJECTS,
    SIDEBAR_ITEM_USERS,
)
from codemie_test_harness.tests.ui.test_data.user_management_bulk_assign_test_data import (
    assign_to_project_toast,
)


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.user
@pytest.mark.smoke
@pytest.mark.oss_standalone
def test_admin_sets_default_project_in_user_details(
    page, user_utils, default_project_member
):
    """TC-21: details rows show the current default; picking another one persists it and moves
    the marker in the users list. The identity block shows the opened member's ID and email."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)
    users_page = UserManagementPage(page).navigate_to()

    users_page.open_user_details(member.email)
    # @case show-user-id-user-details_TC_001
    users_page.should_see_user_identity(member.user_id, member.email)
    users_page.should_see_default_selected_only_for(member.project_a)
    users_page.set_default_project(member.project_b)
    users_page.should_see_default_selected_only_for(member.project_b)
    users_page.close_user_details()

    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_b),
        "The new default must be persisted and replace the previous one",
    )
    users_page.should_see_default_in_users_list(member.email, member.project_b)


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.user
@pytest.mark.parametrize("set_as_default", [True, False], ids=["marked", "unmarked"])
@pytest.mark.oss_standalone
def test_add_project_dialog_default_option(
    page, user_utils, default_project_member, extra_project, set_as_default
):
    """TC-22: the Add Project dialog adds the membership and, only when asked, makes it the default."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)
    users_page = UserManagementPage(page).navigate_to()
    users_page.open_user_details(member.email)

    users_page.add_project(extra_project, set_as_default=set_as_default)

    expected_default = extra_project if set_as_default else member.project_a
    assert_that(
        user_utils.get_user_project_names(member.user_id),
        has_item(extra_project),
        "The project must be added to the user",
    )
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(expected_default),
        "Default must change only when 'Set as default' was switched on",
    )
    users_page.should_see_default_selected_only_for(expected_default)


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.user
@pytest.mark.oss_standalone
def test_users_list_marks_only_the_default_project(
    page, user_utils, default_project_member
):
    """TC-23: the Projects cell marks exactly one project: the personal one while no default is
    stored, the stored default once one is set."""
    member = default_project_member
    users_page = UserManagementPage(page).navigate_to()
    users_page.search_user(member.email)
    users_page.should_see_default_in_users_list(member.email, member.personal_project)

    user_utils.set_default_project(member.user_id, member.project_a)
    users_page.navigate_to()
    users_page.search_user(member.email)

    users_page.should_see_default_in_users_list(member.email, member.project_a)


@pytest.mark.ui
@pytest.mark.user
@pytest.mark.parametrize("acting_credentials", ["maintainer"], indirect=True)
@pytest.mark.oss_standalone
def test_maintainer_can_set_default_project(page, user_utils, default_project_member):
    """TC-24: the maintainer role (without platform admin) can manage the default in the UI."""
    member = default_project_member
    users_page = UserManagementPage(page).navigate_to()
    users_page.open_user_details(member.email)
    users_page.should_see_default_controls_enabled()

    users_page.set_default_project(member.project_a)

    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "Maintainer's change must be stored",
    )


@pytest.mark.ui
@pytest.mark.user
@pytest.mark.parametrize("acting_credentials", ["auditor"], indirect=True)
@pytest.mark.oss_standalone
def test_auditor_sees_default_project_but_cannot_change_it(
    page, user_utils, default_project_member
):
    """TC-25a: the auditor sees the markers in the list and in the details; no write controls are
    offered and a forced click on another project's Default control changes nothing."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)
    users_page = UserManagementPage(page).navigate_to()
    users_page.should_not_see_write_controls()

    users_page.search_user(member.email)
    users_page.should_see_default_in_users_list(member.email, member.project_a)
    users_page.open_user_details(member.email)
    users_page.should_see_default_selected_only_for(member.project_a)
    users_page.should_see_default_read_only()
    users_page.click_default_control_forcing(member.project_b)

    users_page.should_see_default_selected_only_for(member.project_a)
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.project_a),
        "A forced click must not change the stored default",
    )


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.user
@pytest.mark.parametrize("acting_credentials", ["plain_user"], indirect=True)
@pytest.mark.oss_standalone
def test_plain_user_cannot_open_user_management(page):
    """TC-25b: a user without a user-management role gets 'Not found' instead of the page."""
    page.goto(UserManagementPage.PATH)

    UserManagementPage(page).should_see_not_found()


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.user
@pytest.mark.oss_standalone
def test_personal_project_is_shown_as_default_when_none_is_stored(
    page, default_project_member
):
    """TC-26: with no stored default the details table selects the personal project
    only."""
    member = default_project_member
    users_page = UserManagementPage(page).navigate_to()

    users_page.open_user_details(member.email)

    users_page.should_see_default_selected_only_for(member.personal_project)


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.user
@pytest.mark.oss_standalone
def test_projects_table_fits_long_project_names_on_one_row(
    page, default_project_member
):
    """TC-27: long names (personal email) stay on one row; columns do not overlap."""
    member = default_project_member
    users_page = UserManagementPage(page).navigate_to()

    users_page.open_user_details(member.email)

    users_page.should_see_project_names_on_single_line([member.personal_project])
    users_page.should_see_projects_table_columns_laid_out(member.personal_project)


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.user
@pytest.mark.oss_standalone
def test_unassigning_default_project_falls_back_to_personal_project(
    page, user_utils, default_project_member
):
    """TC-28: after the default project is unassigned in the details dialog, the personal project
    is the reported default, in the SDK and in the users list."""
    member = default_project_member
    user_utils.set_default_project(member.user_id, member.project_a)
    users_page = UserManagementPage(page).navigate_to()
    users_page.open_user_details(member.email)
    users_page.should_see_default_selected_only_for(member.project_a)

    users_page.unassign_project(member.project_a)
    users_page.close_user_details()

    assert_that(
        user_utils.get_user_project_names(member.user_id),
        not_(has_item(member.project_a)),
        "The user must be unassigned from the project",
    )
    assert_that(
        user_utils.get_default_project_names(member.user_id),
        contains_exactly(member.personal_project),
        "The default must fall back to the personal project",
    )
    users_page.should_see_default_in_users_list(member.email, member.personal_project)


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.user
def test_user_details_popup_shows_mixed_case_personal_project_as_default(
    page, mixed_case_personal_user
):
    """@case user-management-shows-no-default_TC_002

    A mixed-case-email user's User Details popup must list exactly one project --
    the real mixed-case personal project -- with its Default radio selected, never
    an empty default or a lowercase orphan row."""
    email, _, _ = mixed_case_personal_user
    users_page = UserManagementPage(page).navigate_to()

    # The identity provider lowercases the email, so the users list shows it lowercased;
    # only the personal project keeps the mixed-case name.
    users_page.open_user_details(email.lower())

    users_page.should_see_single_project_in_details(email)
    users_page.should_see_default_selected_only_for(email)


# @case remove-user-management-feature-flag_TC_001
@pytest.mark.user
@pytest.mark.oss_standalone
@pytest.mark.parametrize(
    "acting_credentials",
    [
        pytest.param("admin_user", id="admin"),
        pytest.param("maintainer", id="maintainer"),
    ],
    indirect=True,
)
@pytest.mark.ui
def test_users_management_tab_is_shown_and_opens_the_page_for_admin_and_maintainer(
    page,
):
    """Settings lists the 'Users management' tab for a platform admin and for a maintainer,
    with no feature flag involved, and the tab opens the Users management page
    (/settings/administration/users)."""
    sidebar = SettingsSidebarPage(page).navigate_to()
    sidebar.should_see_sidebar_item(SIDEBAR_ITEM_USERS)

    sidebar.open_sidebar_item(SIDEBAR_ITEM_USERS)

    UserManagementPage(page).should_be_open()


# @case remove-user-management-feature-flag_TC_003
@pytest.mark.user
@pytest.mark.oss_standalone
@pytest.mark.parametrize(
    "acting_credentials",
    [
        pytest.param("platform_user", id="plain user"),
        pytest.param("project_admin_member", id="project admin"),
    ],
    indirect=True,
)
@pytest.mark.ui
def test_users_management_tab_is_hidden_without_admin_maintainer_or_auditor_role(page):
    """A user without the Admin, Maintainer or Auditor role (a fresh plain user, a project
    admin) sees 'Projects management' in Settings but no 'Users management' tab, once the
    current user is loaded."""
    sidebar = SettingsSidebarPage(page).navigate_to()

    sidebar.should_see_sidebar_item(SIDEBAR_ITEM_PROJECTS)
    sidebar.should_not_see_sidebar_item(SIDEBAR_ITEM_USERS)


# @case allow-setting-the-default-project_TC_005
@pytest.mark.user
@pytest.mark.oss_standalone
@pytest.mark.parametrize(
    "acting_credentials,set_as_default",
    [
        pytest.param(
            "admin", True, id="admin marked", marks=pytest.mark.prod_regression
        ),
        pytest.param(
            "admin", False, id="admin unmarked", marks=pytest.mark.prod_regression
        ),
        pytest.param("maintainer", True, id="maintainer marked"),
    ],
    indirect=["acting_credentials"],
)
@pytest.mark.ui
def test_assign_to_project_dialog_default_option(
    page, user_utils, bulk_assign_members, set_as_default
):
    """The bulk 'Assign to Project' dialog offers 'Set as default project', unchecked.
    Cancelling it after picking the project and ticking the box sends nothing, changes nothing
    and resets the box. Assigning two users (one new to the project, one already in it) sends
    one bulk request and makes the project their default only when the box is ticked; the
    users list marker follows."""
    users = bulk_assign_members
    expected_default = users.target if set_as_default else users.listed_in
    users_page = UserManagementPage(page).navigate_to()
    users_page.select_project_in_filter(users.listed_in)
    users_page.select_users([users.member_email, users.second_email])
    users_page.open_assign_to_project_dialog()
    users_page.should_see_set_as_default_project_unchecked()

    users_page.start_recording_bulk_assignment_requests()
    users_page.fill_assign_dialog_and_cancel(users.target)

    users_page.should_have_sent_bulk_assignment_requests(0)
    assert_that(
        user_utils.get_user_project_names(users.second_id),
        not_(has_item(users.target)),
        "Cancelling the dialog must not add the user to the project",
    )
    assert_that(
        user_utils.get_default_project_names(users.member_id),
        contains_exactly(users.listed_in),
        "Cancelling the dialog must not change the member's default",
    )
    assert_that(
        user_utils.get_default_project_names(users.second_id),
        contains_exactly(users.listed_in),
        "Cancelling the dialog must not change the new user's default",
    )
    users_page.open_assign_to_project_dialog()
    users_page.should_see_set_as_default_project_unchecked()

    users_page.start_recording_bulk_assignment_requests()
    users_page.assign_selected_users_to_project(users.target, set_as_default)

    # Positive control: the same recorder catches the real submit.
    users_page.should_have_sent_bulk_assignment_requests(1)
    users_page.should_see_bulk_assign_toast(assign_to_project_toast(2, set_as_default))
    assert_that(
        user_utils.get_user_project_names(users.second_id),
        has_item(users.target),
        "The new user must be added to the project",
    )
    assert_that(
        user_utils.get_default_project_names(users.member_id),
        contains_exactly(expected_default),
        "The existing member's default must follow 'Set as default project'",
    )
    assert_that(
        user_utils.get_default_project_names(users.second_id),
        contains_exactly(expected_default),
        "The new user's default must follow 'Set as default project'",
    )
    users_page.should_see_default_in_users_list(users.member_email, expected_default)
    users_page.should_see_default_in_users_list(users.second_email, expected_default)


# @case allow-setting-the-default-project_TC_006
@pytest.mark.user
@pytest.mark.oss_standalone
@pytest.mark.parametrize("acting_credentials", ["project_admin_member"], indirect=True)
@pytest.mark.ui
def test_project_admin_cannot_reach_set_as_default_project_option(page):
    """A project admin opening Users management by URL gets 'Not found' (the settings layout
    has no Users management tab for them), so no row selection, 'Bulk Actions' or
    'Set as default project' option is offered."""
    page.goto(UserManagementPage.PATH)
    users_page = UserManagementPage(page)

    users_page.should_see_not_found()
    users_page.should_not_see_bulk_assign_controls()
