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

"""Test data for the Analytics CLI Insights page tests: what the page is expected to show."""

CLI_INSIGHTS_TAB_NAME = "CLI Insights"
CLI_INSIGHTS_QUERY_TAB = "cliInsights"

# Overview cards, as the page labels them.
CARD_TOTAL_USERS = "Total Users"
CARD_DAU = "DAU"
CARD_MAU = "MAU"
CARD_TOTAL_SESSIONS = "Total Sessions"
CARD_TOTAL_COST = "Total Cost"
CARD_TOTAL_TOKENS = "Total Tokens"
CARD_TOTAL_PROJECTS = "Total Projects"
CARD_REPOSITORIES = "Repositories"

# Widgets drawn as a chart with no readable values (the values are checked through the API).
CANVAS_WIDGETS = (
    "Activity by Weekday",
    "Activity by Hour of Day",
    "Session Depth",
    "Most Used Tools",
    "Top Users by Cost",
    "Top Projects by Cost",
)

# Widgets drawn as a donut with a legend of "<label>: <value>" entries.
CODING_AGENTS = "Coding Agents"
REQUESTS_BY_MODEL = "Requests by Model"

# User Enrichment: each widget, as a chart and as a table, with the column of its label.
ENRICHMENT_WIDGETS = {
    "Top Countries by Cost": "Country",
    "Top Cities by Cost": "City",
    "Users by Job Title": "Job Title",
    "Users by Primary Skill": "Primary Skill",
    "Users by Job Title Group": "Job Title Group",
}
# The enrichment widgets drawn as a donut with a legend and a Count/Cost toggle; the other two
# (countries and cities) are bar charts on a canvas.
ENRICHMENT_WIDGETS_WITH_TOGGLE = (
    "Users by Job Title",
    "Users by Primary Skill",
    "Users by Job Title Group",
)
ENRICHMENT_NO_DATA = "No Data"
ENRICHMENT_COUNT_COLUMN = "Usage Count"

# Tables of user rows and their columns.
TOP_SPENDERS = "Top Spenders"
ALL_USERS = "All Users"
SESSIONS_COLUMN = "Sessions"
NET_LINES_COLUMN = "Net Lines"
LINES_ADDED_COLUMN = "Lines Added"
LINES_REMOVED_COLUMN = "Lines Removed"
COST_COLUMN = "Cost"

NO_DATA_TEXT = "No data available"

# The user detail dialog.
KEY_METRIC_TOTAL_COST = "Total Cost"
KEY_METRIC_EST_MONTHLY = "Est. Monthly (20 days)"
KEY_METRIC_SESSIONS = "Sessions"
KEY_METRIC_PROMPTS = "Total Prompts"
KEY_METRIC_NET_LINES = "Net Lines Added"
KEY_METRIC_FILES_MODIFIED = "Files Modified"
KEY_METRIC_ACTIVE_DAYS = "Active Days"
DIALOG_TOOLS = "Most Used Tools"
DIALOG_MODELS = "Models"
