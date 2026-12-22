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

"""UI tests for the save semantics of the Assign Budgets dialogs (Users management).

The bulk dialog starts without current assignments: Save applies every loaded category as
shown, so an untouched 'No budget' clears the stored budget. The single-user dialog (row
action) and the User Details editor start from the user's current budgets and keep them.
Stored assignments are read back through the admin users API and in User Details.

Suite: assign-budgets-loading

assign-budgets-loading/TC-004 coverage: steps 1-10
assign-budgets-loading/TC-005 coverage: steps 1-9
"""

import pytest
from hamcrest import assert_that, equal_to, has_entries, none

# Setup remark: the budgets are created through the admin API (TC-004 steps 1-3, TC-005 step 1)
# and checked as stored, so the Create Budget dialog and the budgets table are not exercised.


@pytest.mark.budget
@pytest.mark.ui
def test_bulk_save_applies_loaded_categories_and_clears_untouched_no_budget(
    assign_budgets_dialog, assign_budgets_scene, user_budgets_editor
):
    # @case assign-budgets-loading_TC_004
    """
    TC-004 coverage: steps 1-10
    catches: a bulk Save that keeps or drops the picked budget of a loaded category, or that
    leaves an untouched 'No budget' category on its old budget instead of clearing it.
    """
    # Steps:
    # 1-3. Create two Platform budgets and one CLI budget
    # 4. Open Assign Budgets for the user; all three lists have loaded
    # 5. Pick Platform A and CLI A, Save
    # 6. The stored assignments (and User Details) show Platform A and CLI A
    # 7. Reopen: Platform lists only Platform budgets, pick Platform B; CLI shows No budget
    # 8. Close without Save: stored assignments are still Platform A and CLI A
    # 9. Reopen, pick Platform B, leave CLI on No budget, Save
    # 10. Stored assignments (and User Details after a fresh load): Platform B, no CLI budget
    scene = assign_budgets_scene
    platform_a = scene.create_budget("platform", "a")
    platform_b = scene.create_budget("platform", "b")
    cli_a = scene.create_budget("cli", "a")
    email, _ = scene.create_user("apply")
    dialog = assign_budgets_dialog
    editor = user_budgets_editor

    # Steps 1-3
    budgets = [platform_a, platform_b, cli_a]
    categories = {
        platform_a["budget_id"]: "platform",
        platform_b["budget_id"]: "platform",
        cli_a["budget_id"]: "cli",
    }
    assert_that(scene.stored_categories(budgets), equal_to(categories))
    after_save = {"platform": platform_a["budget_id"], "cli": cli_a["budget_id"]}
    after_clear = {"platform": platform_b["budget_id"], "cli": None}

    # Step 4
    dialog.open_for_users(scene.token, [email])
    dialog.should_be_open_with_category_rows()
    dialog.should_show_loaded_list_on_every_row()

    # Step 5
    dialog.select_budget("platform", platform_a["name"])
    dialog.select_budget("cli", cli_a["name"])
    dialog.save()
    dialog.should_show_update_toast(1)
    dialog.should_be_closed()

    # Step 6
    assert_that(scene.stored_budget_ids(email), has_entries(after_save))
    editor.open_details(email)
    editor.should_show_assignments(after_save)

    # Step 7
    dialog.open_for_users(scene.token, [email])
    dialog.should_show_loaded_list_on_every_row()
    dialog.should_offer_budget("platform", platform_a["name"])
    dialog.should_offer_budget("platform", platform_b["name"])
    dialog.should_not_offer_budget("platform", cli_a["name"])
    dialog.select_budget("platform", platform_b["name"])
    dialog.should_show_selected("platform", platform_b["name"])
    dialog.should_show_no_budget("cli")

    # Step 8
    dialog.close_without_saving()
    assert_that(scene.stored_budget_ids(email), has_entries(after_save))
    editor.open_details(email)
    editor.should_show_assignments(after_save)

    # Step 9
    dialog.open_for_users(scene.token, [email])
    dialog.should_show_loaded_list_on_every_row()
    dialog.select_budget("platform", platform_b["name"])
    dialog.should_show_no_budget("cli")
    dialog.wait_for_toast_to_go()
    dialog.save()
    dialog.should_show_update_toast(1)
    dialog.should_be_closed()

    # Step 10
    stored = scene.stored_budget_ids(email)
    assert_that(stored["platform"], equal_to(platform_b["budget_id"]))
    assert_that(stored.get("cli"), none())
    editor.open_details(email)
    editor.should_show_assignments(after_clear)


@pytest.mark.budget
@pytest.mark.ui
def test_single_user_editor_and_row_action_keep_current_budgets_and_save_one_user(
    assign_budgets_dialog,
    assign_user_budgets_dialog,
    assign_budgets_scene,
    user_budgets_editor,
):
    # @case assign-budgets-loading_TC_005
    """
    TC-005 coverage: steps 1-9
    catches: the single-user editor or row action starting without the user's current
    budgets (so an untouched loaded category is cleared on Save), or a single-user Save that
    reaches the other user.
    """
    # Steps:
    # 1. Create Platform A and B, CLI A, Premium models A
    # 2. Bulk-assign Platform A, CLI A, Premium A to both users
    # 3. User Details of the target user: the three budgets, read-only
    # 4. Edit: each list, once loaded, shows the current budget
    # 5. Cancel: the read-only table shows the same budgets
    # 6. Row action 'Assign budgets': titled with the e-mail, rows loaded, current budgets
    # 7. Pick Platform B, Save: toast 'User budgets updated successfully'
    # 8. User Details of the target user: Platform B, CLI A, Premium A (kept)
    # 9. User Details of the other user: Platform A, CLI A, Premium A (unchanged)
    scene = assign_budgets_scene
    platform_a = scene.create_budget("platform", "a")
    platform_b = scene.create_budget("platform", "b")
    cli_a = scene.create_budget("cli", "a")
    premium_a = scene.create_budget("premium_models", "a")
    single, _ = scene.create_user("single")
    other, _ = scene.create_user("other")
    bulk = assign_budgets_dialog
    row_dialog = assign_user_budgets_dialog
    editor = user_budgets_editor
    ids_a = {
        "platform": platform_a["budget_id"],
        "cli": cli_a["budget_id"],
        "premium_models": premium_a["budget_id"],
    }
    names_a = {
        "platform": platform_a["name"],
        "cli": cli_a["name"],
        "premium_models": premium_a["name"],
    }

    # Step 1
    budgets = [platform_a, platform_b, cli_a, premium_a]
    categories = {
        platform_a["budget_id"]: "platform",
        platform_b["budget_id"]: "platform",
        cli_a["budget_id"]: "cli",
        premium_a["budget_id"]: "premium_models",
    }
    assert_that(scene.stored_categories(budgets), equal_to(categories))

    # Step 2
    bulk.open_for_users(scene.token, [single, other])
    bulk.should_show_loaded_list_on_every_row()
    bulk.select_budget("platform", platform_a["name"])
    bulk.select_budget("cli", cli_a["name"])
    bulk.select_budget("premium_models", premium_a["name"])
    bulk.save()
    bulk.should_show_update_toast(2)
    bulk.should_be_closed()

    # Step 3
    editor.open_details(single)
    editor.should_show_assignments(ids_a)

    # Step 4
    editor.click_edit()
    editor.should_show_editor()
    editor.should_show_loaded_list_on_every_row()
    editor.should_show_selected_budgets(names_a)

    # Step 5
    editor.cancel_edit()
    editor.should_show_assignments(ids_a)

    # Step 6
    row_dialog.open_for_user(single)
    row_dialog.should_be_open_with_category_rows()
    row_dialog.should_show_loaded_list_on_every_row()
    row_dialog.should_show_selected_budgets(names_a)

    # Step 7
    row_dialog.select_budget("platform", platform_b["name"])
    row_dialog.wait_for_toast_to_go()
    row_dialog.save()
    row_dialog.should_show_user_budgets_toast()
    row_dialog.should_be_closed()

    # Step 8
    expected_single = {**ids_a, "platform": platform_b["budget_id"]}
    assert_that(scene.stored_budget_ids(single), has_entries(expected_single))
    editor.open_details(single)
    editor.should_show_assignments(expected_single)

    # Step 9
    assert_that(scene.stored_budget_ids(other), has_entries(ids_a))
    editor.open_details(other)
    editor.should_show_assignments(ids_a)
