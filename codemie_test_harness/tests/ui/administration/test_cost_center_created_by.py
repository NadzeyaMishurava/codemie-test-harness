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

"""UI tests for the 'Created by' column and field of Cost Centers.

The management list, the details page and the linked-projects table show the creator's
display name (the user's name, else the username), never the creator's user id. Both screens
are shown only with the `features:costCenters` flag on, which these tests expect on the target
environment.

The harness account creates the cost center and the project through the API; the fixtures
remove them. The expected name is read from that account's own profile.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.cost_center_details_page import (
    CostCenterDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.cost_centers_management_page import (
    CostCentersManagementPage,
)
from codemie_test_harness.tests.utils.cost_center_utils import (
    creator_display_name,
    get_random_cost_center_name,
)


@pytest.mark.project
@pytest.mark.ui
@pytest.mark.prod_regression
def test_cost_center_list_shows_creator_name_not_user_id(
    page, cost_center, cost_center_creator
):
    # @case cost-center-creator-name_TC_001
    name = get_random_cost_center_name()
    cost_center(name=name)
    cost_centers_page = CostCentersManagementPage(page).navigate_to()

    cost_centers_page.should_show_creator_name(
        name,
        creator_display_name(cost_center_creator),
        cost_center_creator.user_id,
    )


@pytest.mark.project
@pytest.mark.ui
@pytest.mark.prod_regression
def test_cost_center_details_and_linked_projects_show_creator_name(
    page, cost_center, project, cost_center_creator
):
    # @case cost-center-creator-name_TC_002
    cost_center_id = cost_center()
    linked_project = project(cost_center_id=cost_center_id)
    creator_name = creator_display_name(cost_center_creator)
    details_page = CostCenterDetailsPage(page)

    details_page.navigate_to(cost_center_id)

    details_page.should_show_creator_name(creator_name)
    details_page.linked_projects.should_show_creator_name(
        linked_project.name, creator_name, cost_center_creator.user_id
    )


# An auditor and a maintainer open the same pages as an admin: the creator's name shows on the
# list and on the details page, and neither page shows an error.
@pytest.mark.project
@pytest.mark.ui
@pytest.mark.parametrize(
    "acting_credentials",
    [
        pytest.param("cli_auditor", id="auditor", marks=pytest.mark.auditor),
        pytest.param("maintainer", id="maintainer"),
    ],
    indirect=True,
)
def test_auditor_and_maintainer_see_creator_name_on_list_and_details(
    page, cost_center, cost_center_creator
):
    # @case cost-center-creator-name_TC_004
    name = get_random_cost_center_name()
    cost_center_id = cost_center(name=name)
    creator_name = creator_display_name(cost_center_creator)
    cost_centers_page = CostCentersManagementPage(page).navigate_to()

    cost_centers_page.should_show_creator_name(
        name, creator_name, cost_center_creator.user_id
    )
    cost_centers_page.should_not_show_error()

    details_page = CostCenterDetailsPage(page)
    details_page.navigate_to(cost_center_id)

    details_page.should_show_creator_name(creator_name)
    details_page.should_not_show_error()
