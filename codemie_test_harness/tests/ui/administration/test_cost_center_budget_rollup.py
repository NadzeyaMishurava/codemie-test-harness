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

"""UI tests for the cost center budget rollup card.

The 'Budget rollup' section of the cost center details page needs the budget management
feature flag (useBudgetManagementEnabled) on the target environment.

Covered cases:
    TC-002  Combined total and per-category breakdown for a linked project (AC-2, AC-5)
    TC-005  Empty state for a cost center without linked projects (AC-4)

The 'Linked projects' table shows a Budgets column and per-project cards; its tests are
tagged with ``@case`` comments.

Navigation path:
    /settings/administration/cost-centers/{cost_center_id}

Cleanup strategy: create via API → verify via UI → clean up via API.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.cost_center_details_page import (
    CostCenterDetailsPage,
    NOT_ASSIGNED_TEXT,
)
from codemie_test_harness.tests.ui.test_data.cost_center_rollup_test_data import (
    CLI_BUDGET,
    CLI_LABEL,
    PLATFORM_AND_CLI_CATEGORIES,
    PLATFORM_AND_CLI_DURATION,
    PLATFORM_BUDGET,
    PLATFORM_LABEL,
    PLATFORM_ONLY_CATEGORIES,
    PLATFORM_ONLY_DURATION,
    PREMIUM_MODELS_LABEL,
    SECOND_PLATFORM_BUDGET,
    TOTAL_BUDGET,
)


@pytest.mark.budget
@pytest.mark.ui
def test_rollup_card_shows_total_and_category_breakdown_for_linked_project(
    page, cost_center, cost_center_budget_projects
):
    cc_id = cost_center()
    cost_center_budget_projects.create(cc_id, PLATFORM_AND_CLI_CATEGORIES)

    details_page = CostCenterDetailsPage(page)
    details_page.navigate_to(cc_id)

    details_page.should_show_budget_rollup()
    details_page.should_have_summary(
        total_budget=TOTAL_BUDGET, spend=0.0, percent_used="0.0%"
    )
    details_page.should_have_category_budget(
        PLATFORM_LABEL,
        spend=0.0,
        hard_limit=PLATFORM_BUDGET.max_budget,
        remaining=PLATFORM_BUDGET.max_budget,
        soft_limit=PLATFORM_BUDGET.soft_budget,
    )
    details_page.should_have_category_budget(
        CLI_LABEL,
        spend=0.0,
        hard_limit=CLI_BUDGET.max_budget,
        remaining=CLI_BUDGET.max_budget,
        soft_limit=CLI_BUDGET.soft_budget,
    )
    details_page.should_show_category_not_assigned(PREMIUM_MODELS_LABEL)


@pytest.mark.budget
@pytest.mark.ui
def test_rollup_card_shows_no_projects_linked_for_each_category_of_empty_cost_center(
    page, cost_center
):
    cc_id = cost_center()

    details_page = CostCenterDetailsPage(page)
    details_page.navigate_to(cc_id)

    details_page.should_show_budget_rollup()
    details_page.should_show_no_projects_linked(PLATFORM_LABEL)
    details_page.should_show_no_projects_linked(CLI_LABEL)
    details_page.should_show_no_projects_linked(PREMIUM_MODELS_LABEL)
    details_page.should_have_summary(
        total_budget=NOT_ASSIGNED_TEXT, spend="—", percent_used="—"
    )


# @case cost-center-detail-per-project_TC_002
@pytest.mark.budget
@pytest.mark.ui
def test_linked_projects_table_shows_each_projects_budgets_period_in_tooltip_and_category_cards(
    page, cost_center, cost_center_budget_projects, cost_center_utils
):
    # Steps:
    # 1. Link project A (platform and CLI, 30d) and project B (platform, 7d) to a cost center
    # 2. Open the cost center detail page: both projects are listed with their Budgets cells
    # 3. Hover the Budgets cell of A and of B: each tooltip names its own period
    # 4. Expand both rows: per-category cards, "not assigned" for the missing categories
    # 5. The section shows no reset text and no period value

    # Step 1: link the projects
    cc_id = cost_center()
    name_a = cost_center_budget_projects.create(
        cc_id, PLATFORM_AND_CLI_CATEGORIES, budget_duration=PLATFORM_AND_CLI_DURATION
    ).project_name
    name_b = cost_center_budget_projects.create(
        cc_id, PLATFORM_ONLY_CATEGORIES, budget_duration=PLATFORM_ONLY_DURATION
    ).project_name
    cost_center_utils.wait_until_projects_assigned(cc_id, [name_a, name_b])

    # Step 2: open the page
    details_page = CostCenterDetailsPage(page)
    details_page.navigate_to(cc_id)
    linked = details_page.linked_projects
    linked.should_show_budgets_column()
    linked.should_list_project(name_a)
    linked.should_list_project(name_b)
    linked.should_show_budget_category(
        name_a, PLATFORM_LABEL, PLATFORM_BUDGET.max_budget
    )
    linked.should_show_budget_category(name_a, CLI_LABEL, CLI_BUDGET.max_budget)
    linked.should_show_budget_category(
        name_b, PLATFORM_LABEL, SECOND_PLATFORM_BUDGET.max_budget
    )

    # Step 3: hover the Budgets cells
    linked.should_show_duration_in_tooltip(
        name_a, PLATFORM_LABEL, PLATFORM_AND_CLI_DURATION
    )
    linked.should_show_duration_in_tooltip(
        name_b, PLATFORM_LABEL, PLATFORM_ONLY_DURATION
    )

    # Step 4: expand the rows
    linked.expand_project(name_a)
    linked.expand_project(name_b)
    linked.should_show_expanded_category_budget(
        name_a, PLATFORM_LABEL, PLATFORM_BUDGET.max_budget, PLATFORM_BUDGET.soft_budget
    )
    linked.should_show_expanded_category_budget(
        name_a, CLI_LABEL, CLI_BUDGET.max_budget, CLI_BUDGET.soft_budget
    )
    linked.should_show_expanded_category_not_assigned(name_a, PREMIUM_MODELS_LABEL)
    linked.should_show_expanded_category_budget(
        name_b,
        PLATFORM_LABEL,
        SECOND_PLATFORM_BUDGET.max_budget,
        SECOND_PLATFORM_BUDGET.soft_budget,
    )
    linked.should_show_expanded_category_not_assigned(name_b, CLI_LABEL)
    linked.should_show_expanded_category_not_assigned(name_b, PREMIUM_MODELS_LABEL)

    # Step 5: no reset text, no period value outside the tooltips
    linked.should_not_show_reset_or_period_text(
        PLATFORM_AND_CLI_DURATION, PLATFORM_ONLY_DURATION
    )


# @case cost-center-detail-per-project_TC_003
@pytest.mark.budget
@pytest.mark.ui
def test_linked_projects_table_keeps_project_without_budget_as_unassigned(
    page, cost_center, cost_center_budget_projects
):
    # Steps:
    # 1. Link a project without a budget to a cost center
    # 2. Open the cost center detail page: the project is listed
    # 3. Expand its row: every category card shows "not assigned"
    # 4. Its Budgets cell shows "-"

    # Step 1: link the project
    cc_id = cost_center()
    project_name = cost_center_budget_projects.create_without_budget(cc_id)

    # Step 2: open the page
    details_page = CostCenterDetailsPage(page)
    details_page.navigate_to(cc_id)
    linked = details_page.linked_projects
    linked.should_list_project(project_name)

    # Step 3: expand the row. The cards render only once the budgets are loaded, so the
    # cell check after them cannot pass on the loading state.
    linked.expand_project(project_name)
    linked.should_show_expanded_category_not_assigned(project_name, PLATFORM_LABEL)
    linked.should_show_expanded_category_not_assigned(project_name, CLI_LABEL)
    linked.should_show_expanded_category_not_assigned(
        project_name, PREMIUM_MODELS_LABEL
    )

    # Step 4: the Budgets cell
    linked.should_show_no_budget_in_cell(project_name)


# @case cost-center-detail-per-project_TC_004
@pytest.mark.budget
@pytest.mark.ui
def test_linked_projects_table_shows_empty_state_for_cost_center_without_projects(
    page, cost_center
):
    # Steps:
    # 1. Create a cost center without projects
    # 2. Open its detail page: the Linked projects section shows its empty message and no
    #    "Failed to load project budgets" banner

    # Step 1: the cost center
    cc_id = cost_center()

    # Step 2: open the page
    details_page = CostCenterDetailsPage(page)
    details_page.navigate_to(cc_id)

    details_page.linked_projects.should_show_empty_state()


# @case cost-center-detail-per-project_TC_006
@pytest.mark.budget
@pytest.mark.ui
def test_linked_projects_table_keeps_rows_and_shows_banner_when_budgets_fail_to_load(
    page, cost_center, cost_center_budget_projects
):
    # Steps:
    # 1. Link a project to a cost center
    # 2. Abort the project-budgets request of the browser, then open the detail page: the
    #    banner shows above the table and the project row is still listed

    # Step 1: link the project
    cc_id = cost_center()
    project_name = cost_center_budget_projects.create_without_budget(cc_id)

    # Step 2: open the page with the request aborted
    details_page = CostCenterDetailsPage(page)
    linked = details_page.linked_projects
    linked.fail_project_budgets_requests()
    details_page.navigate_to(cc_id)

    linked.should_show_load_error_above_table()
    linked.should_list_project(project_name)


# @case cost-center-detail-per-project_TC_009
@pytest.mark.budget
@pytest.mark.ui
def test_expanded_project_row_opens_the_budgets_page_of_that_project(
    page, cost_center, cost_center_budget_projects, cost_center_utils
):
    # Steps:
    # 1. Link a project with a budget to a cost center
    # 2. Open the detail page and expand the project row: the cards render and the
    #    "View project budget" button is shown
    # 3. Click the button: the landing page is the Budgets tab of that project

    # Step 1: link the project
    cc_id = cost_center()
    project_name = cost_center_budget_projects.create(
        cc_id, PLATFORM_AND_CLI_CATEGORIES, budget_duration=PLATFORM_AND_CLI_DURATION
    ).project_name
    cost_center_utils.wait_until_projects_assigned(cc_id, [project_name])

    # Step 2: expand the row
    details_page = CostCenterDetailsPage(page)
    details_page.navigate_to(cc_id)
    linked = details_page.linked_projects
    linked.expand_project(project_name)
    linked.should_show_expanded_category_budget(
        project_name,
        PLATFORM_LABEL,
        PLATFORM_BUDGET.max_budget,
        PLATFORM_BUDGET.soft_budget,
    )
    linked.should_show_view_project_budget_button(project_name)

    # Step 3: open the project's budgets page
    project_page = linked.click_view_project_budget(project_name)

    project_page.should_be_on_budgets_tab(project_name)
