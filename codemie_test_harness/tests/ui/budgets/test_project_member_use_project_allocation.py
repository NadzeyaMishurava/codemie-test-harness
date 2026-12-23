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

"""UI test: 'Use project allocation' in the member Budget Override modal restores the project allocation."""

import pytest
from hamcrest import assert_that, equal_to, is_not

from codemie_test_harness.tests.test_data.budget_member_override_test_data import (
    MEMBER_OVERRIDE_MAX,
    MEMBER_OVERRIDE_SOFT,
)
from codemie_test_harness.tests.ui.test_data.budget_member_override_ui_test_data import (
    MEMBER_OVERRIDE_EDITED_MAX,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_members_budget_section import (
    ProjectMembersBudgetSection,
)
from codemie_test_harness.tests.utils.admin_project_budget_group_utils import (
    AdminProjectBudgetGroupUtils,
)
from codemie_test_harness.tests.utils.admin_project_budget_utils import (
    AdminProjectBudgetUtils,
)

# Project shares in percent; a member override has to fit inside its category's share.
GROUP_WITH_PREMIUM_SHARE = {"platform": 45.0, "cli": 40.0, "premium_models": 15.0}
GROUP_PLATFORM_AND_CLI = {"platform": 60.0, "cli": 40.0}
CLI_OVERRIDE_MAX = 30.0
CLI_OVERRIDE_SOFT = 10.0
# Typed after the reset: above the pre-click override and inside the platform share.
EDITED_PLATFORM_HARD = 50.0


@pytest.fixture
def member_with_platform_and_cli_overrides(
    project_admin_setup, project_admin_setup_client, member_override_ui_ready
):
    """The member holds fixed Platform and CLI overrides that differ from every project limit.

    Returns:
        tuple: (budget_ids by category, member_id, member_email, budget_utils).
    """
    _, group_id, _, _ = project_admin_setup
    member_email, _, member_id = member_override_ui_ready
    group_utils = AdminProjectBudgetGroupUtils(project_admin_setup_client)
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)

    group_utils.update_group(group_id, GROUP_PLATFORM_AND_CLI)
    budget_ids = AdminProjectBudgetUtils.budget_ids_by_category(
        group_utils.get_group(group_id)
    )
    overrides = {
        "platform": (MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT),
        "cli": (CLI_OVERRIDE_MAX, CLI_OVERRIDE_SOFT),
    }
    for category, (hard, soft) in overrides.items():
        budget_utils.override_member(budget_ids[category], member_id, hard, soft)
        assert_that(
            budget_utils.get_member_allocation(budget_ids[category], member_id)[
                "allocation_mode"
            ],
            equal_to("fixed"),
            f"Precondition: the member must hold a fixed {category} override",
        )
    return budget_ids, member_id, member_email, budget_utils


# @case remove-reset-budget-usage_TC_003
@pytest.mark.budget
@pytest.mark.ui
def test_use_project_allocation_clears_member_override(
    page,
    project_admin_setup,
    project_admin_setup_client,
    member_override_ui_ready,
    platform_budget_id,
):
    project_name, _, _, _ = project_admin_setup
    member_email, _, member_id = member_override_ui_ready
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)
    budget_utils.override_member(
        platform_budget_id, member_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, member_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "Precondition: the member must hold a fixed override",
    )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.should_show_fixed_allocation_marker(member_email)

    modal = members.open_override_modal(member_email)
    modal.use_project_allocation()
    modal.should_mark_category_as_using_project_allocation()
    modal.save_override()

    modal.should_be_closed()
    members.should_not_show_error_notification()
    members.should_not_show_fixed_allocation_marker(member_email)
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, member_id)[
            "allocation_mode"
        ],
        is_not(equal_to("fixed")),
        "Saving 'Use project allocation' must clear the fixed override",
    )


# @case remove-reset-budget-usage_TC_008
# @case single-use-project-allocation-action_TC_001
@pytest.mark.budget
@pytest.mark.ui
def test_use_project_allocation_is_one_staged_action_for_all_overridden_categories(
    page,
    project_admin_setup,
    project_admin_setup_client,
    member_override_ui_ready,
):
    # Steps:
    # 1. The group gets Platform, CLI and Premium Models shares; the member overrides
    #    Platform and CLI and keeps the Premium Models share.
    # 2. Open the member's popup: one 'Use project allocation' action, left of Cancel and Save.
    # 3. Click it: all three categories show the project values, Premium Models included.
    # 4. Cancel: the saved overrides stay.
    project_name, group_id, _, _ = project_admin_setup
    member_email, _, member_id = member_override_ui_ready
    group_utils = AdminProjectBudgetGroupUtils(project_admin_setup_client)
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)

    # Step 1: shares and overrides
    group_utils.update_group(group_id, GROUP_WITH_PREMIUM_SHARE)
    budget_ids = AdminProjectBudgetUtils.budget_ids_by_category(
        group_utils.get_group(group_id)
    )
    for category in ("platform", "cli"):
        budget_utils.override_member(
            budget_ids[category], member_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
        )
        assert_that(
            budget_utils.get_member_allocation(budget_ids[category], member_id)[
                "allocation_mode"
            ],
            equal_to("fixed"),
            f"Precondition: the member must hold a fixed {category} override",
        )
    premium_allocation = budget_utils.get_member_allocation(
        budget_ids["premium_models"], member_id
    )
    assert_that(
        premium_allocation["allocation_mode"],
        is_not(equal_to("fixed")),
        "Precondition: the member must hold no premium_models override",
    )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    # Step 2: open the popup, check the single action and its place
    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.should_show_fixed_allocation_marker_for(member_email, "CLI")

    modal = members.open_override_modal_from_category(member_email, "CLI")
    modal.should_offer_single_use_project_allocation()
    modal.should_place_use_project_allocation_left_of_cancel_and_save()
    modal.should_show_category_limits(
        "premium_models",
        premium_allocation["allocated_max_budget"],
        premium_allocation["allocated_soft_budget"],
    )

    # Step 3: click and check every category
    modal.use_project_allocation()

    modal.should_mark_category_as_using_project_allocation()
    modal.should_note_reset_on_save_of("Platform and CLI")
    for category in ("platform", "cli"):
        project_budget = budget_utils.get_budget(budget_ids[category])
        modal.should_show_category_limits(
            category, project_budget["max_budget"], project_budget["soft_budget"]
        )
    modal.should_show_category_limits(
        "premium_models",
        premium_allocation["allocated_max_budget"],
        premium_allocation["allocated_soft_budget"],
    )
    # Step 4: Cancel
    # Nothing is saved on click: Cancel must leave both overrides in place.
    modal.cancel()
    modal.should_be_closed()
    assert_that(
        budget_utils.get_member_allocation(budget_ids["platform"], member_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "Cancel must leave the platform override saved",
    )
    assert_that(
        budget_utils.get_member_allocation(budget_ids["cli"], member_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "Cancel must leave the cli override saved",
    )


# @case remove-reset-budget-usage_TC_008
@pytest.mark.budget
@pytest.mark.ui
def test_use_project_allocation_resets_every_override_and_an_edit_keeps_one(
    page,
    project_admin_setup,
    project_admin_setup_client,
    member_override_ui_ready,
):
    """One footer action resets every overridden category; typing a limit into one
    of them keeps that category overridden while the others stay reset."""
    project_name, group_id, _, _ = project_admin_setup
    member_email, _, member_id = member_override_ui_ready
    group_utils = AdminProjectBudgetGroupUtils(project_admin_setup_client)
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)

    group_utils.update_group(group_id, {"platform": 60.0, "cli": 40.0})
    budget_ids = AdminProjectBudgetUtils.budget_ids_by_category(
        group_utils.get_group(group_id)
    )
    for category in ("platform", "cli"):
        budget_utils.override_member(
            budget_ids[category], member_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
        )
        assert_that(
            budget_utils.get_member_allocation(budget_ids[category], member_id)[
                "allocation_mode"
            ],
            equal_to("fixed"),
            f"Precondition: the member must hold a fixed {category} override",
        )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.should_show_fixed_allocation_marker_for(member_email, "CLI")

    modal = members.open_override_modal_from_category(member_email, "CLI")
    modal.should_offer_single_use_project_allocation()
    modal.use_project_allocation()

    modal.should_mark_category_as_using_project_allocation()
    modal.should_note_reset_on_save_of("Platform and CLI")

    modal.set_hard_limit_for("CLI", MEMBER_OVERRIDE_EDITED_MAX)
    modal.should_note_reset_on_save_of("Platform")
    modal.should_mark_category_as_using_project_allocation()
    # Nothing is saved: the pre-save UI state is the whole contract under test.
    modal.cancel()
    modal.should_be_closed()


@pytest.mark.budget
@pytest.mark.ui
def test_use_project_allocation_without_saved_override_follows_unsaved_changes(
    page,
    project_admin_setup,
    project_admin_setup_client,
    member_override_ui_ready,
    platform_budget_id,
):
    project_name, _, _, _ = project_admin_setup
    member_email, _, member_id = member_override_ui_ready
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)
    allocation = budget_utils.get_member_allocation(platform_budget_id, member_id)
    assert_that(
        allocation["allocation_mode"],
        is_not(equal_to("fixed")),
        "Precondition: the member must have no saved override",
    )
    # Expected limits come from the API, not from the screen under test.
    project_hard = allocation["allocated_max_budget"]
    project_soft = allocation["allocated_soft_budget"]
    assert_that(
        project_hard,
        is_not(equal_to(MEMBER_OVERRIDE_MAX)),
        "The unsaved hard limit must differ from the project allocation",
    )
    assert_that(
        project_soft,
        is_not(equal_to(MEMBER_OVERRIDE_SOFT)),
        "The unsaved soft limit must differ from the project allocation",
    )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    modal = members.open_override_modal(member_email)
    modal.should_show_limits(project_hard, project_soft)
    modal.should_offer_disabled_use_project_allocation()

    modal.set_hard_limit(MEMBER_OVERRIDE_MAX)
    modal.set_soft_limit(MEMBER_OVERRIDE_SOFT)
    modal.should_enable_use_project_allocation()

    modal.use_project_allocation()
    modal.should_show_limits(project_hard, project_soft)
    # Nothing is saved: the member still has no override.
    modal.cancel()
    modal.should_be_closed()
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, member_id)[
            "allocation_mode"
        ],
        is_not(equal_to("fixed")),
        "Discarding unsaved limits must not create an override",
    )


# @case single-use-project-allocation-action_TC_003
@pytest.mark.budget
@pytest.mark.ui
def test_edit_after_use_project_allocation_saves_the_category_as_a_normal_override(
    page,
    project_admin_setup,
    member_with_platform_and_cli_overrides,
):
    # Steps:
    # 1. Open the member's popup and click 'Use project allocation'.
    # 2. Type a new Platform hard limit: Platform shows it, CLI keeps the project values.
    # 3. Save Override: Platform is a fixed override with the typed limit, CLI is not fixed.
    project_name, _, _, _ = project_admin_setup
    budget_ids, member_id, member_email, budget_utils = (
        member_with_platform_and_cli_overrides
    )
    platform_project = budget_utils.get_budget(budget_ids["platform"])
    cli_project = budget_utils.get_budget(budget_ids["cli"])
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    # Step 1: open the popup and reset
    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.should_show_fixed_allocation_marker_for(member_email, "CLI")
    modal = members.open_override_modal_from_category(member_email, "CLI")
    modal.use_project_allocation()
    modal.should_mark_category_as_using_project_allocation()

    # Step 2: edit Platform after the reset
    modal.set_category_hard_limit("platform", EDITED_PLATFORM_HARD)
    modal.should_show_category_limits(
        "platform", EDITED_PLATFORM_HARD, platform_project["soft_budget"]
    )
    modal.should_show_category_limits(
        "cli", cli_project["max_budget"], cli_project["soft_budget"]
    )

    # Step 3: save
    modal.save_override()

    modal.should_be_closed()
    members.should_not_show_error_notification()
    platform_allocation = budget_utils.get_member_allocation(
        budget_ids["platform"], member_id
    )
    assert_that(
        platform_allocation["allocation_mode"],
        equal_to("fixed"),
        "An edit after the reset must save Platform as a fixed override",
    )
    assert_that(
        platform_allocation["allocated_max_budget"],
        equal_to(EDITED_PLATFORM_HARD),
        "Platform must keep the typed hard limit",
    )
    assert_that(
        budget_utils.get_member_allocation(budget_ids["cli"], member_id)[
            "allocation_mode"
        ],
        is_not(equal_to("fixed")),
        "CLI was reset and not edited: its override must be cleared",
    )


# @case single-use-project-allocation-action_TC_006
@pytest.mark.budget
@pytest.mark.ui
def test_undo_after_use_project_allocation_restores_the_pre_click_limits(
    page,
    project_admin_setup,
    member_with_platform_and_cli_overrides,
):
    # Steps:
    # 1. Open the member's popup: Platform and CLI show their override limits.
    # 2. Click 'Use project allocation': both show the project limits, the action reads 'Undo'.
    # 3. Click 'Undo': both show the override limits again, the action reads 'Use project allocation'.
    project_name, _, _, _ = project_admin_setup
    budget_ids, _, member_email, budget_utils = member_with_platform_and_cli_overrides
    platform_project = budget_utils.get_budget(budget_ids["platform"])
    cli_project = budget_utils.get_budget(budget_ids["cli"])
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    # Step 1: open the popup
    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.should_show_fixed_allocation_marker_for(member_email, "CLI")
    modal = members.open_override_modal_from_category(member_email, "CLI")
    modal.should_show_category_limits(
        "platform", MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    modal.should_show_category_limits("cli", CLI_OVERRIDE_MAX, CLI_OVERRIDE_SOFT)

    # Step 2: reset
    modal.use_project_allocation()

    modal.should_mark_category_as_using_project_allocation()
    modal.should_show_category_limits(
        "platform", platform_project["max_budget"], platform_project["soft_budget"]
    )
    modal.should_show_category_limits(
        "cli", cli_project["max_budget"], cli_project["soft_budget"]
    )

    # Step 3: undo
    modal.undo_project_allocation()

    modal.should_offer_single_use_project_allocation()
    modal.should_show_category_limits(
        "platform", MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    modal.should_show_category_limits("cli", CLI_OVERRIDE_MAX, CLI_OVERRIDE_SOFT)
