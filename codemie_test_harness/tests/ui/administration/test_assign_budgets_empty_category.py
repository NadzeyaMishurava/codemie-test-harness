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

"""UI test for an empty budget category in the bulk 'Assign Budgets' dialog.

Suite: assign-budgets-loading

assign-budgets-loading/TC-006 coverage: steps 1-6
"""

import pytest
from hamcrest import assert_that, equal_to, has_item, not_

from codemie_test_harness.tests.ui.pageobject.administration.budgets_management_page import (
    BudgetsManagementCreateAndFilter,
)
from codemie_test_harness.tests.utils.admin_budget_utils import AdminBudgetUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name


@pytest.mark.budget
@pytest.mark.ui
def test_empty_category_shows_no_budget_without_error(
    page,
    assign_budgets_dialog_list_checks,
    assign_budgets_scene,
    maintainer_client,
):
    # @case assign-budgets-loading_TC_006
    """
    catches: an empty CLI category that shows an error, a Retry or a spinner instead of
    'No budget'; a category that lists budgets of another category; a CLI budget that is
    not offered once created; a Save that was sent although nothing was saved.
    """
    # Control only the empty CLI response. Category isolation is
    # verified separately against real, unmodified API responses.
    dialog = assign_budgets_dialog_list_checks
    budgets_page = BudgetsManagementCreateAndFilter(page)
    budget_utils = AdminBudgetUtils(maintainer_client)
    email, _ = assign_budgets_scene.create_user("empty")

    initial_cli = assign_budgets_scene.stored_budget_ids(email).get("cli")
    platform_budget = assign_budgets_scene.create_budget("platform")
    premium_budget = assign_budgets_scene.create_budget("premium_models")

    platform = budget_utils.list_budgets_by_category("platform")
    premium = budget_utils.list_budgets_by_category("premium_models")
    platform_names = [b["name"] for b in platform]
    premium_names = [b["name"] for b in premium]

    # Step 5 (first), step 3: controlled empty CLI response.
    dialog.intercept_budget_requests().hold("cli")
    dialog.open_for_users(assign_budgets_scene.token, [email])
    dialog.should_be_open_with_category_rows()
    dialog.should_show_spinner_only("cli")
    dialog.deliver_held_with_only("cli", [])
    dialog.should_show_loaded_list_on_every_row()
    dialog.should_show_no_budget_without_error("cli")
    dialog.should_offer_only("platform", platform_names)
    dialog.should_offer_only("premium_models", premium_names)
    dialog.close_without_saving()

    dialog.stop_intercepting()

    # Step 1: create the CLI budget in the Create Budget dialog
    cli_id = get_random_name().replace("_", "-")
    assign_budgets_scene.adopt_budget(cli_id)
    budgets_page.navigate_to()
    budgets_page.create_budget_in_dialog(cli_id, "CLI")
    budgets_page.should_show_budget_row(cli_id, cli_id, "CLI")

    # Step 2: per category filters
    budgets_page.filter_by_category("Platform")
    budgets_page.should_list_rows_but_not(platform_budget["name"], cli_id)
    budgets_page.filter_by_category("Premium models")
    budgets_page.should_list_rows_but_not(premium_budget["name"], cli_id)
    budgets_page.filter_by_category("CLI")
    budgets_page.should_show_budget_row(cli_id, cli_id, "CLI")
    budgets_page.filter_by_category("All categories")
    budgets_page.should_show_budget_row(cli_id, cli_id, "CLI")
    cli_after = budget_utils.list_budgets_by_category("cli")
    assert_that([b["budget_id"] for b in cli_after], has_item(cli_id))
    for category in ("platform", "premium_models"):
        listed = budget_utils.list_budgets_by_category(category)
        assert_that([b["budget_id"] for b in listed], not_(has_item(cli_id)))

    # Steps 3, 4, 6
    cli_name = next(
        b["name"] for b in cli_after if b["budget_id"] == cli_id
    )
    cli_names = [b["name"] for b in cli_after]
    dialog.open_for_users(assign_budgets_scene.token, [email])
    dialog.should_show_loaded_list_on_every_row()
    dialog.should_offer_only("cli", cli_names)
    dialog.select_budget("cli", cli_name)
    dialog.should_show_selected("cli", cli_name)
    dialog.should_show_clear_control("cli")
    dialog.close_without_saving()

    # Final state: nothing was saved
    stored = assign_budgets_scene.stored_budget_ids(email)
    assert_that(stored.get("cli"), equal_to(initial_cli))
