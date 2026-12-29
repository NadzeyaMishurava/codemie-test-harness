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

"""UI coverage for the Analytics > CLI Insights tab.

The browser logs in as the harness admin (tests/ui/conftest.py) and opens the tab for the users
and the project the test made data for, so every figure on the page is the test's own. Spend
comes from fresh users (a CLI request charged to a project budget), session data from sessions
the users post the way the CLI does; the page is compared with the API figures the analytics
returned once they caught up with the ledger.

The session documents of the tests on the shared users are posted without proxy requests, the
way the CLI posts them at the end of a session; the proxy requests a real CLI makes for the same
session are sent by the main test below (TC_004) and by TC_019 of the spend tests.

Covers:
    TC_004  The page renders the spend and the sessions of two users in a project: cards,
            charts, legends, Top Spenders, All Users and the user dialog opened from both
    TC_011  User Enrichment lists a fresh user under 'No Data' as charts and as tables
    TC_013  A user with no CLI activity gives zeros, empty widgets and empty tables
    TC_010  The dialog shows Avg Session in minutes
    TC_012  The TIME PERIOD and USERS filters narrow the page to the chosen users
    TC_017  The dialog shows Workflow Intent: the primary intent and the signal strength in %
"""

import logging
from collections import Counter
from time import sleep

import pytest
from hamcrest import assert_that, close_to, greater_than

from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    INSIGHTS_TABLES_WAIT_TIMEOUT,
)
from codemie_test_harness.tests.test_data.budget_test_data import (
    BUDGET_CACHE_DELAY,
    CLI_BUDGET_CATEGORIES,
    PREMIUM_MODEL,
)
from codemie_test_harness.tests.test_data.cli_insights_test_data import (
    AVG_SESSION_DEFECT,
    SIGNAL_STRENGTH_DEFECT,
    OVERVIEW_COST,
    OVERVIEW_DAU,
    OVERVIEW_MAU,
    OVERVIEW_TOKENS,
)
from codemie_test_harness.tests.ui.test_data.analytics_insights_test_data import (
    Cell,
    Money,
    count_text,
)
from codemie_test_harness.tests.ui.test_data.cli_insights_test_data import (
    ALL_USERS,
    CANVAS_WIDGETS,
    CARD_DAU,
    CARD_MAU,
    CARD_REPOSITORIES,
    CARD_TOTAL_COST,
    CARD_TOTAL_PROJECTS,
    CARD_TOTAL_SESSIONS,
    CARD_TOTAL_TOKENS,
    CARD_TOTAL_USERS,
    CODING_AGENTS,
    COST_COLUMN,
    DIALOG_MODELS,
    DIALOG_TOOLS,
    ENRICHMENT_COUNT_COLUMN,
    ENRICHMENT_NO_DATA,
    ENRICHMENT_WIDGETS,
    ENRICHMENT_WIDGETS_WITH_TOGGLE,
    KEY_METRIC_ACTIVE_DAYS,
    KEY_METRIC_EST_MONTHLY,
    KEY_METRIC_FILES_MODIFIED,
    KEY_METRIC_NET_LINES,
    KEY_METRIC_PROMPTS,
    KEY_METRIC_SESSIONS,
    KEY_METRIC_TOTAL_COST,
    LINES_ADDED_COLUMN,
    LINES_REMOVED_COLUMN,
    NET_LINES_COLUMN,
    REQUESTS_BY_MODEL,
    SESSIONS_COLUMN,
    TOP_SPENDERS,
)
from codemie_test_harness.tests.utils.analytics_utils import (
    assert_figures_close_to,
    assert_insights_figure,
    wait_for_values_close_to,
)
from codemie_test_harness.tests.utils.budget_usage_utils import (
    send_cli_request,
    wait_for_settled_spend,
)
from codemie_test_harness.tests.utils.cli_insights_utils import (
    cli_session_proxy_headers,
    expected_cli_insights,
    ingest_cli_session,
    KnownDefectSymptom,
    world_sessions,
)

logger = logging.getLogger(__name__)


def repository_texts(expected: dict) -> list[list[str]]:
    """The repository rows of the user dialog for the sessions of one user, as cell texts."""
    return [
        [
            row["repository"],
            row["branch"] or "-",
            row["client"],
            count_text(row["sessions"]),
            count_text(row["net_lines"]),
        ]
        for row in expected["repository_rows"]
    ]


# @case analytics-cli-insights-page-tests_TC_004
@pytest.mark.budget
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(1200)
@pytest.mark.ui
def test_cli_insights_page_renders_the_spend_and_the_sessions_of_two_users(
    cli_insights_tab,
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
    #    cache).
    # 2. Each user sends one CLI proxy request naming the project, with the headers of their
    #    first session (client, session id, repository, branch); wait until each user's CLI spend
    #    in the project settled.
    # 3. Each user posts their CLI sessions (three for user 1, one for user 2), as the CLI does at
    #    the end of a session.
    # 4. API: wait until the overview, the project row and the user rows equal the ledgers and
    #    the sessions; read the tokens and the active users.
    # 5. UI: open CLI Insights for the two users and the project; the overview cards, the
    #    charts and the legends of Coding Agents and Requests by Model match.
    # 6. UI: Top Spenders and All Users list each user with sessions, lines and cost.
    # 7. UI: the dialog opened from All Users shows the sections of user 1, with exactly the
    #    repository rows of the sessions.
    # 8. UI: the dialog opened from Top Spenders shows user 2, with exactly their repository
    #    row, and closes.
    email1, _ = keycloak_user_1
    email2, _ = keycloak_user_2
    model = default_llm.base_name
    both_users = f"{user1_id},{user2_id}"

    # Step 1: the project (the factory deletes it) and the budget cache delay.
    project = budget_project_factory(CLI_BUDGET_CATEGORIES, (user2_id,))
    sleep(BUDGET_CACHE_DELAY)

    def settled_ledger(user_id):
        return wait_for_settled_spend(
            lambda: admin_budget_usage_utils.get_member_project_spending(
                user_id, project, "cli"
            )
        )

    # Step 2: one CLI request of each user, with the headers of their first session, and their
    # ledgers.
    sessions = world_sessions(project, (model, PREMIUM_MODEL))
    send_cli_request(
        user1_proxy_utils,
        model,
        project,
        extra_headers=cli_session_proxy_headers(sessions["first"][0], model),
    )
    ledger1 = settled_ledger(user1_id)
    send_cli_request(
        user2_proxy_utils,
        model,
        project,
        extra_headers=cli_session_proxy_headers(sessions["second"][0], model),
    )
    ledger2 = settled_ledger(user2_id)
    assert_that(ledger1, greater_than(0), "The ledger must show the request of user 1")
    assert_that(ledger2, greater_than(0), "The ledger must show the request of user 2")

    # Step 3: the sessions each user posts.
    sent1 = [ingest_cli_session(user1_client, s) for s in sessions["first"]]
    sent2 = [ingest_cli_session(user2_client, s) for s in sessions["second"]]
    expected1 = expected_cli_insights(sent1)
    expected2 = expected_cli_insights(sent2)
    expected_all = expected_cli_insights(sent1 + sent2)
    name1 = user1_client.users.about_me().name
    name2 = user2_client.users.about_me().name

    # Step 4: the analytics catch up with the ledgers and the sessions.
    def read_overview():
        overview = analytics_utils.get_cli_insights_overview(both_users, project)
        return {
            "users": overview["unique_users"],
            "sessions": overview["unique_sessions"],
            "projects": overview["unique_projects"],
            "repositories": overview["unique_repos"],
            "cost": overview[OVERVIEW_COST],
            "cli_requests": analytics_utils.get_model_requests(
                both_users, cli=True
            ).get(model, 0),
        }

    expected_overview = {
        "users": 2,
        "sessions": expected_all["sessions"],
        "projects": expected_all["projects"],
        "repositories": expected_all["repositories"],
        "cost": ledger1 + ledger2,
        "cli_requests": 2 + expected_all["models"].get(model, 0),
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_overview, expected_overview, timeout=INSIGHTS_TABLES_WAIT_TIMEOUT
        ),
        expected_overview,
        "The overview must count both users, the four sessions and the two ledgers",
    )
    assert_insights_figure(
        "Active users (dau)",
        lambda: analytics_utils.get_cli_insights_overview(both_users, project)[
            OVERVIEW_DAU
        ],
        2,
        tolerance=0,
    )
    overview = analytics_utils.get_cli_insights_overview(both_users, project)
    tokens, daily, monthly = (
        overview[OVERVIEW_TOKENS],
        overview[OVERVIEW_DAU],
        overview[OVERVIEW_MAU],
    )

    # Step 5: the overview, the charts and the legends.
    cli_insights_tab.open_for([user1_id, user2_id], [project])
    cli_insights_tab.should_show_overview(
        {
            CARD_TOTAL_USERS: "2",
            CARD_DAU: count_text(int(daily)),
            CARD_MAU: count_text(int(monthly)),
            CARD_TOTAL_SESSIONS: count_text(expected_all["sessions"]),
            CARD_TOTAL_COST: Money(ledger1 + ledger2),
            CARD_TOTAL_TOKENS: count_text(int(tokens)),
            CARD_TOTAL_PROJECTS: count_text(expected_all["projects"]),
            CARD_REPOSITORIES: count_text(expected_all["repositories"]),
        }
    )
    for widget in CANVAS_WIDGETS:
        cli_insights_tab.should_show_chart(widget)
    cli_insights_tab.should_list_exactly_legend(
        CODING_AGENTS,
        {agent: count_text(n) for agent, n in expected_all["agents"].items()},
    )
    requested_models = Counter(expected_all["models"])
    requested_models[model] += 2
    cli_insights_tab.should_list_exactly_legend(
        REQUESTS_BY_MODEL,
        {requested: count_text(n) for requested, n in requested_models.items()},
    )

    # Step 6: the tables of users.
    for name, expected, ledger in (
        (name1, expected1, ledger1),
        (name2, expected2, ledger2),
    ):
        sessions_cell = Cell(count_text(expected["sessions"]), SESSIONS_COLUMN)
        net_cell = Cell(count_text(expected["net_lines"]), NET_LINES_COLUMN)
        cli_insights_tab.should_list_row(
            TOP_SPENDERS, [name, sessions_cell, net_cell, Money(ledger, COST_COLUMN)]
        )
        cli_insights_tab.should_list_row(
            ALL_USERS,
            [
                name,
                sessions_cell,
                Cell(count_text(expected["lines_added"]), LINES_ADDED_COLUMN),
                Cell(count_text(expected["lines_removed"]), LINES_REMOVED_COLUMN),
                net_cell,
                Money(ledger, COST_COLUMN),
            ],
        )

    cli_insights_tab.should_have_row_count(TOP_SPENDERS, 2)
    cli_insights_tab.should_have_row_count(ALL_USERS, 2)

    # Step 7: the dialog of user 1, opened from All Users.
    key_metrics = expected1["key_metrics"]
    cli_insights_tab.open_user_detail(ALL_USERS, name1)
    cli_insights_tab.should_show_user_dialog(email1)
    cli_insights_tab.should_show_dialog_metrics(
        {
            KEY_METRIC_TOTAL_COST: Money(ledger1),
            KEY_METRIC_EST_MONTHLY: Money(round(ledger1 * 20, 2)),
            KEY_METRIC_SESSIONS: count_text(key_metrics["sessions"]),
            KEY_METRIC_PROMPTS: count_text(key_metrics["prompts"]),
            KEY_METRIC_NET_LINES: count_text(key_metrics["net_lines"]),
            KEY_METRIC_FILES_MODIFIED: count_text(key_metrics["files_modified"]),
            KEY_METRIC_ACTIVE_DAYS: count_text(key_metrics["active_days"]),
        }
    )
    cli_insights_tab.should_list_exactly_dialog_legend(
        DIALOG_TOOLS, {tool: count_text(n) for tool, n in expected1["tools"].items()}
    )
    cli_insights_tab.should_list_exactly_dialog_legend(DIALOG_MODELS, {model: "1"})
    cli_insights_tab.should_list_exactly_dialog_repositories(
        repository_texts(expected1)
    )
    branches = {row["branch"] for row in expected1["repository_rows"] if row["branch"]}
    cli_insights_tab.should_show_dialog_heading_counts(
        {
            "Repositories": len(expected1["repository_rows"]),
            "Branches": len(branches),
            "Projects": 1,
        }
    )
    cli_insights_tab.should_show_workflow_intent()
    cli_insights_tab.close_user_detail()

    # Step 8: the dialog of user 2, opened from Top Spenders.
    cli_insights_tab.open_user_detail(TOP_SPENDERS, name2)
    cli_insights_tab.should_show_user_dialog(email2)
    cli_insights_tab.should_show_dialog_metrics(
        {
            KEY_METRIC_TOTAL_COST: Money(ledger2),
            KEY_METRIC_SESSIONS: count_text(expected2["key_metrics"]["sessions"]),
        }
    )
    cli_insights_tab.should_list_exactly_dialog_legend(
        DIALOG_TOOLS, {tool: count_text(n) for tool, n in expected2["tools"].items()}
    )
    cli_insights_tab.should_list_exactly_dialog_legend(DIALOG_MODELS, {model: "1"})
    cli_insights_tab.should_list_exactly_dialog_repositories(
        repository_texts(expected2)
    )
    cli_insights_tab.close_user_detail()


# @case analytics-cli-insights-page-tests_TC_011
@pytest.mark.analytics
@pytest.mark.timeout(600)
@pytest.mark.ui
def test_cli_insights_enrichment_lists_a_fresh_user_under_no_data(
    cli_insights_tab, cli_insights_world
):
    # Steps:
    # 1. The module's first user sent sessions (the fixture sends them and waits); a fresh user
    #    has no country, city, job title, skill or job title group.
    # 2. UI: open CLI Insights for that user; the three donut widgets list the user under
    #    'No Data' (the country and city widgets are bar charts, read through the tables).
    # 3. UI: switch the widgets with a Count/Cost toggle to Cost; the toggle is pressed and the
    #    widgets stay on the page (what Cost mode draws for a user with no spend is not checked).
    # 4. UI: switch to Table; each table has the row 'No Data' with one user.
    user_id = cli_insights_world.users["first"].user_id

    # Step 2: the charts.
    cli_insights_tab.open_for([user_id], [cli_insights_world.project])
    for title in ENRICHMENT_WIDGETS:
        cli_insights_tab.should_show_widget_heading(title)
    for title in ENRICHMENT_WIDGETS_WITH_TOGGLE:
        cli_insights_tab.should_list_widget_entry(title, ENRICHMENT_NO_DATA, "1")

    # Step 3: the Cost mode of the widgets that have the toggle.
    for title in ENRICHMENT_WIDGETS_WITH_TOGGLE:
        cli_insights_tab.choose_enrichment_mode(title, "Cost")
        cli_insights_tab.should_show_widget_heading(title)

    # Step 4: the tables.
    cli_insights_tab.show_enrichment_as("Table")
    for title in ENRICHMENT_WIDGETS:
        cli_insights_tab.should_list_row(
            title,
            [ENRICHMENT_NO_DATA, Cell("1", ENRICHMENT_COUNT_COLUMN)],
        )


# @case analytics-cli-insights-page-tests_TC_013
@pytest.mark.analytics
@pytest.mark.timeout(300)
@pytest.mark.ui
def test_cli_insights_shows_no_data_for_a_user_without_cli_activity(
    cli_insights_tab, keycloak_user_2, user2_id
):
    # Steps:
    # 1. A fresh user that sent no CLI request and no session.
    # 2. UI: open CLI Insights for that user; every overview card shows zero, every widget shows
    #    'No data available' and the tables of users are empty.
    email, _ = keycloak_user_2
    logger.info("Opening CLI Insights for %s, who has no CLI activity", email)

    # Step 2: the page.
    cli_insights_tab.open_for([user2_id])
    cli_insights_tab.should_show_overview(
        {
            CARD_TOTAL_USERS: "0",
            CARD_DAU: "0",
            CARD_TOTAL_SESSIONS: "0",
            CARD_TOTAL_COST: Money(0.0),
            CARD_TOTAL_TOKENS: "0",
            CARD_TOTAL_PROJECTS: "0",
            CARD_REPOSITORIES: "0",
        }
    )
    for widget in (*CANVAS_WIDGETS, CODING_AGENTS, REQUESTS_BY_MODEL):
        cli_insights_tab.should_show_no_data(widget)
    for widget in ENRICHMENT_WIDGETS:
        cli_insights_tab.should_show_no_data(widget)
    cli_insights_tab.should_show_empty_table(TOP_SPENDERS)
    cli_insights_tab.should_show_empty_table(ALL_USERS)


# @case analytics-cli-insights-page-tests_TC_010
@pytest.mark.analytics
@pytest.mark.timeout(600)
@pytest.mark.xfail(raises=KnownDefectSymptom, strict=True, reason=AVG_SESSION_DEFECT)
@pytest.mark.ui
def test_cli_insights_dialog_shows_avg_session_in_minutes(
    cli_insights_tab, cli_insights_world
):
    # Steps:
    # 1. The module's first user sent three finished sessions of 1, 3 and 2 minutes.
    # 2. UI: open the dialog of that user from All Users; Avg Session shows 2 minutes.
    world = cli_insights_world
    user = world.users["first"]
    minutes = expected_cli_insights(world.sessions["first"])["key_metrics"][
        "avg_session_duration_min"
    ]

    # Step 2: the dialog.
    cli_insights_tab.open_for([user.user_id], [world.project])
    cli_insights_tab.open_user_detail(ALL_USERS, user.client.users.about_me().name)
    cli_insights_tab.should_show_user_dialog(user.email)
    shown = cli_insights_tab.read_dialog_avg_session()
    if abs(shown - minutes * 60) < 0.05:
        raise KnownDefectSymptom(
            f"Avg Session shows {shown} minutes, the average in seconds, for {minutes} minutes"
        )
    assert_that(shown, close_to(minutes, 0.05), "Avg Session must show the minutes")


# @case analytics-cli-insights-page-tests_TC_012
@pytest.mark.analytics
@pytest.mark.timeout(600)
@pytest.mark.ui
def test_cli_insights_filters_narrow_the_page_to_the_chosen_users(
    cli_insights_tab, cli_insights_world
):
    # Steps:
    # 1. Two users sent sessions (three and one; the fixture sends them and waits).
    # 2. UI: open CLI Insights with no filter, choose the period 'Last Hour' and the first user;
    #    the overview counts that user and three sessions, and All Users lists only them.
    # 3. UI: add the second user; the overview counts two users and four sessions.
    world = cli_insights_world
    first, second = world.users["first"], world.users["second"]
    first_name = first.client.users.about_me().name
    second_name = second.client.users.about_me().name

    # Step 2: the first user alone.
    cli_insights_tab.open_unfiltered()
    cli_insights_tab.select_time_period("Last Hour")
    cli_insights_tab.select_user(first.email)
    cli_insights_tab.should_show_overview(
        {CARD_TOTAL_USERS: "1", CARD_TOTAL_SESSIONS: "3"}
    )
    cli_insights_tab.should_list_row(ALL_USERS, [first_name])
    cli_insights_tab.should_not_list_row(ALL_USERS, [second_name])

    # Step 3: both users.
    cli_insights_tab.select_user(second.email)
    cli_insights_tab.should_show_overview(
        {CARD_TOTAL_USERS: "2", CARD_TOTAL_SESSIONS: "4"}
    )
    cli_insights_tab.should_list_row(ALL_USERS, [second_name])


# @case analytics-cli-insights-page-tests_TC_017
@pytest.mark.analytics
@pytest.mark.timeout(600)
@pytest.mark.xfail(
    raises=KnownDefectSymptom, strict=True, reason=SIGNAL_STRENGTH_DEFECT
)
@pytest.mark.ui
def test_cli_insights_dialog_shows_workflow_intent_and_its_signal_strength_in_percent(
    cli_insights_tab, cli_insights_world
):
    # Steps:
    # 1. The first user of the module sent sessions that used 4 read, 8 bash and 4 edit calls;
    #    their weighted scores make Active Development the primary intent, with 12 of 28.8.
    # 2. UI: open the dialog of that user from All Users; Primary Intent is Active Development
    #    and Signal Strength shows 41.7%.
    world = cli_insights_world
    user = world.users["first"]
    intent, strength = expected_cli_insights(world.sessions["first"])["intent"]

    # Step 2: the dialog.
    cli_insights_tab.open_for([user.user_id], [world.project])
    cli_insights_tab.open_user_detail(ALL_USERS, user.client.users.about_me().name)
    cli_insights_tab.should_show_user_dialog(user.email)
    cli_insights_tab.should_show_dialog_primary_intent(intent)
    shown = cli_insights_tab.read_dialog_signal_strength()
    if abs(shown - strength) < 0.01:
        raise KnownDefectSymptom(
            f"Signal Strength shows {shown}%, the share without the factor of 100, for {strength * 100}%"
        )
    assert_that(
        shown, close_to(strength * 100, 0.1), "Signal Strength must show a percentage"
    )
