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

"""UI tests for the loading states of the bulk 'Assign Budgets' dialog (Users management).

Each Budget Name list loads on its own: a spinner while loading, the list when loaded, an
error with Retry when its request fails. Save never clears a category that is pending or
failed. The budgets requests are held or failed through request interception; stored
assignments are read back through the admin users API.

Suite: assign-budgets-loading

assign-budgets-loading/TC-001 coverage: steps 1-6
assign-budgets-loading/TC-002 coverage: steps 1-6
assign-budgets-loading/TC-003 coverage: steps 1-6 (steps 1-3 run as the cli_pending test,
    steps 4-6 as the cli_failed test; each starts from freshly assigned users, which is step 4's restore)
TC-003 note: the save payload is not asserted. The shape is observed from the request and
    logged for the pending case and for the failed case.
"""

import pytest
from hamcrest import assert_that, has_entries, has_length, only_contains

from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)


@pytest.mark.budget
@pytest.mark.ui
def test_budget_lists_load_independently_with_spinner(
    assign_budgets_dialog, assign_budgets_scene
):
    # @case assign-budgets-loading_TC_001
    """
    catches: a Budget Name list that shows an empty select instead of a spinner while it
    loads, or that waits for the slowest of the three lists.
    """
    # Steps:
    # 1. Hold all three budgets requests
    # 2. Open Assign Budgets for the user; rows Platform, CLI, Premium models
    # 3. All three lists show a spinner
    # 4. Release Platform and Premium models; CLI keeps its spinner
    # 5. Select the Platform budget while CLI is pending
    # 6. Release CLI; its list is offered, no spinner and no error remain
    platform = assign_budgets_scene.create_budget("platform")
    cli = assign_budgets_scene.create_budget("cli")
    premium = assign_budgets_scene.create_budget("premium_models")
    email, _ = assign_budgets_scene.create_user("load")
    dialog = assign_budgets_dialog

    # Step 1
    dialog.intercept_budget_requests().hold("platform", "cli", "premium_models")

    # Step 2
    dialog.open_for_users(assign_budgets_scene.token, [email])
    dialog.should_be_open_with_category_rows()

    # Step 3
    dialog.should_show_spinner_on_every_row()

    # Step 4
    dialog.release("platform", "premium_models")
    dialog.should_show_loaded_list("platform").should_show_loaded_list("premium_models")
    dialog.should_offer_budget("platform", platform["name"])
    dialog.should_offer_budget("premium_models", premium["name"])
    dialog.should_show_spinner_only("cli")

    # Step 5
    dialog.select_budget("platform", platform["name"])
    dialog.should_show_selected("platform", platform["name"])
    dialog.should_show_spinner_only("cli")

    # Step 6
    dialog.release("cli")
    dialog.should_show_loaded_list("cli")
    dialog.should_offer_budget("cli", cli["name"])
    dialog.should_show_loaded_list_on_every_row()
    dialog.should_show_selected("platform", platform["name"])
    dialog.close_without_saving()


@pytest.mark.budget
@pytest.mark.ui
def test_failed_category_shows_error_and_retry_reloads_only_it(
    assign_budgets_dialog, assign_budgets_scene
):
    # @case assign-budgets-loading_TC_002
    """
    catches: a failed budgets request that looks like an empty list, or a Retry that reloads
    the other categories or sends more than one request.
    """
    # Steps:
    # 1. Fail every CLI budgets request; open Assign Budgets
    # 2. CLI shows the error and Retry
    # 3. Platform and Premium models list their budgets, no error
    # 4. Retry while CLI still fails: only CLI returns to a spinner, then the error again
    # 5. Let CLI succeed, Retry: only CLI shows a spinner, then lists its budget
    # 6. Platform and Premium models are unchanged
    platform = assign_budgets_scene.create_budget("platform")
    cli = assign_budgets_scene.create_budget("cli")
    premium = assign_budgets_scene.create_budget("premium_models")
    email, _ = assign_budgets_scene.create_user("retry")
    dialog = assign_budgets_dialog

    # Step 1
    dialog.intercept_budget_requests().fail("cli")
    dialog.open_for_users(assign_budgets_scene.token, [email])

    # Step 2
    dialog.should_show_error_with_retry("cli")

    # Step 3
    dialog.should_show_loaded_list("platform").should_offer_budget(
        "platform", platform["name"]
    )
    dialog.should_show_loaded_list("premium_models").should_offer_budget(
        "premium_models", premium["name"]
    )

    # Step 4
    dialog.hold("cli").click_retry("cli")
    dialog.should_show_spinner_only("cli")
    dialog.should_show_loaded_list("platform").should_show_loaded_list("premium_models")
    dialog.fail_held("cli")
    dialog.should_show_error_with_retry("cli")
    dialog.should_have_requested("cli", 2)
    dialog.should_have_requested("platform", 1)
    dialog.should_have_requested("premium_models", 1)

    # Step 5
    dialog.hold("cli").click_retry("cli")
    dialog.should_show_spinner_only("cli")
    dialog.should_show_loaded_list("platform").should_show_loaded_list("premium_models")
    dialog.release("cli")
    dialog.should_show_loaded_list("cli").should_offer_budget("cli", cli["name"])

    # Step 6
    dialog.should_show_loaded_list("platform").should_offer_budget(
        "platform", platform["name"]
    )
    dialog.should_show_loaded_list("premium_models").should_offer_budget(
        "premium_models", premium["name"]
    )
    dialog.should_have_requested("platform", 1)
    dialog.should_have_requested("premium_models", 1)
    dialog.should_have_requested("cli", 3)
    dialog.close_without_saving()


@pytest.mark.budget
@pytest.mark.ui
@pytest.mark.parametrize(
    "cli_state", ["pending", "failed"], ids=["cli_pending", "cli_failed"]
)
def test_save_omits_pending_and_failed_category(
    cli_state,
    assign_budgets_dialog,
    assign_budgets_scene,
):
    # @case assign-budgets-loading_TC_003
    """
    catches: Save clearing the CLI budget of every selected user to 'No budget' because the
    CLI list was still loading or had failed to load.
    """
    # Steps (the case runs the pending and the failed variant one after the other):
    # 1/4. CLI is held (pending) or failed; open Assign Budgets for both users
    # 2/5. Select the new Platform budget, Save; the success toast shows, the dialog closes
    # 3/6. The users list stores the new Platform budget and keeps the CLI budget
    scenario = assign_budgets_scene.create_save_scenario()
    dialog = assign_budgets_dialog

    # Steps 1 and 4
    dialog.intercept_budget_requests().apply_cli_state(cli_state)
    dialog.open_for_users(scenario.search_token, scenario.emails)
    dialog.should_show_cli_state(cli_state)
    dialog.should_show_loaded_list("platform")
    dialog.should_show_loaded_list("premium_models")

    # Steps 2 and 5
    dialog.select_budget("platform", scenario.platform_b["name"])
    dialog.observe_save_request()
    dialog.save()
    dialog.should_show_update_toast(2)
    dialog.should_be_closed()
    logger.info(f"Save payload with CLI {cli_state}: {dialog.observed_save_payload()}")

    # Steps 3 and 6
    stored = [
        assign_budgets_scene.stored_budget_ids(email) for email in scenario.emails
    ]
    assert_that(
        stored,
        only_contains(
            has_entries(
                platform=scenario.platform_b["budget_id"],
                cli=scenario.cli_a["budget_id"],
            )
        ),
    )
    assert_that(stored, has_length(2))
