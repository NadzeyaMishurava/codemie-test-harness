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

"""Test data of the CLI Insights tests: the ids the API gives the overview cards, the SDK
methods of its tables and how a charged CLI request is expected to be shown."""

from dataclasses import dataclass

# How long the analytics may take to count session documents the CLI posted.
CLI_INSIGHTS_INGEST_TIMEOUT = 300

# Ids of the CLI Overview cards in the cli-summary response.
OVERVIEW_USERS = "unique_users"
OVERVIEW_DAU = "dau"
OVERVIEW_MAU = "mau"
OVERVIEW_SESSIONS = "unique_sessions"
OVERVIEW_COST = "cli_cost"
OVERVIEW_TOKENS = "total_tokens"
OVERVIEW_PROJECTS = "unique_projects"
OVERVIEW_REPOSITORIES = "unique_repos"

# SDK methods of the CLI Insights tables, by the widget they feed.
TOP_USERS_BY_COST = "get_cli_insights_top_users_by_cost"
TOP_PROJECTS_BY_COST = "get_cli_insights_top_projects_by_cost"
TOP_SPENDERS_METHOD = "get_cli_insights_top_spenders"
ALL_USERS_METHOD = "get_cli_insights_users"

# The tables that list a user with the CLI cost of the user, as their cost column is named.
USER_COST_TABLES = (TOP_USERS_BY_COST, TOP_SPENDERS_METHOD, ALL_USERS_METHOD)
# Key Metrics id of the cost card in the user dialog.
DIALOG_TOTAL_COST = "total_cost"
DIALOG_EST_MONTHLY = "est_monthly_20d"


@dataclass(frozen=True)
class ChargedCliRequest:
    """One way a CLI request can be charged, and where the analytics must show its cost.

    The analytics show the money under the project whose budget was charged. A member
    project without a CLI budget is not charged: the funded default project pays, or the
    personal CLI budget when there is none, and a personally paid call stays under the
    project it was made in.
    """

    named_project_budget: bool | None  # None: no project is sent
    default_project: bool
    shown_under: str  # named, default or personal
    paid_by: str  # named, default or personal: whose CLI ledger carries the spend


CHARGED_CLI_REQUESTS = {
    "member_project_with_cli_budget": ChargedCliRequest(True, False, "named", "named"),
    "member_project_without_budget_funded_default": ChargedCliRequest(
        False, True, "default", "default"
    ),
    "member_project_without_budget_no_default": ChargedCliRequest(
        False, False, "named", "personal"
    ),
    "no_project_sent_funded_default": ChargedCliRequest(
        None, True, "default", "default"
    ),
    "no_project_sent_no_default": ChargedCliRequest(
        None, False, "personal", "personal"
    ),
}

# The User Enrichment widgets: the SDK method of each and the key that names its group.
ENRICHMENT_NO_DATA = "No Data"
ENRICHMENT_ENDPOINTS = {
    "get_cli_insights_by_enriched_user_country": "country",
    "get_cli_insights_by_enriched_user_city": "city",
    "get_cli_insights_by_enriched_user_job_title": "job_title",
    "get_cli_insights_by_enriched_user_primary_skill": "primary_skill",
    "get_cli_insights_by_enriched_user_job_title_group": "job_title_group",
}

# Defects that are reported and not fixed: the reason of the strict expected failure.
AVG_SESSION_DEFECT = (
    "known bug: cli-insights-avg-session-in-seconds - User key metrics "
    '"avg_session_duration_min" returns seconds instead of minutes (120 vs 2)'
)
SIGNAL_STRENGTH_DEFECT = (
    "known bug: cli-insights-signal-strength-percent - CLI Insights user detail: "
    '"Signal Strength" shows 0.42% instead of 41.67%'
)
ALL_USERS_ORDER_DEFECT = (
    "known bug: cli-insights-all-users-order - CLI Insights: All Users table is sorted "
    "by spend instead of alphabetically"
)
