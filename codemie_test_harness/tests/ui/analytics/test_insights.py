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

"""UI coverage for the Analytics > Insights tab.

The data is made through the API (fixtures of the budgets tests) and the page, opened as the
admin and narrowed to the users that made it, must show it: the money as the ledger holds
it, everything else as the analytics API returns it.

Covers:
    TC_004  Summary Metrics, Money Spent Breakdown and LLM Usage (API figures first, then the page)
    TC_005  The activity tables: Power Users, Top Assistants Usage, Top Workflow Usage,
    TC_009  Assistants Chats, Workflows, Published to Marketplace, Webhooks Invocations
            (one setup: the API values first, then the same figures on the page)
"""

from time import sleep

import pytest
from hamcrest import assert_that, greater_than

from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    INSIGHTS_PAGE_SIZE,
    INSIGHTS_PERIOD,
    INSIGHTS_POLL_INTERVAL,
    INSIGHTS_PROJECT_BUDGETS,
    INSIGHTS_TABLES_WAIT_TIMEOUT,
    INSIGHTS_TOKEN_CARDS,
    MONEY_CARD_CLI,
    MONEY_CARD_PLATFORM,
    MONEY_CARD_TOTAL,
)

from codemie_test_harness.tests.test_data.budget_test_data import (
    BUDGET_CACHE_DELAY,
    DEFAULT_PLATFORM_BUDGET_ID,
    PLATFORM_BUDGET_CATEGORIES,
    budget_chat_prompt_bigger,
)
from codemie_test_harness.tests.ui.test_data.analytics_insights_test_data import (
    ACTIVITY_TABLES,
    CLI_COST_COLUMN,
    CLI_REQUESTS_BY_MODEL,
    CLI_SPENT_BY_USER,
    PLATFORM_SPENT_BY_USER,
    REQUESTS_BY_MODEL,
    TOTAL_COST_COLUMN,
    TOTAL_SPENT_BY_PROJECT,
    TOTAL_SPENT_BY_USER,
    Money,
    cell_text,
    count_text,
    summary_metric_expectations,
)
from codemie_test_harness.tests.utils.analytics_utils import (
    assert_insights_figure,
    assert_figures_close_to,
    table_diagnostics,
    sum_costs,
    wait_for_values_close_to,
    wait_until_stable,
)
from codemie_test_harness.tests.utils.budget_usage_utils import (
    run_workflow,
    send_cli_request,
    wait_for_settled_member_spend,
    wait_for_visible_spend,
)


# @case automate-analytics-insights-page-tests_TC_004
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.ui
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.parametrize(
    "asset_budgeted, has_default",
    [
        pytest.param(True, False, id="project_budget"),
        pytest.param(False, True, id="default_project"),
    ],
)
def test_insights_page_renders_the_spend_of_a_user(
    asset_budgeted,
    has_default,
    insights_tab,
    keycloak_user_2,
    user2_id,
    user_utils,
    budget_project_factory,
    user2_assistant,
    user2_assistant_utils,
    user2_proxy_utils,
    default_llm,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. Two projects with platform and CLI budgets (the asset project has none when
    #    "default_project"); user 2 is a member of both; with "default_project" the default is set.
    # 2. User 2 chats once with an assistant of the asset project; wait until the charged
    #    project's platform ledger >= 0.005.
    # 3. User 2 sends one CLI proxy request naming the charged project; wait until its CLI
    #    ledger >= 0.005.
    # 4. API: wait until the money cards equal the two ledgers, read the token cards.
    # 5. API: the money cards equal the ledgers.
    # 6. API: Total Spent by Project, Total Spent by User and Platform Spent by User equal the
    #    ledgers; the uncharged project shows nothing.
    # 7. API: Requests by Model counts the chat and the CLI request.
    # 8. UI: open Insights for user 2 and compare the cards, the tables and the donut legends.
    # Variant: project_budget = the asset project has the budget and is charged;
    #          default_project = the asset project has none, the default project is charged.
    email, _ = keycloak_user_2
    model = default_llm.base_name

    # Step 1: projects (the factory deletes them), default project, budget cache delay.
    asset_project = budget_project_factory(
        INSIGHTS_PROJECT_BUDGETS if asset_budgeted else None, (user2_id,)
    )
    default_project = budget_project_factory(INSIGHTS_PROJECT_BUDGETS, (user2_id,))
    if has_default:
        user_utils.set_default_project(user2_id, default_project)
    sleep(BUDGET_CACHE_DELAY)
    charged_project = default_project if has_default else asset_project
    uncharged_project = asset_project if has_default else default_project

    # Step 2: one chat, then the charged project's platform ledger.
    assistant = user2_assistant(project_name=asset_project)
    user2_assistant_utils.ask_assistant(assistant, budget_chat_prompt_bigger())
    platform_ledger = wait_for_visible_spend(
        lambda: admin_project_utils.get_project_budget_spending(
            charged_project, "platform"
        ),
        "One assistant chat",
    )

    # Step 3: one CLI proxy request, then the charged project's CLI ledger.
    send_cli_request(user2_proxy_utils, model, charged_project)
    cli_ledger = wait_for_visible_spend(
        lambda: admin_project_utils.get_project_budget_spending(charged_project, "cli"),
        "One CLI proxy request",
    )

    # Step 4: the money cards reach the ledgers; then the tokens and request counts the page
    # is compared with are read.
    wait_for_values_close_to(
        lambda: {
            card: value
            for card, value in analytics_utils.get_money_cards(user2_id).items()
            if card in (MONEY_CARD_PLATFORM, MONEY_CARD_CLI)
        },
        {MONEY_CARD_PLATFORM: platform_ledger, MONEY_CARD_CLI: cli_ledger},
        timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
    )
    summary = analytics_utils.get_summary_values(user2_id)
    tokens = {card: summary[card] for card in INSIGHTS_TOKEN_CARDS}

    # Step 5: the money cards, each compared with the ledger at 0.0001; a failure names the
    # figure and its source, so the first one that disagrees is reported.
    total_ledger = platform_ledger + cli_ledger
    total = Money(total_ledger, TOTAL_COST_COLUMN)

    def summary_card(card):
        return lambda: analytics_utils.get_summary_values(user2_id)[card]

    assert_insights_figure(
        f"Summary Metrics '{MONEY_CARD_TOTAL}'",
        summary_card(MONEY_CARD_TOTAL),
        total_ledger,
    )
    assert_insights_figure(
        f"Summary Metrics '{MONEY_CARD_PLATFORM}'",
        summary_card(MONEY_CARD_PLATFORM),
        platform_ledger,
    )
    assert_insights_figure(
        f"Summary Metrics '{MONEY_CARD_CLI}'",
        summary_card(MONEY_CARD_CLI),
        cli_ledger,
    )

    # Step 6: the tables of money. Weekly Money Spent is not checked: its fixed 3-hour UTC
    # buckets cannot isolate a test's own spend.
    def project_cost(project):
        return lambda: analytics_utils.get_project_costs([project], user2_id)[project]

    assert_insights_figure(
        f"Total Spent by Project, charged project {charged_project}",
        project_cost(charged_project),
        total_ledger,
    )
    assert_insights_figure(
        f"Total Spent by Project, uncharged project {uncharged_project}",
        project_cost(uncharged_project),
        0.0,
    )
    assert_insights_figure(
        "Total Spent by User (users-spending)",
        lambda: sum_costs(analytics_utils.get_users_spending_rows(user2_id)),
        total_ledger,
    )
    assert_insights_figure(
        "Platform Spent by User (spending/by-users/platform)",
        lambda: sum_costs(analytics_utils.get_platform_spending_rows(user2_id)),
        platform_ledger,
    )

    # Step 7: the request counts; Requests by Model counts both the chat and the CLI request.
    # The page is compared with these verified counts, not with an early read.
    cli_model_requests = 1
    model_requests = 2
    assert_insights_figure(
        f"CLI Requests by Model, model {model} (cli-llms)",
        lambda: analytics_utils.get_model_requests(user2_id, cli=True).get(model, 0),
        cli_model_requests,
        tolerance=0,
    )
    assert_insights_figure(
        f"Requests by Model, model {model} (llms-usage): one chat and one CLI request",
        lambda: analytics_utils.get_model_requests(user2_id).get(model, 0),
        model_requests,
        tolerance=0,
    )

    # Step 8: the page shows the same figures.
    insights_tab.open_for_users([user2_id])
    insights_tab.should_show_summary_metrics(
        summary_metric_expectations(platform_ledger, cli_ledger, tokens)
    )
    insights_tab.should_list_row(TOTAL_SPENT_BY_PROJECT, [charged_project, total])
    insights_tab.should_not_list_row(TOTAL_SPENT_BY_PROJECT, [uncharged_project])
    insights_tab.should_list_row(TOTAL_SPENT_BY_USER, [email, total])
    insights_tab.should_list_row(
        PLATFORM_SPENT_BY_USER,
        [email, Money(platform_ledger, TOTAL_COST_COLUMN)],
    )
    insights_tab.should_list_row(
        CLI_SPENT_BY_USER, [email, Money(cli_ledger, CLI_COST_COLUMN)]
    )
    insights_tab.should_list_legend_entry(
        REQUESTS_BY_MODEL, model, count_text(model_requests)
    )
    insights_tab.should_list_legend_entry(
        CLI_REQUESTS_BY_MODEL, model, count_text(cli_model_requests)
    )


# @case automate-analytics-insights-page-tests_TC_005
# @case automate-analytics-insights-page-tests_TC_009
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.ui
@pytest.mark.enterprise
@pytest.mark.marketplace
@pytest.mark.timeout(900)
def test_insights_activity_tables_match_the_analytics_api_and_the_page(
    insights_tab,
    user1_id,
    user2_id,
    budget_project_factory,
    user1_insights_published_assistant,
    user1_assistant_utils,
    user1_workflow,
    user1_workflow_utils,
    user2_trigger,
    admin_project_utils,
    analytics_utils,
):
    # Steps:
    # 1. Project with a platform budget; user 2 is a member.
    # 2. User 1 publishes an assistant to the marketplace (then waits for the budget cache).
    # 3. User 1 chats once with the long prompt; wait until the personal platform ledger >= 0.005.
    # 4. User 1 runs a workflow once.
    # 5. User 2 triggers a webhook of the assistant once; wait until their personal ledger
    #    shows the assistant run the webhook starts.
    # 6. API: wait until the figures of what the two users did equal the expected ones (lower
    #    bounds for the workflow and webhook counts, see the comments).
    # 7. API: read the activity tables until they are all filled and two reads agree.
    # 8. UI: open Insights for both users and compare the rows with the API's.
    user_ids = f"{user1_id},{user2_id}"
    runs = 1
    triggers = 1

    # Step 1: the project (the factory deletes it) and the budget cache delay.
    project_name = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (user2_id,))

    # Step 2: the published assistant (the fixture unpublishes and deletes it).
    assistant = user1_insights_published_assistant(project_name)
    sleep(BUDGET_CACHE_DELAY)

    # Step 3: one chat; a marketplace assistant is charged to user 1's default project, which
    # is the personal project, so the personal platform ledger is read.
    user1_assistant_utils.ask_assistant(assistant, budget_chat_prompt_bigger())
    assistant_cost = wait_for_visible_spend(
        lambda: admin_project_utils.get_member_budget_spending(
            DEFAULT_PLATFORM_BUDGET_ID, "platform", user1_id
        ),
        "One chat with the published assistant",
    )

    # Step 4: one workflow run (the fixture deletes the workflow).
    workflow = user1_workflow(project_name)
    run_workflow(user1_workflow_utils, workflow)

    # Step 5: one webhook trigger (the fixture deletes the webhook). It returns before the
    # assistant run it starts has finished; that run is charged to user 2's personal project,
    # and its chat and cost reach the tables a while after the trigger.
    user2_trigger["webhook"](project_name, assistant)
    webhook_cost = wait_for_settled_member_spend(
        admin_project_utils, DEFAULT_PLATFORM_BUDGET_ID, "platform", user2_id
    )
    assert_that(
        webhook_cost,
        greater_than(0),
        "The ledger must show the assistant run the webhook started",
    )

    # Step 6: the analytics API first: the figures of what the two users did, the cost of
    # the assistant equal to the ledger.
    expected = {
        "assistant_chats": 1.0,  # one conversation
        "workflow_runs": 1.0,  # unique executions: the exact count of runs
        # The Webhooks Invocation table counts webhook_invocation_total documents, and a webhook
        # without security configuration writes a verification document as well as the
        # invocation, so one trigger counts twice. Here: at least the triggers, capped at them.
        "webhook_invocations_capped_at_triggers": float(triggers),
        "platform_activity_lists_creation": 1.0,
        "published_assistants": 1.0,
        "top_assistant_invocations": 1.0,
        "top_assistant_cost": assistant_cost,
        "webhook_run_chats": 1.0,  # the run the webhook started, under user 2
        "webhook_run_cost": webhook_cost,
        # Top Workflow Usage counts workflow_execution_total metric documents, written per LLM
        # run of an execution, so one run can count more than once; the Workflows table counts
        # unique executions (the exact check). Here: at least the runs, capped at the runs.
        "top_workflow_invocations_capped_at_runs": float(runs),
    }
    diagnostics = table_diagnostics(
        analytics_utils.activity_table_readers(user1_id, user2_id),
        summary=lambda: analytics_utils.get_money_cards(user1_id),
    )
    assert_figures_close_to(
        wait_for_values_close_to(
            lambda: analytics_utils.get_activity_figures(
                user1_id, user2_id, assistant.name, workflow.name, runs, triggers
            ),
            expected,
            timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        ),
        expected,
        "Each activity table must show the one conversation with its requests, the workflow "
        "run, the webhook invocation and the publication, and the assistant cost must equal "
        "the ledger. The '..._capped_at_...' figures are the counts capped at the runs or "
        "triggers, so they reach them exactly when at least that many are counted",
        diagnostics=diagnostics,
    )

    # Step 7: with the figures final, read every activity table until they are all filled and
    # two reads agree, so the page, opened afterwards, is compared with what the analytics
    # will keep showing.
    def read_activity_tables():
        tables = {}
        for table in ACTIVITY_TABLES:
            response = getattr(analytics_utils, table.api_method)(
                time_period=INSIGHTS_PERIOD, users=user_ids, per_page=INSIGHTS_PAGE_SIZE
            )
            formats = {column.id: column.format for column in response.data.columns}
            labels = {column.id: column.label for column in response.data.columns}
            tables[table.title] = [
                [
                    cell_text(row.get(column), formats.get(column), labels.get(column))
                    for column in table.columns
                ]
                for row in response.data.rows
            ]
        return tables

    activity_tables = wait_until_stable(
        read_activity_tables,
        lambda tables: all(tables.values()),
        timeout=INSIGHTS_TABLES_WAIT_TIMEOUT,
        interval=INSIGHTS_POLL_INTERVAL,
    )

    # Step 8: the page shows the same rows.
    insights_tab.open_for_users([user1_id, user2_id])
    insights_tab.should_list_tables(activity_tables)
