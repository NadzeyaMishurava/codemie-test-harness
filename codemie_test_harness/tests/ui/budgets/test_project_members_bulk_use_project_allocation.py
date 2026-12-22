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

"""UI tests: 'Use project allocation' in the bulk 'Budget Override — N users' modal.

The bulk modal opens from the Members tab (select members, then Bulk Actions > Override budgets).
Each category card offers 'Use project allocation' when a selected member holds an override in
that category; the change takes effect on 'Save Override'.
"""

import pytest
from hamcrest import assert_that, close_to, equal_to, is_not

from codemie_test_harness.tests.test_data.budget_member_override_test_data import (
    MEMBER_OVERRIDE_MAX,
    MEMBER_OVERRIDE_SOFT,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_members_budget_section import (
    ProjectMembersBudgetSection,
)
from codemie_test_harness.tests.ui.test_data.budget_bulk_override_test_data import (
    BULK_CLI_MEMBER_MAX,
    BULK_CLI_MEMBER_SOFT,
    BULK_CLI_TYPED_HARD_LIMIT,
    BULK_PLATFORM_MEMBER_MAX,
    BULK_PLATFORM_MEMBER_SOFT,
    BULK_SHARE_ADMIN_OVERRIDES,
    BULK_SHARE_ENFORCED_PLATFORM_PREVIEW,
    BULK_SHARE_FIRST_OVERRIDES,
    BULK_SHARE_SECOND_OVERRIDES,
    BULK_TWO_CATEGORY_DISTRIBUTION,
    BULK_UNDO_PREVIEW,
    BULK_UNDO_PROJECT_LIMITS,
    bulk_saved_toast,
)
from codemie_test_harness.tests.ui.test_data.budget_member_override_ui_test_data import (
    ENFORCEMENT_STATE_IDS,
    ENFORCEMENT_STATES,
    NOT_ENFORCED_PREVIEW,
)
from codemie_test_harness.tests.utils.admin_project_budget_group_utils import (
    AdminProjectBudgetGroupUtils,
)
from codemie_test_harness.tests.utils.admin_project_budget_utils import (
    AdminProjectBudgetUtils,
)


# @case bulk-override-use-project-allocation_TC_001
@pytest.mark.budget
@pytest.mark.ui
def test_bulk_use_project_allocation_clears_override_of_every_selected_member(
    page,
    project_admin_setup,
    project_admin_setup_client,
    two_member_override_ui_ready,
    platform_budget_id,
):
    project_name, _, _, _ = project_admin_setup
    (first_email, _, first_id), (second_email, _, second_id) = (
        two_member_override_ui_ready
    )
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)
    budget_utils.override_member(
        platform_budget_id, first_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    budget_utils.override_member(
        platform_budget_id, second_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, first_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "Precondition: the first member must hold a fixed override",
    )
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, second_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "Precondition: the second member must hold a fixed override",
    )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.should_show_fixed_allocation_marker(first_email)
    members.should_show_fixed_allocation_marker(second_email)

    members.select_members(first_email, second_email)
    bulk_modal = members.open_bulk_override_modal(2)
    bulk_modal.should_offer_use_project_allocation_for("Platform")
    bulk_modal.use_project_allocation_for("Platform")
    bulk_modal.save_override()

    bulk_modal.should_show_saved_toast(bulk_saved_toast(2))
    bulk_modal.should_be_closed()
    members.should_not_show_fixed_allocation_marker(first_email)
    members.should_not_show_fixed_allocation_marker(second_email)
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, first_id)[
            "allocation_mode"
        ],
        is_not(equal_to("fixed")),
        "Saving 'Use project allocation' must clear the first member's fixed override",
    )
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, second_id)[
            "allocation_mode"
        ],
        is_not(equal_to("fixed")),
        "Saving 'Use project allocation' must clear the second member's fixed override",
    )


# @case bulk-override-use-project-allocation_TC_002
@pytest.mark.budget
@pytest.mark.ui
def test_bulk_use_project_allocation_leaves_unselected_members_unchanged(
    page,
    project_admin_setup,
    project_admin_setup_client,
    two_member_override_ui_ready,
    platform_budget_id,
):
    project_name, _, _, _ = project_admin_setup
    (first_email, _, first_id), (second_email, _, second_id) = (
        two_member_override_ui_ready
    )
    admin_id = project_admin_setup_client.users.about_me().user_id
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)
    budget_utils.override_member(
        platform_budget_id, first_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    budget_utils.override_member(
        platform_budget_id, admin_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    second_before = budget_utils.get_member_allocation(platform_budget_id, second_id)
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, first_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "Precondition: the first member must hold a fixed override",
    )
    assert_that(
        second_before["allocation_mode"],
        is_not(equal_to("fixed")),
        "Precondition: the second member must hold no override",
    )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.select_members(first_email, second_email)
    bulk_modal = members.open_bulk_override_modal(2)
    bulk_modal.should_offer_use_project_allocation_for("Platform")
    bulk_modal.use_project_allocation_for("Platform")
    bulk_modal.save_override()

    bulk_modal.should_show_saved_toast(bulk_saved_toast(2))
    bulk_modal.should_be_closed()
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, first_id)[
            "allocation_mode"
        ],
        is_not(equal_to("fixed")),
        "The selected member's fixed override must be cleared",
    )
    second_after = budget_utils.get_member_allocation(platform_budget_id, second_id)
    assert_that(
        second_after["allocation_mode"],
        equal_to(second_before["allocation_mode"]),
        "The second member, who held no override, must keep its allocation mode",
    )
    # Finding: clearing the first member's override makes the backend recompute the hard limit
    # of every equal-share member, including the selected second member, so its limit is not
    # asserted here. Only its override state is checked.
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, admin_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "The project admin, who is not selected, must keep the fixed override",
    )


# @case bulk-override-use-project-allocation_TC_004
@pytest.mark.budget
@pytest.mark.ui
def test_bulk_modal_offers_no_use_project_allocation_without_overrides(
    page,
    project_admin_setup,
    project_admin_setup_client,
    two_member_override_ui_ready,
    platform_budget_id,
):
    project_name, _, _, _ = project_admin_setup
    (first_email, _, first_id), (second_email, _, second_id) = (
        two_member_override_ui_ready
    )
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, first_id)[
            "allocation_mode"
        ],
        is_not(equal_to("fixed")),
        "Precondition: the first member must hold no override",
    )
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, second_id)[
            "allocation_mode"
        ],
        is_not(equal_to("fixed")),
        "Precondition: the second member must hold no override",
    )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.select_members(first_email, second_email)
    bulk_modal = members.open_bulk_override_modal(2)

    bulk_modal.should_not_offer_use_project_allocation()
    bulk_modal.should_offer_cancel_and_save()


# @case bulk-override-use-project-allocation_TC_005
@pytest.mark.budget
@pytest.mark.ui
def test_bulk_use_project_allocation_and_override_save_in_one_action(
    page,
    project_admin_setup,
    project_admin_setup_client,
    two_member_override_ui_ready,
):
    project_name, group_id, _, _ = project_admin_setup
    (first_email, _, first_id), (second_email, _, second_id) = (
        two_member_override_ui_ready
    )
    group_utils = AdminProjectBudgetGroupUtils(project_admin_setup_client)
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)
    group_utils.update_group(group_id, BULK_TWO_CATEGORY_DISTRIBUTION)
    budget_ids = AdminProjectBudgetUtils.budget_ids_by_category(
        group_utils.get_group(group_id)
    )
    budget_utils.override_member(
        budget_ids["platform"],
        first_id,
        BULK_PLATFORM_MEMBER_MAX,
        BULK_PLATFORM_MEMBER_SOFT,
    )
    budget_utils.override_member(
        budget_ids["cli"], first_id, BULK_CLI_MEMBER_MAX, BULK_CLI_MEMBER_SOFT
    )
    budget_utils.override_member(
        budget_ids["platform"],
        second_id,
        BULK_PLATFORM_MEMBER_MAX,
        BULK_PLATFORM_MEMBER_SOFT,
    )
    budget_utils.override_member(
        budget_ids["cli"], second_id, BULK_CLI_MEMBER_MAX, BULK_CLI_MEMBER_SOFT
    )
    assert_that(
        budget_utils.get_member_allocation(budget_ids["platform"], first_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "Precondition: the first member must hold a fixed platform override",
    )
    second_cli_before = budget_utils.get_member_allocation(budget_ids["cli"], second_id)
    assert_that(
        second_cli_before["allocation_mode"],
        equal_to("fixed"),
        "Precondition: the second member must hold a fixed cli override",
    )
    assert_that(
        second_cli_before["allocated_max_budget"],
        equal_to(BULK_CLI_MEMBER_MAX),
        "Precondition: the second member's cli override must differ from the typed limit",
    )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.select_members(first_email, second_email)
    bulk_modal = members.open_bulk_override_modal(2)
    bulk_modal.should_offer_use_project_allocation_for("Platform")
    bulk_modal.should_offer_use_project_allocation_for("CLI")
    bulk_modal.use_project_allocation_for("Platform")
    bulk_modal.set_hard_limit_for("CLI", BULK_CLI_TYPED_HARD_LIMIT)
    bulk_modal.save_override()

    bulk_modal.should_show_saved_toast(bulk_saved_toast(2))
    bulk_modal.should_be_closed()
    first_platform = budget_utils.get_member_allocation(
        budget_ids["platform"], first_id
    )
    first_cli = budget_utils.get_member_allocation(budget_ids["cli"], first_id)
    second_platform = budget_utils.get_member_allocation(
        budget_ids["platform"], second_id
    )
    second_cli = budget_utils.get_member_allocation(budget_ids["cli"], second_id)
    assert_that(
        first_platform["allocation_mode"],
        is_not(equal_to("fixed")),
        "The platform override must be cleared for the first selected member",
    )
    assert_that(
        second_platform["allocation_mode"],
        is_not(equal_to("fixed")),
        "The platform override must be cleared for the second selected member",
    )
    assert_that(
        first_cli["allocation_mode"],
        equal_to("fixed"),
        "The cli override must stay for the first selected member",
    )
    assert_that(
        second_cli["allocation_mode"],
        equal_to("fixed"),
        "The cli override must stay for the second selected member",
    )
    assert_that(
        first_cli["allocated_max_budget"],
        equal_to(BULK_CLI_TYPED_HARD_LIMIT),
        "The typed cli hard limit must be saved for the first selected member",
    )
    assert_that(
        second_cli["allocated_max_budget"],
        equal_to(BULK_CLI_TYPED_HARD_LIMIT),
        "The typed cli hard limit must be saved for the second selected member",
    )


# @case bulk-override-use-project-allocation_TC_006
@pytest.mark.budget
@pytest.mark.ui
def test_bulk_undo_cancels_pending_use_project_allocation(
    page,
    project_admin_setup,
    project_admin_setup_client,
    two_member_override_ui_ready,
    set_budget_group_limits,
):
    project_name, _, _, _ = project_admin_setup
    (first_email, _, first_id), (second_email, _, second_id) = (
        two_member_override_ui_ready
    )
    # The project admin and the two members share the budget: the share after a reset is a
    # third of the limits. The fixture checks the members and that nobody is fixed yet.
    admin_id = project_admin_setup_client.users.about_me().user_id
    budget_ids = set_budget_group_limits(
        BULK_UNDO_PROJECT_LIMITS, [admin_id, first_id, second_id]
    )
    platform_budget_id = budget_ids["platform"]
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)
    budget_utils.override_member(
        platform_budget_id, first_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    budget_utils.override_member(
        platform_budget_id, second_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, first_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "Precondition: the first member must hold a fixed override",
    )
    assert_that(
        budget_utils.get_member_allocation(platform_budget_id, second_id)[
            "allocation_mode"
        ],
        equal_to("fixed"),
        "Precondition: the second member must hold a fixed override",
    )
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.select_members(first_email, second_email)
    bulk_modal = members.open_bulk_override_modal(2)
    bulk_modal.use_project_allocation_for("Platform")

    bulk_modal.should_show_undo_for("Platform")
    bulk_modal.should_show_limits_for("Platform", *BULK_UNDO_PREVIEW)
    bulk_modal.undo_for("Platform")
    bulk_modal.should_disable_save_override()
    bulk_modal.should_offer_use_project_allocation_for("Platform")
    bulk_modal.should_show_limits_for(
        "Platform", MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )

    # Reset again and Cancel: the overrides stay stored. This reads stored state only; it
    # cannot show that no write request was sent.
    bulk_modal.use_project_allocation_for("Platform")
    bulk_modal.should_show_limits_for("Platform", *BULK_UNDO_PREVIEW)
    bulk_modal.cancel()
    bulk_modal.should_be_closed()
    for user_id in (first_id, second_id):
        stored = budget_utils.get_member_allocation(platform_budget_id, user_id)
        assert_that(
            stored["allocation_mode"],
            equal_to("fixed"),
            "Cancel must leave the member's Platform override stored",
        )
        assert_that(stored["allocated_max_budget"], equal_to(MEMBER_OVERRIDE_MAX))
        assert_that(stored["allocated_soft_budget"], equal_to(MEMBER_OVERRIDE_SOFT))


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


def _assert_amounts(dataset, user_id, category, hard, soft):
    """Check through the API the user's stored hard and soft limit in one category."""
    allocation = dataset.budget_utils.get_member_allocation(
        dataset.budget_ids[category], user_id
    )
    assert_that(
        allocation["allocated_max_budget"],
        close_to(hard, 0.001),
        f"Stored {category} hard limit",
    )
    assert_that(
        allocation["allocated_soft_budget"],
        close_to(soft, 0.001),
        f"Stored {category} soft limit",
    )


def _seed_overrides(dataset, user_id, overrides):
    """Give the user a fixed override in each category of ``overrides``; check it is stored."""
    for category, (hard, soft) in overrides.items():
        dataset.budget_utils.override_member(
            dataset.budget_ids[category], user_id, hard, soft
        )
    _assert_modes(dataset, user_id, overrides, fixed=True)


# Manual cases BT-02, BT-04, BT-05 and the Undo part of BT-03 (Stage 1 matrix N-B1..N-B4).
# The soft limit the popup shows after reopening with enforcement off is a known baseline
# behavior and is not asserted; with enforcement off only the Members-page hard limit, the
# removed markers and the stored modes are checked after Save.
@pytest.mark.budget
@pytest.mark.ui
@pytest.mark.parametrize("enforced", ENFORCEMENT_STATES, ids=ENFORCEMENT_STATE_IDS)
def test_bulk_use_project_allocation_previews_and_saves_the_share_of_every_selected_member(
    page,
    project_admin_setup,
    allocation_dataset,
    set_enforcement,
    enforced,
):
    # Steps:
    # 1. The project admin (not selected) holds a fixed Platform override; the two members
    #    to be selected hold different fixed Platform and CLI overrides.
    # 2. Select both members and open the bulk popup: Platform and CLI read 'Mixed'.
    # 3. 'Use project allocation' on Platform: both members share one value (the share with
    #    enforcement on, the project limits with it off); CLI still reads 'Mixed'.
    # 4. Undo: Platform reads 'Mixed' again and Save is disabled. Reset again.
    # 5. Save Override: the Platform overrides of the two members are cleared; their CLI
    #    overrides and the project admin's Platform override stay.
    # 6. Enforcement on only: the stored allocations and the reopened popup show the share.
    project_name, _, admin_email, _ = project_admin_setup
    dataset = allocation_dataset
    hard, soft = (
        BULK_SHARE_ENFORCED_PLATFORM_PREVIEW
        if enforced
        else NOT_ENFORCED_PREVIEW["platform"]
    )
    selected = (dataset.first_id, dataset.second_id)

    # Step 1: overrides, then the enforcement state
    _seed_overrides(dataset, dataset.admin_id, BULK_SHARE_ADMIN_OVERRIDES)
    _seed_overrides(dataset, dataset.first_id, BULK_SHARE_FIRST_OVERRIDES)
    _seed_overrides(dataset, dataset.second_id, BULK_SHARE_SECOND_OVERRIDES)
    set_enforcement(enforced, dataset.budget_ids["premium_models"], dataset.admin_id)
    _assert_modes(dataset, dataset.admin_id, BULK_SHARE_ADMIN_OVERRIDES, fixed=True)
    for user_id in selected:
        _assert_modes(dataset, user_id, ["platform", "cli"], fixed=True)
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    # Step 2: select both members and open the bulk popup
    details_page.navigate_to(project_name)
    details_page.open_members_tab()
    members.should_show_fixed_allocation_marker_for(dataset.first_email, "Platform")
    members.should_show_fixed_allocation_marker_for(dataset.second_email, "Platform")
    members.select_members(dataset.first_email, dataset.second_email)
    bulk_modal = members.open_bulk_override_modal(2)
    bulk_modal.should_show_mixed_limits_for("Platform")
    bulk_modal.should_show_mixed_limits_for("CLI")

    # Step 3: reset Platform only
    bulk_modal.use_project_allocation_for("Platform")

    bulk_modal.should_show_undo_for("Platform")
    bulk_modal.should_show_limits_for("Platform", hard, soft)
    bulk_modal.should_show_mixed_limits_for("CLI")
    for user_id in selected:
        _assert_modes(dataset, user_id, ["platform"], fixed=True)

    # Step 4: Undo, then reset again
    bulk_modal.undo_for("Platform")
    bulk_modal.should_disable_save_override()
    bulk_modal.should_offer_use_project_allocation_for("Platform")
    bulk_modal.should_show_mixed_limits_for("Platform")
    bulk_modal.use_project_allocation_for("Platform")
    bulk_modal.should_show_limits_for("Platform", hard, soft)

    # Step 5: save
    bulk_modal.save_override()

    bulk_modal.should_show_saved_toast(bulk_saved_toast(2))
    bulk_modal.should_be_closed()
    members.should_not_show_error_notification()
    for email in (dataset.first_email, dataset.second_email):
        members.should_not_show_fixed_allocation_marker_for(email, "Platform")
        members.should_show_category_allocated_limit(email, "Platform", hard)
        members.should_show_fixed_allocation_marker_for(email, "CLI")
    admin_hard, _ = BULK_SHARE_ADMIN_OVERRIDES["platform"]
    members.should_show_fixed_allocation_marker_for(admin_email, "Platform")
    members.should_show_category_allocated_limit(admin_email, "Platform", admin_hard)
    for user_id in selected:
        _assert_modes(dataset, user_id, ["platform"], fixed=False)
        _assert_modes(dataset, user_id, ["cli"], fixed=True)
    _assert_modes(dataset, dataset.admin_id, ["platform"], fixed=True)
    for user_id, overrides in (
        (dataset.first_id, BULK_SHARE_FIRST_OVERRIDES),
        (dataset.second_id, BULK_SHARE_SECOND_OVERRIDES),
    ):
        _assert_amounts(dataset, user_id, "cli", *overrides["cli"])
    _assert_amounts(
        dataset, dataset.admin_id, "platform", *BULK_SHARE_ADMIN_OVERRIDES["platform"]
    )

    # Step 6: persisted values and reopened popup (enforcement on only)
    if enforced:
        for user_id in selected:
            _assert_amounts(dataset, user_id, "platform", hard, soft)
        reopened = members.open_override_modal_from_category(
            dataset.first_email, "Platform"
        )
        reopened.should_show_category_limits("platform", hard, soft)
        reopened.cancel()
        reopened.should_be_closed()
