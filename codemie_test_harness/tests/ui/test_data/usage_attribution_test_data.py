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

"""Test data for the Analytics > Usage Attribution UI tests.

Labels are the ones the UI ships (the 'Chargeback Potential' tile and column, the period and date
filters only, the People columns and filters), not the older wording of the requirements.
"""

from dataclasses import dataclass
from enum import StrEnum

import pytest


class SubTab(StrEnum):
    """Sub-tabs of the Usage Attribution tab, valued by their button labels."""

    OVERVIEW = "Overview"
    PEOPLE = "People"
    HOW_IT_WORKS = "How It Works"


TAB_NAME = "Usage Attribution"

# Tabs the Usage Attribution tab is placed after, when the user has them.
TABS_BEFORE_USAGE_ATTRIBUTION = (
    "Insights",
    "CLI Insights",
    "CLI Analytics",
    "Leaderboard",
)

# The tab filters by period and dates only; the note takes the place of the Project and Users filters.
FILTER_SECTIONS_SHOWN = ("Time Period", "Start Date", "End Date")
FILTER_SECTIONS_HIDDEN = ("Project", "Users")
FILTER_NOTE = "No project or user filter on this tab"

SUMMARY_TILES = (
    "Total Spend",
    "Web Platform",
    "CLI",
    "Charged Back",
    "CLI Production",
    "CLI Experiments",
    "Chargeback Potential",
    "CLI Unclassified",
)
MONEY_WIDGETS = (
    "Where the Money Goes",
    "Who Pays",
    "CLI Spend by Category",
)
BREAKDOWN_WIDGETS = (
    "CLI Spend Paid From Personal Budgets, by Country",
    "CLI Spend Paid From Personal Budgets, by Job Title Group",
)

HOW_IT_WORKS_TILES = (
    "Coverage",
    "CLI Unclassified",
    "Allocated by Person",
    "Not in Total",
)
HOW_IT_WORKS_SECTIONS = (
    "This Analysis",
    "What CodeMie Records",
    "How Repositories Are Identified",
    "How Repositories Are Grouped",
    "Evidence Used for CLI Categories",
)


@dataclass(frozen=True)
class TableSpec:
    """A table of the tab: where it is, its shipped labels and the API call a scope change triggers."""

    sub_tab: SubTab
    aria_label: str
    columns: tuple[str, ...]
    search_placeholder: str
    options_select: str
    """Accessible name of the select that switches the scope or the filter."""
    option_patterns: tuple[str, ...]
    """Regular expressions for the option labels; the counts and the amounts depend on the data."""
    all_rows_option: str
    """Regular expression for the option that lists every row."""
    endpoint: str
    all_rows_query: str
    """Query parameter the list endpoint receives once every row is listed."""


SHARED_PROJECTS_TABLE = TableSpec(
    sub_tab=SubTab.OVERVIEW,
    aria_label="Shared projects without a budget",
    columns=(
        "Project",
        "Used Via",
        "Chargeback Potential",
        "Web Platform",
        "CLI",
        "% of Total Spend",
        "People",
        "CLI Production",
    ),
    search_placeholder="Search projects…",
    options_select="Projects to show",
    option_patterns=(
        r"^Over \$[\d,]+(?:\.\d{2})? per 30 days \(\d+\)$",
        r"^All \(\d+\)$",
    ),
    all_rows_option=r"^All \(\d+\)$",
    endpoint="shared-projects",
    all_rows_query="scope=all",
)
REPOSITORY_GROUPS_TABLE = TableSpec(
    sub_tab=SubTab.OVERVIEW,
    aria_label="Repository groups in personal projects",
    columns=(
        "Repository Group",
        "Grouped By",
        "Repositories",
        "People",
        "Chargeback Potential",
        "CLI Spend",
        "% of Total Spend",
        "CLI Production",
    ),
    search_placeholder="Search repositories…",
    options_select="Repository groups to show",
    option_patterns=(
        r"^Over \$[\d,]+(?:\.\d{2})? per 30 days \(\d+\)$",
        r"^All groups \(\d+\)$",
    ),
    all_rows_option=r"^All groups \(\d+\)$",
    endpoint="repository-groups",
    all_rows_query="scope=all",
)
PEOPLE_TABLE = TableSpec(
    sub_tab=SubTab.PEOPLE,
    aria_label="People",
    columns=(
        "User",
        "Total Spend",
        "Charged Back",
        "Production",
        "Learning & Experiments",
        "Other",
        "Production Days",
        "Works In",
    ),
    search_placeholder="Search users…",
    options_select="Filter people",
    option_patterns=(
        r"^Chargeback candidates \(\d+\)$",
        r"^All people \(\d+\)$",
        r"^Production on a personal budget \(\d+\)$",
        r"^Learning & experiments over \$[\d,]+(?:\.\d{2})? per 30 days \(\d+\)$",
        r"^In a shared project without a budget \(\d+\)$",
        r"^Web Platform over \$[\d,]+(?:\.\d{2})? per 30 days \(\d+\)$",
    ),
    all_rows_option=r"^All people \(\d+\)$",
    endpoint="people",
    all_rows_query="filter=all",
)

TABLES = [
    pytest.param(SHARED_PROJECTS_TABLE, id="shared-projects"),
    pytest.param(REPOSITORY_GROUPS_TABLE, id="repository-groups"),
    pytest.param(PEOPLE_TABLE, id="people"),
]


@dataclass(frozen=True)
class PopupSpec:
    """The popup that opens from the first row of a table."""

    table: TableSpec
    header_prefix: str
    """Text before the row name in the popup header."""
    tiles: tuple[str, ...]
    sections: tuple[str, ...]


SHARED_PROJECT_POPUP = PopupSpec(
    table=SHARED_PROJECTS_TABLE,
    header_prefix="",
    tiles=("Chargeback Potential", "Web Platform", "CLI", "People"),
    sections=(
        "Models",
        "Coding agents",
        "People",
        "CLI repositories in this project",
    ),
)
REPOSITORY_GROUP_POPUP = PopupSpec(
    table=REPOSITORY_GROUPS_TABLE,
    header_prefix="Repository group: ",
    tiles=("Chargeback Potential", "CLI Spend", "CLI Production", "People"),
    sections=(
        "Why these repositories are one group",
        "CLI spend by category",
        "Repositories and how they were identified",
        "Models",
        "Coding agents",
        "CodeMie projects used",
        "People",
    ),
)
PERSON_POPUP = PopupSpec(
    table=PEOPLE_TABLE,
    header_prefix="User: ",
    tiles=(
        "Total Spend",
        "Web Platform",
        "CLI",
        "Charged Back",
        "Personal Budget: Production",
        "Personal Budget: Learning & Experiments",
        "Net Lines Added",
        "Main Repository",
    ),
    sections=(
        "CodeMie projects",
        "Models",
        "Coding agents",
        "Repositories",
        "Sessions by category",
        "Why these categories",
        "Recent sessions",
    ),
)

POPUPS = [
    pytest.param(SHARED_PROJECT_POPUP, id="shared-project"),
    pytest.param(REPOSITORY_GROUP_POPUP, id="repository-group"),
    pytest.param(PERSON_POPUP, id="person"),
]

# ── Cross-tab tests: the figures the Overview, People and How It Works views show ─────

SUMMARY_WIDGET = "Summary"
WHERE_THE_MONEY_GOES_WIDGET = "Where the Money Goes"
WHO_PAYS_WIDGET = "Who Pays"
CATEGORY_TABLE_LABEL = "CLI spend by category"
THIS_ANALYSIS_WIDGET = "This Analysis"
IDENTITY_RULES_TABLE_LABEL = "Identity rules"

TILE_TOTAL = "Total Spend"
TILE_WEB = "Web Platform"
TILE_CLI = "CLI"
TILE_CHARGED_BACK = "Charged Back"
TILE_PRODUCTION = "CLI Production"
TILE_EXPERIMENTS = "CLI Experiments"
TILE_UNCLASSIFIED = "CLI Unclassified"
TILE_NOT_IN_TOTAL = "Not in Total"

# The legend of Where the Money Goes: Web Platform, then the CLI categories.
SLICE_WEB = "Web Platform"
SLICE_PRODUCTION = "Production"
SLICE_LIKELY_PRODUCTION = "Likely production"
SLICE_EXPERIMENTS = "Experiments"
SLICE_UNCLASSIFIED = "Unclassified, other"
PIE_SLICES = (
    SLICE_WEB,
    SLICE_PRODUCTION,
    SLICE_LIKELY_PRODUCTION,
    SLICE_EXPERIMENTS,
    SLICE_UNCLASSIFIED,
)

# The legend of Who Pays; the amounts are written in whole dollars.
PAYER_CHARGED_BACK = "Charged back"
PAYER_SHARED = "Shared project, no budget"
PAYER_PERSONAL = "Personal project"
PAYER_UNCLASSIFIED = "Unclassified"
PAYERS_SHOWN = (PAYER_CHARGED_BACK, PAYER_SHARED, PAYER_PERSONAL, PAYER_UNCLASSIFIED)

# Rows of CLI Spend by Category; the experiment categories add up to the Experiments tile.
CATEGORY_PRODUCTION = "Production"
CATEGORY_UNCLASSIFIED = "Unclassified"
EXPERIMENT_CATEGORIES = ("Learning", "Testing", "Experimental", "Pet Project")

# The tabs the Usage Attribution figures are compared with, as their cards are labelled.
INSIGHTS_CARD_TOTAL = "Total Money Spent"
INSIGHTS_CARD_PLATFORM = "Platform LLM Cost"
INSIGHTS_CARD_CLI = "CLI Cost"
CLI_INSIGHTS_CARD_COST = "Total Cost"

PEOPLE_PAGE_SIZE = 100
# How many of the biggest spenders of the People table are compared with the Insights tab.
TOP_SPENDERS_COMPARED = 10

# Columns of the tables read as figures; a cell is found by the position of its column.
CATEGORY_TABLE_COLUMNS = (
    "Category",
    "CLI Spend",
    "% of CLI Spend",
    "% of Total Spend",
    "Charged Back",
    "Shared Project, No Budget",
    "Personal Project",
    "Users",
)
IDENTITY_RULES_COLUMNS = ("Rule", "Case", "Values", "Repositories", "Spend")
CATEGORIES = (
    "Production",
    "Learning",
    "Testing",
    "Experimental",
    "Pet Project",
    "Unclassified",
)
# A share of the pie is rounded to a tenth of a percent.
SHARE_ROUNDING = 0.1
