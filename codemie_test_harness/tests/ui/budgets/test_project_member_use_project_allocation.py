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
from hamcrest import assert_that, close_to, equal_to, is_not

from codemie_test_harness.tests.test_data.budget_member_override_test_data import (
    MEMBER_OVERRIDE_MAX,
    MEMBER_OVERRIDE_SOFT,
)
from codemie_test_harness.tests.ui.test_data.budget_member_override_ui_test_data import (
    ALL_CATEGORIES_FIRST_OVERRIDES,
    ALL_CATEGORIES_SECOND_OVERRIDES,
    ENFORCED_PREVIEW,
    ENFORCEMENT_STATE_IDS,
    ENFORCEMENT_STATES,
    MEMBER_OVERRIDE_EDITED_MAX,
    MEMBERS_PAGE_CATEGORY_LABELS,
    NOT_ENFORCED_PREVIEW,
    TICKET_FIRST_OVERRIDES,
    TICKET_OTHER_MEMBERS_BEFORE_RESET,
    TICKET_PLATFORM_SHARE,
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

# Project limits (hard, soft) of the two-member scenarios: the project admin and the member
# share every category, and a member override has to fit inside its category's limits. The
# hard limits are the former shares of a group total of 100.
GROUP_WITH_PREMIUM_SHARE = {
    "platform": (45.0, 36.0),
    "cli": (40.0, 32.0),
    "premium_models": (15.0, 12.0),
}
GROUP_PLATFORM_AND_CLI = {"platform": (60.0, 48.0), "cli": (40.0, 32.0)}
# What 'Use project allocation' previews with enforcement on: the limit split between the
# member and the project admin (nobody else holds an override), floored to cents.
PREMIUM_SHARE_ENFORCED_PREVIEW = {"platform": (22.5, 18.0), "cli": (20.0, 16.0)}
PLATFORM_AND_CLI_ENFORCED_PREVIEW = {"platform": (30.0, 24.0), "cli": (20.0, 16.0)}
CLI_OVERRIDE_MAX = 30.0
CLI_OVERRIDE_SOFT = 10.0
# Typed after the reset: above the pre-click override and inside the platform share.
EDITED_PLATFORM_HARD = 50.0


@pytest.fixture
def member_with_platform_and_cli_overrides(
    project_admin_setup_client,
    member_override_ui_ready,
    project_admin_id,
    set_budget_group_limits,
):
    """The member holds fixed Platform and CLI overrides that differ from every project limit.

    The project admin and the member are the two members sharing each budget, so the member's
    share after a reset is half of the limit (``PLATFORM_AND_CLI_ENFORCED_PREVIEW``).

    Returns:
        tuple: (budget_ids by category, member_id, member_email, budget_utils).
    """
    member_email, _, member_id = member_override_ui_ready
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)

    budget_ids = set_budget_group_limits(
        GROUP_PLATFORM_AND_CLI, [project_admin_id, member_id]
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
@pytest.mark.parametrize("enforced", ENFORCEMENT_STATES, ids=ENFORCEMENT_STATE_IDS)
def test_use_project_allocation_is_one_staged_action_for_all_overridden_categories(
    page,
    project_admin_setup,
    project_admin_setup_client,
    member_override_ui_ready,
    project_admin_id,
    set_budget_group_limits,
    set_enforcement,
    enforced,
):
    # Steps:
    # 1. The group gets explicit Platform, CLI and Premium Models limits; the member
    #    overrides Platform and CLI and keeps the Premium Models share.
    # 2. Open the member's popup: one 'Use project allocation' action, left of Cancel and Save.
    # 3. Click it: Platform and CLI show the member's share with enforcement on and the
    #    project limits with it off; Premium Models keeps its allocation.
    # 4. Cancel: the saved overrides stay.
    project_name, _, _, _ = project_admin_setup
    member_email, _, member_id = member_override_ui_ready
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)

    # Step 1: limits, overrides and the enforcement state
    budget_ids = set_budget_group_limits(
        GROUP_WITH_PREMIUM_SHARE, [project_admin_id, member_id]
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
    set_enforcement(enforced, budget_ids["premium_models"], project_admin_id)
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
    preview = PREMIUM_SHARE_ENFORCED_PREVIEW if enforced else GROUP_WITH_PREMIUM_SHARE
    for category in ("platform", "cli"):
        modal.should_show_category_limits(category, *preview[category])
    modal.should_show_category_limits(
        "premium_models",
        premium_allocation["allocated_max_budget"],
        premium_allocation["allocated_soft_budget"],
    )
    # Step 4: Cancel
    # Cancel must leave both overrides stored as fixed (stored state only: write requests
    # are not intercepted).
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
    # 2. Type a new Platform hard limit: Platform shows it with the previewed soft
    #    limit, CLI keeps its previewed share.
    # 3. Save Override: Platform is a fixed override with the typed limit, CLI is not fixed.
    project_name, _, _, _ = project_admin_setup
    budget_ids, member_id, member_email, budget_utils = (
        member_with_platform_and_cli_overrides
    )
    platform_preview = PLATFORM_AND_CLI_ENFORCED_PREVIEW["platform"]
    cli_preview = PLATFORM_AND_CLI_ENFORCED_PREVIEW["cli"]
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
        "platform", EDITED_PLATFORM_HARD, platform_preview[1]
    )
    modal.should_show_category_limits("cli", *cli_preview)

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
        platform_allocation["allocated_soft_budget"],
        close_to(platform_preview[1], 0.001),
        "Platform must keep the soft limit previewed after the reset",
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
    # 2. Click 'Use project allocation': both show the member's share, the action reads 'Undo'.
    # 3. Click 'Undo': both show the override limits again, the action reads 'Use project allocation'.
    project_name, _, _, _ = project_admin_setup
    _, _, member_email, _ = member_with_platform_and_cli_overrides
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
    for category, (hard, soft) in PLATFORM_AND_CLI_ENFORCED_PREVIEW.items():
        modal.should_show_category_limits(category, hard, soft)

    # Step 3: undo
    modal.undo_project_allocation()

    modal.should_offer_single_use_project_allocation()
    modal.should_show_category_limits(
        "platform", MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    modal.should_show_category_limits("cli", CLI_OVERRIDE_MAX, CLI_OVERRIDE_SOFT)


def _assert_modes(dataset, user_id, categories, fixed):
    """Check through the API that the user's stored allocation in each category is, or is
    not, fixed. This reads stored state only: it cannot show that no write request was sent.
    """
    expected = equal_to("fixed") if fixed else is_not(equal_to("fixed"))
    for category in categories:
        mode = dataset.budget_utils.get_member_allocation(
            dataset.budget_ids[category], user_id
        )["allocation_mode"]
        assert_that(mode, expected, f"Stored allocation mode in the {category} budget")


def _seed_overrides(dataset, user_id, overrides):
    """Give the user a fixed override in each category of ``overrides``; check it is stored."""
    for category, (hard, soft) in overrides.items():
        dataset.budget_utils.override_member(
            dataset.budget_ids[category], user_id, hard, soft
        )
    _assert_modes(dataset, user_id, overrides, fixed=True)


# Manual cases ST-01, ST-03 (Stage 1 matrix N-S1).
@pytest.mark.budget
@pytest.mark.ui
def test_use_project_allocation_previews_and_persists_the_member_share(
    page,
    project_admin_setup,
    allocation_dataset,
):
    # Steps:
    # 1. The project admin and two members share Platform 300/240; the first member holds a
    #    fixed 50/40 override, so the other two hold 125/100 each. CLI and Premium Models
    #    are not overridden.
    # 2. Open the first member's popup and click 'Use project allocation': Platform shows
    #    100/80, not 300/240; CLI and Premium Models keep their allocations. The stored
    #    allocation of the first member is still fixed (stored state only).
    # 3. Save Override: the Members page shows $100.00 for both members and no override
    #    marker for the first one; its stored allocation is 100/80.
    # 4. Reopen the popup: Platform shows the persisted 100/80, the other categories are
    #    unchanged.
    project_name, _, _, _ = project_admin_setup
    dataset = allocation_dataset
    budget_utils = dataset.budget_utils
    platform_id = dataset.budget_ids["platform"]
    hard, soft = TICKET_PLATFORM_SHARE
    other_hard, other_soft = TICKET_OTHER_MEMBERS_BEFORE_RESET

    # Step 1: the override and the allocations around it
    _seed_overrides(dataset, dataset.first_id, TICKET_FIRST_OVERRIDES)
    for user_id in (dataset.admin_id, dataset.second_id):
        before = budget_utils.get_member_allocation(platform_id, user_id)
        assert_that(
            before["allocated_max_budget"],
            close_to(other_hard, 0.001),
            "Precondition: the hard share of a member without an override",
        )
        assert_that(
            before["allocated_soft_budget"],
            close_to(other_soft, 0.001),
            "Precondition: the soft share of a member without an override",
        )
    unaffected = {
        category: budget_utils.get_member_allocation(
            dataset.budget_ids[category], dataset.first_id
        )
        for category in ("cli", "premium_models")
    }
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    # Step 2: open the popup and reset
    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.should_show_fixed_allocation_marker_for(dataset.first_email, "Platform")
    modal = members.open_override_modal_from_category(dataset.first_email, "Platform")
    modal.use_project_allocation()

    modal.should_mark_category_as_using_project_allocation()
    modal.should_show_category_limits("platform", hard, soft)
    for category, allocation in unaffected.items():
        modal.should_show_category_limits(
            category,
            allocation["allocated_max_budget"],
            allocation["allocated_soft_budget"],
        )
    _assert_modes(dataset, dataset.first_id, ["platform"], fixed=True)

    # Step 3: save
    modal.save_override()

    modal.should_be_closed()
    members.should_not_show_error_notification()
    members.should_not_show_fixed_allocation_marker_for(dataset.first_email, "Platform")
    members.should_show_category_allocated_limit(dataset.first_email, "Platform", hard)
    members.should_show_category_allocated_limit(dataset.second_email, "Platform", hard)
    saved = budget_utils.get_member_allocation(platform_id, dataset.first_id)
    assert_that(
        saved["allocation_mode"],
        is_not(equal_to("fixed")),
        "Saving 'Use project allocation' must clear the fixed override",
    )
    assert_that(saved["allocated_max_budget"], close_to(hard, 0.001))
    assert_that(saved["allocated_soft_budget"], close_to(soft, 0.001))

    # Step 4: reopen and check the persisted values
    reopened = members.open_override_modal_from_category(
        dataset.first_email, "Platform"
    )
    reopened.should_show_category_limits("platform", hard, soft)
    for category, allocation in unaffected.items():
        reopened.should_show_category_limits(
            category,
            allocation["allocated_max_budget"],
            allocation["allocated_soft_budget"],
        )
    reopened.cancel()
    reopened.should_be_closed()


# Manual cases ST-04, ST-05, ST-06, ST-11 (Stage 1 matrix N-S2, N-S3). The soft limit the
# popup shows after reopening with enforcement off is a known baseline behavior and is not
# asserted; with enforcement off only the Members-page hard limit, the removed markers and
# the stored modes are checked after Save.
@pytest.mark.budget
@pytest.mark.ui
@pytest.mark.parametrize("enforced", ENFORCEMENT_STATES, ids=ENFORCEMENT_STATE_IDS)
def test_use_project_allocation_previews_and_saves_every_overridden_category(
    page,
    project_admin_setup,
    allocation_dataset,
    set_enforcement,
    enforced,
):
    # Steps:
    # 1. The first member overrides all three categories, the second member Platform only.
    # 2. Open the first member's popup and click 'Use project allocation': every category
    #    shows the member's share with enforcement on and the project limits with it off.
    #    The stored modes of the first member are still fixed (stored state only).
    # 3. Save Override: the Members page shows the previewed hard limit and no override
    #    marker for the first member; the second member keeps its Platform override.
    # 4. Enforcement on only: the stored allocations and the reopened popup show the
    #    previewed hard and soft limits.
    project_name, _, _, _ = project_admin_setup
    dataset = allocation_dataset
    preview = ENFORCED_PREVIEW if enforced else NOT_ENFORCED_PREVIEW
    categories = list(ALL_CATEGORIES_FIRST_OVERRIDES)

    # Step 1: overrides, then the enforcement state
    _seed_overrides(dataset, dataset.first_id, ALL_CATEGORIES_FIRST_OVERRIDES)
    _seed_overrides(dataset, dataset.second_id, ALL_CATEGORIES_SECOND_OVERRIDES)
    set_enforcement(enforced, dataset.budget_ids["premium_models"], dataset.admin_id)
    _assert_modes(dataset, dataset.first_id, categories, fixed=True)
    _assert_modes(
        dataset, dataset.second_id, ALL_CATEGORIES_SECOND_OVERRIDES, fixed=True
    )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    # Step 2: open the popup and reset
    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    for category in categories:
        members.should_show_fixed_allocation_marker_for(
            dataset.first_email, MEMBERS_PAGE_CATEGORY_LABELS[category]
        )
    modal = members.open_override_modal_from_category(dataset.first_email, "Platform")
    modal.use_project_allocation()

    modal.should_mark_category_as_using_project_allocation()
    for category in categories:
        modal.should_show_category_limits(category, *preview[category])
    _assert_modes(dataset, dataset.first_id, categories, fixed=True)

    # Step 3: save
    modal.save_override()

    modal.should_be_closed()
    members.should_not_show_error_notification()
    for category in categories:
        label = MEMBERS_PAGE_CATEGORY_LABELS[category]
        members.should_not_show_fixed_allocation_marker_for(dataset.first_email, label)
        members.should_show_category_allocated_limit(
            dataset.first_email, label, preview[category][0]
        )
    second_hard, second_soft = ALL_CATEGORIES_SECOND_OVERRIDES["platform"]
    members.should_show_fixed_allocation_marker_for(dataset.second_email, "Platform")
    members.should_show_category_allocated_limit(
        dataset.second_email, "Platform", second_hard
    )
    _assert_modes(dataset, dataset.first_id, categories, fixed=False)
    second = dataset.budget_utils.get_member_allocation(
        dataset.budget_ids["platform"], dataset.second_id
    )
    assert_that(second["allocation_mode"], equal_to("fixed"))
    assert_that(second["allocated_max_budget"], close_to(second_hard, 0.001))
    assert_that(second["allocated_soft_budget"], close_to(second_soft, 0.001))

    # Step 4: persisted values (enforcement on only)
    if enforced:
        for category, (hard, soft) in preview.items():
            stored = dataset.budget_utils.get_member_allocation(
                dataset.budget_ids[category], dataset.first_id
            )
            assert_that(
                stored["allocated_max_budget"],
                close_to(hard, 0.001),
                f"Stored {category} hard limit",
            )
            assert_that(
                stored["allocated_soft_budget"],
                close_to(soft, 0.001),
                f"Stored {category} soft limit",
            )
        reopened = members.open_override_modal_from_category(
            dataset.first_email, "Platform"
        )
        for category, (hard, soft) in preview.items():
            reopened.should_show_category_limits(category, hard, soft)
        reopened.cancel()
        reopened.should_be_closed()
