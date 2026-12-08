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
@pytest.mark.budget
@pytest.mark.ui
def test_use_project_allocation_is_one_staged_action_for_all_overridden_categories(
    page,
    project_admin_setup,
    project_admin_setup_client,
    member_override_ui_ready,
):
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
    modal.should_show_reset_note("Platform and CLI")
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
