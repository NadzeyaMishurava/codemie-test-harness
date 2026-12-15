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

"""API tests for the cost center budget rollup.

GET /v1/admin/cost-centers/{costCenterId}/budget-rollup sums the budgets of every project
linked to a cost center, per category and overall. It needs a build of the target environment
that includes the rollup endpoint.

Covered cases:
    TC-001  Per-category and overall sums across linked projects (AC-1, AC-2, AC-5)
    TC-003  A project budget change shows on the next request (AC-3)
    TC-004  A cost center without projects returns zero totals (AC-4)
    TC-008  Rows with a different reset window are excluded, mixed periods null the limit
    TC-009  A member in two linked projects is counted once, both spends are in the total
    TC-011  Cost center spend equals the sum of its projects' spend after real spend

GET /v1/admin/cost-centers/{costCenterId}/project-budgets lists the budget of each linked
project on its own, with its own reset window. Its tests are tagged with ``@case`` comments.
"""

import logging

import pytest
from hamcrest import (
    all_of,
    assert_that,
    close_to,
    contains_exactly,
    contains_inanyorder,
    empty,
    equal_to,
    greater_than,
    greater_than_or_equal_to,
    has_properties,
    is_,
    less_than_or_equal_to,
    none,
    not_none,
)

from codemie_test_harness.tests.test_data.budget_test_data import (
    budget_chat_prompt,
    budget_chat_prompt_biggest,
)
from codemie_test_harness.tests.test_data.cost_center_rollup_test_data import (
    AMOUNT_TOLERANCE,
    DEFAULT_RESET_WINDOW,
    LINKED_PROJECT_PLATFORM_AND_CLI,
    LINKED_PROJECT_PLATFORM_ONLY,
    PROJECT_A_ALL_CATEGORIES,
    PROJECT_A_PLATFORM_ONLY,
    PROJECT_B_PLATFORM_AND_CLI,
    PROJECT_B_PLATFORM_ONLY,
    SHORT_RESET_WINDOW,
    SINGLE_PROJECT_PLATFORM,
    SINGLE_PROJECT_PLATFORM_AFTER_UPDATE,
    SPEND_ROUNDING_TOLERANCE,
    SPENDING_PLATFORM_ONLY,
)
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.utils.cost_center_budget_projects import (
    MIN_PROJECT_SPEND_GAP,
    generate_platform_spend,
    spend_target_clearly_above,
)
from codemie_test_harness.tests.utils.cost_center_budget_projects import (
    collect_platform_budget_items as _collect_platform_budget_items,
)
from codemie_test_harness.tests.utils.cost_center_utils import CostCenterUtils
from codemie_test_harness.tests.utils.project_utils import ProjectUtils

logger = logging.getLogger(__name__)

# How long the project-budgets list and the rollup may trail the spend the projects API
# already shows (they read the same ledger, but a read can land on a pod with a cold cache).
_LIST_SPEND_WAIT = 180


@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.api
def test_rollup_sums_budgets_per_category_and_overall_across_linked_projects(
    cost_center, cost_center_budget_projects, cost_center_utils
):
    cc_id = cost_center()
    cost_center_budget_projects.create(cc_id, PROJECT_A_ALL_CATEGORIES)
    cost_center_budget_projects.create(cc_id, PROJECT_B_PLATFORM_ONLY)

    summary = cost_center_utils.get_budget_rollup(cc_id)

    assert_that(
        [b.budget_category for b in summary.budgets],
        contains_inanyorder("platform", "cli", "premium_models"),
        "The rollup must list exactly the categories that have budgets.",
    )
    platform = cost_center_utils.rollup_category(summary, "platform")
    cli = cost_center_utils.rollup_category(summary, "cli")
    premium = cost_center_utils.rollup_category(summary, "premium_models")

    a, b = PROJECT_A_ALL_CATEGORIES, PROJECT_B_PLATFORM_ONLY
    assert_that(
        platform.max_budget,
        close_to(
            a["platform"]["max_budget"] + b["platform"]["max_budget"], AMOUNT_TOLERANCE
        ),
        "Platform max_budget must be project A plus project B.",
    )
    assert_that(
        platform.soft_budget,
        close_to(
            a["platform"]["soft_budget"] + b["platform"]["soft_budget"],
            AMOUNT_TOLERANCE,
        ),
        "Platform soft_budget must be project A plus project B.",
    )
    assert_that(
        cli.max_budget,
        close_to(a["cli"]["max_budget"], AMOUNT_TOLERANCE),
        "CLI max_budget must be project A alone: project B has no CLI budget.",
    )
    assert_that(
        cli.soft_budget,
        close_to(a["cli"]["soft_budget"], AMOUNT_TOLERANCE),
        "CLI soft_budget must be project A alone: project B has no CLI budget.",
    )
    assert_that(
        premium.max_budget,
        close_to(a["premium_models"]["max_budget"], AMOUNT_TOLERANCE),
        "Premium models max_budget must be project A alone.",
    )
    assert_that(
        premium.soft_budget,
        close_to(a["premium_models"]["soft_budget"], AMOUNT_TOLERANCE),
        "Premium models soft_budget must be project A alone.",
    )
    assert_that(
        summary.budget_limit,
        close_to(sum(entry.max_budget for entry in summary.budgets), AMOUNT_TOLERANCE),
        "budget_limit must equal the sum of the category max_budget.",
    )
    assert_that(summary.current_spending, greater_than_or_equal_to(0.0))
    assert_that(
        summary.total_percent,
        all_of(greater_than_or_equal_to(0.0), less_than_or_equal_to(100.0)),
        "total_percent must stay within 0..100.",
    )


@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.api
def test_rollup_reflects_project_budget_change_on_next_request(
    cost_center,
    cost_center_budget_projects,
    cost_center_utils,
    admin_project_budget_utils,
):
    cc_id = cost_center()
    budget = cost_center_budget_projects.create(cc_id, SINGLE_PROJECT_PLATFORM)
    before = SINGLE_PROJECT_PLATFORM["platform"]
    after = SINGLE_PROJECT_PLATFORM_AFTER_UPDATE["platform"]

    summary_before = cost_center_utils.get_budget_rollup(cc_id)
    platform_before = cost_center_utils.rollup_category(summary_before, "platform")
    assert_that(platform_before, not_none())
    assert_that(
        platform_before.max_budget,
        close_to(before["max_budget"], AMOUNT_TOLERANCE),
        "The first read must show the initial platform budget.",
    )

    admin_project_budget_utils.update_budget_group_category(
        budget.group_id,
        "platform",
        max_budget=after["max_budget"],
        soft_budget=after["soft_budget"],
    )

    summary_after = cost_center_utils.get_budget_rollup(cc_id)
    platform_after = cost_center_utils.rollup_category(summary_after, "platform")
    assert_that(platform_after, not_none())
    assert_that(
        platform_after.max_budget,
        close_to(after["max_budget"], AMOUNT_TOLERANCE),
        "The next read must show the updated platform max_budget, not the old one.",
    )
    assert_that(
        platform_after.soft_budget,
        close_to(after["soft_budget"], AMOUNT_TOLERANCE),
        "The next read must show the updated platform soft_budget.",
    )
    assert_that(
        summary_after.budget_limit,
        close_to(after["max_budget"], AMOUNT_TOLERANCE),
        "budget_limit must follow the updated budget.",
    )


@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.api
def test_rollup_of_cost_center_without_linked_projects_returns_no_totals(
    cost_center, cost_center_utils
):
    cc_id = cost_center()

    summary = cost_center_utils.get_budget_rollup(cc_id)

    assert_that(summary.current_spending, is_(none()))
    assert_that(summary.budget_limit, is_(none()))
    assert_that(summary.total_percent, is_(none()))
    assert_that(summary.budgets, is_(empty()))


@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.api
def test_rollup_excludes_rows_with_other_reset_window_and_nulls_limit_for_mixed_periods(
    cost_center, cost_center_budget_projects, cost_center_utils
):
    cc_id = cost_center()
    cost_center_budget_projects.create(
        cc_id, PROJECT_A_PLATFORM_ONLY, budget_duration=DEFAULT_RESET_WINDOW
    )
    cost_center_budget_projects.create(
        cc_id, PROJECT_B_PLATFORM_AND_CLI, budget_duration=SHORT_RESET_WINDOW
    )

    summary = cost_center_utils.get_budget_rollup(cc_id)

    platform = cost_center_utils.rollup_category(summary, "platform")
    cli = cost_center_utils.rollup_category(summary, "cli")
    assert_that(platform, not_none())
    assert_that(cli, not_none())
    assert_that(platform.budget_duration, equal_to(DEFAULT_RESET_WINDOW))
    assert_that(
        platform.excluded_count,
        equal_to(1),
        "Project B's platform row has another reset window and must be excluded.",
    )
    assert_that(
        platform.max_budget,
        close_to(PROJECT_A_PLATFORM_ONLY["platform"]["max_budget"], AMOUNT_TOLERANCE),
        "Platform max_budget must be project A alone.",
    )
    assert_that(
        platform.soft_budget,
        close_to(PROJECT_A_PLATFORM_ONLY["platform"]["soft_budget"], AMOUNT_TOLERANCE),
        "Platform soft_budget must be project A alone.",
    )
    assert_that(cli.budget_duration, equal_to(SHORT_RESET_WINDOW))
    assert_that(
        summary.budget_limit,
        is_(none()),
        "budget_limit must be null when the categories use different reset windows.",
    )


@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1500)
@pytest.mark.api
def test_rollup_counts_member_of_two_projects_once_and_sums_both_projects_spend(
    keycloak_user,
    user_client,
    user_assistant,
    user_assistant_utils,
    cost_center,
    cost_center_budget_projects,
    cost_center_utils,
    admin_project_utils,
    lite_llm_budget_utils,
):
    # The user creates both projects, so each has this user as its only member. A project
    # delete removes the assistants in it, so only the last assistant needs fixture cleanup.
    cc_id = cost_center()
    user_projects = ProjectUtils(user_client)
    budget_a = cost_center_budget_projects.create(
        cc_id,
        SPENDING_PLATFORM_ONLY,
        creator_utils=user_projects,
        track_members=True,
    )
    budget_b = cost_center_budget_projects.create(
        cc_id,
        SPENDING_PLATFORM_ONLY,
        creator_utils=user_projects,
        track_members=True,
    )
    cost_center_budget_projects.wait_until_budgets_usable(budget_a, budget_b)

    user_assistant_utils.ask_assistant(
        user_assistant(project_name=budget_a.project_name), budget_chat_prompt()
    )
    user_assistant_utils.ask_assistant(
        user_assistant(project_name=budget_b.project_name), budget_chat_prompt()
    )

    item_a, item_b = _collect_platform_budget_items(
        admin_project_utils,
        lite_llm_budget_utils,
        budget_a,
        budget_b,
    )
    assert_that(item_a.member_count, equal_to(1), "Project A must have one member.")
    assert_that(item_b.member_count, equal_to(1), "Project B must have one member.")

    summary = cost_center_utils.get_budget_rollup(cc_id)

    platform = cost_center_utils.rollup_category(summary, "platform")
    assert_that(platform, not_none())
    assert_that(
        platform.member_count,
        equal_to(1),
        "The user in both projects must be counted once, not once per project.",
    )
    assert_that(
        platform.current_spending,
        close_to(
            float(item_a.current_spending) + float(item_b.current_spending),
            SPEND_ROUNDING_TOLERANCE,
        ),
        "Platform spend must include the user's spend in both projects.",
    )
    assert_that(
        summary.current_spending,
        close_to(
            float(item_a.current_spending) + float(item_b.current_spending),
            SPEND_ROUNDING_TOLERANCE,
        ),
        "Overall spend must include the user's spend in both projects.",
    )


@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1500)
@pytest.mark.api
def test_rollup_spend_equals_sum_of_project_spend_after_real_spend_and_collection(
    keycloak_user_1,
    keycloak_user_2,
    user1_client,
    user2_client,
    user1_assistant,
    user2_assistant,
    user1_assistant_utils,
    user2_assistant_utils,
    cost_center,
    cost_center_budget_projects,
    cost_center_utils,
    admin_project_utils,
    lite_llm_budget_utils,
):
    # The test uses no API keys, so the rollup's key spend share is zero and its overall
    # spend is the sum of the category spend.
    cc_id = cost_center()
    budget_a = cost_center_budget_projects.create(
        cc_id,
        SPENDING_PLATFORM_ONLY,
        creator_utils=ProjectUtils(user1_client),
        track_members=True,
    )
    budget_b = cost_center_budget_projects.create(
        cc_id,
        SPENDING_PLATFORM_ONLY,
        creator_utils=ProjectUtils(user2_client),
        track_members=True,
    )
    cost_center_budget_projects.wait_until_budgets_usable(budget_a, budget_b)

    user1_assistant_utils.ask_assistant(
        user1_assistant(project_name=budget_a.project_name), budget_chat_prompt()
    )
    user2_assistant_utils.ask_assistant(
        user2_assistant(project_name=budget_b.project_name), budget_chat_prompt()
    )

    item_a, item_b = _collect_platform_budget_items(
        admin_project_utils,
        lite_llm_budget_utils,
        budget_a,
        budget_b,
    )

    summary = cost_center_utils.get_budget_rollup(cc_id)

    assert_that(
        summary.current_spending,
        close_to(
            float(item_a.current_spending) + float(item_b.current_spending),
            SPEND_ROUNDING_TOLERANCE,
        ),
        "Cost center spend must equal the sum of both projects' own spend.",
    )
    platform = cost_center_utils.rollup_category(summary, "platform")
    assert_that(platform, not_none())
    assert_that(
        platform.current_spending,
        close_to(
            float(item_a.current_spending) + float(item_b.current_spending),
            SPEND_ROUNDING_TOLERANCE,
        ),
        "Platform spend must equal the sum of both projects' own platform spend.",
    )


def _budget_item(category: str, duration: str, amounts: dict):
    """Matcher of one budgets[] item: its category, its own reset window and its amounts."""
    return has_properties(
        budget_category=category,
        budget_duration=duration,
        max_budget=close_to(amounts[category]["max_budget"], AMOUNT_TOLERANCE),
        soft_budget=close_to(amounts[category]["soft_budget"], AMOUNT_TOLERANCE),
    )


# @case cost-center-detail-per-project_TC_001
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.api
def test_project_budgets_list_returns_each_linked_project_with_its_own_period_ordered_by_name(
    cost_center, cost_center_budget_projects, cost_center_utils
):
    # Steps:
    # 1. Link three projects to a cost center: A (platform and CLI, 30d), B (platform, 7d)
    #    and C without a budget
    # 2. Read the project-budgets list as a platform admin
    # 3. Check the entries of A and B: assigned, each budget with its own amounts and period
    # 4. Check the entry of C: listed, unassigned, no budgets

    # Step 1: link the projects
    cc_id = cost_center()
    budget_a = cost_center_budget_projects.create(
        cc_id, LINKED_PROJECT_PLATFORM_AND_CLI, budget_duration=DEFAULT_RESET_WINDOW
    )
    budget_b = cost_center_budget_projects.create(
        cc_id, LINKED_PROJECT_PLATFORM_ONLY, budget_duration=SHORT_RESET_WINDOW
    )
    name_c = cost_center_budget_projects.create_without_budget(cc_id)
    name_a, name_b = budget_a.project_name, budget_b.project_name

    # Step 2: read the list
    summaries = cost_center_utils.wait_until_projects_assigned(cc_id, [name_a, name_b])

    assert_that(
        [s.project_name for s in summaries],
        equal_to(sorted([name_a, name_b, name_c])),
        "The list must hold exactly the linked projects, ordered by project name.",
    )

    # Step 3: entries of A and B
    entry_a = cost_center_utils.project_summary(summaries, name_a)
    assert_that(entry_a.budget_state, equal_to("assigned"))
    assert_that(
        entry_a.budgets,
        contains_inanyorder(
            _budget_item(
                "platform", DEFAULT_RESET_WINDOW, LINKED_PROJECT_PLATFORM_AND_CLI
            ),
            _budget_item("cli", DEFAULT_RESET_WINDOW, LINKED_PROJECT_PLATFORM_AND_CLI),
        ),
        "Project A must list its platform and CLI budgets, each with the 30d period.",
    )
    entry_b = cost_center_utils.project_summary(summaries, name_b)
    assert_that(entry_b.budget_state, equal_to("assigned"))
    assert_that(
        entry_b.budgets,
        contains_inanyorder(
            _budget_item("platform", SHORT_RESET_WINDOW, LINKED_PROJECT_PLATFORM_ONLY),
        ),
        "Project B must list its platform budget with its own 7d period.",
    )

    # Step 4: entry of C
    entry_c = cost_center_utils.project_summary(summaries, name_c)
    assert_that(entry_c.budget_state, equal_to("unassigned"))
    assert_that(entry_c.budgets, is_(empty()), "Project C has no budget.")


# @case cost-center-detail-per-project_TC_005
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.auditor
@pytest.mark.api
def test_auditor_reads_project_budgets_list_of_cost_center(
    cost_center, cost_center_budget_projects, verified_auditor_client
):
    # Steps:
    # 1. Link one project to a cost center
    # 2. Read the project-budgets list as an auditor

    # Step 1: link the project
    cc_id = cost_center()
    project_name = cost_center_budget_projects.create_without_budget(cc_id)

    # Step 2: read the list as the auditor
    summaries = CostCenterUtils(verified_auditor_client).get_project_budgets(cc_id)

    assert_that(
        summaries,
        contains_exactly(
            has_properties(project_name=project_name, budget_state="unassigned")
        ),
        "The auditor must get the linked project's summary.",
    )


# @case cost-center-detail-per-project_TC_010
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.api
def test_project_budgets_list_shows_each_projects_real_spend_and_rollup_equals_their_sum(
    keycloak_user,
    user_client,
    user_assistant,
    user_assistant_utils,
    cost_center,
    cost_center_budget_projects,
    cost_center_utils,
    admin_project_utils,
    lite_llm_budget_utils,
):
    # Steps:
    # 1. Link two projects with a platform budget of one reset window to a cost center
    # 2. Wait until both budgets are usable
    # 3. Chat in project A until its platform key holds visible spend
    # 4. Chat in project B until its platform key spend is clearly above project A's
    # 5. Read each project's own platform spend from the admin projects API
    # 6. The two projects' spend differs by at least the required gap
    # 7. GET project-budgets once both projects show their spend
    # 8. Each project summary shows its own spend, and does not flag it as hidden
    # 9. Each platform item of the list shows its own spend, and does not flag it as hidden
    # 10. GET budget-rollup once it shows the spend
    # 11. Overall and platform spend of the rollup equal the sum of the two projects' own spend

    # Step 1: link the projects. The user creates both, so each has it as its only member.
    cc_id = cost_center()
    user_projects = ProjectUtils(user_client)
    budget_a = cost_center_budget_projects.create(
        cc_id,
        SPENDING_PLATFORM_ONLY,
        creator_utils=user_projects,
        track_members=True,
    )
    budget_b = cost_center_budget_projects.create(
        cc_id,
        SPENDING_PLATFORM_ONLY,
        creator_utils=user_projects,
        track_members=True,
    )

    # Step 2: the budgets are usable
    cost_center_budget_projects.wait_until_budgets_usable(budget_a, budget_b)

    # Step 3: spend in project A (a project delete removes its assistants)
    assistant_a = user_assistant(project_name=budget_a.project_name)
    key_spend_a = generate_platform_spend(
        lambda: user_assistant_utils.ask_assistant(
            assistant_a, budget_chat_prompt_biggest()
        ),
        lite_llm_budget_utils,
        budget_a,
    )

    # Step 4: spend in project B, target A's spend plus 0.031. A message costs 0.04 to 0.07
    # (preview), so B may need up to 5 messages; if the target is not reached the helper
    # fails with its diagnostic.
    assistant_b = user_assistant(project_name=budget_b.project_name)
    generate_platform_spend(
        lambda: user_assistant_utils.ask_assistant(
            assistant_b, budget_chat_prompt_biggest()
        ),
        lite_llm_budget_utils,
        budget_b,
        minimum=spend_target_clearly_above(key_spend_a),
    )

    # Step 5: the projects' own spend, as the admin projects API reports it
    item_a, item_b = _collect_platform_budget_items(
        admin_project_utils, lite_llm_budget_utils, budget_a, budget_b
    )
    own_spend = {
        budget_a.project_name: float(item_a.current_spending),
        budget_b.project_name: float(item_b.current_spending),
    }

    # Step 6: the two spends can be told apart
    assert_that(
        own_spend[budget_b.project_name] - own_spend[budget_a.project_name],
        greater_than_or_equal_to(MIN_PROJECT_SPEND_GAP),
        "Both projects must have clearly different spend or a swapped figure would pass: "
        f"the projects API shows {own_spend}, project B must be at least "
        f"{MIN_PROJECT_SPEND_GAP} above project A.",
    )

    # Step 7: the list, read again while it trails the spend the projects API shows
    summaries = cost_center_utils.wait_until_spend_listed(
        cc_id, own_spend, SPEND_ROUNDING_TOLERANCE, timeout=_LIST_SPEND_WAIT
    )

    # Step 8: the summary of each project
    list_summaries = {}
    for name, own in own_spend.items():
        summary = cost_center_utils.project_summary(summaries, name)
        assert_that(summary, not_none(), f"{name} is not in the project-budgets list.")
        hidden = (
            f"The list hides the spend of {name}: the admin projects API shows {own}, "
            f"the summary shows {summary.current_spending} "
            f"(spend_unavailable={summary.spend_unavailable}, "
            f"spend_partial={summary.spend_partial})."
        )
        assert_that(summary.current_spending, not_none(), hidden)
        assert_that(float(summary.current_spending), greater_than(0), hidden)
        assert_that(summary.spend_unavailable, is_(False), hidden)
        assert_that(summary.spend_partial, is_(False), hidden)
        assert_that(
            float(summary.current_spending),
            close_to(own, SPEND_ROUNDING_TOLERANCE),
            f"The summary spend of {name} must equal its own spend from the "
            "admin projects API.",
        )
        list_summaries[name] = summary

    # Step 9: the platform item of each project
    for name, own in own_spend.items():
        platform = cost_center_utils.platform_item(list_summaries[name])
        assert_that(platform, not_none(), f"{name} has no platform item in the list.")
        hidden = (
            f"The list hides the platform spend of {name}: the admin projects API shows "
            f"{own}, the platform item shows {platform.current_spending} "
            f"(spend_unavailable={platform.spend_unavailable}, "
            f"spend_partial={platform.spend_partial})."
        )
        assert_that(platform.current_spending, not_none(), hidden)
        assert_that(float(platform.current_spending), greater_than(0), hidden)
        assert_that(platform.spend_unavailable, is_(False), hidden)
        assert_that(platform.spend_partial, is_(False), hidden)
        assert_that(
            float(platform.current_spending),
            close_to(own, SPEND_ROUNDING_TOLERANCE),
            f"The platform spend of {name} in the list must equal its own spend "
            "from the admin projects API.",
        )

    # Step 10: the rollup, read again while it trails the list. The rollup rounds once, after
    # adding the unrounded spend of the projects, so it is compared with the sum of the
    # projects' own spend, not with the sum of the list's rounded amounts.
    own_sum = sum(own_spend.values())
    rollup = poll_until(
        lambda: cost_center_utils.get_budget_rollup(cc_id),
        lambda current: (
            current.current_spending is not None
            and abs(float(current.current_spending) - own_sum)
            <= SPEND_ROUNDING_TOLERANCE
        ),
        timeout=_LIST_SPEND_WAIT,
        interval=5.0,
    )
    rollup_platform = cost_center_utils.rollup_category(rollup, "platform")

    # Step 11: the rollup equals the sum of the projects' own spend
    assert_that(rollup_platform, not_none(), "The rollup has no platform category.")
    assert_that(
        rollup.current_spending,
        not_none(),
        f"The rollup hides the cost center spend: the projects' own spend adds up to {own_sum} "
        f"(spend_unavailable={rollup.spend_unavailable}, "
        f"spend_partial={rollup.spend_partial}).",
    )
    assert_that(rollup.spend_unavailable, is_(False), "Rollup spend is unavailable.")
    assert_that(rollup.spend_partial, is_(False), "Rollup spend is partial.")
    assert_that(
        float(rollup.current_spending),
        close_to(own_sum, SPEND_ROUNDING_TOLERANCE),
        "Overall rollup spend must equal the sum of the two projects' own spend from "
        "the admin projects API.",
    )
    assert_that(
        rollup_platform.current_spending,
        not_none(),
        f"The rollup hides the platform spend: the projects' own spend adds up to {own_sum} "
        f"(spend_unavailable={rollup_platform.spend_unavailable}, "
        f"spend_partial={rollup_platform.spend_partial}).",
    )
    assert_that(
        rollup_platform.spend_unavailable, is_(False), "Platform spend unavailable."
    )
    assert_that(rollup_platform.spend_partial, is_(False), "Platform spend is partial.")
    assert_that(
        float(rollup_platform.current_spending),
        close_to(own_sum, SPEND_ROUNDING_TOLERANCE),
        "Platform rollup spend must equal the sum of the two projects' own spend from "
        "the admin projects API (both projects have only a platform budget).",
    )
