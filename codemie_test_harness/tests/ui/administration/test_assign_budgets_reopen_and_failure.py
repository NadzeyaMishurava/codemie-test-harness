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

"""UI tests for reopening the single-user 'Assign budgets' dialog and for the single-user
editor and row action under delayed and failed budgets requests (Users management).

A late answer of an earlier open must not replace the latest result; a failed or never-loaded
category is requested once more on reopen; Save is enabled once a category has loaded. The
User Details editor and the row-action dialog show a spinner or an error with Retry for the
CLI row only. The budgets requests are held, answered late or failed through request
interception; data is set up and read back through the admin API.

Suite: assign-budgets-loading

assign-budgets-loading/TC-007 coverage: steps 1-9 (steps 1-3 run as the late_response test,
    steps 4-9 as the reopen_requests_failed_category test)
assign-budgets-loading/TC-009 coverage: steps 1-17 (steps 1-5 run as the group1 name test,
    steps 6-17 as the group2 loading_retry_reopen_save test)
"""

import pytest
from hamcrest import assert_that, equal_to, has_entries

# Setup remark: the budgets, users and assignments are created through the admin API (TC-007
# steps 1 and 2 create their CLI budgets there; no UI is used for setup). Lists that loaded
# once are not requested again on reopen, so no test asserts a request count for them.


@pytest.mark.budget
@pytest.mark.ui
def test_late_response_of_an_earlier_open_does_not_replace_the_latest_result(
    assign_user_budgets_dialog, assign_budgets_scene
):
    # @case assign-budgets-loading_TC_007
    """
    TC-007 coverage: steps 1-3
    catches: a late answer of an earlier open that replaces the CLI list of the latest open
    (the stale-response overwrite after a reopen).
    """
    # Steps:
    # 1. Reload; hold the CLI request of the first open (A); title, CLI spinner, others loaded
    # 2. Close, create CLI B, stop holding, reopen (B): the CLI select offers A and B
    # 3. Release A late with only A: the CLI select still offers A and B, no error, no Retry
    scene = assign_budgets_scene
    cli_a = scene.create_budget("cli", "a")
    email, _ = scene.create_user("race")
    dialog = assign_user_budgets_dialog

    # Step 1
    dialog.intercept_budget_requests().hold("cli")
    dialog.open_for_user(email)
    dialog.should_be_open_with_category_rows()
    dialog.should_be_loading("cli")
    dialog.should_be_loaded("platform").should_be_loaded("premium_models")

    # Step 2
    dialog.close_without_saving()
    cli_b = scene.create_budget("cli", "b")
    dialog.stop_holding("cli")
    dialog.reopen()
    dialog.should_be_loaded("cli")
    dialog.should_offer_budget("cli", cli_a["name"])
    dialog.should_offer_budget("cli", cli_b["name"])

    # Step 3
    dialog.deliver_held_with_only("cli", [cli_a["budget_id"]])
    dialog.should_have_delivered("cli", 1)
    dialog.should_be_loaded("cli")
    dialog.should_offer_budget("cli", cli_a["name"])
    dialog.should_offer_budget("cli", cli_b["name"])


@pytest.mark.budget
@pytest.mark.ui
def test_reopen_requests_failed_category_once_save_follows_loading_and_late_failure_is_ignored(
    assign_user_budgets_dialog, assign_budgets_scene
):
    # @case assign-budgets-loading_TC_007
    """
    TC-007 coverage: steps 4-9
    catches: a reopened dialog that keeps an earlier error, does not request the failed
    category exactly once more, a Save that is enabled with no category loaded or disabled
    with one loaded, or the late failure of an earlier open shown after a reopen.
    """
    # Steps:
    # 4. Reload, fail every CLI request, open: CLI error with Retry, others loaded, Save enabled
    # 5. Close, CLI passes but held, reopen: spinner again, one new CLI request, others shown
    # 6. Release CLI: the CLI select offers A and B, no spinner, no error
    # 7. Reload, hold all three, open: three spinners, Save disabled
    # 8. Release Platform, Premium models, CLI one by one: each row finishes on its own
    # 9. Reload, hold only CLI (A2), open, close, reopen (B2), release A2 as a failure: no error
    scene = assign_budgets_scene
    cli_a = scene.create_budget("cli", "a")
    cli_b = scene.create_budget("cli", "b")
    email, _ = scene.create_user("race")
    dialog = assign_user_budgets_dialog

    # Step 4
    dialog.intercept_budget_requests().fail("cli")
    dialog.open_for_user(email)
    dialog.should_show_failed("cli")
    dialog.should_be_loaded("platform").should_be_loaded("premium_models")
    dialog.should_have_save_enabled()

    # Step 5
    dialog.close_without_saving()
    dialog.hold("cli")
    dialog.reset_counts()
    dialog.reopen()
    dialog.should_be_loading("cli")
    dialog.should_be_loaded("platform").should_be_loaded("premium_models")
    dialog.settle()
    dialog.should_have_requested("cli", 1)

    # Step 6
    dialog.release("cli")
    dialog.should_be_loaded_on_every_row()
    dialog.should_offer_budget("cli", cli_a["name"])
    dialog.should_offer_budget("cli", cli_b["name"])

    # Step 7
    dialog.close_without_saving()
    dialog.hold("platform", "cli", "premium_models")
    dialog.open_for_user(email)
    dialog.should_be_loading_on_every_row()
    dialog.should_have_save_disabled()

    # Step 8
    dialog.release("platform")
    dialog.should_be_loaded("platform")
    dialog.should_be_loading("cli").should_be_loading("premium_models")
    dialog.should_have_save_enabled()
    dialog.release("premium_models")
    dialog.should_be_loaded("premium_models")
    dialog.should_be_loading("cli")
    dialog.release("cli")
    dialog.should_be_loaded_on_every_row()
    dialog.should_offer_budget("cli", cli_a["name"])
    dialog.should_offer_budget("cli", cli_b["name"])

    # Step 9
    dialog.close_without_saving()
    dialog.hold("cli")
    dialog.open_for_user(email)
    dialog.should_be_loading("cli")
    dialog.close_without_saving()
    dialog.stop_holding("cli")
    dialog.reopen()
    dialog.should_be_loaded("cli")
    dialog.should_offer_budget("cli", cli_a["name"])
    dialog.should_offer_budget("cli", cli_b["name"])
    dialog.deliver_held_failure("cli")
    dialog.should_have_delivered("cli", 1)
    dialog.should_be_loaded("cli")
    dialog.should_offer_budget("cli", cli_b["name"])


@pytest.mark.budget
@pytest.mark.ui
@pytest.mark.xfail(
    reason="EPMCDME-19756: Budget ID displayed instead of name during loading or error",
    strict=True,
)
def test_group1_current_budget_name_stays_visible_while_pending_or_failed(
    assign_user_budgets_dialog, assign_budgets_scene, user_budgets_editor
):
    # @case assign-budgets-loading_TC_009
    """
    TC-009 coverage: steps 1-5
    catches: the single-user editor or row action that shows the budget ID instead of the
    current budget NAME while the CLI list is pending or failed (AC-9).
    """
    # Known defect (suspected, classification pending): the product shows the budget ID in
    # these states and the name only after load, so this test fails at its first name check.
    # Steps:
    # 1. Reload, hold CLI, User Details > Edit: CLI spinner, others loaded, current NAME shown
    # 2. Release CLI: no spinner, the NAME shown, no error
    # 3. Reload, fail CLI, User Details > Edit: error with Retry, the NAME shown, others loaded
    # 4. Reload, hold CLI, row action 'Assign budgets': title, spinner, NAME, Platform, Premium
    # 5. Release, close, reload, fail CLI, row action: error with Retry, the NAME, others loaded
    scene = assign_budgets_scene
    platform_a = scene.create_budget("platform", "a")
    cli_a = scene.create_budget("cli", "a")
    email, user_id = scene.create_user("editor")
    scene.assign(user_id, "platform", platform_a["budget_id"])
    scene.assign(user_id, "cli", cli_a["budget_id"])
    editor = user_budgets_editor
    row_dialog = assign_user_budgets_dialog.share_interception_of(editor)

    # Step 1
    editor.intercept_budget_requests().hold("cli")
    editor.open_details(email)
    editor.click_edit()
    editor.should_show_editor()
    editor.should_be_loading("cli")
    editor.should_be_loaded("platform").should_be_loaded("premium_models")
    editor.should_show_selected("cli", cli_a["name"])

    # Step 2
    editor.release("cli")
    editor.should_be_loaded("cli")
    editor.should_show_selected("cli", cli_a["name"])

    # Step 3
    editor.fail("cli")
    editor.open_details(email)
    editor.click_edit()
    editor.should_show_editor()
    editor.should_show_failed("cli")
    editor.should_show_selected("cli", cli_a["name"])
    editor.should_be_loaded("platform").should_be_loaded("premium_models")

    # Step 4
    editor.hold("cli")
    row_dialog.open_for_user(email)
    row_dialog.should_be_open_with_category_rows()
    row_dialog.should_be_loading("cli")
    row_dialog.should_show_selected("cli", cli_a["name"])
    row_dialog.should_be_loaded("platform")
    row_dialog.should_show_selected("platform", platform_a["name"])
    row_dialog.should_be_loaded("premium_models")
    row_dialog.should_show_budget_or_none(
        "premium_models", scene.stored_budget_name(email, "premium_models")
    )

    # Step 5
    row_dialog.release("cli")
    row_dialog.close_without_saving()
    row_dialog.fail("cli")
    row_dialog.open_for_user(email)
    row_dialog.should_show_failed("cli")
    row_dialog.should_show_selected("cli", cli_a["name"])
    row_dialog.should_be_loaded("platform")
    row_dialog.should_be_loaded("premium_models")


@pytest.mark.budget
@pytest.mark.ui
def test_group2_loading_retry_reopen_and_save_availability_of_single_user_surfaces(
    assign_user_budgets_dialog, assign_budgets_scene, user_budgets_editor
):
    # @case assign-budgets-loading_TC_009
    """
    TC-009 coverage: steps 6-17
    catches: a single-user editor or row action whose Retry, Cancel then Edit or reopen
    reloads more than the failed CLI category (or not exactly once), shows no spinner or
    error with Retry for the CLI row, or a Save that ignores whether a category has loaded.
    """
    # Steps (no name or ID is asserted in a pending or failed state):
    # 6. Reload, fail CLI, User Details > Edit: error with Retry, others loaded, Save enabled
    # 7. Retry while CLI fails: error again, one new CLI request, no other request
    # 8. CLI passes but held, Retry: CLI spinner only, one new CLI request
    # 9. Release CLI: loaded, the NAME shown, counts unchanged
    # 10. Reload, fail CLI, Edit, Cancel, hold CLI, Edit again: spinner, one request, Save enabled
    # 11. Release CLI: loaded, the NAME shown, no error
    # 12. Reload, fail CLI, row action, close, hold CLI, reopen: spinner, one request, Save enabled
    # 13. Release, close, reload, fail CLI, row action, hold CLI, Retry: spinner only, one request
    # 14. Release CLI: loaded, the NAME shown, counts unchanged
    # 15. Reload, hold all three, row action: three spinners, Save disabled
    # 16. Release Platform: loaded, Save enabled, then release the others: all loaded
    # 17. Close; User Details: the stored budget ids, nothing saved
    scene = assign_budgets_scene
    platform_a = scene.create_budget("platform", "a")
    cli_a = scene.create_budget("cli", "a")
    email, user_id = scene.create_user("editor")
    scene.assign(user_id, "platform", platform_a["budget_id"])
    scene.assign(user_id, "cli", cli_a["budget_id"])
    premium_id = scene.stored_budget_ids(email).get("premium_models")
    expected_ids = {
        "platform": platform_a["budget_id"],
        "cli": cli_a["budget_id"],
        "premium_models": premium_id,
    }
    editor = user_budgets_editor
    row_dialog = assign_user_budgets_dialog.share_interception_of(editor)

    # Step 6
    editor.intercept_budget_requests().fail("cli")
    editor.open_details(email)
    editor.click_edit()
    editor.should_show_editor()
    editor.should_show_failed("cli")
    editor.should_be_loaded("platform").should_be_loaded("premium_models")
    editor.should_have_save_enabled()

    # Step 7
    editor.reset_counts()
    editor.click_retry_and_wait_for_answer("cli")
    editor.should_show_failed("cli")
    editor.should_have_requested("cli", 1)
    editor.should_have_requested("platform", 0)
    editor.should_have_requested("premium_models", 0)

    # Step 8
    editor.hold("cli")
    editor.reset_counts()
    editor.click_retry("cli")
    editor.should_be_loading("cli")
    editor.should_be_loaded("platform").should_be_loaded("premium_models")
    editor.settle()
    editor.should_have_requested("cli", 1)
    editor.should_have_requested("platform", 0)
    editor.should_have_requested("premium_models", 0)

    # Step 9
    editor.release("cli")
    editor.should_be_loaded("cli")
    editor.should_show_selected("cli", cli_a["name"])
    editor.settle()
    editor.should_have_requested("cli", 1)
    editor.should_have_requested("platform", 0)
    editor.should_have_requested("premium_models", 0)

    # Step 10
    editor.fail("cli")
    editor.open_details(email)
    editor.click_edit()
    editor.should_show_failed("cli")
    editor.cancel_edit()
    editor.hold("cli")
    editor.reset_counts()
    editor.click_edit()
    editor.should_show_editor()
    editor.should_be_loading("cli")
    editor.should_be_loaded("platform").should_be_loaded("premium_models")
    editor.should_have_save_enabled()
    editor.settle()
    editor.should_have_requested("cli", 1)

    # Step 11
    editor.release("cli")
    editor.should_be_loaded("cli")
    editor.should_show_selected("cli", cli_a["name"])

    # Step 12
    editor.fail("cli")
    row_dialog.open_for_user(email)
    row_dialog.should_show_failed("cli")
    row_dialog.close_without_saving()
    row_dialog.hold("cli")
    row_dialog.reset_counts()
    row_dialog.reopen()
    row_dialog.should_be_loading("cli")
    row_dialog.should_be_loaded("platform")
    row_dialog.should_be_loaded("premium_models")
    row_dialog.should_have_save_enabled()
    row_dialog.settle()
    row_dialog.should_have_requested("cli", 1)

    # Step 13
    row_dialog.release("cli")
    row_dialog.close_without_saving()
    row_dialog.fail("cli")
    row_dialog.open_for_user(email)
    row_dialog.should_show_failed("cli")
    row_dialog.hold("cli")
    row_dialog.reset_counts()
    row_dialog.click_retry("cli")
    row_dialog.should_be_loading("cli")
    row_dialog.should_be_loaded("platform")
    row_dialog.should_be_loaded("premium_models")
    row_dialog.settle()
    row_dialog.should_have_requested("cli", 1)
    row_dialog.should_have_requested("platform", 0)
    row_dialog.should_have_requested("premium_models", 0)

    # Step 14
    row_dialog.release("cli")
    row_dialog.should_be_loaded("cli")
    row_dialog.should_show_selected("cli", cli_a["name"])
    row_dialog.settle()
    row_dialog.should_have_requested("cli", 1)
    row_dialog.should_have_requested("platform", 0)
    row_dialog.should_have_requested("premium_models", 0)

    # Step 15
    row_dialog.hold("platform", "cli", "premium_models")
    row_dialog.open_for_user(email)
    row_dialog.should_be_loading_on_every_row()
    row_dialog.should_have_save_disabled()

    # Step 16
    row_dialog.release("platform")
    row_dialog.should_be_loaded("platform")
    row_dialog.should_be_loading("cli")
    row_dialog.should_be_loading("premium_models")
    row_dialog.should_have_save_enabled()
    row_dialog.release("cli", "premium_models")
    row_dialog.should_be_loaded_on_every_row()

    # Step 17
    row_dialog.close_without_saving()
    editor.open_details(email)
    editor.should_show_assignments(expected_ids)
    stored = scene.stored_budget_ids(email)
    assert_that(
        stored,
        has_entries(
            platform=platform_a["budget_id"],
            cli=cli_a["budget_id"],
        ),
    )
    assert_that(stored.get("premium_models"), equal_to(premium_id))
