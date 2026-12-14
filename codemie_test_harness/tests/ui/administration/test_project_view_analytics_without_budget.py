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

"""UI tests: "View analytics" of a project without a budget opens from the 1st of the month.

With no budget there is no budget period to open Analytics on, so the link falls back to the
1st of the current month at 00:00 in the browser's time zone. The period has a start date
only, so it runs up to now, and no time period preset is selected.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)


@pytest.mark.project
@pytest.mark.budget
@pytest.mark.ui
def test_view_analytics_of_project_without_budget_opens_from_month_start(page, project):
    created = project()

    details_page = ProjectDetailsPage(page)
    details_page.navigate_to_without_budget(created.name)

    analytics_page = details_page.click_view_analytics()
    analytics_page.should_show_month_start_without_end_date(
        expected_project=created.name
    )


@pytest.mark.project
@pytest.mark.budget
@pytest.mark.ui
def test_member_row_view_analytics_of_project_without_budget_opens_from_month_start(
    page, project_with_ordered_members
):
    project_name, members = project_with_ordered_members
    member_email = members.emails[0]

    details_page = ProjectDetailsPage(page)
    details_page.navigate_to_members_without_budget(project_name)

    analytics_page = details_page.click_view_analytics_of_member(member_email)
    analytics_page.should_show_month_start_without_end_date(
        expected_project=project_name, expected_user_id=members.users[0].id
    )
