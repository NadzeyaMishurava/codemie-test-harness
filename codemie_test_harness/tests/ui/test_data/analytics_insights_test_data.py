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

"""Test data for the Analytics Insights page tests: what the page is expected to show."""

from dataclasses import dataclass

from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    TOKEN_CARD_CACHE_CREATION,
    TOKEN_CARD_CACHE_READ,
    TOKEN_CARD_INPUT,
    TOKEN_CARD_OUTPUT,
    TOKEN_CARD_TOTAL,
)

INSIGHTS_TAB_NAME = "Insights"

# Titles of the widgets, as the page shows them.
SUMMARY_METRICS = "Summary Metrics"
TOTAL_SPENT_BY_PROJECT = "Total Spent by Project"
TOTAL_SPENT_BY_USER = "Total Spent by User"
PLATFORM_SPENT_BY_USER = "Platform Spent by User"
CLI_SPENT_BY_USER = "CLI Spent by User"
REQUESTS_BY_MODEL = "Requests by Model"
CLI_REQUESTS_BY_MODEL = "CLI Requests by Model"


@dataclass(frozen=True)
class ActivityTable:
    """One activity table of the page: where the API gives its rows and which columns the
    page shows as they are (a time or a rate that moves between two reads is left out)."""

    title: str
    api_method: str
    columns: tuple[str, ...]


ACTIVITY_TABLES = (
    ActivityTable(
        "Power Users",
        "get_power_users",
        (
            "user_email",
            "created_assistants",
            "updated_assistants",
            "deleted_assistants",
            "created_workflows",
            "updated_workflows",
            "deleted_workflows",
        ),
    ),
    ActivityTable(
        "Top Assistants Usage",
        "get_top_agents_usage",
        ("assistant_name", "invocations", "money_spent", "unique_users", "recent_user"),
    ),
    ActivityTable(
        "Top Workflow Usage",
        "get_top_workflow_usage",
        ("workflow_name", "invocations", "money_spent", "unique_users", "recent_user"),
    ),
    ActivityTable(
        "Assistants Chats",
        "get_assistants_chats",
        (
            "assistant",
            "total_chats",
            "total_messages",
            "unique_users",
            "success_ops",
            "total_errors",
            "total_cost_usd",
        ),
    ),
    ActivityTable(
        "Workflows",
        "get_workflows",
        (
            "workflow_name",
            "total_runs",
            "success",
            "failed",
            "aborted",
            "total_cost_usd",
        ),
    ),
    ActivityTable(
        "Published to Marketplace",
        "get_published_to_marketplace",
        ("user_email", "last_assistant_name", "total_count"),
    ),
    ActivityTable(
        "Webhooks Invocations",
        "get_webhooks_invocation",
        ("user_id", "webhook_alias", "total_invocations"),
    ),
)


# Headers of the money columns of the tables, as the page shows them.
TOTAL_COST_COLUMN = "Total Cost ($)"
CLI_COST_COLUMN = "CLI Cost ($)"


@dataclass(frozen=True)
class Money:
    """An amount of money the page shows in a cell or a card, expected as a number.

    The page chooses how many decimals it writes (an amount under one cent gets more), so
    the text is never built here: the page object reads the text, takes the number out of
    it and compares it with ``value`` to the precision the text shows.

    ``column`` is the header of the table column that holds the amount; a Summary Metrics
    card needs none.
    """

    value: float
    column: str | None = None


@dataclass(frozen=True)
class Cell:
    """The text a table cell shows, expected in the column headed ``column``."""

    text: str
    column: str


def count_text(value: int) -> str:
    """A whole number as the page writes it: with thousands separators."""
    return f"{value:,}"


def cell_text(value, column_format: str | None, column_label: str):
    """What a table cell shows for one API value: ``Money`` for an amount, otherwise its
    text as a ``Cell`` of the column ``column_label``."""
    if column_format == "currency" and value is not None:
        return Money(float(value), column_label)
    return Cell(_cell_text(value, column_format), column_label)


def _cell_text(value, column_format: str | None) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if column_format == "percentage":
        return f"{float(value):.2f}%"
    if isinstance(value, int):
        return count_text(value)
    if isinstance(value, float):
        return f"{round(value, 3):,.3f}".rstrip("0").rstrip(".")
    return str(value)


def summary_metric_expectations(
    platform_ledger: float, cli_ledger: float, tokens: dict[str, int]
) -> dict[str, str | Money]:
    """The Summary Metrics cards of the page: the money from the two ledgers, the tokens
    (by card id) from the analytics API."""
    return {
        "Total Money Spent": Money(platform_ledger + cli_ledger),
        "Platform LLM Cost": Money(platform_ledger),
        "CLI Cost": Money(cli_ledger),
        "Embedding Cost": Money(0.0),
        "Total Tokens": count_text(tokens[TOKEN_CARD_TOTAL]),
        "LLM Input Tokens": count_text(tokens[TOKEN_CARD_INPUT]),
        "Total Cache Read Tokens": count_text(tokens[TOKEN_CARD_CACHE_READ]),
        "Total Cache Creation Tokens": count_text(tokens[TOKEN_CARD_CACHE_CREATION]),
        "LLM Output Tokens": count_text(tokens[TOKEN_CARD_OUTPUT]),
    }
