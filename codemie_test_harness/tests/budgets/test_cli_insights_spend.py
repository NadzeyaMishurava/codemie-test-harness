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

"""E2E check of the CLI spend the Analytics CLI Insights tab shows.

Money is compared with the spend ledger only: after the spend settled, every CLI Insights
figure that carries it must equal the CLI ledger, under the project the budget attribution
charged and under no other. Tokens are compared with what LiteLLM logged. Every figure is
read for the users and the projects the test owns, never as a count of a shared table.

Covers:
    TC_001  Money, tokens and active users of a CLI request; platform spend is not counted
    TC_002  The project a CLI request is shown under: a member project with a CLI budget, a
            member project without a budget (funded default project, or none), no project
            sent (funded default project, or none)
    TC_003  Two users in one project: the project row adds both, Top Spenders ranks them by
            cost, All Users pages them and lists them alphabetically
    TC_004  A member removed from a project: the earlier spend stays under the project, the
            later spend shows under the personal project
    TC_005  The default project changed, then the user removed from it: new CLI spend follows
            the default, earlier spend stays where it was
    TC_007  Requests by Model counts a CLI request of the default and of the premium model
    TC_014  A user with platform spend only is not counted or listed in CLI Insights
    TC_019  A CLI session as the real CLI sends it (proxy requests on two models, then the
            session): the user dialog lists both models and Requests by Model counts them
    TC_016  A CLI request that names its repository and branch is listed under them in the
            user dialog, not under 'Cowork'
"""

import logging
from urllib.parse import quote
from datetime import datetime, timedelta, timezone
from time import sleep

import pytest
from hamcrest import (
    assert_that,
    has_length,
    contains_exactly,
    empty,
    equal_to,
    greater_than,
    not_,
)

from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    INSIGHTS_LEDGER_TIMEOUT,
    INSIGHTS_MONEY_TOLERANCE,
    INSIGHTS_TABLES_WAIT_TIMEOUT,
    MONEY_CARD_PLATFORM,
)
from codemie_test_harness.tests.test_data.budget_test_data import (
    BUDGET_CACHE_DELAY,
    CLI_BUDGET_CATEGORIES,
    DEFAULT_CLI_BUDGET_ID,
    DEFAULT_PLATFORM_BUDGET_ID,
    PREMIUM_MODEL,
    budget_chat_prompt_bigger,
)
from codemie_test_harness.tests.test_data.cli_insights_test_data import (
    ALL_USERS_ORDER_DEFECT,
    CHARGED_CLI_REQUESTS,
    DIALOG_EST_MONTHLY,
    DIALOG_TOTAL_COST,
    OVERVIEW_COST,
    OVERVIEW_DAU,
    OVERVIEW_MAU,
    OVERVIEW_TOKENS,
    OVERVIEW_USERS,
    USER_COST_TABLES,
)
from codemie_test_harness.tests.utils.analytics_utils import (
    assert_figures_close_to,
    assert_insights_figure,
    table_diagnostics,
    wait_for_values_close_to,
)
from codemie_test_harness.tests.utils.cli_insights_utils import (
    CliInsightsSession,
    cli_session_proxy_headers,
    ingest_cli_session,
    KnownDefectSymptom,
)
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.utils.budget_usage_utils import (
    send_cli_request,
    wait_for_settled_member_spend,
    wait_for_settled_project_spend,
    wait_for_settled_spend,
)

logger = logging.getLogger(__name__)

# How far before the test the LiteLLM request log is read; the user is created by the test,
# so nothing older belongs to it.
LITELLM_LOG_LOOKBACK = timedelta(minutes=5)


# ── TC_001 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_001
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.api
def test_cli_spend_tokens_and_active_users_equal_the_ledger_and_litellm(
    keycloak_user,
    user_id,
    default_llm,
    user_assistant,
    user_assistant_utils,
    user_proxy_utils,
    admin_project_utils,
    lite_llm_budget_utils,
    analytics_utils,
):
    # Steps:
    # 1. A fresh budget user (no project); note the time the LiteLLM log is read from.
    # 2. The user chats once with a personal assistant; wait until the platform ledger settled.
    # 3. The user sends one CLI proxy request; wait until the personal CLI ledger settled.
    # 4. API: wait until Total Cost, the cost of the user in Top Users by Cost, Top Spenders and
    #    All Users, and Total Cost of the user dialog equal the CLI ledger (the platform spend
    #    is not part of them); Est. Monthly of the dialog is that cost over the one-day
    #    window, times 20; DAU and MAU count the user.
    # 5. LiteLLM: Total Tokens of the overview equal the tokens logged for the CLI request.

    # Step 1: the user and the start of the log window.
    email, _ = keycloak_user
    since = datetime.now(timezone.utc) - LITELLM_LOG_LOOKBACK

    # Step 2: one platform chat, which the CLI figures must not count.
    assistant = user_assistant(project_name=email)
    logger.info("Chatting with a personal assistant as %s", email)
    user_assistant_utils.ask_assistant(assistant, budget_chat_prompt_bigger())
    platform_ledger = wait_for_settled_member_spend(
        admin_project_utils, DEFAULT_PLATFORM_BUDGET_ID, "platform", user_id
    )
    assert_that(platform_ledger, greater_than(0), "The ledger must show the chat")

    # Step 3: one CLI request and its ledger.
    logger.info("Sending one CLI request as %s", email)
    send_cli_request(user_proxy_utils, default_llm.base_name)
    cli_ledger = wait_for_settled_member_spend(
        admin_project_utils, DEFAULT_CLI_BUDGET_ID, "cli", user_id
    )
    assert_that(cli_ledger, greater_than(0), "The ledger must show the CLI request")
    assert_that(
        cli_ledger, not_(platform_ledger), "The two ledgers must carry different spend"
    )

    # Step 4: the analytics, read for the user.
    def read_cost_figures():
        sections = analytics_utils.get_cli_insights_user_sections(
            email,
            user_id,
            sections=("key_metrics",),
        )
        overview = analytics_utils.get_cli_insights_overview(user_id)
        return {
            "total_cost": overview[OVERVIEW_COST],
            "dau": overview[OVERVIEW_DAU],
            "mau": overview[OVERVIEW_MAU],
            "dialog_total_cost": sections["key_metrics"][DIALOG_TOTAL_COST],
            "dialog_est_monthly": sections["key_metrics"][DIALOG_EST_MONTHLY],
            **{
                table: analytics_utils.get_cli_insights_user_costs(table, user_id)
                for table in USER_COST_TABLES
            },
        }

    expected = {
        "total_cost": cli_ledger,
        "dau": 1.0,
        "mau": 1.0,
        "dialog_total_cost": cli_ledger,
        "dialog_est_monthly": round(cli_ledger * 20, 2),
        **dict.fromkeys(USER_COST_TABLES, cli_ledger),
    }
    diagnostics = table_diagnostics(
        {
            table: lambda table=table: analytics_utils.get_cli_insights_rows(
                table, user_id
            )
            for table in USER_COST_TABLES
        }
    )
    assert_figures_close_to(
        wait_for_values_close_to(
            read_cost_figures, expected, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected,
        "Every CLI Insights money figure must equal the CLI ledger, not the platform one",
        diagnostics=diagnostics,
    )

    # Step 5: the tokens LiteLLM logged for the personal CLI customer.
    litellm = lite_llm_budget_utils.wait_for_end_user_token_usage(
        f"{email}_{DEFAULT_CLI_BUDGET_ID}", since
    )
    assert_that(litellm.request_count, greater_than(0), "LiteLLM logged no request")
    expected_tokens = {OVERVIEW_TOKENS: litellm.total_tokens}
    assert_figures_close_to(
        wait_for_values_close_to(
            lambda: {
                OVERVIEW_TOKENS: analytics_utils.get_cli_insights_overview(user_id)[
                    OVERVIEW_TOKENS
                ]
            },
            expected_tokens,
            tolerance=0,
            timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        ),
        expected_tokens,
        "Total Tokens must equal the tokens LiteLLM logged for the CLI request",
        tolerance=0,
    )


# ── TC_002 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_002
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.parametrize(
    "charged", list(CHARGED_CLI_REQUESTS.values()), ids=list(CHARGED_CLI_REQUESTS)
)
@pytest.mark.api
def test_cli_request_is_shown_under_the_project_that_was_charged(
    charged,
    keycloak_user_2,
    user2_id,
    user_utils,
    user2_proxy_utils,
    default_llm,
    budget_project_factory,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. Projects the case needs (a named project with a CLI budget, or without a budget; a
    #    funded default project, or none); the default project is set (waits for the budget
    #    cache).
    # 2. User 2 sends one CLI request, naming the project or none.
    # 3. Wait until the CLI ledger that pays the request settled: the CLI ledger of the funded
    #    project, or the personal CLI ledger.
    # 4. API: wait until the project row of the project the request is shown under equals that
    #    ledger, every other project has no row, no project outside the case has any cost, and
    #    the cost of the user in Top Users by Cost equals it too.
    # Cases: see CHARGED_CLI_REQUESTS; the money is shown under the project whose budget was
    #        charged, and a call the personal budget pays stays under the project it was made in.

    # Step 1: the projects (the factory deletes them) and the default project.
    email, _ = keycloak_user_2
    named = None
    if charged.named_project_budget is not None:
        named = budget_project_factory(
            CLI_BUDGET_CATEGORIES if charged.named_project_budget else None,
            (user2_id,),
        )
    default = None
    if charged.default_project:
        default = budget_project_factory(CLI_BUDGET_CATEGORIES, (user2_id,))
        user_utils.set_default_project(user2_id, default)
    sleep(BUDGET_CACHE_DELAY)
    projects = {"named": named, "default": default, "personal": email}
    listed = [name for name in projects.values() if name]

    # Step 2: one CLI request.
    logger.info("Sending one CLI request naming %s as %s", named, email)
    send_cli_request(user2_proxy_utils, default_llm.base_name, named)

    # Step 3: the ledger that pays it.
    if charged.paid_by == "personal":
        ledger = wait_for_settled_member_spend(
            admin_project_utils, DEFAULT_CLI_BUDGET_ID, "cli", user2_id
        )
    else:
        ledger = wait_for_settled_project_spend(
            admin_project_utils, projects[charged.paid_by], "cli"
        )
    assert_that(ledger, greater_than(0), "The ledger must show the CLI request")

    # Step 4: the analytics, read for the user and the projects.
    shown_under = projects[charged.shown_under]

    def read_insights():
        costs = analytics_utils.get_cli_insights_project_costs(listed, user2_id)
        every_project = analytics_utils.get_cli_insights_rows(
            "get_cli_insights_top_projects_by_cost", user2_id
        )
        return {
            **costs,
            "projects_with_cost": float(
                sum(1 for row in every_project if (row["total_cost"] or 0.0) > 0)
            ),
            "top_users_by_cost": analytics_utils.get_cli_insights_user_costs(
                "get_cli_insights_top_users_by_cost", user2_id
            ),
        }

    expected = {
        **{name: (ledger if name == shown_under else 0.0) for name in listed},
        "projects_with_cost": 1.0,
        "top_users_by_cost": ledger,
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_insights,
            expected,
            tolerance=INSIGHTS_MONEY_TOLERANCE,
            timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        ),
        expected,
        f"The CLI request must be shown under the {charged.shown_under} project only, "
        f"with the ledger of the {charged.paid_by} budget",
        diagnostics=table_diagnostics(
            {
                "Top Projects by Cost": lambda: analytics_utils.get_cli_insights_rows(
                    "get_cli_insights_top_projects_by_cost", user2_id
                )
            }
        ),
    )


# ── TC_003 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_003
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.xfail(
    raises=KnownDefectSymptom, strict=True, reason=ALL_USERS_ORDER_DEFECT
)
@pytest.mark.api
def test_two_users_in_one_project_add_up_and_rank_by_cost(
    keycloak_user_1,
    keycloak_user_2,
    user1_id,
    user2_id,
    user1_client,
    user2_client,
    user1_proxy_utils,
    user2_proxy_utils,
    default_llm,
    budget_project_factory,
    admin_budget_usage_utils,
    analytics_utils,
):
    # Steps:
    # 1. One project with a CLI budget; users 1 and 2 are both members (waits for the budget
    #    cache). The user whose name comes later in the alphabet pays for two requests, so the
    #    order of the cost is the reverse of the alphabetical order.
    # 2. The first user in the alphabet sends one CLI request naming the project; wait until
    #    their CLI spend in the project settled.
    # 3. The other user sends one CLI request naming the project.
    # 4. The same user sends a second one; wait until their CLI spend settled.
    # 5. API: wait until the project row equals the sum of both ledgers and Top Spenders lists
    #    each user with their own ledger.
    # 6. API: Top Spenders ranks the user who paid more first; pages of one row of All Users
    #    show the users one by one in the order of the full list.
    # 7. API: All Users lists the users alphabetically, as its description says.

    # Step 1: the shared project (the factory deletes it) and who pays for what.
    project_name = budget_project_factory(CLI_BUDGET_CATEGORIES, (user2_id,))
    sleep(BUDGET_CACHE_DELAY)
    both_users = f"{user1_id},{user2_id}"
    payers = sorted(
        [
            (
                user1_client.users.about_me().name,
                user1_id,
                keycloak_user_1[0],
                user1_proxy_utils,
            ),
            (
                user2_client.users.about_me().name,
                user2_id,
                keycloak_user_2[0],
                user2_proxy_utils,
            ),
        ],
        key=lambda payer: payer[0].lower(),
    )
    (first_name, first_id, first_email, first_proxy) = payers[0]
    (later_name, later_id, later_email, later_proxy) = payers[1]

    def settled_ledger(user_id):
        return wait_for_settled_spend(
            lambda: admin_budget_usage_utils.get_member_project_spending(
                user_id, project_name, "cli"
            )
        )

    # Step 2: the first user's request and ledger.
    logger.info("The users send CLI requests naming project %s", project_name)
    send_cli_request(first_proxy, default_llm.base_name, project_name)
    first_ledger = settled_ledger(first_id)
    assert_that(first_ledger, greater_than(0), "The ledger must show the first request")

    # Step 3: the other user's first request and ledger.
    send_cli_request(later_proxy, default_llm.base_name, project_name)
    later_first_ledger = settled_ledger(later_id)
    assert_that(
        later_first_ledger, greater_than(0), "The ledger must show the second user"
    )

    # Step 4: the other user's second request, and the ledger once it grew and settled.
    send_cli_request(later_proxy, default_llm.base_name, project_name)
    poll_until(
        lambda: admin_budget_usage_utils.get_member_project_spending(
            later_id, project_name, "cli"
        ),
        lambda ledger: ledger > later_first_ledger,
        timeout=INSIGHTS_LEDGER_TIMEOUT,
        interval=10,
    )
    later_ledger = settled_ledger(later_id)
    assert_that(
        later_ledger,
        greater_than(first_ledger),
        "Two requests must cost more than one",
    )

    # Step 5: the project row and Top Spenders.
    def read_costs():
        rows = analytics_utils.get_cli_insights_rows(
            "get_cli_insights_top_spenders", both_users, project_name
        )
        by_email = {row["user_email"].lower(): row["total_cost"] for row in rows}
        return {
            "project": analytics_utils.get_cli_insights_project_costs(
                [project_name], both_users
            )[project_name],
            "first_user": by_email.get(first_email.lower()),
            "later_user": by_email.get(later_email.lower()),
            "user_rows": float(len(rows)),
        }

    expected = {
        "project": first_ledger + later_ledger,
        "first_user": first_ledger,
        "later_user": later_ledger,
        "user_rows": 2.0,
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_costs, expected, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected,
        "The project must show the sum of both ledgers, and Top Spenders each user with "
        "their own ledger",
    )

    # Step 6: ranks and pages.
    spenders = analytics_utils.get_cli_insights_rows(
        "get_cli_insights_top_spenders", both_users, project_name
    )
    assert_that(
        [(row["rank"], row["user_email"].lower()) for row in spenders],
        contains_exactly((1, later_email.lower()), (2, first_email.lower())),
        "Top Spenders must rank the user who paid more first",
    )
    all_users = analytics_utils.get_cli_insights_rows(
        "get_cli_insights_users", both_users, project_name
    )
    names = [row["user_name"] for row in all_users]
    assert_that(
        sorted(names),
        equal_to(sorted([first_name, later_name])),
        "All Users must list each of the two users exactly once",
    )
    pages = [
        analytics_utils.get_cli_insights_rows(
            "get_cli_insights_users", both_users, project_name, per_page=1, page=page
        )
        for page in (0, 1)
    ]
    for number, page in enumerate(pages):
        assert_that(
            page, has_length(1), f"Page {number} of one row must hold exactly one user"
        )
    paged_names = [row["user_name"] for page in pages for row in page]
    assert_that(
        sorted(paged_names),
        equal_to(sorted([first_name, later_name])),
        "Pages of one row must show each of the two users exactly once",
    )
    assert_that(
        paged_names,
        contains_exactly(*names),
        "Pages of one row must show the users one by one in the order of the full list",
    )

    # Step 7: the order of All Users. Both users are listed once by now, so the only symptom
    # taken as the known defect is the order of the spend: the user who paid more comes first.
    if names == [later_name, first_name]:
        raise KnownDefectSymptom(
            f"All Users lists {later_name}, who paid more, before {first_name}: spend order"
        )
    assert_that(
        names,
        contains_exactly(first_name, later_name),
        "All Users must list the users alphabetically",
    )


# ── TC_004 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_004
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.api
def test_removed_member_cli_spend_moves_to_the_personal_project_and_the_project_row_is_kept(
    keycloak_user_2,
    user1_project_utils,
    lifecycle_project_with_cli_budget,
    user2_proxy_utils,
    default_llm,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. A project with a CLI budget; user 2 is a member.
    # 2. User 2 sends one CLI request naming the project; wait until the project's CLI ledger
    #    settled.
    # 3. API: the project row equals that ledger and the personal project shows nothing.
    # 4. User 1 removes user 2 from the project (waits for the budget cache); user 2 sends one
    #    CLI request without a project; wait until the personal CLI ledger settled; the
    #    project's ledger must not have grown.
    # 5. API: the project row keeps its value, the personal project shows the new spend, and
    #    the cost of the user adds both.

    # Step 1: the project (the fixture deletes it).
    email, _ = keycloak_user_2
    project_name, user2_id, _, _ = lifecycle_project_with_cli_budget
    projects = [project_name, email]

    # Step 2: one CLI request in the project.
    logger.info("Phase 1: the member sends a CLI request naming %s", project_name)
    send_cli_request(user2_proxy_utils, default_llm.base_name, project_name)
    project_ledger = wait_for_settled_project_spend(
        admin_project_utils, project_name, "cli"
    )
    assert_that(project_ledger, greater_than(0), "The ledger must show the request")

    # Step 3: the analytics before the removal.
    before_removal = {project_name: project_ledger, email: 0.0}
    assert_figures_close_to(
        wait_for_values_close_to(
            lambda: analytics_utils.get_cli_insights_project_costs(projects, user2_id),
            before_removal,
            timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        ),
        before_removal,
        "Before the removal the project row must equal the ledger, and the personal project "
        "show nothing",
    )

    # Step 4: remove the member, one CLI request without a project.
    logger.info("Phase 2: the member is removed and sends a CLI request")
    user1_project_utils.remove_user_from_project(project_name, user2_id)
    sleep(BUDGET_CACHE_DELAY)
    send_cli_request(user2_proxy_utils, default_llm.base_name)
    personal_ledger = wait_for_settled_member_spend(
        admin_project_utils, DEFAULT_CLI_BUDGET_ID, "cli", user2_id
    )
    assert_that(personal_ledger, greater_than(0), "The ledger must show the request")
    assert_figures_close_to(
        {
            "project_ledger": admin_project_utils.get_project_budget_spending(
                project_name, "cli"
            )
        },
        {"project_ledger": project_ledger},
        "The ledger of the project must not grow with the spend after the removal",
    )

    # Step 5: the analytics after the removal.
    def read_insights():
        return {
            **analytics_utils.get_cli_insights_project_costs(projects, user2_id),
            "top_users_by_cost": analytics_utils.get_cli_insights_user_costs(
                "get_cli_insights_top_users_by_cost", user2_id
            ),
        }

    expected = {
        project_name: project_ledger,
        email: personal_ledger,
        "top_users_by_cost": project_ledger + personal_ledger,
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_insights, expected, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected,
        "The project row must keep its value, the later spend show under the personal "
        "project, and the cost of the user add both",
    )


# ── TC_005 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_005
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.api
def test_cli_spend_follows_the_default_project_when_it_changes_and_is_removed(
    keycloak_user_2,
    user2_id,
    user_utils,
    user1_project_utils,
    user2_proxy_utils,
    default_llm,
    budget_project_factory,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. Two projects with a CLI budget; user 2 is a member of both; the first is the default
    #    project (waits for the budget cache).
    # 2. User 2 sends one CLI request without a project; wait until the first project's CLI
    #    ledger settled; API: only the first project shows spend.
    # 3. The default project is changed to the second (waits for the cache); the same request;
    #    wait until the second project's ledger settled; API: the first keeps its total.
    # 4. User 1 removes user 2 from the second project (waits for the cache); the same request;
    #    wait until the personal CLI ledger settled; API: both projects are frozen and the
    #    personal project shows the spend.

    # Step 1: the projects (the factory deletes them) and the default project.
    email, _ = keycloak_user_2
    first_project = budget_project_factory(CLI_BUDGET_CATEGORIES, (user2_id,))
    second_project = budget_project_factory(CLI_BUDGET_CATEGORIES, (user2_id,))
    user_utils.set_default_project(user2_id, first_project)
    sleep(BUDGET_CACHE_DELAY)
    projects = [first_project, second_project, email]

    def assert_project_rows(expected, message):
        assert_figures_close_to(
            wait_for_values_close_to(
                lambda: analytics_utils.get_cli_insights_project_costs(
                    projects, user2_id
                ),
                expected,
                timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
            ),
            expected,
            message,
            diagnostics=table_diagnostics(
                {
                    "Top Projects by Cost": lambda: analytics_utils.get_cli_insights_rows(
                        "get_cli_insights_top_projects_by_cost", user2_id
                    )
                }
            ),
        )

    # Step 2: the first default project pays.
    logger.info("Phase 1: the default project is %s", first_project)
    send_cli_request(user2_proxy_utils, default_llm.base_name)
    first_ledger = wait_for_settled_project_spend(
        admin_project_utils, first_project, "cli"
    )
    assert_that(first_ledger, greater_than(0), "The ledger must show the request")
    assert_project_rows(
        {first_project: first_ledger, second_project: 0.0, email: 0.0},
        "Only the first default project must show the spend",
    )

    # Step 3: the default project changes.
    logger.info("Phase 2: the default project becomes %s", second_project)
    user_utils.set_default_project(user2_id, second_project)
    sleep(BUDGET_CACHE_DELAY)
    send_cli_request(user2_proxy_utils, default_llm.base_name)
    second_ledger = wait_for_settled_project_spend(
        admin_project_utils, second_project, "cli"
    )
    assert_that(second_ledger, greater_than(0), "The ledger must show the request")
    assert_project_rows(
        {first_project: first_ledger, second_project: second_ledger, email: 0.0},
        "The new default project must show the new spend and the first keep its total",
    )

    # Step 4: the user leaves the default project.
    logger.info("Phase 3: the member is removed from %s", second_project)
    user1_project_utils.remove_user_from_project(second_project, user2_id)
    sleep(BUDGET_CACHE_DELAY)
    send_cli_request(user2_proxy_utils, default_llm.base_name)
    personal_ledger = wait_for_settled_member_spend(
        admin_project_utils, DEFAULT_CLI_BUDGET_ID, "cli", user2_id
    )
    assert_that(personal_ledger, greater_than(0), "The ledger must show the request")
    assert_project_rows(
        {
            first_project: first_ledger,
            second_project: second_ledger,
            email: personal_ledger,
        },
        "Both projects must be frozen and the personal project show the new spend",
    )


# ── TC_007 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_007
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.api
def test_requests_by_model_counts_a_cli_request_of_the_default_and_of_the_premium_model(
    keycloak_user,
    user_id,
    default_llm,
    user_proxy_utils,
    analytics_utils,
):
    # Steps:
    # 1. A fresh budget user (no project) sends one CLI request on the default model.
    # 2. The same user sends one CLI request on the premium model.
    # 3. API: wait until Requests by Model counts each model once.

    # Step 1: one request on the default model.
    email, _ = keycloak_user
    logger.info("Sending a CLI request on each model as %s", email)
    send_cli_request(user_proxy_utils, default_llm.base_name)

    # Step 2: one request on the premium model.
    send_cli_request(user_proxy_utils, PREMIUM_MODEL)

    # Step 3: the counts of both models.
    for model in (default_llm.base_name, PREMIUM_MODEL):
        assert_insights_figure(
            f"CLI Requests by Model, model {model} (cli-llms)",
            lambda model=model: analytics_utils.get_model_requests(
                user_id, cli=True
            ).get(model, 0),
            1,
            tolerance=0,
        )


# ── TC_014 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_014
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.api
def test_a_user_with_platform_spend_only_is_not_counted_or_listed_in_cli_insights(
    keycloak_user,
    user_id,
    user_assistant,
    user_assistant_utils,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. A fresh budget user (no project) chats once with a personal assistant; wait until the
    #    platform ledger settled.
    # 2. API: wait until the Insights tab shows that platform spend, so the analytics processed
    #    the chat.
    # 3. API: CLI Insights counts no user and no cost, and lists the user in no table.

    # Step 1: one platform chat.
    email, _ = keycloak_user
    logger.info("Chatting with a personal assistant as %s", email)
    assistant = user_assistant(project_name=email)
    user_assistant_utils.ask_assistant(assistant, budget_chat_prompt_bigger())
    platform_ledger = wait_for_settled_member_spend(
        admin_project_utils, DEFAULT_PLATFORM_BUDGET_ID, "platform", user_id
    )
    assert_that(platform_ledger, greater_than(0), "The ledger must show the chat")

    # Step 2: the platform analytics caught up.
    assert_insights_figure(
        f"Summary Metrics '{MONEY_CARD_PLATFORM}'",
        lambda: analytics_utils.get_summary_values(user_id)[MONEY_CARD_PLATFORM],
        platform_ledger,
    )

    # Step 3: CLI Insights knows nothing of the user.
    overview = analytics_utils.get_cli_insights_overview(user_id)
    assert_that(
        overview[OVERVIEW_USERS], equal_to(0), "Total Users must not count the user"
    )
    assert_that(overview[OVERVIEW_COST], equal_to(0.0), "Total Cost must show no spend")
    for table in (*USER_COST_TABLES,):
        assert_that(
            analytics_utils.get_cli_insights_rows(table, user_id),
            empty(),
            f"The user must not be listed in {table}",
        )


# ── TC_016 ─────────────────────────────────────────────────────────────────────

REQUEST_REPOSITORY = "autotest-org/cli-insights-proxy"
REQUEST_BRANCH = "feature/proxy"
NO_REPOSITORY = "Cowork"


# @case analytics-cli-insights-page-tests_TC_016
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.api
def test_cli_request_names_its_repository_and_branch_in_the_user_dialog(
    keycloak_user,
    user_id,
    default_llm,
    user_proxy_utils,
    analytics_utils,
):
    # Steps:
    # 1. A fresh budget user (no project) sends one CLI request that names a repository and a
    #    branch in the headers the CLI sends (URL-encoded).
    # 2. API: wait until the repositories of the user dialog list that repository and branch,
    #    and no row under 'Cowork', the name shown for a request that names no repository.

    # Step 1: one CLI request with the repository headers.
    email, _ = keycloak_user
    logger.info("Sending a CLI request naming %s as %s", REQUEST_REPOSITORY, email)
    send_cli_request(
        user_proxy_utils,
        default_llm.base_name,
        extra_headers={
            "X-CodeMie-Repository": quote(REQUEST_REPOSITORY, safe=""),
            "X-CodeMie-Branch": quote(REQUEST_BRANCH, safe=""),
        },
    )

    # Step 2: the repositories of the dialog.
    def read_repositories():
        rows = analytics_utils.get_cli_insights_user_sections(
            email, user_id, sections=("repositories",)
        )["repositories"]
        return {
            "named rows": sum(
                row["repository"] == REQUEST_REPOSITORY
                and row["branch"] == REQUEST_BRANCH
                for row in rows
            ),
            "Cowork rows": sum(row["repository"] == NO_REPOSITORY for row in rows),
        }

    expected = {"named rows": 1, "Cowork rows": 0}
    assert_figures_close_to(
        wait_for_values_close_to(
            read_repositories,
            expected,
            tolerance=0,
            timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        ),
        expected,
        "The request must be listed under the repository and branch it named, not under 'Cowork'",
        tolerance=0,
    )


# ── TC_019 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_019
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.api
def test_user_dialog_lists_the_models_of_a_cli_session_as_the_real_cli_sends_it(
    keycloak_user,
    user_id,
    user_client,
    default_llm,
    user_proxy_utils,
    analytics_utils,
):
    # Steps:
    # 1. A fresh budget user (no project) sends one proxy request of a CLI session on the default
    #    model, with the headers the CLI adds (client, session id, request id, model, repository,
    #    branch).
    # 2. The same session sends one proxy request on the premium model.
    # 3. The CLI posts the session (its two documents) on the default model and the same
    #    session id.
    # 4. API: wait until Requests by Model counts the default model twice (the request and the
    #    session) and the premium model once.
    # 5. API: the Models of the user dialog list both models, once for each proxy request.

    # Step 1: the first proxy request.
    email, _ = keycloak_user
    default_model = default_llm.base_name
    session = CliInsightsSession(
        client="codemie-claude",
        repository=REQUEST_REPOSITORY,
        branch=REQUEST_BRANCH,
        prompts=2,
        tools={"read": 2, "edit": 1},
        model=default_model,
    )
    logger.info("Sending a CLI session on two models as %s", email)
    send_cli_request(
        user_proxy_utils,
        default_model,
        extra_headers=cli_session_proxy_headers(session, default_model),
    )

    # Step 2: the second proxy request, on the premium model.
    send_cli_request(
        user_proxy_utils,
        PREMIUM_MODEL,
        extra_headers=cli_session_proxy_headers(session, PREMIUM_MODEL),
    )

    # Step 3: the session the CLI posts at its end.
    ingest_cli_session(user_client, session)

    # Step 4: Requests by Model.
    requests_by_model = {
        f"model {default_model}": 2,
        f"model {PREMIUM_MODEL}": 1,
        "model_rows": 2,
    }

    def read_requests_by_model():
        requests = analytics_utils.get_model_requests(user_id, cli=True)
        return {
            **{f"model {name}": count for name, count in requests.items()},
            "model_rows": len(requests),
        }

    assert_figures_close_to(
        wait_for_values_close_to(
            read_requests_by_model,
            requests_by_model,
            tolerance=0,
            timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        ),
        requests_by_model,
        "Requests by Model must count each proxy request and the posted session",
        tolerance=0,
    )

    # Step 5: the Models of the dialog.
    dialog_models = {
        f"model {default_model}": 1,
        f"model {PREMIUM_MODEL}": 1,
        "model_rows": 2,
    }

    def read_dialog_models():
        rows = analytics_utils.get_cli_insights_user_sections(
            email, user_id, sections=("models",)
        )["models"]
        shown = {name: 0 for name in dialog_models}
        shown.update({f"model {row['model_name']}": row["count"] for row in rows})
        return {**shown, "model_rows": len(rows)}

    assert_figures_close_to(
        wait_for_values_close_to(
            read_dialog_models,
            dialog_models,
            tolerance=0,
            timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        ),
        dialog_models,
        "The Models of the user dialog must list each model of the proxy requests once",
        tolerance=0,
    )
