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

"""E2E check of the money and the tokens the Analytics Insights page shows.

Money is compared with the spend ledger only: after the spend settled, every analytics
figure that carries it must equal the ledger. Tokens are compared with what LiteLLM logged
for the user's requests.

The users these tests create make the only requests in the last-hour window, so every
figure is read for the user (and project) the test owns, never as a count of a shared table.

Covers:
    TC_001  Platform spend of a budgeted project and of the default project
    TC_002  CLI spend and embedding spend (indexing a public Git repository)
    TC_003  Token cards of an assistant chat and of a workflow run, Requests by Model
    TC_006  Routing Analytics of a router model request
    TC_015  Requests by Model of a platform and a premium model, platform/premium split
"""

import logging
from datetime import datetime, timedelta, timezone
from time import sleep

import pytest
from hamcrest import (
    assert_that,
    contains_inanyorder,
    equal_to,
    greater_than,
    greater_than_or_equal_to,
    has_entries,
    not_,
)

from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES,
    INSIGHTS_MIN_VISIBLE_SPEND,
    INSIGHTS_MONEY_TOLERANCE,
    INSIGHTS_TABLES_WAIT_TIMEOUT,
    INSIGHTS_PAGE_SIZE,
    INSIGHTS_PERIOD,
    INSIGHTS_ROUTING_MIN_SHOWN_COST,
    INSIGHTS_ROUTING_ROUNDING_PER_PATH,
    MONEY_CARD_CLI,
    MONEY_CARD_EMBEDDING,
    MONEY_CARD_PLATFORM,
    MONEY_CARD_TOTAL,
    ROUTING_ANALYTICS_CAPABILITY,
    TOKEN_CARD_CACHE_CREATION,
    TOKEN_CARD_CACHE_READ,
    TOKEN_CARD_INPUT,
    TOKEN_CARD_OUTPUT,
    TOKEN_CARD_TOTAL,
)
from codemie_test_harness.tests.test_data.budget_test_data import (
    BUDGET_CACHE_DELAY,
    DEFAULT_CLI_BUDGET_ID,
    PLATFORM_BUDGET_CATEGORIES,
    PREMIUM_MODEL,
    budget_chat_prompt_bigger,
    budget_chat_prompt_biggest,
)
from codemie_test_harness.tests.utils.analytics_utils import (
    assert_figures_close_to,
    assert_insights_figure,
    table_diagnostics,
    sum_costs,
    wait_for_values_close_to,
)
from codemie_test_harness.tests.utils.budget_usage_utils import (
    wait_for_settled_member_spend,
    wait_for_settled_project_spend,
    generate_visible_spend,
    run_workflow,
    send_cli_request,
    wait_for_visible_spend,
)

logger = logging.getLogger(__name__)

# How far before the test the LiteLLM request log is read; the user is created by the test,
# so nothing older belongs to it.
LITELLM_LOG_LOOKBACK = timedelta(minutes=5)


# ── TC_001 ─────────────────────────────────────────────────────────────────────


# @case automate-analytics-insights-page-tests_TC_001
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.timeout(1000)
@pytest.mark.parametrize(
    "asset_categories, has_default, charged, uncharged",
    [
        pytest.param(
            PLATFORM_BUDGET_CATEGORIES,
            False,
            "asset_project",
            "default_project",
            id="project_budget",
        ),
        pytest.param(
            None,
            True,
            "default_project",
            "asset_project",
            id="default_project",
        ),
    ],
)
def test_platform_spend_shows_in_insights_under_the_charged_project(
    asset_categories,
    has_default,
    charged,
    uncharged,
    keycloak_user_2,
    user2_id,
    user_utils,
    budget_project_factory,
    user2_assistant,
    user2_assistant_utils,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. Two projects with a platform budget (the asset project has none in "default_project");
    #    user 2 is a member of both; with "default_project" it is also made the default project.
    # 2. User 2 chats once with an assistant of the asset project; wait until the charged
    #    project's platform ledger >= 0.005; the other project's ledger must be 0.
    # 3. API: wait until the cards, the project rows and the user rows equal the ledger, with
    #    the other project at 0 (a failure prints the raw rows).
    # Variant: project_budget = the asset project has the budget and is charged;
    #          default_project = the asset project has none, the default project is charged.

    # Step 1: projects (the factory deletes them), default project, budget cache delay.
    asset_project = budget_project_factory(asset_categories, (user2_id,))
    default_project = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (user2_id,))
    if has_default:
        user_utils.set_default_project(user2_id, default_project)
    sleep(BUDGET_CACHE_DELAY)
    projects = {"asset_project": asset_project, "default_project": default_project}
    charged_project = projects[charged]
    uncharged_project = projects[uncharged]

    # Step 2: one chat, then the ledger of the charged project (and of the other one).
    logger.info(
        "Chatting with an assistant of %s, expecting %s", asset_project, charged_project
    )
    assistant = user2_assistant(project_name=asset_project)
    user2_assistant_utils.ask_assistant(assistant, budget_chat_prompt_bigger())
    ledger = wait_for_visible_spend(
        lambda: admin_project_utils.get_project_budget_spending(
            charged_project, "platform"
        ),
        "One chat on the charged project",
    )
    assert_that(
        admin_project_utils.get_project_budget_spending(uncharged_project, "platform"),
        equal_to(0.0),
        "The ledger must not charge the other project",
    )

    # Step 3: the analytics. Weekly Money Spent is not checked: its fixed 3-hour UTC buckets
    # cannot isolate a test's own spend.
    def read_insights():
        summary = analytics_utils.get_summary_values(user2_id)
        costs = analytics_utils.get_project_costs(
            [charged_project, uncharged_project], user2_id
        )
        return {
            "total_money_spent": summary[MONEY_CARD_TOTAL],
            "platform_cost": summary[MONEY_CARD_PLATFORM],
            "charged_project": costs[charged_project],
            "uncharged_project": costs[uncharged_project],
            "total_spent_by_user": sum_costs(
                analytics_utils.get_users_spending_rows(user2_id)
            ),
            "platform_spent_by_user": sum_costs(
                analytics_utils.get_platform_spending_rows(user2_id)
            ),
        }

    expected = {
        "total_money_spent": ledger,
        "platform_cost": ledger,
        "charged_project": ledger,
        "uncharged_project": 0.0,
        "total_spent_by_user": ledger,
        "platform_spent_by_user": ledger,
    }
    diagnostics = table_diagnostics(
        {
            "Total Spent by Project": lambda: analytics_utils.get_project_cost_rows(
                [charged_project, uncharged_project], user2_id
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
    assert_figures_close_to(
        wait_for_values_close_to(
            read_insights, expected, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected,
        "Every Insights money figure of the chat must equal the ledger, under the charged project only",
        diagnostics=diagnostics,
    )


# ── TC_002 ─────────────────────────────────────────────────────────────────────


# @case automate-analytics-insights-page-tests_TC_002
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.timeout(600)
def test_cli_spend_shows_in_insights_equal_to_the_ledger(
    keycloak_user,
    user_id,
    user_proxy_utils,
    default_llm,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. User (a fresh budget user, no project) sends one CLI proxy request with the long prompt.
    # 2. Wait until the user's personal CLI ledger shows spend (> 0).
    # 3. API: wait until the CLI cost, total money and CLI Spent by User equal the ledger.
    # 4. API: CLI Requests by Model counts the one request.
    # Compare with the embedding test, which spends through an indexing.

    # Step 1: one CLI request (both CLI headers, see cli_request_headers).
    logger.info("Sending one CLI request as %s", keycloak_user[0])
    send_cli_request(user_proxy_utils, default_llm.base_name)

    # Step 2: the personal CLI ledger.
    ledger = wait_for_settled_member_spend(
        admin_project_utils, DEFAULT_CLI_BUDGET_ID, "cli", user_id
    )
    assert_that(ledger, greater_than(0), "The ledger must show the CLI request")

    # Step 3: the analytics. Weekly Money Spent is not checked: its fixed 3-hour UTC buckets
    # cannot isolate a test's own spend.
    def read_insights():
        summary = analytics_utils.get_summary_values(user_id)
        return {
            "cli_cost": summary[MONEY_CARD_CLI],
            "total_money_spent": summary[MONEY_CARD_TOTAL],
            "cli_spent_by_user": sum_costs(
                analytics_utils.get_cli_spending_rows(user_id)
            ),
        }

    expected = {
        "cli_cost": ledger,
        "total_money_spent": ledger,
        "cli_spent_by_user": ledger,
    }
    seen = wait_for_values_close_to(
        read_insights, expected, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
    )
    assert_figures_close_to(
        seen,
        expected,
        "Every Insights money figure of the CLI request must equal the ledger",
        diagnostics=lambda: (
            "CLI Spent by User rows as returned: "
            f"{analytics_utils.get_cli_spending_rows(user_id)}"
        ),
    )
    # Step 4: Requests by Model for the CLI; the counts can trail the money, so it is polled.
    assert_insights_figure(
        f"CLI Requests by Model, model {default_llm.base_name} (cli-llms)",
        lambda: analytics_utils.get_model_requests(user_id, cli=True).get(
            default_llm.base_name, 0
        ),
        1,
        tolerance=0,
    )


# @case automate-analytics-insights-page-tests_TC_002
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.timeout(800)
def test_embedding_spend_shows_in_insights_equal_to_the_ledger(
    user2_id,
    budget_project_factory,
    user2_git_datasource,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. Project with a platform budget; user 2 is a member (then waits for the budget cache).
    # 2. User 2 indexes the public Git repository once; wait until the project's platform
    #    ledger shows spend (> 0).
    # 3. API: wait until the embedding cost, platform cost, total money and Platform Spent by
    #    User equal the ledger, and the CLI cost is 0.
    # Compare with the CLI test, which spends through a proxy request.

    # Step 1: the project (the factory deletes it) and the budget cache delay.
    project_name = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (user2_id,))
    sleep(BUDGET_CACHE_DELAY)

    # Step 2: one indexing (the fixture deletes the datasource), then the ledger.
    logger.info("Indexing the public Git repository in %s", project_name)
    user2_git_datasource(project_name)
    ledger = wait_for_settled_project_spend(admin_project_utils, project_name)
    assert_that(ledger, greater_than(0), "The ledger must show the indexing")

    # Step 3: the analytics. Weekly Money Spent is not checked: its fixed 3-hour UTC buckets
    # cannot isolate a test's own spend.
    def read_insights():
        summary = analytics_utils.get_summary_values(user2_id)
        return {
            "embedding_cost": summary[MONEY_CARD_EMBEDDING],
            "platform_cost": summary[MONEY_CARD_PLATFORM],
            "total_money_spent": summary[MONEY_CARD_TOTAL],
            "cli_cost": summary[MONEY_CARD_CLI],
            "platform_spent_by_user": sum_costs(
                analytics_utils.get_platform_spending_rows(user2_id)
            ),
        }

    expected = {
        "embedding_cost": ledger,
        "platform_cost": ledger,
        "total_money_spent": ledger,
        "cli_cost": 0.0,
        "platform_spent_by_user": ledger,
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_insights, expected, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected,
        "Every Insights money figure of the indexing must equal the ledger, and none is CLI",
    )


# ── TC_003 ─────────────────────────────────────────────────────────────────────


def assert_tokens_equal_litellm(
    analytics_utils, lite_llm_budget_utils, user_id, email, since, model=None
):
    """The Summary Metrics token cards of the user equal what LiteLLM logged.

    With a ``model``, the Requests by Model count of that model must also equal the number
    of requests LiteLLM logged.
    """
    litellm = lite_llm_budget_utils.wait_for_end_user_token_usage(email, since)
    assert_that(
        litellm.request_count, greater_than(0), "LiteLLM logged no request of the user"
    )

    def read_insights():
        summary = analytics_utils.get_summary_values(user_id)
        return {
            TOKEN_CARD_TOTAL: summary[TOKEN_CARD_TOTAL],
            TOKEN_CARD_INPUT: summary[TOKEN_CARD_INPUT],
            TOKEN_CARD_CACHE_READ: summary[TOKEN_CARD_CACHE_READ],
            TOKEN_CARD_CACHE_CREATION: summary[TOKEN_CARD_CACHE_CREATION],
            TOKEN_CARD_OUTPUT: summary[TOKEN_CARD_OUTPUT],
            **(
                {
                    "model_requests": analytics_utils.get_model_requests(user_id).get(
                        model, 0
                    )
                }
                if model
                else {}
            ),
        }

    expected = {
        TOKEN_CARD_TOTAL: litellm.total_tokens,
        TOKEN_CARD_INPUT: litellm.input_tokens,
        TOKEN_CARD_CACHE_READ: litellm.cache_read_tokens,
        TOKEN_CARD_CACHE_CREATION: litellm.cache_creation_tokens,
        TOKEN_CARD_OUTPUT: litellm.output_tokens,
        **({"model_requests": litellm.request_count} if model else {}),
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_insights, expected, tolerance=0, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected,
        "The token cards (and the request count of the model, when asked) must equal the LiteLLM figures",
        tolerance=0,
    )


# @case automate-analytics-insights-page-tests_TC_003
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.timeout(600)
def test_token_cards_equal_litellm_tokens_of_an_assistant_chat(
    keycloak_user,
    user_id,
    default_llm,
    user_assistant,
    user_assistant_utils,
    lite_llm_budget_utils,
    analytics_utils,
):
    # Steps:
    # 1. A fresh budget user (no project); note the time the LiteLLM log is read from.
    # 2. The user creates a personal assistant and chats once with the long prompt.
    # 3. LiteLLM: wait until the user's request log is settled and sum its tokens.
    # 4. API: wait until the five token cards and Requests by Model equal the LiteLLM figures.
    # Variant: assistant = one chat (Requests by Model is checked too); workflow = one run
    #          (the token cards only, workflow calls are not in Requests by Model).

    # Step 1: the user and the start of the log window.
    email, _ = keycloak_user
    since = datetime.now(timezone.utc) - LITELLM_LOG_LOOKBACK

    # Step 2: the assistant (the fixture deletes it) and one chat.
    assistant = user_assistant(project_name=email)
    logger.info("Chatting with a personal assistant as %s", email)
    user_assistant_utils.ask_assistant(assistant, budget_chat_prompt_bigger())

    # Steps 3 and 4: LiteLLM tokens against the analytics cards.
    assert_tokens_equal_litellm(
        analytics_utils,
        lite_llm_budget_utils,
        user_id,
        email,
        since,
        model=default_llm.base_name,
    )


# @case automate-analytics-insights-page-tests_TC_003
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.timeout(600)
def test_token_cards_equal_litellm_tokens_of_a_workflow_run(
    keycloak_user,
    user_id,
    user_workflow,
    user_workflow_utils,
    lite_llm_budget_utils,
    analytics_utils,
):
    # Steps:
    # 1. A fresh budget user (no project); note the time the LiteLLM log is read from.
    # 2. The user creates a personal workflow and runs it once with the long prompt.
    # 3. LiteLLM: wait until the user's request log is settled and sum its tokens.
    # 4. API: wait until the five token cards equal the LiteLLM figures.
    # Variant: workflow = one run (the token cards only); compare with the assistant test.

    # Step 1: the user and the start of the log window.
    email, _ = keycloak_user
    since = datetime.now(timezone.utc) - LITELLM_LOG_LOOKBACK

    # Step 2: the workflow (the fixture deletes it) and one run.
    workflow = user_workflow(project_name=email)
    logger.info("Running a personal workflow as %s", email)
    run_workflow(user_workflow_utils, workflow)

    # Steps 3 and 4: Requests by Model is not checked for a workflow run: its LLM calls are not
    # among the metrics that table counts, so the token cards are the check of the workflow.
    assert_tokens_equal_litellm(
        analytics_utils, lite_llm_budget_utils, user_id, email, since
    )


# ── TC_006 ─────────────────────────────────────────────────────────────────────


# @case automate-analytics-insights-page-tests_TC_006
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.requires_capability(ROUTING_ANALYTICS_CAPABILITY)
@pytest.mark.timeout(1200)
def test_routing_analytics_count_a_router_model_request_and_show_its_cost(
    router_model,
    user_id,
    project_with_platform_budget,
    user_model_assistant,
    user_assistant_utils,
    admin_budget_usage_utils,
    analytics_utils,
):
    # Steps:
    # 1. Project with a platform budget (the user is a member) and an enabled router model
    #    from the catalog (the test is skipped when there is none).
    # 2. The user creates an assistant on the router model in that project.
    # 3. The user chats with the biggest prompt, one more message while the settled ledger is
    #    below 0.005 (at most five); the ledger is the user's platform spend in the project.
    # 4. API: Routing Paths counts the messages sent (so every path row is there).
    # 5. API: the router paths' actual cost equals the ledger, within the two-decimal rounding
    #    of each path; a single path must not show $0.00.
    # 6. API: Routing Summary counts the messages sent.
    # 7. API: Routers lists the router model with the messages sent.
    # 8. API: Routing Activity counts the messages sent.

    # Step 1: the project (the fixture deletes it) and the router model.
    project_name, _, _ = project_with_platform_budget
    router = router_model.base_name
    filters = {"time_period": INSIGHTS_PERIOD, "users": user_id}

    def routing_path_rows():
        return analytics_utils.get_routing_paths(
            **filters, per_page=INSIGHTS_PAGE_SIZE
        ).data.rows

    def routing_paths_text() -> str:
        mine = [row for row in routing_path_rows() if row.get("router") == router]
        lines = [f"router {router}", f"Routing Paths rows of the router: {len(mine)}"]
        for row in mine[:20]:
            lines.append(
                f"  routed_model={row.get('routed_model')} tier={row.get('tier')} "
                f"request_count={row.get('request_count')} "
                f"actual_cost_usd={row.get('actual_cost_usd')}"
            )
        return "\n".join(lines)

    # Step 2: the router assistant (the fixture deletes it).
    assistant = user_model_assistant(project_name, router)

    # Step 3: the chat. The complexity router sends a request it judges simple to a cheaper
    # concrete model, so the same prompt cost 0.00014 to 0.0050 in different runs whatever it
    # asks for. The chat uses the biggest prompt, and while the settled ledger is under the
    # floor one more message is sent (INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES at most): the figures
    # below follow the number of messages actually sent. The routing endpoints and the page
    # show money rounded to two decimals, so the spend must be large enough that the figure
    # shown is not $0.00.
    logger.info("Chatting with an assistant on the router model %s", router)
    ledger, sent = generate_visible_spend(
        lambda: user_assistant_utils.ask_assistant(
            assistant, budget_chat_prompt_biggest()
        ),
        lambda: admin_budget_usage_utils.get_member_project_spending(
            user_id, project_name, "platform"
        ),
        "The router-model chat",
        max_messages=INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES,
        diagnostics=routing_paths_text,
    )

    # Steps 4 to 8: the request counts can trail the cost, so each count is polled until it
    # equals the number of messages sent.
    # Step 4: Routing Paths counts the messages on the router -> routed model paths.
    assert_insights_figure(
        f"Routing Paths request count of the {sent} messages sent",
        lambda: sum(
            row["request_count"]
            for row in routing_path_rows()
            if row["router"] == router
        ),
        sent,
        tolerance=0,
    )

    # Step 5: the cost of the paths. The routing endpoints return the cost of each path
    # rounded to two decimals, while the ledger is one total, so the sum of the paths is within
    # half a cent per path (plus the usual 0.0001) of the ledger, not within 0.0001. The router
    # can send the messages to different models; each path may then show less than one cent.
    # With one path, the ledger of at least the minimum spend must show as at least $0.01.
    paths = [row for row in routing_path_rows() if row["router"] == router]
    tolerance = (
        INSIGHTS_ROUTING_ROUNDING_PER_PATH * len(paths) + INSIGHTS_MONEY_TOLERANCE
    )

    def read_paths():
        return {
            "actual_cost": sum_costs(
                [row for row in routing_path_rows() if row["router"] == router],
                "actual_cost_usd",
            )
        }

    paths_cost = wait_for_values_close_to(
        read_paths,
        {"actual_cost": ledger},
        tolerance=tolerance,
        timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
    )
    assert_figures_close_to(
        paths_cost,
        {"actual_cost": ledger},
        f"The actual cost of the {len(paths)} router path(s) must equal the ledger of the "
        f"{sent} messages sent at the two-decimal precision of each path of the routing "
        "endpoint",
        tolerance=tolerance,
        diagnostics=routing_paths_text,
    )
    if len(paths) == 1:
        assert_that(
            paths_cost["actual_cost"],
            greater_than_or_equal_to(INSIGHTS_ROUTING_MIN_SHOWN_COST),
            f"The ledger of the {sent} messages is at least {INSIGHTS_MIN_VISIBLE_SPEND} and "
            "went through one path, so that path must not show $0.00",
        )

    # Step 6: Routing Summary.
    assert_insights_figure(
        f"Routing Summary request count of the {sent} messages sent",
        lambda: sum(
            metric.value
            for metric in analytics_utils.get_routing_summary(**filters).data.metrics
            if metric.id == "request_count"
        ),
        sent,
        tolerance=0,
    )

    # Step 7: Routers (the requested model distribution).
    assert_insights_figure(
        f"Routers request count of the router model {router}",
        lambda: sum(
            row["request_count"]
            for row in analytics_utils.get_routing_requested_model_distribution(
                **filters, per_page=INSIGHTS_PAGE_SIZE
            ).data.rows
            if row["requested_model"] == router
        ),
        sent,
        tolerance=0,
    )

    # Step 8: Routing Activity, the requests of all buckets of the window.
    assert_insights_figure(
        f"Routing Activity requests of the {sent} messages sent in the window",
        lambda: sum(
            count
            for row in analytics_utils.get_routing_activity(**filters).data.rows
            for column, count in row.items()
            if column.endswith("_requests")
        ),
        sent,
        tolerance=0,
    )


# ── TC_015 ─────────────────────────────────────────────────────────────────────


# @case automate-analytics-insights-page-tests_TC_015
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
def test_requests_by_model_and_the_platform_premium_split_match_the_ledger(
    client,
    user_id,
    default_llm,
    project_with_all_three_budgets,
    user_assistant,
    user_premium_assistant,
    user_assistant_utils,
    admin_budget_usage_utils,
    analytics_utils,
):
    # Steps:
    # 1. Project with platform, CLI and premium budgets (the user is a member); the catalog has
    #    one platform model (the default) and the premium model.
    # 2. The user chats once with an assistant on the platform model; wait until the member's
    #    platform ledger in the project >= 0.005.
    # 3. The user chats once with an assistant on the premium model; wait until the member's
    #    premium ledger in the project >= 0.005.
    # 4. API: wait until Requests by Model (1 and 1), the member's platform and premium spend
    #    and the project total equal what was sent and the ledgers.
    # 5. API: Requests by Model lists each of the two models once.

    # Step 1: the project (the fixture deletes it) and the catalog check.
    project_name, *_ = project_with_all_three_budgets
    platform_model = default_llm.base_name
    assert_that(
        {model.base_name: model.is_premium for model in client.llms.list()},
        has_entries(
            {platform_model: not_(equal_to(True)), PREMIUM_MODEL: equal_to(True)}
        ),
        "The test needs one platform model and one premium model in the catalog",
    )
    platform_assistant = user_assistant(project_name=project_name)
    premium_assistant = user_premium_assistant(project_name=project_name)

    # Step 2: one chat on the platform model.
    logger.info("Chatting with each of a platform and a premium model assistant")
    user_assistant_utils.ask_assistant(platform_assistant, budget_chat_prompt_bigger())
    platform_ledger = wait_for_visible_spend(
        lambda: admin_budget_usage_utils.get_member_project_spending(
            user_id, project_name, "platform"
        ),
        "One chat on the platform model",
    )
    # Step 3: one chat on the premium model.
    user_assistant_utils.ask_assistant(premium_assistant, budget_chat_prompt_bigger())
    premium_ledger = wait_for_visible_spend(
        lambda: admin_budget_usage_utils.get_member_project_spending(
            user_id, project_name, "premium_models"
        ),
        "One chat on the premium model",
    )

    # Step 4: the analytics.
    def read_insights():
        requests = analytics_utils.get_model_requests(user_id)
        members = analytics_utils.get_project_member_spending(
            project_name, per_page=INSIGHTS_PAGE_SIZE
        ).data.rows
        member = next((row for row in members if row["user_id"] == user_id), {})
        return {
            "platform_model_requests": requests.get(platform_model, 0),
            "premium_model_requests": requests.get(PREMIUM_MODEL, 0),
            "member_platform": member.get("platform"),
            "member_premium": member.get("premium_models"),
            "project_total": analytics_utils.get_project_costs([project_name], user_id)[
                project_name
            ],
        }

    expected = {
        "platform_model_requests": 1,
        "premium_model_requests": 1,
        "member_platform": platform_ledger,
        "member_premium": premium_ledger,
        "project_total": platform_ledger + premium_ledger,
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_insights, expected, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected,
        "Requests by Model, the platform/premium split of the member and the project total "
        "must equal what was sent and the ledger",
    )
    # Step 5: each model is listed once.
    listed_models = [
        row["model_name"]
        for row in analytics_utils.get_llms_usage(
            time_period=INSIGHTS_PERIOD, users=user_id, per_page=INSIGHTS_PAGE_SIZE
        ).data.rows
    ]
    assert_that(
        listed_models,
        contains_inanyorder(platform_model, PREMIUM_MODEL),
        "Requests by Model must list each model once",
    )
