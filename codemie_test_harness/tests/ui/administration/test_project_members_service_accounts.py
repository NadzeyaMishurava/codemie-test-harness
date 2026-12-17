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

"""UI tests for service accounts on the Members tab of a project.

Covers:
  - the "Account type" filter and the "Service account" badge a project admin gets
  - the "View analytics" row action of a service account, in a project without a budget
  - what a plain member of the project gets instead

The project, its members and the service account are created through the API
(`ownership_project`, `project_service_account`, `project_regular_member`, and the member
named by `acting_credentials`) and removed by their fixtures; the browser only drives the flow
under test.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_members_accounts_section import (
    ProjectMembersAccountsSection,
)
from codemie_test_harness.tests.ui.test_data.project_members_service_accounts_test_data import (
    REGULAR_USER_OPTION,
    SERVICE_ACCOUNT_OPTION,
)


@pytest.mark.project
@pytest.mark.prod_regression
@pytest.mark.parametrize("acting_credentials", ["project_admin_member"], indirect=True)
@pytest.mark.ui
def test_project_admin_filters_members_by_account_type(
    page, ownership_project, project_service_account, project_regular_member
):
    """A project admin can narrow the Members tab to service accounts, which carry the
    "Service account" badge, and to regular users, which leaves the service account out."""
    # @case enable-project-managers-manage-budgets_TC_005
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersAccountsSection(page)
    service_account = project_service_account.email
    regular_member = project_regular_member.email

    details_page.navigate_to_members(ownership_project.name)
    members.should_offer_account_type_filter()
    details_page.should_list_member(service_account)
    details_page.should_list_member(regular_member)

    members.toggle_account_types(SERVICE_ACCOUNT_OPTION)
    details_page.should_list_member(service_account)
    members.should_show_service_account_badge(service_account)
    details_page.should_not_list_member(regular_member)

    members.toggle_account_types(SERVICE_ACCOUNT_OPTION, REGULAR_USER_OPTION)
    details_page.should_list_member(regular_member)
    details_page.should_not_list_member(service_account)


@pytest.mark.project
@pytest.mark.enterprise
@pytest.mark.parametrize("acting_credentials", ["project_admin_member"], indirect=True)
@pytest.mark.ui
def test_view_analytics_of_service_account_opens_analytics_for_project(
    page, ownership_project, project_service_account
):
    """ "View analytics" on a service account row opens the Analytics page on the Insights
    tab, scoped to the project and to that service account."""
    # @case enable-project-managers-manage-budgets_TC_006
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersAccountsSection(page)

    details_page.navigate_to_members(ownership_project.name)
    details_page.should_list_member(project_service_account.email)
    members.open_view_analytics(project_service_account.email)

    members.should_be_on_analytics_for_member(
        ownership_project.name, project_service_account.user_id
    )


@pytest.mark.project
@pytest.mark.enterprise
@pytest.mark.parametrize("acting_credentials", ["project_admin_member"], indirect=True)
@pytest.mark.ui
def test_service_account_without_budget_or_usage_links_to_start_of_current_month(
    page, ownership_project, project_service_account
):
    """In a project without a budget, a service account without usage still renders with its
    badge, "View analytics" is enabled, and the link starts at the beginning of the current month
    instead of a budget period (no end date, no time period)."""
    # @case enable-project-managers-manage-budgets_TC_007
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersAccountsSection(page)

    details_page.navigate_to_members(ownership_project.name)
    details_page.should_list_member(project_service_account.email)
    members.should_show_service_account_badge(project_service_account.email)
    members.open_view_analytics(project_service_account.email)

    members.should_use_start_of_current_month()
    members.should_be_on_analytics_for_member(
        ownership_project.name, project_service_account.user_id
    )


@pytest.mark.project
@pytest.mark.prod_regression
@pytest.mark.parametrize("acting_credentials", ["plain_member"], indirect=True)
@pytest.mark.ui
def test_plain_member_gets_no_account_type_filter_or_service_account_badge(
    page, ownership_project, project_service_account, project_regular_member
):
    """A plain member of the project sees its members without the "Account type" filter and
    without the "Service account" badge.

    The badge check alone would pass trivially, because the backend also leaves service
    accounts out of a plain member's listing. The regular member's row is the positive control
    that the table loaded, and the service account's row staying out is checked beside it."""
    # @case enable-project-managers-manage-budgets_TC_008
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersAccountsSection(page)

    details_page.navigate_to_members(ownership_project.name)
    details_page.should_list_member(project_regular_member.email)

    members.should_not_offer_account_type_filter()
    members.should_not_show_service_account_badge()
    details_page.should_not_list_member(project_service_account.email)
