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

"""UI tests for the Budget category filter of the Projects management list.

The filter narrows the list to the projects that have an active budget in the chosen
category. It must not narrow the Budgets cell: a listed project keeps a row for every one of
its categories and the Total, which is the sum of those rows.

Project A has a budget group split Platform / CLI / Premium models (`project_with_distributed_budget`);
project B has no budget (`disposable_project`). Both are created through the API and removed by
their fixtures. The browser is signed in as the default administration user.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.project_management_page import (
    ProjectManagementPage,
)
from codemie_test_harness.tests.ui.test_data.project_budget_category_filter_test_data import (
    BUDGETS_CELL_HARD_LIMITS,
    CLI_CATEGORY,
    PLATFORM_CATEGORY,
)


@pytest.mark.project
@pytest.mark.budget
@pytest.mark.ui
def test_budget_category_filter_keeps_every_category_row_and_total_of_listed_project(
    page, project_with_distributed_budget, disposable_project
):
    # @case projects-management-list-budget-category_TC_001
    project_a, _ = project_with_distributed_budget
    project_b = disposable_project().name
    projects_page = ProjectManagementPage(page).navigate_to()

    projects_page.should_list_project(project_a)
    projects_page.should_show_budget_rows(project_a, BUDGETS_CELL_HARD_LIMITS)

    projects_page.select_budget_category(PLATFORM_CATEGORY)
    projects_page.should_list_project(project_a)
    projects_page.should_show_budget_rows(project_a, BUDGETS_CELL_HARD_LIMITS)
    projects_page.should_find_no_project_named(project_b)

    projects_page.select_budget_category(CLI_CATEGORY)
    projects_page.should_list_project(project_a)
    projects_page.should_show_budget_rows(project_a, BUDGETS_CELL_HARD_LIMITS)
    projects_page.should_find_no_project_named(project_b)

    projects_page.clear_budget_category_filter()
    projects_page.should_list_project(project_a)
    projects_page.should_show_budget_rows(project_a, BUDGETS_CELL_HARD_LIMITS)
    projects_page.should_list_project(project_b)
