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

"""E2E check of the project and user attribution the Analytics Insights page shows.

After the spend settled, the money of Total Spent by Project, Total Spent by User and
Platform Spent by User must equal the ledger, under the project the budget attribution
charged and under no other. Every figure is read for the users and projects the test owns.

Covers:
    TC_010  Two users in one budgeted project
    TC_011  A member removed from a budgeted project
    TC_012  The default project changed, then removed
    TC_013  AI generation requests that are billed to no asset
    TC_016  A chat through the user's own global LiteLLM integration: the ledger and the
            project keys stay at 0, the analytics attribute the spend to the projects
"""

import logging
from time import sleep

import pytest
from hamcrest import (
    assert_that,
    close_to,
    equal_to,
    greater_than,
    greater_than_or_equal_to,
    has_entries,
    not_none,
)

from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES,
    INSIGHTS_TABLES_WAIT_TIMEOUT,
    INSIGHTS_GENERATION_REQUESTS,
    INSIGHTS_MIN_VISIBLE_SPEND,
    INSIGHTS_MONEY_TOLERANCE,
    INSIGHTS_PAGE_SIZE,
    INSIGHTS_PERIOD,
    INSIGHTS_POLL_INTERVAL,
    MONEY_CARD_CLI,
    MONEY_CARD_EMBEDDING,
    MONEY_CARD_PLATFORM,
    MONEY_CARD_TOTAL,
)
from codemie_test_harness.tests.test_data.budget_test_data import (
    BUDGET_CACHE_DELAY,
    DEFAULT_PLATFORM_BUDGET_ID,
    DEFAULT_PREMIUM_BUDGET_ID,
    PLATFORM_BUDGET_CATEGORIES,
    PREMIUM_MODEL,
    budget_chat_prompt_bigger,
    project_key_alias,
)
from codemie_test_harness.tests.utils.analytics_utils import (
    assert_figures_close_to,
    table_diagnostics,
    with_diagnostics,
    sum_costs,
    wait_for_values_close_to,
)
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.utils.budget_usage_utils import (
    generate_visible_spend,
    wait_for_settled_spend,
    wait_for_visible_spend,
)

logger = logging.getLogger(__name__)

# The AI generation requests whose destination is read from the analytics: assistant
# generation, assistant prompt generation and skill refinement.
GENERATION_REQUEST_NAMES = (
    "assistant_generate",
    "assistant_prompt_generate",
    "skill_refine",
)


# ── TC_010 ─────────────────────────────────────────────────────────────────────


# @case automate-analytics-insights-page-tests_TC_010
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
def test_two_users_in_one_project_sum_in_total_spent_by_project(
    keycloak_user_1,
    keycloak_user_2,
    two_user_project_with_platform_budget,
    user1_assistant,
    user2_assistant,
    user1_assistant_utils,
    user2_assistant_utils,
    admin_budget_usage_utils,
    analytics_utils,
):
    # Steps:
    # 1. One project with a platform budget; users 1 and 2 are both members (waits for the
    #    budget cache).
    # 2. User 1 chats once with an assistant of the project; wait until their platform spend
    #    in the project >= 0.005.
    # 3. User 2 does the same with their own assistant.
    # 4. API: wait until the project row equals the sum of both ledgers and Total Spent by
    #    User lists one row per user with its own ledger.

    # Step 1: the shared project (the fixture deletes it).
    project_name, _, _, user1_id, user2_id = two_user_project_with_platform_budget
    email1, _ = keycloak_user_1
    email2, _ = keycloak_user_2
    both_users = f"{user1_id},{user2_id}"

    # Step 2: user 1's chat and ledger.
    logger.info("Both users chat with an assistant of project %s", project_name)
    assistant1 = user1_assistant(project_name=project_name)
    assistant2 = user2_assistant(project_name=project_name)
    user1_assistant_utils.ask_assistant(assistant1, budget_chat_prompt_bigger())
    ledger1 = wait_for_visible_spend(
        lambda: admin_budget_usage_utils.get_member_project_spending(
            user1_id, project_name, "platform"
        ),
        "One chat of user 1",
    )
    # Step 3: user 2's chat and ledger.
    user2_assistant_utils.ask_assistant(assistant2, budget_chat_prompt_bigger())
    ledger2 = wait_for_visible_spend(
        lambda: admin_budget_usage_utils.get_member_project_spending(
            user2_id, project_name, "platform"
        ),
        "One chat of user 2",
    )

    # Step 4: the analytics. Weekly Money Spent is not checked: its fixed 3-hour UTC buckets
    # cannot isolate a test's own spend.
    def read_insights():
        rows = analytics_utils.get_users_spending_rows(both_users)
        by_email = {
            (row["user_email"] or "").lower(): row["total_cost_usd"] for row in rows
        }
        return {
            "project": analytics_utils.get_project_costs([project_name], both_users)[
                project_name
            ],
            "user1": by_email.get(email1.lower()),
            "user2": by_email.get(email2.lower()),
            "user_rows": float(len(rows)),
        }

    expected = {
        "project": ledger1 + ledger2,
        "user1": ledger1,
        "user2": ledger2,
        "user_rows": 2.0,
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_insights, expected, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected,
        "The project must show the sum of both ledgers, and Total Spent by User one row per "
        "user with its own ledger",
    )


# ── TC_011 ─────────────────────────────────────────────────────────────────────


# @case automate-analytics-insights-page-tests_TC_011
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.parametrize(
    "budget_fixture, llm_model, category, personal_budget_id",
    [
        pytest.param(
            "lifecycle_project_with_platform_budget",
            None,
            "platform",
            DEFAULT_PLATFORM_BUDGET_ID,
            id="platform",
        ),
        pytest.param(
            "lifecycle_project_with_premium_budget",
            PREMIUM_MODEL,
            "premium_models",
            DEFAULT_PREMIUM_BUDGET_ID,
            id="premium",
        ),
    ],
)
def test_removed_member_spend_moves_to_the_personal_row_and_the_project_row_is_kept(
    budget_fixture,
    llm_model,
    category,
    personal_budget_id,
    request,
    keycloak_user_2,
    user1_project_utils,
    user2_assistants,
    user2_assistant_utils,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. Project with a budget of the category (platform or premium); user 2 is a member.
    # 2. User 2 chats once in the project; wait until the project's ledger >= 0.005.
    # 3. API: the project row equals that ledger and the personal row shows nothing.
    # 4. User 1 removes user 2 from the project (waits for the budget cache); user 2 chats once
    #    under their personal project; wait until the personal ledger >= 0.005; the project's
    #    ledger must not have grown.
    # 5. API: the project row keeps its value, the personal row shows the new spend, and the
    #    user rows add both.
    # Variant: platform = a platform-model assistant, platform budget; premium = the premium
    #          model, premium budget.

    # Step 1: the project (the fixture deletes it).
    email, _ = keycloak_user_2
    project_name, user2_id, _, _ = request.getfixturevalue(budget_fixture)
    projects = [project_name, email]

    # Step 2: one chat in the project.
    logger.info("Phase 1: the member chats in project %s", project_name)
    project_assistant = user2_assistants(project_name, llm_model)
    user2_assistant_utils.ask_assistant(project_assistant, budget_chat_prompt_bigger())
    project_ledger = wait_for_visible_spend(
        lambda: admin_project_utils.get_project_budget_spending(project_name, category),
        "One chat of the member in the project",
    )

    def read_projects():
        return analytics_utils.get_project_costs(projects, user2_id)

    # Step 3: the analytics before the removal.
    before_removal = {project_name: project_ledger, email: 0.0}
    assert_figures_close_to(
        wait_for_values_close_to(
            read_projects, before_removal, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        before_removal,
        "Before the removal the project row must equal the ledger, and the personal row show nothing",
    )

    # Step 4: remove the member, one chat under the personal project.
    logger.info("Phase 2: the member is removed and chats under the personal project")
    user1_project_utils.remove_user_from_project(project_name, user2_id)
    sleep(BUDGET_CACHE_DELAY)
    personal_assistant = user2_assistants(email, llm_model)
    user2_assistant_utils.ask_assistant(personal_assistant, budget_chat_prompt_bigger())
    personal_ledger = wait_for_visible_spend(
        lambda: admin_project_utils.get_member_budget_spending(
            personal_budget_id, category, user2_id
        ),
        "One chat after the removal",
    )
    assert_that(
        admin_project_utils.get_project_budget_spending(project_name, category),
        close_to(project_ledger, INSIGHTS_MONEY_TOLERANCE),
        "The ledger of the project must not grow with the spend after the removal",
    )

    # Step 5: the analytics after the removal.
    def read_insights():
        return {
            **read_projects(),
            "total_spent_by_user": sum_costs(
                analytics_utils.get_users_spending_rows(user2_id)
            ),
            "platform_spent_by_user": sum_costs(
                analytics_utils.get_platform_spending_rows(user2_id)
            ),
        }

    expected = {
        project_name: project_ledger,
        email: personal_ledger,
        "total_spent_by_user": project_ledger + personal_ledger,
        "platform_spent_by_user": project_ledger + personal_ledger,
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_insights, expected, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected,
        "The project row must keep its value, the later spend show under the personal row, "
        "and the user rows add both",
    )


# ── TC_012 ─────────────────────────────────────────────────────────────────────


# @case automate-analytics-insights-page-tests_TC_012
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
def test_insights_follow_the_default_project_when_it_changes_and_is_removed(
    keycloak_user_2,
    user2_id,
    user_utils,
    user1_project_utils,
    user2_skills_utils,
    budget_project_factory,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. Two projects with a platform budget; user 2 is a member of both; the first is the
    #    default project (waits for the budget cache).
    # 2. User 2 sends a skill refinement (billed to no asset), one more while the settled
    #    ledger is below 0.005 (at most five); the first project's ledger is read; API: only
    #    the first project shows spend.
    # 3. The default project is changed to the second (waits for the cache); the same requests
    #    until the second project's ledger >= 0.005; API: the first keeps its total.
    # 4. User 1 removes user 2 from the second project (waits for the cache); the same
    #    requests until the personal ledger >= 0.005; API: both projects are frozen and the
    #    personal row shows the spend.

    # Step 1: the projects (the factory deletes them) and the default project.
    email, _ = keycloak_user_2
    first_project = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (user2_id,))
    second_project = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (user2_id,))
    user_utils.set_default_project(user2_id, first_project)
    sleep(BUDGET_CACHE_DELAY)
    projects = [first_project, second_project, email]

    def assert_project_rows(expected, message):
        """Wait until Total Spent by Project shows ``expected``; a failure prints the rows."""
        diagnostics = table_diagnostics(
            {
                "Total Spent by Project": lambda: analytics_utils.get_project_cost_rows(
                    projects, user2_id
                ),
                "Total Spent by User": lambda: analytics_utils.get_users_spending_rows(
                    user2_id
                ),
            },
            summary=lambda: analytics_utils.get_money_cards(user2_id),
        )
        assert_figures_close_to(
            wait_for_values_close_to(
                lambda: analytics_utils.get_project_costs(projects, user2_id),
                expected,
                timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
            ),
            expected,
            message,
            diagnostics=diagnostics,
        )

    def send_generation():
        """A skill refinement with a long answer asked for: billed to no asset."""
        user2_skills_utils.refine_skill(
            instructions="Greet visitors", refine_prompt=budget_chat_prompt_bigger()
        )

    # Step 2: one request, only the first project is charged.
    logger.info("Phase 1: only the initial default project is charged")
    first_ledger, _ = generate_visible_spend(
        send_generation,
        lambda: admin_project_utils.get_project_budget_spending(
            first_project, "platform"
        ),
        "The skill refinement on the initial default project",
        max_messages=INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES,
    )
    assert_project_rows(
        {first_project: first_ledger, second_project: 0.0, email: 0.0},
        "Only the initial default project must show the spend",
    )

    # Step 3: the default changes, the old total freezes.
    logger.info("Phase 2: the default changes, the old total freezes")
    user_utils.set_default_project(user2_id, second_project)
    sleep(BUDGET_CACHE_DELAY)
    second_ledger, _ = generate_visible_spend(
        send_generation,
        lambda: admin_project_utils.get_project_budget_spending(
            second_project, "platform"
        ),
        "The skill refinement on the new default project",
        max_messages=INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES,
    )
    assert_project_rows(
        {first_project: first_ledger, second_project: second_ledger, email: 0.0},
        "The first project must keep its total and the new default show only the later spend",
    )

    # Step 4: the default membership is removed, the spend turns personal.
    logger.info("Phase 3: the default membership is removed, spend turns personal")
    user1_project_utils.remove_user_from_project(second_project, user2_id)
    sleep(BUDGET_CACHE_DELAY)
    personal_ledger, _ = generate_visible_spend(
        send_generation,
        lambda: admin_project_utils.get_member_budget_spending(
            DEFAULT_PLATFORM_BUDGET_ID, "platform", user2_id
        ),
        "The skill refinement after the removal",
        max_messages=INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES,
    )
    assert_project_rows(
        {
            first_project: first_ledger,
            second_project: second_ledger,
            email: personal_ledger,
        },
        "Both projects must stay frozen and the personal row show the spend after the removal",
    )


# ── TC_013 ─────────────────────────────────────────────────────────────────────


# @case automate-analytics-insights-page-tests_TC_013
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.parametrize("request_name", GENERATION_REQUEST_NAMES)
@pytest.mark.parametrize(
    "has_default, expected_charged",
    [
        pytest.param(True, "default_project", id="with_default"),
        pytest.param(False, "personal", id="without_default"),
    ],
)
def test_ai_generation_shows_under_the_default_project_or_the_personal_project(
    request_name,
    has_default,
    expected_charged,
    keycloak_user_2,
    user2_id,
    user_utils,
    budget_project_factory,
    user2_assistant_utils,
    user2_skills_utils,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. One project with a platform budget; user 2 is a member; with "with_default" it is the
    #    default project (waits for the budget cache).
    # 2. User 2 sends the generation request (billed to no asset), one more while the settled
    #    ledger is below 0.005 (at most five); the ledger is the default project's, or the
    #    personal one without a default.
    # 3. API: only the charged project shows spend, and its row equals the final ledger.
    # Variant: request = assistant_generate, assistant_prompt_generate or skill_refine;
    #          with_default = the project is the default and is charged; without_default =
    #          the personal project is charged.

    # Step 1: the project (the factory deletes it), the default project, the cache delay.
    email, _ = keycloak_user_2
    default_project = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (user2_id,))
    if has_default:
        user_utils.set_default_project(user2_id, default_project)
    sleep(BUDGET_CACHE_DELAY)
    charged_project = {"default_project": default_project, "personal": email}[
        expected_charged
    ]
    ledgers = {
        "default_project": lambda: admin_project_utils.get_project_budget_spending(
            default_project, "platform"
        ),
        "personal": lambda: admin_project_utils.get_member_budget_spending(
            DEFAULT_PLATFORM_BUDGET_ID, "platform", user2_id
        ),
    }

    # Step 2: the generation request(s), then the final ledger.
    logger.info("Sending %s, expecting %s", request_name, charged_project)
    # The cost of one generation request varies a lot with the same text (0.001 to 0.005), so
    # while the settled ledger is under the floor one more request is sent
    # (INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES at most); the project row is compared with the
    # final ledger, which includes every request sent.
    ledger, sent = generate_visible_spend(
        lambda: INSIGHTS_GENERATION_REQUESTS[request_name](
            user2_assistant_utils, user2_skills_utils
        ),
        ledgers[expected_charged],
        f"The {request_name} request (repeated while the ledger is under the floor)",
        max_messages=INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES,
    )
    # Step 3: the analytics.
    assert_that(
        analytics_utils.wait_for_projects_with_spend(
            [default_project, email], charged_project, user2_id
        ),
        equal_to({charged_project}),
        f"The analytics must show only the project the {sent} {request_name} request(s) "
        "were charged to",
    )
    expected = {charged_project: ledger}
    assert_figures_close_to(
        wait_for_values_close_to(
            lambda: analytics_utils.get_project_costs([charged_project], user2_id),
            expected,
            timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        ),
        expected,
        f"The charged project row must equal the ledger of the {sent} {request_name} "
        "request(s) sent",
    )


# ── TC_016 ─────────────────────────────────────────────────────────────────────


# @case automate-analytics-insights-page-tests_TC_016
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
def test_chat_through_the_global_litellm_integration_is_attributed_to_the_projects_in_the_analytics(
    keycloak_user_2,
    user2_project1_with_platform_budget,
    lifecycle_project2_with_all_three_budgets,
    user2_litellm_key,
    user2_global_integration_project1,
    user2_assistants,
    user2_assistant_utils,
    lite_llm_budget_utils,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. Two projects with budgets (project 1: platform; project 2: all three) and the user's
    #    own global LiteLLM key as an integration; baseline of the money figures.
    # 2. User 2 chats once in each context: project 1, project 2 and the personal project.
    # 3. The user's own key spent >= 0.005.
    # 4. The project keys are at 0 and the ledger is 0 (the ledger does not track the user's
    #    own key).
    # 5. API: wait for the three chats in Assistants Chats (advisory, not a gate).
    # 6. API: wait until each Total Spent by Project row (both projects and the personal one)
    #    is above its baseline.
    # 7. No row is left at its baseline; a failure prints the deltas, the key spend and the
    #    raw rows.

    # Step 1: the projects, the global key integration (the fixtures delete them), baseline.
    user2_email, _ = keycloak_user_2
    project1_name = user2_project1_with_platform_budget
    project2_name, user2_id = lifecycle_project2_with_all_three_budgets
    projects = [project1_name, project2_name, user2_email]

    def read_money():
        summary = analytics_utils.get_summary_values(user2_id)
        return {
            MONEY_CARD_TOTAL: summary[MONEY_CARD_TOTAL],
            MONEY_CARD_PLATFORM: summary[MONEY_CARD_PLATFORM],
            MONEY_CARD_CLI: summary[MONEY_CARD_CLI],
            MONEY_CARD_EMBEDDING: summary[MONEY_CARD_EMBEDDING],
            "total_spent_by_user": sum_costs(
                analytics_utils.get_users_spending_rows(user2_id)
            ),
            "platform_spent_by_user": sum_costs(
                analytics_utils.get_platform_spending_rows(user2_id)
            ),
            **analytics_utils.get_project_costs(projects, user2_id),
        }

    baseline = read_money()

    # Step 2: one chat in each context.
    logger.info("Chatting once under project 1, project 2 and the personal project")
    user2_assistant_utils.ask_assistant(
        user2_assistants(project1_name), budget_chat_prompt_bigger()
    )
    user2_assistant_utils.ask_assistant(
        user2_assistants(project2_name), budget_chat_prompt_bigger()
    )
    user2_assistant_utils.ask_assistant(
        user2_assistants(user2_email), budget_chat_prompt_bigger()
    )

    # Step 3: the user's own key paid for the three chats.
    key_info = lite_llm_budget_utils.wait_for_key_spending(user2_litellm_key)
    assert_that(key_info, not_none(), "No spend on the user's own LiteLLM key")
    key_spend = wait_for_settled_spend(
        lambda: float(lite_llm_budget_utils.get_key_info(user2_litellm_key)["spend"])
    )
    assert_that(
        key_spend,
        greater_than_or_equal_to(INSIGHTS_MIN_VISIBLE_SPEND),
        "The user's own key must have paid for the three chats, and enough of it that the "
        "analytics figures below are not rounding noise",
    )

    # Step 4: the project keys and the ledger stayed at 0.
    assert_that(
        lite_llm_budget_utils.get_spends(
            {
                "project1_platform": project_key_alias(project1_name, "platform"),
                "project2_platform": project_key_alias(project2_name, "platform"),
                "project2_cli": project_key_alias(project2_name, "cli"),
                "project2_premium": project_key_alias(project2_name, "premium_models"),
            },
            {},
        ),
        has_entries(
            {
                "project1_platform": equal_to(0.0),
                "project2_platform": equal_to(0.0),
                "project2_cli": equal_to(0.0),
                "project2_premium": equal_to(0.0),
            }
        ),
        "The project budget keys must stay unused while the global key pays: the ledger "
        "does not track the user's own key",
    )
    project1_ledger = admin_project_utils.get_project_budget_spending(
        project1_name, "platform"
    )
    project2_ledger = sum(
        admin_project_utils.get_project_budget_spending(project2_name, category)
        for category in ("platform", "cli", "premium_models")
    )
    personal_ledger = admin_project_utils.get_member_budget_spending(
        DEFAULT_PLATFORM_BUDGET_ID, "platform", user2_id
    )
    ledger_total = project1_ledger + project2_ledger + personal_ledger
    assert_that(
        ledger_total, equal_to(0.0), "The ledger must not track the user's own key"
    )

    # Step 5: wait for the three chats in Assistants Chats. The tables list their rows from
    # metric documents, which can arrive after the ledger, so this is not a gate: when it does
    # not reach 3 the test goes on, and a failure of Step 7 reports what the guard saw.
    expected_chats = {"chats": 3.0}
    chats_diagnostics = table_diagnostics(
        {
            "Assistants Chats": lambda: analytics_utils.get_assistants_chats(
                time_period=INSIGHTS_PERIOD, users=user2_id, per_page=INSIGHTS_PAGE_SIZE
            ).data.rows,
        },
        summary=lambda: analytics_utils.get_money_cards(user2_id),
    )
    chats_seen = wait_for_values_close_to(
        lambda: {
            "chats": float(
                sum(
                    row["total_chats"]
                    for row in analytics_utils.get_assistants_chats(
                        time_period=INSIGHTS_PERIOD, users=user2_id
                    ).data.rows
                )
            )
        },
        expected_chats,
        tolerance=0,
        timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
    )

    # Step 6: wait until every Total Spent by Project row (both projects and the personal one)
    # is above its baseline. The ledger stays at 0 because the user's own key pays, but the
    # analytics attribute each chat's spend to the project it was generated under.
    def increased(costs):
        return all(
            costs[project] > baseline[project] + INSIGHTS_MONEY_TOLERANCE
            for project in projects
        )

    spend_diagnostics = table_diagnostics(
        {
            "Total Spent by Project": lambda: analytics_utils.get_project_cost_rows(
                projects, user2_id
            ),
            "Total Spent by User": lambda: analytics_utils.get_users_spending_rows(
                user2_id
            ),
            "Platform Spent by User": lambda: analytics_utils.get_platform_spending_rows(
                user2_id
            ),
        },
        summary=lambda: analytics_utils.get_money_cards(user2_id),
    )
    after = poll_until(
        lambda: analytics_utils.get_project_costs(projects, user2_id),
        increased,
        timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        interval=INSIGHTS_POLL_INTERVAL,
    )

    # Step 7: no row is left at its baseline. How the three figures relate to the key spend is
    # not verified, so the deltas and the key spend are only reported in the failure message.
    not_increased = [
        project
        for project in projects
        if not after[project] > baseline[project] + INSIGHTS_MONEY_TOLERANCE
    ]

    def failure_message(project):
        deltas = {name: after[name] - baseline[name] for name in projects}
        message = (
            f"Total Spent by Project of {project} should have increased over the "
            f"baseline {baseline[project]}: it is {after[project]}. Deltas {deltas}, the "
            f"user's own key spent {key_spend}, the ledger holds {ledger_total}. "
            f"The three-chats guard read {chats_seen['chats']} of 3.0 chats in the "
            "Assistants Chats table"
        )
        if chats_seen["chats"] != expected_chats["chats"]:
            message += (
                " (the tables had not taken in all the chats, which may explain it)"
            )
        return with_diagnostics(
            message, lambda: chats_diagnostics() + "\n" + spend_diagnostics()
        )

    if not_increased:
        project = not_increased[0]
        assert_that(
            after[project],
            greater_than(baseline[project] + INSIGHTS_MONEY_TOLERANCE),
            failure_message(project),
        )
