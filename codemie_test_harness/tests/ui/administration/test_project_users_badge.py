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

"""UI tests for the Users badge of Projects Management.

The 'Users' column of the projects table stays, but its cell is now a badge (aria-label 'Users',
user icon, count) instead of plain text. The badge of a shared project is a link to the Members tab
of the same project (/settings/administration/projects/<project name>/members) for every role that
can open the list, a project admin without a platform role included; the badge of a personal
project is shown without a link.

Projects and users are created through the API and removed by their fixtures; counts are read
back through the SDK. Role accounts of the non-link case come from the module-scoped
`cli_ui_world` fixture (tests/ui/administration/conftest.py).
"""

import pytest
from hamcrest import assert_that, greater_than
from playwright.sync_api import expect

from codemie_test_harness.tests.test_data.admin_users_order_test_data import (
    SIMILAR_NAMES,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_management_page import (
    ProjectManagementPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.user_management_page import (
    UserManagementPage,
)


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
def test_users_cell_shows_badge_with_user_count(page, project_utils, project):
    """The Users cell holds a badge (svg icon + count) equal to
    the project's user count from the API; the Users column header remains.

    The zero-users variant cannot be built: the backend never lets the project creator be
    unassigned (400 "Cannot remove the project creator from the project",
    project_assignment_service._reject_if_creator), so every project has at least one user.
    """
    name = project().name
    expected_count = project_utils.get_project_detail(name).user_count
    assert_that(expected_count, greater_than(0), "Project must have at least one user")
    projects_page = ProjectManagementPage(page).navigate_to()

    projects_page.should_list_project(name)

    projects_page.should_see_users_badge(name, expected_count)


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
def test_users_badge_opens_members_tab_listing_only_assigned_user(
    page, project_utils, platform_user, second_platform_user, project
):
    """Clicking the Users badge opens the Members tab of the same project
    (.../projects/<project name>/members); the assigned user is listed and the unassigned one
    is not."""
    assigned_email, assigned_id = platform_user.email, platform_user.user_id
    unassigned_email = second_platform_user.email
    created = project()
    project_utils.assign_user_to_project(
        created.name, assigned_id, is_project_admin=False
    )
    project_utils.wait_for_project_member(created.name, assigned_id)
    projects_page = ProjectManagementPage(page).navigate_to()
    projects_page.should_list_project(created.name)

    projects_page.click_users_badge(created.name)

    details_page = ProjectDetailsPage(page)
    details_page.should_be_on_members_tab(created.name)
    details_page.should_list_member(assigned_email)
    details_page.should_not_list_member(unassigned_email)


@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
def test_members_tab_shows_selected_project_after_badge_navigation(page, project):
    """After navigating through the Users badge the project is shown as selected on the page
    (heading is the project's name, Members tab is the selected tab), not only present in the
    URL; the Overview tab is not selected."""
    created = project()
    projects_page = ProjectManagementPage(page).navigate_to()
    projects_page.should_list_project(created.name)

    projects_page.click_users_badge(created.name)

    details_page = ProjectDetailsPage(page)
    details_page.should_be_on_members_tab(created.name)
    expect(details_page.overview_tab).to_have_attribute(
        "aria-selected", "false", timeout=15000
    )


@pytest.mark.ui
@pytest.mark.project
@pytest.mark.parametrize(
    "acting_credentials",
    [
        pytest.param("cli_project_admin", id="project admin - link"),
        pytest.param("cli_maintainer", id="maintainer - link"),
    ],
    indirect=True,
)
@pytest.mark.oss_standalone
def test_users_badge_is_a_link_to_members_tab_for_every_role(
    page, project_utils, cli_ui_world, acting_credentials
):
    """The Users badge shows the count and is a link to the project's Members tab for a
    maintainer and for a project admin without a platform role."""
    target = cli_ui_world.target
    expected_count = project_utils.get_project_detail(target).user_count
    projects_page = ProjectManagementPage(page).navigate_to()

    projects_page.should_list_project(target)

    projects_page.should_see_users_badge(target, expected_count, as_link=True)
    projects_page.should_link_users_badge_to_members_tab(target)


# @case project-management-open-project-members_TC_001
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_users_badge_opens_members_tab_of_same_project(
    page, project_utils, platform_user, project
):
    """The Users badge links to the same project's Members tab (the assigned user is
    listed there) and does not open User Management."""
    created = project()
    project_utils.assign_user_to_project(
        created.name, platform_user.user_id, is_project_admin=False
    )
    project_utils.wait_for_project_member(created.name, platform_user.user_id)
    projects_page = ProjectManagementPage(page).navigate_to()
    projects_page.should_list_project(created.name)
    projects_page.should_link_users_badge_to_members_tab(created.name)

    projects_page.click_users_badge(created.name)

    details_page = ProjectDetailsPage(page)
    details_page.should_be_on_members_tab(created.name)
    details_page.should_list_member(platform_user.email)
    details_page.should_not_be_in_user_management()


# @case project-management-open-project-members_TC_002
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_members_tab_stays_selected_on_reload_and_direct_navigation(
    page, project_utils, platform_user, project
):
    """After arriving through the Users badge, a browser reload and a fresh navigation to the
    same Members URL both show the same project with the Members tab selected."""
    created = project()
    project_utils.assign_user_to_project(
        created.name, platform_user.user_id, is_project_admin=False
    )
    project_utils.wait_for_project_member(created.name, platform_user.user_id)
    projects_page = ProjectManagementPage(page).navigate_to()
    projects_page.should_list_project(created.name)
    projects_page.click_users_badge(created.name)
    details_page = ProjectDetailsPage(page)
    details_page.should_be_on_members_tab(created.name)

    details_page.reload()

    details_page.should_be_on_members_tab(created.name)
    details_page.should_list_member(platform_user.email)

    details_page.navigate_to_members(created.name)

    details_page.should_be_on_members_tab(created.name)
    details_page.should_list_member(platform_user.email)


# @case project-management-open-project-members_TC_003
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_project_name_opens_details_on_overview_tab(page, project):
    """Clicking the project name still opens the project details on the default Overview
    tab, not on the Members tab."""
    created = project()
    projects_page = ProjectManagementPage(page).navigate_to()
    projects_page.should_list_project(created.name)

    projects_page.open_project(created.name)

    ProjectDetailsPage(page).should_be_on_overview_tab(created.name)


# @case project-management-open-project-members_TC_004
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_personal_project_users_badge_is_not_a_link(page, platform_user):
    """The Users badge of a personal project (named after its owner's e-mail) is shown
    without a link."""
    personal_project = platform_user.email
    projects_page = ProjectManagementPage(page).navigate_to()

    projects_page.should_list_project(personal_project)

    projects_page.should_see_users_badge_without_link(personal_project)


# @case project-management-open-project-members_TC_005
@pytest.mark.project
@pytest.mark.parametrize("acting_credentials", ["cli_project_admin"], indirect=True)
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_project_admin_without_platform_role_users_link_opens_members_tab(
    page, cli_ui_world, acting_credentials
):
    """A project admin without a platform role gets the Users badge as a link, and it opens
    the Members tab of that project."""
    target = cli_ui_world.target
    projects_page = ProjectManagementPage(page).navigate_to()
    projects_page.should_list_project(target)
    projects_page.should_link_users_badge_to_members_tab(target)

    projects_page.click_users_badge(target)

    ProjectDetailsPage(page).should_be_on_members_tab(target)


# @case remove-user-management-feature-flag_TC_005
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_view_row_action_opens_project_details(page, project):
    """The row actions menu of the full projects table offers 'View' with no feature flag
    involved; choosing it opens the project's details page
    (/settings/administration/projects/<project name>) on the Overview tab."""
    created = project()
    projects_page = ProjectManagementPage(page).navigate_to()
    projects_page.should_list_project(created.name)

    projects_page.view_project(created.name)

    ProjectDetailsPage(page).should_be_on_overview_tab(created.name)


# @case remove-user-management-feature-flag_TC_007
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_member_details_opens_users_management_filtered_by_that_member(
    page, project_utils, platform_user, project
):
    """'Details' on a project member opens Users management seeded with that member
    (?search=<member e-mail>&user_id=<member id>) and lists the member, instead of the old
    'Users Management is unavailable in this environment' message."""
    created = project()
    project_utils.assign_user_to_project(
        created.name, platform_user.user_id, is_project_admin=False
    )
    project_utils.wait_for_project_member(created.name, platform_user.user_id)
    details_page = ProjectDetailsPage(page).navigate_to_members(created.name)
    details_page.should_list_member(platform_user.email)

    details_page.open_member_details(platform_user.email)

    UserManagementPage(page).should_be_seeded_with_member(
        platform_user.email, platform_user.user_id
    )


# @case improve-user-management-search-identify_TC_001
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_member_details_lists_only_that_member_among_similar_names(
    page, project_with_similar_named_members
):
    """With members named `Similar`, `Similar 2` and `Similar12` in the project, 'Details' on
    `Similar` opens Users management seeded with its e-mail and id
    (?search=<e-mail>&user_id=<id>); the list holds exactly that member's row (`Similar 2` and
    `Similar12` are not listed), and as a single search result it is not highlighted: no row
    has data-highlighted="true" and no 'Selected member' label is shown."""
    project_name, members = project_with_similar_named_members
    selected = members.users[0]
    details_page = ProjectDetailsPage(page).navigate_to_members(project_name)
    details_page.should_list_member(selected.email)

    details_page.open_member_details(selected.email)

    users_page = UserManagementPage(page)
    users_page.should_be_seeded_with_member(selected.email, selected.id)
    users_page.should_list_only_users([selected.email])
    users_page.should_not_highlight_any_member()


# @case improve-user-management-search-identify_TC_003
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.parametrize(
    "query_field",
    [pytest.param("name", id="name"), pytest.param("email", id="e-mail")],
)
@pytest.mark.ui
def test_typed_search_after_seeded_selection_clears_selection(
    page, ordered_users, query_field
):
    """Opened with ?search=<token>&user_id=<id of `Similar`> while the users named `Similar`,
    `Similar 2` and `Similar12` share the token, only the `Similar` row is highlighted with
    the 'Selected member' label; typing the name or e-mail of `Similar 2` into the search box
    clears the highlight and the label, and the list is requested with the typed text as
    `search`."""
    users = ordered_users(SIMILAR_NAMES)
    first, second, third = users.users
    typed = getattr(second, query_field)
    users_page = UserManagementPage(page).navigate_with_selection(
        first.id, search=users.token
    )
    users_page.should_highlight_only_member(first.id, first.name)
    users_page.should_list_without_highlight([second.email, third.email])
    users_page.capture_user_list_requests()

    users_page.type_search(typed)

    users_page.should_have_requested_users_with_search(typed)
    users_page.should_not_highlight_any_member()


# @case improve-user-management-search-identify_TC_004
@pytest.mark.prod_regression
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.parametrize("acting_credentials", ["project_admin_member"], indirect=True)
@pytest.mark.ui
def test_project_admin_without_platform_role_gets_no_member_details_action(
    page, ownership_project, project_regular_member, acting_credentials
):
    """A project admin without a platform role (no Users tab access) opens a member's row
    actions on the Members tab and finds no 'Details' item there."""
    details_page = ProjectDetailsPage(page).navigate_to_members(ownership_project.name)
    details_page.should_list_member(project_regular_member.email)

    options_menu = details_page.open_member_actions(project_regular_member.email)

    options_menu.should_not_list_item("Details")


# @case improve-user-management-search-identify_TC_007
@pytest.mark.project
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_member_details_single_search_result_is_not_highlighted(
    page, project_utils, platform_user, project
):
    """'Details' on a project member whose unique e-mail search finds only that user opens
    Users management (?search=<e-mail>&user_id=<id>) listing exactly that one row; the row is
    not highlighted and its name cell has no 'Selected member' label."""
    created = project()
    project_utils.assign_user_to_project(
        created.name, platform_user.user_id, is_project_admin=False
    )
    project_utils.wait_for_project_member(created.name, platform_user.user_id)
    details_page = ProjectDetailsPage(page).navigate_to_members(created.name)
    details_page.should_list_member(platform_user.email)

    details_page.open_member_details(platform_user.email)

    users_page = UserManagementPage(page)
    users_page.should_be_seeded_with_member(platform_user.email, platform_user.user_id)
    users_page.should_list_only_users([platform_user.email])
    users_page.should_not_highlight_any_member()
