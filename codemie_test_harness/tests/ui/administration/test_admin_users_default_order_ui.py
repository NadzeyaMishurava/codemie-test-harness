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

"""UI tests: administration screens list users A to Z by name, the default of GET /v1/admin/users.

Users are created per test (admin API on local-auth stands, auth server plus first login
elsewhere); the assertions only look at users found by the per-run search token.
"""

import pytest

from codemie_test_harness.tests.test_data.admin_users_order_test_data import (
    MIXED_CASE_NAMES,
    SIMILAR_NAMES,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_members_section import (
    ProjectMembersSection,
)
from codemie_test_harness.tests.ui.pageobject.administration.user_management_page import (
    UserManagementPage,
)


@pytest.mark.project
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.oss_standalone
def test_project_members_tab_lists_members_a_to_z_without_sort_params(
    page, project_with_ordered_members
):
    # @case admin-users-default-name-order_TC_002
    project_name, members = project_with_ordered_members
    members_section = ProjectMembersSection(page).capture_user_list_requests()
    details_page = ProjectDetailsPage(page)

    details_page.navigate_to(project_name)
    details_page.open_members_tab()

    members_section.should_list_members_in_order(members.token, members.emails)
    members_section.should_have_loaded_members_without_sort_params()


@pytest.mark.user
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.oss_standalone
def test_users_management_lists_users_a_to_z(page, ordered_users):
    # @case admin-users-default-name-order_TC_005
    users = ordered_users(MIXED_CASE_NAMES)
    users_page = UserManagementPage(page).navigate_to()

    users_page.should_list_users_in_order(users.token, users.emails)


# @case improve-user-management-search-identify_TC_002
@pytest.mark.user
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_users_page_seeded_with_similar_names_highlights_only_selected_id(
    page, ordered_users
):
    """Opened with ?search=<token>&user_id=<id of `Similar 2`>, the list holds the users named
    `Similar`, `Similar 2` and `Similar12`; only the row of that id is highlighted, with the
    stored name and the 'Selected member' label, and the two other rows are not."""
    users = ordered_users(SIMILAR_NAMES)
    first, selected, third = users.users

    users_page = UserManagementPage(page).navigate_with_selection(
        selected.id, search=users.token
    )

    users_page.should_highlight_only_member(selected.id, selected.name)
    users_page.should_list_without_highlight([first.email, third.email])


# @case improve-user-management-search-identify_TC_005
@pytest.mark.user
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_users_page_selection_seed_edge_states(page, ordered_users, platform_user):
    """A seeded user_id that is not in the search result shows the hint 'Selected user is not
    on this page, refine the search' and highlights no row; a user_id given without a search
    is ignored: no row is highlighted and no hint is shown."""
    users = ordered_users(SIMILAR_NAMES)
    outside_id = platform_user.user_id

    users_page = UserManagementPage(page).navigate_with_selection(
        outside_id, search=users.token
    )

    users_page.should_list_without_highlight(users.emails)
    users_page.should_show_selected_member_missing_hint()

    users_page.navigate_with_selection(users.users[0].id)

    users_page.should_not_highlight_any_member()
