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
from hamcrest import (
    assert_that,
    close_to,
    equal_to,
    greater_than,
    greater_than_or_equal_to,
    is_not,
    not_none,
)

from codemie_test_harness.tests.test_data.budget_test_data import (
    budget_chat_prompt_biggest,
)
from codemie_test_harness.tests.ui.pageobject.administration.cost_center_details_page import (
    NOT_ASSIGNED_TEXT,
    CostCenterDetailsPage,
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
from codemie_test_harness.tests.ui.utils.money import MONEY_TOLERANCE, format_money
from codemie_test_harness.tests.utils.cost_center_budget_projects import (
    MIN_PROJECT_SPEND_GAP,
    collect_platform_budget_items,
    generate_platform_spend,
    spend_target_clearly_above,
)
from codemie_test_harness.tests.utils.project_utils import ProjectUtils

# How long the project-budgets list may trail the spend the projects API already shows.
_LIST_SPEND_WAIT = 180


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


# @case cost-center-detail-per-project_TC_011
@pytest.mark.budget
@pytest.mark.ui
@pytest.mark.timeout(1200)
def test_linked_projects_table_and_rollup_card_show_real_spend_of_each_project(
    page,
    spending_user,
    spending_assistant,
    cost_center,
    cost_center_budget_projects,
    cost_center_utils,
    project_utils,
    lite_llm_budget_utils,
):
    # Steps:
    # 1. Link two projects with a platform budget of one reset window to a cost center
    # 2. Wait until both budgets are usable
    # 3. Chat in project A until its platform key holds visible spend
    # 4. Chat in project B until its platform key spend is clearly above project A's
    # 5. Read each project's own platform spend from the admin projects API
    # 6. The two projects' spend differs by at least the required gap, also as shown in
    #    cents
    # 7. Wait until the project-budgets API lists that spend, then open the page
    # 8. Collapsed rows: each Budgets cell platform line shows the project's own spend
    # 9. Collapsed rows: each tooltip 'Spend: <amount>' shows the same spend
    # 10. Expanded rows: each platform card 'Spend / hard limit' shows the same spend
    # 11. Budget rollup card: Summary 'Spend' and platform 'Spend' equal the sum

    # Step 1: link the projects. The spending user creates both, so each has it as its only
    # member.
    cc_id = cost_center()
    creator = ProjectUtils(spending_user.client)
    budget_a = cost_center_budget_projects.create(
        cc_id,
        PLATFORM_ONLY_CATEGORIES,
        budget_duration=PLATFORM_ONLY_DURATION,
        creator_utils=creator,
        track_members=True,
    )
    budget_b = cost_center_budget_projects.create(
        cc_id,
        PLATFORM_ONLY_CATEGORIES,
        budget_duration=PLATFORM_ONLY_DURATION,
        creator_utils=creator,
        track_members=True,
    )

    # Step 2: the budgets are usable
    cost_center_budget_projects.wait_until_budgets_usable(budget_a, budget_b)

    # Step 3: spend in project A
    assistant_a, assistant_utils = spending_assistant(budget_a.project_name)
    key_spend_a = generate_platform_spend(
        lambda: assistant_utils.ask_assistant(
            assistant_a, budget_chat_prompt_biggest()
        ),
        lite_llm_budget_utils,
        budget_a,
    )

    # Step 4: spend in project B, target A's spend plus 0.031. A message costs 0.04 to 0.07
    # (preview), so B may need up to 5 messages; if the target is not reached the helper
    # fails with its diagnostic.
    assistant_b, _ = spending_assistant(budget_b.project_name)
    generate_platform_spend(
        lambda: assistant_utils.ask_assistant(
            assistant_b, budget_chat_prompt_biggest()
        ),
        lite_llm_budget_utils,
        budget_b,
        minimum=spend_target_clearly_above(key_spend_a),
    )

    # Step 5: the projects' own spend, as the admin projects API reports it
    item_a, item_b = collect_platform_budget_items(
        project_utils, lite_llm_budget_utils, budget_a, budget_b
    )
    spend_a = float(item_a.current_spending)
    spend_b = float(item_b.current_spending)
    own_spend = {budget_a.project_name: spend_a, budget_b.project_name: spend_b}
    assert_that(spend_a, greater_than(0))
    assert_that(spend_b, greater_than(0))

    # Step 6: the two spends can be told apart
    assert_that(
        spend_b - spend_a,
        greater_than_or_equal_to(MIN_PROJECT_SPEND_GAP),
        "Both projects must have clearly different spend or a swapped figure would pass: "
        f"the projects API shows {own_spend}, project B must be at least "
        f"{MIN_PROJECT_SPEND_GAP} above project A.",
    )
    assert_that(
        format_money(spend_b),
        is_not(equal_to(format_money(spend_a))),
        "Both projects must have clearly different spend or a swapped figure would pass: "
        f"the page would show {format_money(spend_a)} for both.",
    )

    # Step 7: the page shows what the project-budgets API lists, so the API is read first
    summaries = cost_center_utils.wait_until_spend_listed(
        cc_id, own_spend, MONEY_TOLERANCE, timeout=_LIST_SPEND_WAIT
    )
    for name, own in own_spend.items():
        summary = cost_center_utils.project_summary(summaries, name)
        platform = None if summary is None else cost_center_utils.platform_item(summary)
        assert_that(platform, not_none(), f"{name} has no platform item in the list.")
        assert_that(
            platform.current_spending,
            not_none(),
            f"The project-budgets API hides the platform spend of {name} (the projects "
            f"API shows {own}), so the page cannot show it.",
        )
        assert_that(
            float(platform.current_spending),
            close_to(own, MONEY_TOLERANCE),
            f"The project-budgets API must list the own platform spend of {name}.",
        )
    details_page = CostCenterDetailsPage(page)
    details_page.navigate_to(cc_id)
    linked = details_page.linked_projects
    linked.should_list_project(budget_a.project_name)
    linked.should_list_project(budget_b.project_name)

    # Step 8: Budgets cell lines of the collapsed rows
    linked.should_show_budget_category_spend(
        budget_a.project_name, PLATFORM_LABEL, spend_a
    )
    linked.should_show_budget_category_spend(
        budget_b.project_name, PLATFORM_LABEL, spend_b
    )

    # Step 9: tooltips of the collapsed rows
    linked.should_show_tooltip_spend(budget_a.project_name, PLATFORM_LABEL, spend_a)
    linked.should_show_tooltip_spend(budget_b.project_name, PLATFORM_LABEL, spend_b)

    # Step 10: platform cards of the expanded rows
    linked.expand_project(budget_a.project_name)
    linked.expand_project(budget_b.project_name)
    linked.should_show_expanded_category_spend(
        budget_a.project_name, PLATFORM_LABEL, spend_a
    )
    linked.should_show_expanded_category_spend(
        budget_b.project_name, PLATFORM_LABEL, spend_b
    )

    # Step 11: the cost center total on the page is the sum of the two projects
    details_page.should_show_budget_rollup()
    details_page.should_have_summary_spend(spend_a + spend_b)
    details_page.should_have_category_spend(PLATFORM_LABEL, spend_a + spend_b)
