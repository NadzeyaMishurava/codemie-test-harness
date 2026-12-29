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

"""E2E check of the session data the Analytics CLI Insights tab shows.

The tab reads the session and tool usage documents the CLI posts to ``/v1/metrics``. The
module's two fresh users send known sessions to a project of their own name (the
``cli_insights_world`` fixture), so every figure is read for the users and the project the
tests own and compared with what the sessions add up to (``expected_cli_insights``). The
analytics follow the documents a short while later, so every figure is polled.

The users post session documents only, the way the CLI posts them at the end of a session. The
proxy requests a real CLI makes for the same session (cost, tokens, DAU and MAU, the models of
the user dialog) are covered by the spend tests and by the main UI test.

Covers:
    TC_008  The overview cards, the usage patterns, Coding Agents, Most Used Tools, Requests by
            Model and the user rows of a user match the sessions the user sent
    TC_009  The user detail sections (key metrics, tools, repositories) match the sessions
    TC_010  Avg Session of the Key Metrics is in the unit of the user detail
    TC_011  User Enrichment groups a fresh user under 'No Data' in every widget
    TC_012  The users and projects filters, and a past time window, narrow every widget
"""

from datetime import datetime, timedelta, timezone

import pytest
from hamcrest import assert_that, contains_inanyorder, empty, equal_to

from codemie_test_harness.tests.test_data.cli_insights_test_data import (
    ALL_USERS_METHOD,
    AVG_SESSION_DEFECT,
    CLI_INSIGHTS_INGEST_TIMEOUT,
    ENRICHMENT_ENDPOINTS,
    ENRICHMENT_NO_DATA,
    OVERVIEW_PROJECTS,
    OVERVIEW_REPOSITORIES,
    OVERVIEW_SESSIONS,
    OVERVIEW_USERS,
    TOP_SPENDERS_METHOD,
)
from codemie_test_harness.tests.utils.analytics_utils import (
    assert_figures_close_to,
    wait_for_values_close_to,
)
from codemie_test_harness.tests.utils.cli_insights_utils import (
    expected_cli_insights,
    SESSION_DEPTH_BUCKETS,
    KnownDefectSymptom,
)

WEEKDAY_PATTERN = "get_cli_insights_weekday_pattern"
HOURLY_USAGE = "get_cli_insights_hourly_usage"
SESSION_DEPTH = "get_cli_insights_session_depth"
CLI_AGENTS = "get_cli_agents"
CLI_TOOLS = "get_cli_tools"


def usage_figures(analytics_utils, user_id: str, projects: str | None = None) -> dict:
    """Every session-based figure of the tab for the user: one number per figure."""

    def rows(method: str) -> list[dict]:
        return analytics_utils.get_cli_insights_rows(method, user_id, projects)

    overview = analytics_utils.get_cli_insights_overview(user_id, projects)
    agents = rows(CLI_AGENTS)
    tools = rows(CLI_TOOLS)
    models = analytics_utils.get_model_requests(user_id, cli=True)
    user_rows = rows(ALL_USERS_METHOD)
    return {
        "users": overview[OVERVIEW_USERS],
        "sessions": overview[OVERVIEW_SESSIONS],
        "projects": overview[OVERVIEW_PROJECTS],
        "repositories": overview[OVERVIEW_REPOSITORIES],
        "weekday_activity": sum(row["activity_count"] for row in rows(WEEKDAY_PATTERN)),
        "hour_activity": sum(row["activity_count"] for row in rows(HOURLY_USAGE)),
        **{f"depth {label}": 0 for label, _, _ in SESSION_DEPTH_BUCKETS},
        **{f"depth {row['range']}": row["count"] for row in rows(SESSION_DEPTH)},
        "agent_rows": len(agents),
        **{f"agent {row['client_name']}": row["total_usage"] for row in agents},
        "tool_rows": len(tools),
        **{f"tool {row['tool_name']}": row["session_count"] for row in tools},
        "model_rows": len(models),
        **{f"model {name}": count for name, count in models.items()},
        "user_rows": len(user_rows),
        "user_sessions": sum(row["total_sessions"] for row in user_rows),
        "user_lines_added": sum(row["total_lines_added"] for row in user_rows),
        "user_lines_removed": sum(row["total_lines_removed"] for row in user_rows),
        "user_net_lines": sum(row["net_lines"] for row in user_rows),
    }


def expected_usage_figures(sessions) -> dict:
    """What ``usage_figures`` must read for the sessions of one user."""
    expected = expected_cli_insights(sessions)
    return {
        "users": 1,
        "sessions": expected["sessions"],
        "projects": expected["projects"],
        "repositories": expected["repositories"],
        "weekday_activity": expected["activity_total"],
        "hour_activity": expected["activity_total"],
        **{f"depth {label}": n for label, n in expected["session_depth"].items()},
        "agent_rows": len(expected["agents"]),
        **{f"agent {name}": n for name, n in expected["agents"].items()},
        "tool_rows": len(expected["tool_sessions"]),
        **{f"tool {name}": n for name, n in expected["tool_sessions"].items()},
        "model_rows": len(expected["models"]),
        **{f"model {name}": n for name, n in expected["models"].items()},
        "user_rows": 1,
        "user_sessions": expected["sessions"],
        "user_lines_added": expected["lines_added"],
        "user_lines_removed": expected["lines_removed"],
        "user_net_lines": expected["net_lines"],
    }


# ── TC_008 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_008
@pytest.mark.analytics
@pytest.mark.timeout(900)
@pytest.mark.api
def test_overview_usage_patterns_and_user_rows_match_the_sessions_of_a_user(
    cli_insights_world, analytics_utils
):
    # Steps:
    # 1. The module's first user sent three sessions (two repositories, two clients, two tools,
    #    two models) to the module's project (the fixture sends them and waits).
    # 2. API: wait until the overview cards, the weekday and hour totals, Session Depth,
    #    Coding Agents, Most Used Tools, Requests by Model and the user rows of that user
    #    equal what the sessions add up to.

    # Step 1: the user and what the sessions add up to.
    user_id = cli_insights_world.users["first"].user_id
    expected = expected_usage_figures(cli_insights_world.sessions["first"])

    # Step 2: every figure of the tab, read for the user.
    assert_figures_close_to(
        wait_for_values_close_to(
            lambda: usage_figures(analytics_utils, user_id),
            expected,
            tolerance=0,
            timeout=CLI_INSIGHTS_INGEST_TIMEOUT,
        ),
        expected,
        "Every figure of the CLI Insights tab must equal what the sessions of the user add up to",
        tolerance=0,
    )


# ── TC_009 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_009
@pytest.mark.analytics
@pytest.mark.timeout(900)
@pytest.mark.api
def test_user_detail_sections_match_the_sessions_of_a_user(
    cli_insights_world, analytics_utils
):
    # Steps:
    # 1. The module's first user sent three sessions to the module's project.
    # 2. API: wait until the user detail payload, the key metrics, the tools, the repositories
    #    and the signal strength of Workflow Intent of that user equal what the sessions add up
    #    to; the primary intent is the one the tool usage points to.

    # Step 1: the user and what the sessions add up to.
    user = cli_insights_world.users["first"]
    expected = expected_cli_insights(cli_insights_world.sessions["first"])
    key_metrics = expected["key_metrics"]

    # Step 2: the sections of the user dialog.
    def read_sections():
        sections = analytics_utils.get_cli_insights_user_sections(
            user.email, user.user_id
        )
        detail = sections["detail"]
        cards = sections["key_metrics"]
        return {
            "detail_sessions": detail["total_sessions"],
            "detail_prompts": detail["total_prompts"],
            "detail_commands": detail["total_commands"],
            "detail_net_lines": detail["net_lines"],
            "detail_files_created": detail["files_created"],
            "detail_files_modified": detail["files_modified"],
            "detail_files_deleted": detail["files_deleted"],
            "detail_active_days": detail["active_days"],
            "detail_repositories": detail["unique_repositories"],
            "detail_prompts_per_session": detail["prompts_per_session"],
            "card_sessions": cards["total_sessions"],
            "card_prompts": cards["total_prompts"],
            "card_net_lines": cards["net_lines"],
            "card_files_modified": cards["files_modified"],
            "card_active_days": cards["active_days"],
            "intent_strength": float(sections["intent"]["signal_strength"]),
            **{
                f"tool {row['tool_name']}": row["usage_count"]
                for row in sections["tools"]
            },
            "tool_rows": len(sections["tools"]),
            **{
                f"repository {row['repository']} / {row['branch']} / {row['client']}": row[
                    "sessions"
                ]
                for row in sections["repositories"]
            },
            **{
                f"net lines {row['repository']} / {row['branch']} / {row['client']}": row[
                    "net_lines"
                ]
                for row in sections["repositories"]
            },
            "repository_rows": len(sections["repositories"]),
        }

    expected_figures = {
        "detail_sessions": key_metrics["sessions"],
        "detail_prompts": key_metrics["prompts"],
        "detail_commands": key_metrics["commands"],
        "detail_net_lines": key_metrics["net_lines"],
        "detail_files_created": key_metrics["files_created"],
        "detail_files_modified": key_metrics["files_modified"],
        "detail_files_deleted": key_metrics["files_deleted"],
        "detail_active_days": key_metrics["active_days"],
        "detail_repositories": expected["repositories"],
        "detail_prompts_per_session": key_metrics["prompts_per_session"],
        "card_sessions": key_metrics["sessions"],
        "card_prompts": key_metrics["prompts"],
        "card_net_lines": key_metrics["net_lines"],
        "card_files_modified": key_metrics["files_modified"],
        "card_active_days": key_metrics["active_days"],
        "intent_strength": expected["intent"][1],
        **{f"tool {name}": n for name, n in expected["tools"].items()},
        "tool_rows": len(expected["tools"]),
        **{
            f"repository {row['repository']} / {row['branch']} / {row['client']}": row[
                "sessions"
            ]
            for row in expected["repository_rows"]
        },
        **{
            f"net lines {row['repository']} / {row['branch']} / {row['client']}": row[
                "net_lines"
            ]
            for row in expected["repository_rows"]
        },
        "repository_rows": len(expected["repository_rows"]),
    }
    assert_figures_close_to(
        wait_for_values_close_to(
            read_sections,
            expected_figures,
            tolerance=0.005,
            timeout=CLI_INSIGHTS_INGEST_TIMEOUT,
        ),
        expected_figures,
        "The user detail sections must equal what the sessions of the user add up to",
        tolerance=0.005,
    )
    assert_that(
        analytics_utils.get_cli_insights_user_sections(
            user.email, user.user_id, sections=("intent",)
        )["intent"]["primary_intent"],
        equal_to(expected["intent"][0]),
        "Workflow Intent must name the intent the tool usage points to",
    )


# ── TC_010 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_010
@pytest.mark.analytics
@pytest.mark.timeout(900)
@pytest.mark.xfail(raises=KnownDefectSymptom, strict=True, reason=AVG_SESSION_DEFECT)
@pytest.mark.api
def test_avg_session_of_the_key_metrics_is_in_the_unit_of_the_user_detail(
    cli_insights_world, analytics_utils
):
    # Steps:
    # 1. The module's first user sent three sessions (1, 3 and 2 minutes long, all finished).
    # 2. API: wait until the user detail reports 2.0 minutes as the average session.
    # 3. The Avg Session card of the Key Metrics must show the same number: the page labels it
    #    with the unit 'm' (minutes).

    # Step 1: the user and the average the sessions add up to.
    user = cli_insights_world.users["first"]
    expected_minutes = expected_cli_insights(cli_insights_world.sessions["first"])[
        "key_metrics"
    ]["avg_session_duration_min"]

    # Step 2: the user detail payload.
    figures = wait_for_values_close_to(
        lambda: {
            "detail": analytics_utils.get_cli_insights_user_sections(
                user.email, user.user_id, sections=("detail",)
            )["detail"]["avg_session_duration_min"]
        },
        {"detail": expected_minutes},
        tolerance=0.005,
        timeout=CLI_INSIGHTS_INGEST_TIMEOUT,
    )
    assert_figures_close_to(
        figures,
        {"detail": expected_minutes},
        "The user detail must report the average of the sessions in minutes",
        tolerance=0.005,
    )

    # Step 3: the card.
    card = analytics_utils.get_cli_insights_user_sections(
        user.email, user.user_id, sections=("key_metrics",)
    )["key_metrics"]["avg_session_duration_min"]
    if abs(card - expected_minutes * 60) < 0.05:
        raise KnownDefectSymptom(
            f"The Avg Session card carries {card}, the average in seconds, for {expected_minutes} minutes"
        )
    assert_figures_close_to(
        {"card": card},
        {"card": expected_minutes},
        "The Avg Session card is labelled in minutes, so it must carry minutes",
        tolerance=0.005,
    )


# ── TC_012 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_012
@pytest.mark.analytics
@pytest.mark.timeout(900)
@pytest.mark.api
def test_filters_narrow_the_cli_insights_to_the_users_the_project_and_the_period(
    cli_insights_world, analytics_utils
):
    # Steps:
    # 1. Two users sent sessions to the module's project (the first three, the second one).
    # 2. API: for the project alone, the overview counts both users and four sessions, and All
    #    Users and Top Spenders list both; for each user alone, only that user.
    # 3. API: for another project, and for a time window that ended before the sessions were
    #    sent, nothing is listed.

    # Step 1: the users and the project.
    world = cli_insights_world
    first, second = world.users["first"], world.users["second"]
    both = f"{first.user_id},{second.user_id}"

    # Step 2: the project and each user alone.
    def read_project():
        overview = analytics_utils.get_cli_insights_overview(both, world.project)
        return {
            "users": overview[OVERVIEW_USERS],
            "sessions": overview[OVERVIEW_SESSIONS],
            "all_users": len(
                analytics_utils.get_cli_insights_rows(
                    ALL_USERS_METHOD, None, world.project
                )
            ),
            "top_spenders": len(
                analytics_utils.get_cli_insights_rows(
                    TOP_SPENDERS_METHOD, None, world.project
                )
            ),
        }

    expected = {"users": 2, "sessions": 4, "all_users": 2, "top_spenders": 2}
    assert_figures_close_to(
        wait_for_values_close_to(
            read_project, expected, tolerance=0, timeout=CLI_INSIGHTS_INGEST_TIMEOUT
        ),
        expected,
        "The project alone must show both users and all four sessions",
        tolerance=0,
    )
    for role, sessions in world.sessions.items():
        user_id = world.users[role].user_id
        rows = analytics_utils.get_cli_insights_rows(
            ALL_USERS_METHOD, user_id, world.project
        )
        assert_that(
            [row["user_email"].lower() for row in rows],
            contains_inanyorder(world.users[role].email.lower()),
            f"The {role} user alone must be the only user listed",
        )
        assert_that(
            sum(row["total_sessions"] for row in rows),
            equal_to(len(sessions)),
            f"The {role} user alone must show its own sessions",
        )

    # Step 3: another project, and a past window.
    assert_that(
        analytics_utils.get_cli_insights_rows(
            ALL_USERS_METHOD, both, f"{world.project}-other"
        ),
        empty(),
        "A project the users sent nothing to must list nobody",
    )
    ended = datetime.now(timezone.utc) - timedelta(days=2)
    past = analytics_utils.get_cli_insights_rows(
        ALL_USERS_METHOD,
        both,
        world.project,
        time_period=None,
        start_date=(ended - timedelta(hours=1)).isoformat(),
        end_date=ended.isoformat(),
    )
    assert_that(
        past, empty(), "A window that ended before the sessions must list nobody"
    )


# ── TC_011 ─────────────────────────────────────────────────────────────────────


# @case analytics-cli-insights-page-tests_TC_011
@pytest.mark.analytics
@pytest.mark.timeout(900)
@pytest.mark.api
def test_user_enrichment_groups_a_fresh_user_under_no_data(
    cli_insights_world, analytics_utils
):
    # Steps:
    # 1. The module's first user sent sessions; a fresh user has no country, city, job title,
    #    skill or job title group (they come from an external sync).
    # 2. API: wait until each User Enrichment widget has one group, 'No Data', with the one
    #    user and no cost.

    # Step 1: the user.
    user_id = cli_insights_world.users["first"].user_id

    # Step 2: the five widgets.
    def read_groups():
        figures = {}
        for method, key in ENRICHMENT_ENDPOINTS.items():
            rows = analytics_utils.get_cli_insights_enrichment_rows(
                method, user_id, cli_insights_world.project
            )
            figures[f"{key} groups"] = len(rows)
            figures[f"{key} users in {ENRICHMENT_NO_DATA}"] = sum(
                row["user_count"] for row in rows if row[key] == ENRICHMENT_NO_DATA
            )
            figures[f"{key} cost"] = sum(row["total_cost"] or 0.0 for row in rows)
        return figures

    expected = {}
    for key in ENRICHMENT_ENDPOINTS.values():
        expected[f"{key} groups"] = 1
        expected[f"{key} users in {ENRICHMENT_NO_DATA}"] = 1
        expected[f"{key} cost"] = 0.0
    assert_figures_close_to(
        wait_for_values_close_to(
            read_groups, expected, tolerance=0, timeout=CLI_INSIGHTS_INGEST_TIMEOUT
        ),
        expected,
        "Every User Enrichment widget must group the fresh user under 'No Data', at no cost",
        tolerance=0,
    )
