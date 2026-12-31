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

"""Utility class for analytics operations."""

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from codemie_sdk.models.analytics import (
    AnalyticsDetailResponse,
    AnalyticsQueryParams,
    CliAnalyticsCostResponse,
    CliAnalyticsQueryParams,
    CliAnalyticsRepositoriesResponse,
    CliAnalyticsSessionRow,
    CliAnalyticsSessionsQueryParams,
    CliAnalyticsSessionsResponse,
    CliAnalyticsUsersResponse,
    CliEnrichedUserQueryParams,
    CliInsightsUserDetailQueryParams,
    PaginatedAnalyticsQueryParams,
    RunAttributesQueryParams,
    SummariesResponse,
    TabularResponse,
    UsersListResponse,
)

from hamcrest import assert_that, close_to, equal_to
from requests import HTTPError

from codemie_test_harness.otlp_builder import build_hook_events
from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.test_data.assistants_requests_analytics_test_data import (
    CHATS_QUERY_ROW_CAP,
    MAX_PER_PAGE,
    REQUESTS_INDEX_TIMEOUT_S,
    REQUESTS_POLL_INTERVAL_S,
    REQUESTS_TIME_PERIOD,
    REQUESTS_WINDOW_MARGIN_MIN,
)
from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    INSIGHTS_MONEY_TOLERANCE,
    INSIGHTS_PAGE_SIZE,
    INSIGHTS_PERIOD,
    INSIGHTS_POLL_INTERVAL,
    INSIGHTS_TABLES_WAIT_TIMEOUT,
    INSIGHTS_WAIT_TIMEOUT,
    MONEY_CARD_CLI,
    MONEY_CARD_EMBEDDING,
    MONEY_CARD_PLATFORM,
    MONEY_CARD_TOTAL,
)

from codemie_test_harness.tests.test_data.usage_attribution_test_data import (
    CROSS_TAB_MONEY_FLOOR,
    CROSS_TAB_RELATIVE_TOLERANCE,
)

from .base_utils import BaseUtils, poll_until
from .cli_analytics_api_utils import (
    CT_JSON,
    CT_NDJSON,
    CliAnalyticsApi,
    IngestClient,
    assert_accepted,
    assert_not_discarded,
    assert_nothing_discarded,
    parse_discard_response,
)

CLI_ANALYTICS_FEATURE_ID = "features:cliAnalytics"
# A newly created project or membership can be visible through /v1/projects before the
# CLI-ingest gate's project context cache catches up on every backend instance.
CLI_PROJECT_CONTEXT_TIMEOUT = 30
# Ingested events reach the session tables on the next rollup refresh (30 s by default).
CLI_SESSION_ROLLUP_TIMEOUT = 180


def requests_window_start() -> str:
    """ISO start of a short window that opens just before a test creates its data.

    Narrowing both assistants endpoints to this window keeps the rows of the shared stand
    out of the result. Pass it as ``start_date``; the end defaults to now.
    """
    start = datetime.now(timezone.utc) - timedelta(minutes=REQUESTS_WINDOW_MARGIN_MIN)
    return start.strftime("%Y-%m-%dT%H:%M:%SZ")


def _period_filters(filters: dict) -> dict:
    """Default to the recent time period unless the caller gave its own start_date.

    The API gives ``time_period`` precedence over ``start_date``, so both must not be sent.
    """
    if "start_date" in filters:
        return filters
    return {"time_period": REQUESTS_TIME_PERIOD, **filters}


@dataclass(frozen=True)
class CLIAnalyticsTestSession:
    """A CLI Analytics session seeded by the test harness."""

    session_id: str
    repository: str
    prompt: str
    project: str


def sum_costs(rows: list[dict], column: str = "total_cost_usd") -> float:
    """Money of a spending table: the sum of one column over its rows.

    A row the ledger could not answer holds no figure and adds nothing.
    """
    return sum(row[column] or 0.0 for row in rows)


def wait_for_values_close_to(
    read: Callable[[], dict[str, float]],
    expected: dict[str, float],
    tolerance: float = INSIGHTS_MONEY_TOLERANCE,
    timeout: float = INSIGHTS_WAIT_TIMEOUT,
    interval: float = INSIGHTS_POLL_INTERVAL,
) -> dict[str, float]:
    """Poll ``read()`` until each named figure is within ``tolerance`` of its expected value.

    Analytics follow the ledger a short while after it settles, so one read can still
    show the figures from before. Returns the last read whether or not it matched, so the
    caller's assertion shows the figures it saw.
    """

    def matches(values: dict[str, float]) -> bool:
        return all(
            values.get(name) is not None and abs(values[name] - value) <= tolerance
            for name, value in expected.items()
        )

    return poll_until(read, matches, timeout=timeout, interval=interval)


def wait_until_stable(
    read: Callable[[], Any],
    is_filled: Callable[[Any], bool],
    timeout: float = INSIGHTS_WAIT_TIMEOUT,
    interval: float = INSIGHTS_POLL_INTERVAL,
) -> Any:
    """Poll ``read()`` until its value ``is_filled`` and two reads in a row are equal.

    Returns the last read whether or not it settled, so the caller's assertion shows what
    the analytics held.
    """
    deadline = time.monotonic() + timeout
    previous = None
    value = read()
    while time.monotonic() < deadline and (value != previous or not is_filled(value)):
        previous = value
        time.sleep(interval)
        value = read()
    return value


def assert_insights_figure(
    source: str,
    read: Callable[[], float | None],
    expected: float,
    tolerance: float = INSIGHTS_MONEY_TOLERANCE,
    timeout: float = INSIGHTS_TABLES_WAIT_TIMEOUT,
) -> None:
    """Assert one Insights figure equals ``expected`` within ``tolerance``, once the analytics
    caught up with the ledger (polled up to ``timeout``, which returns as soon as it matches).

    ``source`` names the widget or endpoint the figure comes from, so a failure says which
    figure disagreed and by how much instead of listing every figure of the test.
    """
    actual = wait_for_values_close_to(
        lambda: {source: read()}, {source: expected}, tolerance, timeout=timeout
    )[source]
    assert_that(
        actual,
        close_to(expected, tolerance),
        f"{source} should be {expected} within {tolerance}, it is {actual}",
    )


def diagnostics_text(diagnostics: Callable[[], str] | None) -> str:
    """The text of ``diagnostics``, called now. An error inside it is reported as text, so
    it never hides the assertion that asked for it."""
    if diagnostics is None:
        return ""
    try:
        return str(diagnostics())
    except Exception as error:
        return f"the diagnostics could not be read: {error!r}"


def with_diagnostics(message: str, diagnostics: Callable[[], str] | None) -> str:
    """``message``, followed by the diagnostics under "Diagnostics:" when there are any."""
    text = diagnostics_text(diagnostics)
    return f"{message}\nDiagnostics:\n{text}" if text else message


def table_diagnostics(
    tables: dict[str, Callable[[], list[dict]]],
    summary: Callable[[], dict] | None = None,
    limit: int = 20,
) -> Callable[[], str]:
    """A diagnostics function for ``assert_figures_close_to``: what the tables hold right now.

    Create it just before the wait it reports on. When called (only when a figure differs) it
    reads each table again with the filters the test used and prints the seconds waited since
    its creation, the summary-card money figures, and the raw rows of each table, one line per
    row exactly as the API returned them (including any ``*_unavailable`` or ``*_partial``
    flags), at most ``limit`` rows per table. It calls the API only when called.

    Args:
        tables: Table name to a function that reads its rows
        summary: A function that reads the summary-card money figures, if wanted
        limit: Most rows printed per table
    """
    started = time.monotonic()

    def build() -> str:
        lines = [f"waited {time.monotonic() - started:.0f}s before this failure"]
        if summary is not None:
            try:
                lines.append(f"summary cards: {summary()}")
            except Exception as error:
                lines.append(f"summary cards: could not be read: {error!r}")
        for name, read in tables.items():
            try:
                rows = read()
            except Exception as error:
                lines.append(f"{name}: could not be read: {error!r}")
                continue
            lines.append(f"{name}: {len(rows)} rows")
            for row in rows[:limit]:
                lines.append("  " + json.dumps(row, default=str, sort_keys=True))
            if len(rows) > limit:
                lines.append(f"  ... {len(rows) - limit} more rows")
        return "\n".join(lines)

    return build


def assert_figures_close_to(
    actual: dict[str, float | None],
    expected: dict[str, float],
    message: str,
    tolerance: float = INSIGHTS_MONEY_TOLERANCE,
    diagnostics: Callable[[], str] | None = None,
) -> None:
    """Assert every figure of ``actual`` is within ``tolerance`` of ``expected``, and report all of them.

    A Hamcrest ``has_entries`` matcher stops at the first mismatch (in alphabetical order), which
    hides the others behind it. This compares every expected figure and, when any differs,
    fails with one message that lists them all as ``<name>: expected <x> (±tolerance), got <y>``,
    the ones that match marked ``ok``, so the whole picture is in one failure. A figure that is
    missing or has no value reads as ``None`` and differs.

    Args:
        actual: The figures as read (the last read of ``wait_for_values_close_to``)
        expected: The figures the test expects, by name
        message: What the figures are, said at the top of the failure
        tolerance: How far a figure may be from its expected value
        diagnostics: Called only when a figure differs; its text is appended to the failure
            under "Diagnostics:". An error inside it is reported as text.
    """
    lines = []
    mismatched = 0
    for name, wanted in expected.items():
        got = actual.get(name)
        matches = got is not None and abs(got - wanted) <= tolerance
        mismatched += 0 if matches else 1
        lines.append(
            f"  {name}: expected {wanted} (±{tolerance}), got {got}"
            + ("  ok" if matches else "  MISMATCH")
        )
    assert mismatched == 0, with_diagnostics(
        f"{message}\n{mismatched} of {len(expected)} figures differ:\n"
        + "\n".join(lines),
        diagnostics,
    )


def allowed_cross_tab_difference(
    expected: float, floor: float = CROSS_TAB_MONEY_FLOOR
) -> float:
    """How far a figure may be from the one of another tab: the larger of ``floor`` and the relative tolerance."""
    return max(floor, CROSS_TAB_RELATIVE_TOLERANCE * abs(expected))


def top_amounts(amounts: list[float], count: int) -> list[float]:
    """The ``count`` biggest amounts, the biggest first."""
    return sorted(amounts, reverse=True)[:count]


def pair_with_nearest_amounts(
    amounts: list[float], candidates: list[float]
) -> list[float]:
    """For each amount, the nearest candidate that no earlier amount took.

    Two amounts never share a candidate, so a figure listed twice finds no second partner.
    """
    assert candidates, "There are no amounts to compare with"
    free = list(candidates)
    partners = []
    for amount in amounts:
        assert free, f"No amount is left to compare {amount} with"
        nearest = min(free, key=lambda candidate: abs(candidate - amount))
        free.remove(nearest)
        partners.append(nearest)
    return partners


def assert_figures_agree(
    shown: dict[str, float | None],
    expected: dict[str, float],
    message: str,
    floor: float = CROSS_TAB_MONEY_FLOOR,
) -> None:
    """Assert every figure of ``shown`` is within the cross-tab tolerance of the one it is compared with.

    The tolerance is ``allowed_cross_tab_difference``: two tabs read the same money at
    different moments. Every figure is compared and all mismatches are reported in one
    failure, like ``assert_figures_close_to``. Figures of one analysis, which differ only by
    rounding, are compared with ``assert_figures_close_to`` instead.
    """
    lines = []
    mismatched = 0
    for name, wanted in expected.items():
        got = shown.get(name)
        allowed = allowed_cross_tab_difference(wanted, floor)
        matches = got is not None and abs(got - wanted) <= allowed
        mismatched += 0 if matches else 1
        lines.append(
            f"  {name}: expected {wanted:.2f} (±{allowed:.2f}), got {got}"
            + ("  ok" if matches else "  MISMATCH")
        )
    assert mismatched == 0, (
        f"{message}\n{mismatched} of {len(expected)} figures differ:\n"
        + "\n".join(lines)
    )


class AnalyticsUtils(BaseUtils):
    """Utility class for analytics operations."""

    def get_summaries(self, **kwargs) -> SummariesResponse:
        """Get overall platform summary metrics.

        Args:
            **kwargs: Query parameters (time_period, start_date, end_date, users, projects)

        Returns:
            SummariesResponse with metrics array
        """
        params = AnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_summaries(params)

    def get_headroom_summary(self, **kwargs) -> SummariesResponse:
        """Get Headroom (context compression) summary metrics.

        Args:
            **kwargs: Query parameters (time_period, start_date, end_date, users, projects);
                ``users`` takes platform user ids, comma-separated

        Returns:
            SummariesResponse with the Headroom savings metrics
        """
        params = AnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_headroom_summary(params)

    def get_headroom_timeseries(self, **kwargs) -> TabularResponse:
        """Get Headroom savings per time bucket.

        Args:
            **kwargs: Query parameters (time_period, start_date, end_date, users, projects)

        Returns:
            TabularResponse with one row per time bucket
        """
        params = AnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_headroom_timeseries(params)

    def get_headroom_by_strategy(self, **kwargs) -> TabularResponse:
        """Get Headroom savings broken down by compression strategy.

        Args:
            **kwargs: Query parameters (time_period, start_date, end_date, users, projects,
                page, per_page)

        Returns:
            TabularResponse with one row per strategy
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_headroom_by_strategy(params)

    def get_cli_summary(self, **kwargs) -> SummariesResponse:
        """Get CLI-specific summary metrics.

        Args:
            **kwargs: Query parameters (time_period, start_date, end_date, users, projects)

        Returns:
            SummariesResponse with CLI metrics
        """
        params = AnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_cli_summary(params)

    def get_assistants_chats(self, **kwargs) -> TabularResponse:
        """Get assistants chats analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with assistant performance metrics
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_assistants_chats(params)

    def get_assistants_requests(
        self, assistant_id: str | None = None, **kwargs
    ) -> TabularResponse:
        """Get per-request assistant analytics.

        Args:
            assistant_id: Optional exact assistant id to list the requests of
            **kwargs: Query parameters including pagination and the attributes filter

        Returns:
            TabularResponse with one row per assistant request
        """
        params = RunAttributesQueryParams(assistant_id=assistant_id, **kwargs)
        return self.client.analytics.get_assistants_requests(params)

    def wait_for_assistant_requests(
        self,
        expected_count: int,
        settled: bool = False,
        timeout: float = REQUESTS_INDEX_TIMEOUT_S,
        **filters,
    ) -> TabularResponse:
        """Poll assistants-requests until it lists ``expected_count`` rows.

        Analytics documents reach the index shortly after the chat reply. With
        ``settled`` the poll also waits until every row carries a recorded cost
        (a number, with no ``spend_unavailable`` flag), since the ledger settles later.
        Returns the last response whether or not the condition held; the caller asserts.
        """

        def is_ready(response: TabularResponse) -> bool:
            rows = response.data.rows
            return len(rows) >= expected_count and (
                not settled
                or all(
                    row["money_spent"] is not None and not row["spend_unavailable"]
                    for row in rows
                )
            )

        return poll_until(
            lambda: self.get_assistants_requests(
                per_page=MAX_PER_PAGE, **_period_filters(filters)
            ),
            is_ready,
            timeout=timeout,
            interval=REQUESTS_POLL_INTERVAL_S,
        )

    def wait_for_assistants_chats_row(
        self,
        assistant_name: str,
        assistant_id: str,
        *,
        start_date: str,
        settled: bool = False,
        timeout: float = REQUESTS_INDEX_TIMEOUT_S,
        **filters,
    ) -> dict:
        """Poll assistants-chats until it lists the row of one assistant, and return it.

        assistants-chats groups by assistant id but its rows do not expose the id: each row
        is labelled with the assistant's current name (or with the id itself when the
        assistant no longer exists). The row is therefore found by ``assistant_name``, which
        is unique per test run; ``assistant_id`` only sharpens the failure message.
        ``start_date`` is required: assistants-chats ranks assistants by message count and
        keeps only the first 1000 before paging, so on a long-lived stand a fresh assistant
        is cut off unless the window is narrowed to the test's own data
        (see ``requests_window_start``).
        With ``settled`` the poll also waits for the row's cost to be recorded.

        Raises AssertionError, saying what came back, when the row is not listed or the
        name matches more than one row.
        """

        sent_filters = _period_filters({"start_date": start_date, **filters})

        def fetch() -> tuple[TabularResponse, list[dict]]:
            response = self.get_assistants_chats(per_page=MAX_PER_PAGE, **sent_filters)
            matches = [
                row for row in response.data.rows if row["assistant"] == assistant_name
            ]
            return response, matches

        def is_ready(fetched: tuple[TabularResponse, list[dict]]) -> bool:
            _, matches = fetched
            return len(matches) == 1 and (
                not settled
                or (
                    matches[0]["total_cost_usd"] is not None
                    and not matches[0]["spend_unavailable"]
                )
            )

        response, matches = poll_until(
            fetch,
            is_ready,
            timeout=timeout,
            interval=REQUESTS_POLL_INTERVAL_S,
        )
        assert len(matches) == 1, self._describe_chats_miss(
            response, matches, assistant_id, sent_filters
        )
        return matches[0]

    @staticmethod
    def _describe_chats_miss(
        response: TabularResponse,
        matches: list[dict],
        assistant_id: str,
        filters: dict,
    ) -> str:
        """Say why assistants-chats has no single row for the assistant."""
        rows = response.data.rows
        pagination = response.pagination
        truncated = (
            pagination.has_more
            if pagination is not None
            else len(rows) >= CHATS_QUERY_ROW_CAP
        )
        labelled_by_id = [row for row in rows if row["assistant"] == assistant_id]
        return (
            f"assistants-chats returned {len(rows)} rows for the filters sent, "
            f"{filters}; truncated at the page or query cap: {truncated}; "
            f"rows labelled with the assistant's name: {len(matches)}; "
            f"rows labelled with the assistant's id instead of its name: "
            f"{len(labelled_by_id)}"
        )

    def get_workflows_executions(self, **kwargs) -> TabularResponse:
        """Get per-execution workflow analytics.

        Args:
            **kwargs: Query parameters including pagination and the attributes filter

        Returns:
            TabularResponse with one row per workflow execution
        """
        params = RunAttributesQueryParams(**kwargs)
        return self.client.analytics.get_workflows_executions(params)

    def get_attributes_usage(
        self, attribute_key: str | None = None, **kwargs
    ) -> TabularResponse:
        """Get usage grouped by the values of one run attribute key.

        Args:
            attribute_key: Attribute key to group by; omitted from the request when None
            **kwargs: Query parameters including pagination and the attributes filter

        Returns:
            TabularResponse with one row per attribute value
        """
        params = RunAttributesQueryParams(**kwargs)
        return self.client.analytics.get_attributes_usage(attribute_key, params)

    def get_workflows(self, **kwargs) -> TabularResponse:
        """Get workflows analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with workflow execution metrics
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_workflows(params)

    def get_tools_usage(self, **kwargs) -> TabularResponse:
        """Get tool usage analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with tool usage metrics
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_tools_usage(params)

    def get_webhooks_invocation(self, **kwargs) -> TabularResponse:
        """Get webhooks invocation statistics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with webhook usage patterns
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_webhooks_invocation(params)

    def get_mcp_servers(self, **kwargs) -> TabularResponse:
        """Get top MCP servers analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with MCP server usage distribution
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_mcp_servers(params)

    def get_mcp_servers_by_users(self, **kwargs) -> TabularResponse:
        """Get MCP servers usage by users.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with individual user MCP adoption
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_mcp_servers_by_users(params)

    def get_projects_spending(self, **kwargs) -> TabularResponse:
        """Get money spent by projects.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with project-level spending
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_projects_spending(params)

    def wait_for_projects_with_spend(
        self,
        projects: list[str],
        expected: str,
        user_id: str,
        timeout: float = 600,
        interval: float = 20,
    ) -> set[str]:
        """Names among ``projects`` that show spend of the user in the last hour.

        Waits until ``expected`` shows spend, then one more interval so that a project
        wrongly charged a little later is still seen. Raises TimeoutError if ``expected``
        never shows spend.
        """
        deadline = time.monotonic() + timeout
        while True:
            shown = self._projects_with_spend(projects, user_id)
            if expected in shown:
                time.sleep(interval)
                return self._projects_with_spend(projects, user_id)
            if time.monotonic() > deadline:
                raise TimeoutError(
                    f"{expected} shows no spend in the analytics within {timeout}s"
                )
            time.sleep(interval)

    def _projects_with_spend(self, projects: list[str], user_id: str) -> set[str]:
        response = self.get_projects_spending(
            time_period="last_hour",
            projects=",".join(projects),
            users=user_id,
            per_page=len(projects),
        )
        return {
            row["project_name"]
            for row in response.data.rows
            if row["total_cost_usd"] > 0
        }

    def get_llms_usage(self, **kwargs) -> TabularResponse:
        """Get top LLMs usage analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with LLM model usage distribution
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_llms_usage(params)

    def get_llms_expenses(self, **kwargs) -> TabularResponse:
        """Get LLM expenses per model.

        Args:
            **kwargs: Query parameters including pagination and client_source

        Returns:
            TabularResponse with one row per model (model_name, total_cost_usd)
            ordered by cost; with client_source set every total_cost_usd is None
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_llms_expenses(params)

    def wait_for_llms_with_cost(
        self, timeout: float = REQUESTS_INDEX_TIMEOUT_S, **filters
    ) -> TabularResponse:
        """Poll llms-expenses until at least one model row carries a positive cost.

        The ledger settles a request's cost after the chat reply, so a page opened just after
        a chat can show no cost yet. Returns the last response whether or not the condition
        held; the caller asserts.
        """

        def has_cost(response: TabularResponse) -> bool:
            return any((row["total_cost_usd"] or 0) > 0 for row in response.data.rows)

        return poll_until(
            lambda: self.get_llms_expenses(**filters),
            has_cost,
            timeout=timeout,
            interval=REQUESTS_POLL_INTERVAL_S,
        )

    def workflow_llm_calls(self, **filters) -> int:
        """LLM calls of the workflow runs in scope, as listed by workflows-executions.

        A run writes one usage document per LLM call, and the row of an execution counts
        them (``usage_records``). Meant for a scope with few runs: reads one page.
        """
        rows = self.get_workflows_executions(
            per_page=MAX_PER_PAGE, **_period_filters(filters)
        ).data.rows
        return sum(row.get("usage_records") or 0 for row in rows)

    def wait_for_workflow_llm_calls(
        self, timeout: float = REQUESTS_INDEX_TIMEOUT_S, **filters
    ) -> int:
        """Poll ``workflow_llm_calls`` until it is above zero; returns the last value."""
        return poll_until(
            lambda: self.workflow_llm_calls(**filters),
            lambda calls: calls > 0,
            timeout=timeout,
            interval=REQUESTS_POLL_INTERVAL_S,
        )

    def assistant_llm_requests(self, **filters) -> int:
        """Assistant requests that name their LLM model, as listed by assistants-requests.

        Each row is one conversation_assistant_usage document; the LLM Model Distribution
        counts such a document under its model. Meant for a scope with few rows: reads
        one page.
        """
        rows = self.get_assistants_requests(
            per_page=MAX_PER_PAGE, **_period_filters(filters)
        ).data.rows
        return sum(1 for row in rows if row.get("llm_model"))

    def llms_usage_total_requests(self, **filters) -> int:
        """Sum of ``total_requests`` over every model row of the LLM Model Distribution."""
        filters = _period_filters(filters)
        total = 0
        page = 0
        while True:
            rows = self.get_llms_usage(
                page=page, per_page=MAX_PER_PAGE, **filters
            ).data.rows
            total += sum(row.get("total_requests") or 0 for row in rows)
            if len(rows) < MAX_PER_PAGE:
                return total
            page += 1

    def wait_for_llms_usage_total_requests(
        self, at_least: int, timeout: float = REQUESTS_INDEX_TIMEOUT_S, **filters
    ) -> int:
        """Poll ``llms_usage_total_requests`` until it reaches ``at_least``; returns the last value."""
        return poll_until(
            lambda: self.llms_usage_total_requests(**filters),
            lambda total: total >= at_least,
            timeout=timeout,
            interval=REQUESTS_POLL_INTERVAL_S,
        )

    def get_users_spending(self, **kwargs) -> TabularResponse:
        """Get money spent by users.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with individual user spending
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_users_spending(params)

    def get_budget_soft_limit(self, **kwargs) -> TabularResponse:
        """Get soft budget limit violations.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with users exceeding soft limits
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_budget_soft_limit(params)

    def get_budget_hard_limit(self, **kwargs) -> TabularResponse:
        """Get hard budget limit violations.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with users exceeding hard limits
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_budget_hard_limit(params)

    def get_users_activity(self, **kwargs) -> TabularResponse:
        """Get most active users analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with comprehensive user activity metrics
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_users_activity(params)

    def get_projects_activity(self, **kwargs) -> TabularResponse:
        """Get most active projects analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with project activity metrics
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_projects_activity(params)

    def get_agents_usage(self, **kwargs) -> TabularResponse:
        """Get top agents usage analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with agent usage analytics
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_agents_usage(params)

    def get_cli_agents(self, **kwargs) -> TabularResponse:
        """Get top CLI agents analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with CLI agent usage distribution
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_cli_agents(params)

    def get_cli_llms(self, **kwargs) -> TabularResponse:
        """Get top CLI LLMs analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with CLI LLM usage distribution
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_cli_llms(params)

    def get_cli_users(self, **kwargs) -> TabularResponse:
        """Get most active CLI users analytics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with CLI user activity
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_cli_users(params)

    def get_cli_errors(self, **kwargs) -> TabularResponse:
        """Get top error codes for CLI.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with most common CLI error codes
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_cli_errors(params)

    def get_cli_repositories(self, **kwargs) -> TabularResponse:
        """Get repository statistics.

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with repository-level metrics
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_cli_repositories(params)

    def get_users(self, **kwargs) -> UsersListResponse:
        """Get users list.

        Args:
            **kwargs: Query parameters (time_period, start_date, end_date, users, projects)

        Returns:
            UsersListResponse with list of unique users
        """
        params = AnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_users(params)

    def get_cli_insights_user_detail(self, **kwargs) -> AnalyticsDetailResponse:
        """Get the CLI Insights drilldown of one user.

        Args:
            **kwargs: user_name (required), user_id, time_period, start_date,
                end_date, users, projects

        Returns:
            AnalyticsDetailResponse with the user's detail payload
        """
        return self.client.analytics.get_cli_insights_user_detail(
            CliInsightsUserDetailQueryParams(**kwargs)
        )

    # ── Insights page: spending by users, activity tables, routing ───────────

    def get_platform_spending_by_users(self, **kwargs) -> TabularResponse:
        """Get platform money spent by users (Platform Spent by User).

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with rows user_email, total_cost_usd
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_platform_spending_by_users(params)

    def get_cli_spending_by_users(self, **kwargs) -> TabularResponse:
        """Get CLI money spent by users (CLI Spent by User).

        Args:
            **kwargs: Query parameters including pagination

        Returns:
            TabularResponse with rows user_name, total_cost_usd
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_cli_spending_by_users(params)

    def get_project_member_spending(self, project: str, **kwargs) -> TabularResponse:
        """Get the spend of each member of the one project ``project``.

        Returns:
            TabularResponse with one row per member: user_id, then platform, cli and
            premium_models spend with their limits
        """
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_project_member_spending(project, params)

    def get_power_users(self, **kwargs) -> TabularResponse:
        """Get the Platform Activity (Power Users) table."""
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_power_users(params)

    def get_top_agents_usage(self, **kwargs) -> TabularResponse:
        """Get the Top Assistants Usage table."""
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_top_agents_usage(params)

    def get_top_workflow_usage(self, **kwargs) -> TabularResponse:
        """Get the Top Workflow Usage table."""
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_top_workflow_usage(params)

    def get_published_to_marketplace(self, **kwargs) -> TabularResponse:
        """Get the Published to Marketplace table."""
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_published_to_marketplace(params)

    def get_routing_summary(self, **kwargs) -> SummariesResponse:
        """Get the Routing Summary metrics."""
        params = AnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_routing_summary(params)

    def get_routing_requested_model_distribution(self, **kwargs) -> TabularResponse:
        """Get the Routers table: requests per requested (router) model."""
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_routing_requested_model_distribution(params)

    def get_routing_activity(self, **kwargs) -> TabularResponse:
        """Get Routing Activity: requests per 3-hour bucket and routing tier."""
        params = AnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_routing_activity(params)

    def get_routing_paths(self, **kwargs) -> TabularResponse:
        """Get Routing Paths: router, routed model, tier, request count and cost."""
        params = PaginatedAnalyticsQueryParams(**kwargs) if kwargs else None
        return self.client.analytics.get_routing_paths(params)

    # ── Insights page: the values of the users the tests create ──────────────

    def get_summary_values(self, user_ids: str) -> dict:
        """The Summary Metrics of the last hour for the users, as {metric id: value}.

        Args:
            user_ids: Comma-separated ids of the users the figures are narrowed to
        """
        response = self.get_summaries(time_period=INSIGHTS_PERIOD, users=user_ids)
        return {metric.id: metric.value for metric in response.data.metrics}

    def get_project_cost_rows(self, projects: list[str], user_ids: str) -> list[dict]:
        """Rows of Total Spent by Project of the last hour for the users, as the API returned them."""
        return self.get_projects_spending(
            time_period=INSIGHTS_PERIOD,
            projects=",".join(projects),
            users=user_ids,
            per_page=INSIGHTS_PAGE_SIZE,
        ).data.rows

    def get_project_costs(self, projects: list[str], user_ids: str) -> dict[str, float]:
        """Total Spent by Project of the last hour for the users, per project name.

        A project with no row has no spend of these users, so it reads as 0.0.
        """
        costs = dict.fromkeys(projects, 0.0)
        costs.update(
            {
                row["project_name"]: row["total_cost_usd"] or 0.0
                for row in self.get_project_cost_rows(projects, user_ids)
            }
        )
        return costs

    def get_money_cards(self, user_ids: str) -> dict[str, float]:
        """The four money cards of Summary Metrics of the last hour for the users."""
        summary = self.get_summary_values(user_ids)
        return {
            card: summary.get(card)
            for card in (
                MONEY_CARD_TOTAL,
                MONEY_CARD_PLATFORM,
                MONEY_CARD_CLI,
                MONEY_CARD_EMBEDDING,
            )
        }

    def get_users_spending_rows(self, user_ids: str) -> list[dict]:
        """Rows of Total Spent by User (all sources) of the last hour for the users."""
        return self.get_users_spending(
            time_period=INSIGHTS_PERIOD, users=user_ids, per_page=INSIGHTS_PAGE_SIZE
        ).data.rows

    def get_biggest_user_costs(self, time_period: str) -> list[float]:
        """Total Spent by User (all sources) of a period: the amounts of the first page of the table.

        The table lists the biggest spenders first, so the page holds the biggest spenders of
        the period, whatever order the rows come in.
        """
        rows = self.get_users_spending(
            time_period=time_period, per_page=INSIGHTS_PAGE_SIZE
        ).data.rows
        return top_amounts(
            [
                row["total_cost_usd"]
                for row in rows
                if row["total_cost_usd"] is not None
            ],
            INSIGHTS_PAGE_SIZE,
        )

    def get_platform_spending_rows(self, user_ids: str) -> list[dict]:
        """Rows of Platform Spent by User of the last hour for the users."""
        return self.get_platform_spending_by_users(
            time_period=INSIGHTS_PERIOD, users=user_ids, per_page=INSIGHTS_PAGE_SIZE
        ).data.rows

    def get_cli_spending_rows(self, user_ids: str) -> list[dict]:
        """Rows of CLI Spent by User of the last hour for the users."""
        return self.get_cli_spending_by_users(
            time_period=INSIGHTS_PERIOD, users=user_ids, per_page=INSIGHTS_PAGE_SIZE
        ).data.rows

    # ── CLI Insights tab ──────────────────────────────────────────────────────

    def get_cli_insights_overview(
        self, user_ids: str, projects: str | None = None
    ) -> dict[str, Any]:
        """The CLI Overview cards of the last hour for the users, as {metric id: value}."""
        response = self.get_cli_summary(
            time_period=INSIGHTS_PERIOD, users=user_ids, projects=projects
        )
        return {metric.id: metric.value for metric in response.data.metrics}

    def get_cli_insights_rows(
        self,
        method: str,
        user_ids: str | None = None,
        projects: str | None = None,
        **extra,
    ) -> list[dict]:
        """Rows of a CLI Insights table of the last hour, by the name of its SDK method.

        Args:
            method: Name of the analytics service method, e.g. 'get_cli_insights_top_spenders'
            user_ids: Comma-separated ids of the users the rows are narrowed to
            projects: Comma-separated projects the rows are narrowed to
            **extra: Further query parameters, e.g. ``page``, ``per_page`` or a ``time_period``
        """
        params = PaginatedAnalyticsQueryParams(
            time_period=extra.pop("time_period", INSIGHTS_PERIOD),
            users=user_ids,
            projects=projects,
            per_page=extra.pop("per_page", INSIGHTS_PAGE_SIZE),
            **extra,
        )
        return getattr(self.client.analytics, method)(params).data.rows

    def get_cli_insights_enrichment_rows(
        self, method: str, user_ids: str, projects: str | None = None
    ) -> list[dict]:
        """Rows of a User Enrichment widget of the last hour, by the name of its SDK method."""
        params = CliEnrichedUserQueryParams(
            time_period=INSIGHTS_PERIOD,
            users=user_ids,
            projects=projects,
            per_page=INSIGHTS_PAGE_SIZE,
        )
        return getattr(self.client.analytics, method)(params).data.rows

    def get_cli_insights_project_costs(
        self, projects: list[str], user_ids: str
    ) -> dict[str, float]:
        """Top Projects by Cost of the last hour for the users, per project name.

        A project with no row has no CLI spend of these users, so it reads as 0.0.
        """
        costs = dict.fromkeys(projects, 0.0)
        rows = self.get_cli_insights_rows(
            "get_cli_insights_top_projects_by_cost", user_ids, ",".join(projects)
        )
        costs.update({row["project_name"]: row["total_cost"] or 0.0 for row in rows})
        return costs

    def get_cli_insights_user_costs(self, method: str, user_ids: str) -> float:
        """The CLI cost the table fed by ``method`` lists for the users, added up."""
        return sum_costs(
            self.get_cli_insights_rows(method, user_ids), column="total_cost"
        )

    def get_cli_insights_user_sections(
        self,
        user_name: str,
        user_id: str,
        projects: str | None = None,
        sections: tuple[str, ...] | None = None,
    ) -> dict[str, Any]:
        """The sections of the CLI user dialog of the last hour, as the API returns them.

        Args:
            sections: Which sections to read, one request each; all of them when omitted. The
                names are 'detail' (the detail payload), 'key_metrics' and 'intent' ({metric
                id: value}), and 'tools', 'models' and 'repositories' (rows)
        """
        params = CliInsightsUserDetailQueryParams(
            time_period=INSIGHTS_PERIOD,
            user_name=user_name,
            user_id=user_id,
            projects=projects,
        )
        service = self.client.analytics
        readers = {
            "detail": lambda: service.get_cli_insights_user_detail(params).data,
            "key_metrics": lambda: {
                metric.id: metric.value
                for metric in service.get_cli_insights_user_key_metrics(
                    params
                ).data.metrics
            },
            "tools": lambda: service.get_cli_insights_user_tools(params).data.rows,
            "models": lambda: service.get_cli_insights_user_models(params).data.rows,
            "repositories": lambda: service.get_cli_insights_user_repositories(
                params
            ).data.rows,
            "intent": lambda: {
                metric.id: metric.value
                for metric in service.get_cli_insights_user_workflow_intent(
                    params
                ).data.metrics
            },
        }
        return {
            name: read()
            for name, read in readers.items()
            if sections is None or name in sections
        }

    def activity_table_readers(
        self, user1_id: str, user2_id: str
    ) -> dict[str, Callable[[], list[dict]]]:
        """Readers of the raw rows of the activity tables, for diagnostics.

        Each reader uses the filters ``get_activity_figures`` uses: the tables of user 1 are
        read for user 1, Webhooks Invocation for user 2.
        """
        user1 = {
            "time_period": INSIGHTS_PERIOD,
            "users": user1_id,
            "per_page": INSIGHTS_PAGE_SIZE,
        }
        user2 = {**user1, "users": user2_id}
        return {
            "Assistants Chats": lambda: self.get_assistants_chats(**user1).data.rows,
            "Workflows": lambda: self.get_workflows(**user1).data.rows,
            "Power Users": lambda: self.get_power_users(**user1).data.rows,
            "Published to Marketplace": lambda: self.get_published_to_marketplace(
                **user1
            ).data.rows,
            "Top Assistants Usage": lambda: self.get_top_agents_usage(
                **user1
            ).data.rows,
            "Top Workflow Usage": lambda: self.get_top_workflow_usage(
                **user1
            ).data.rows,
            "Webhooks Invocations (user 2)": lambda: self.get_webhooks_invocation(
                **user2
            ).data.rows,
            "Assistants Chats (user 2)": lambda: self.get_assistants_chats(
                **user2
            ).data.rows,
            "Top Assistants Usage (user 2)": lambda: self.get_top_agents_usage(
                **user2
            ).data.rows,
        }

    def get_activity_figures(
        self,
        user1_id: str,
        user2_id: str,
        assistant_name: str,
        workflow_name: str,
        runs: int,
        triggers: int,
    ) -> dict[str, float]:
        """The activity tables of the Insights page for the two users, reduced to the figures
        of what they did: chats and invocations of the assistant, runs of the workflow,
        webhook invocations, publications, whether Platform Activity lists the creation, the
        cost of the assistant, the chat and the cost of the assistant run the webhook started
        (user 2), the Top Workflow Usage invocations capped at ``runs`` and the Webhooks
        Invocation count capped at ``triggers``.
        """

        def filters(user_id: str) -> dict:
            return {
                "time_period": INSIGHTS_PERIOD,
                "users": user_id,
                "per_page": INSIGHTS_PAGE_SIZE,
            }

        user1 = filters(user1_id)
        chats = self.get_assistants_chats(**user1).data.rows
        workflows = self.get_workflows(**user1).data.rows
        power_users = self.get_power_users(**user1).data.rows
        published = self.get_published_to_marketplace(**user1).data.rows
        top_assistants = [
            row
            for row in self.get_top_agents_usage(**user1).data.rows
            if row["assistant_name"] == assistant_name
        ]
        top_workflows = [
            row
            for row in self.get_top_workflow_usage(**user1).data.rows
            if row["workflow_name"] == workflow_name
        ]
        webhooks = self.get_webhooks_invocation(**filters(user2_id)).data.rows
        webhook_chats = self.get_assistants_chats(**filters(user2_id)).data.rows
        webhook_top_assistants = [
            row
            for row in self.get_top_agents_usage(**filters(user2_id)).data.rows
            if row["assistant_name"] == assistant_name
        ]
        return {
            "assistant_chats": float(
                sum(
                    row["total_chats"]
                    for row in chats
                    if row["assistant"] == assistant_name
                )
            ),
            "workflow_runs": float(
                sum(
                    row["total_runs"]
                    for row in workflows
                    if row["workflow_name"] == workflow_name
                )
            ),
            # The table counts webhook_invocation_total documents and a webhook without security
            # writes a verification document as well, so one trigger can count twice: only
            # whether the triggers are counted at all is a figure to compare (the count capped
            # at the triggers reaches them exactly when at least that many are counted).
            "webhook_invocations_capped_at_triggers": min(
                float(sum(row["total_invocations"] for row in webhooks)),
                float(triggers),
            ),
            "platform_activity_lists_creation": float(
                min(sum(row["created_assistants"] for row in power_users), 1)
            ),
            "published_assistants": float(sum(row["total_count"] for row in published)),
            "top_assistant_invocations": float(
                sum(row["invocations"] for row in top_assistants)
            ),
            "top_assistant_cost": sum_costs(top_assistants, "money_spent"),
            # The assistant run the webhook starts is counted under user 2, a while after the
            # trigger: its chat and its cost.
            "webhook_run_chats": float(
                sum(
                    row["total_chats"]
                    for row in webhook_chats
                    if row["assistant"] == assistant_name
                )
            ),
            "webhook_run_cost": sum_costs(webhook_top_assistants, "money_spent"),
            # Top Workflow Usage counts metric documents, which one run can write more than
            # once, so only whether the runs are counted at all is a figure to compare: the
            # count capped at the runs (``workflow_runs`` of the activity) reaches it exactly
            # when at least that many are counted.
            "top_workflow_invocations_capped_at_runs": min(
                float(sum(row["invocations"] for row in top_workflows)),
                float(runs),
            ),
        }

    def get_model_requests(self, user_ids: str, cli: bool = False) -> dict[str, int]:
        """Requests by Model (or CLI Requests by Model) of the last hour, per model name."""
        read = self.get_cli_llms if cli else self.get_llms_usage
        response = read(
            time_period=INSIGHTS_PERIOD, users=user_ids, per_page=INSIGHTS_PAGE_SIZE
        )
        return {row["model_name"]: row["total_requests"] for row in response.data.rows}

    def get_leaderboard_summary(self, **kwargs) -> dict:
        return self.client.analytics.get_leaderboard_summary(**kwargs)

    def get_leaderboard_scores(self, **kwargs) -> dict:
        return self.client.analytics.get_leaderboard_scores(**kwargs)

    def get_leaderboard_tiers(self, **kwargs) -> dict:
        return self.client.analytics.get_leaderboard_tiers(**kwargs)

    def get_leaderboard_top_performers(self, **kwargs) -> dict:
        return self.client.analytics.get_leaderboard_top_performers(**kwargs)

    def get_leaderboard_dimensions(self, **kwargs) -> dict:
        return self.client.analytics.get_leaderboard_dimensions(**kwargs)

    def get_leaderboard_entries(self, **kwargs) -> dict:
        return self.client.analytics.get_leaderboard_entries(**kwargs)

    def get_leaderboard_seasons(self, **kwargs) -> dict:
        kwargs.setdefault("view", "monthly")
        return self.client.analytics.get_leaderboard_seasons(**kwargs)

    def get_leaderboard_projects(self, **kwargs) -> dict:
        return self.client.analytics.get_leaderboard_projects(**kwargs)

    def get_leaderboard_framework(self, **kwargs) -> dict:
        return self.client.analytics.get_leaderboard_framework(**kwargs)

    def create_cli_session(
        self, timeout: int = 120, project: str = PROJECT
    ) -> CLIAnalyticsTestSession:
        """Seed one CLI Analytics session for the current user and wait until it is listed.

        Every call creates a new session with a unique id. The ingest API has no delete
        endpoint, so seeded data stays until retention; token counts are minimal
        (cost ~ $0) and the repository/branch are marked "autotest" to tell it apart.

        `project` is sent as X-CodeMie-Project and as codemie_project_name on all four
        events. The project must have CLI analytics enabled and the sending user must be
        able to access it; a discarded batch fails here at once (the server answers 200
        with a discard body) instead of timing out after `timeout` seconds.
        """
        user = self.client.users.about_me()
        session_id = f"autotest-cli-{uuid.uuid4().hex[:12]}"
        session = CLIAnalyticsTestSession(
            session_id=session_id,
            repository=f"autotest/{session_id}",
            prompt=f"Autotest CLI Analytics session {session_id}",
            project=project,
        )
        events = build_hook_events(
            session_id, project, user.name, session.repository, session.prompt
        )
        result = self.client.analytics.send_cli_hook_events(events, project=project)
        assert_not_discarded(result, f"CLI analytics batch for project {project!r}")
        self.wait_for_cli_session(session.session_id, timeout=timeout)
        return session

    def get_ai_adoption_feature_adoption(self, **kwargs) -> dict:
        return self.client.analytics.get_ai_adoption_feature_adoption(**kwargs)

    def get_ai_adoption_config(self, **kwargs) -> dict:
        return self.client.analytics.get_ai_adoption_config(**kwargs)

    # ── CLI Analytics: /v1/analytics/cli-analytics/* ─────────────────────────

    def is_cli_analytics_enabled(self) -> bool:
        """Whether the features:cliAnalytics customer-config flag is on."""
        component = next(
            (
                c
                for c in self.client.customer_config.get_config()
                if c.get("id") == CLI_ANALYTICS_FEATURE_ID
            ),
            None,
        )
        return bool(component and component.get("settings", {}).get("enabled"))

    def ingest_cli_event_hooks(
        self, events: list[dict], project: str | None = None
    ) -> None:
        """Send CLI hook events as the client's own user.

        `project` is sent as X-CodeMie-Project: the BE stores the batch only for a project
        with CLI analytics enabled that the sender may use. A newly created project or
        membership may briefly be missing from the ingest gate's cache even after the project
        is readable, so only ``project_context_required`` is retried for the bounded cache
        propagation window. Any other discard fails at once, quoting reason and dropped. The
        whole batch is one request, as in create_cli_session.
        """
        result = poll_until(
            lambda: self.client.analytics.send_cli_hook_events(events, project=project),
            lambda reply: (reply or {}).get("reason") != "project_context_required",
            timeout=CLI_PROJECT_CONTEXT_TIMEOUT,
            interval=2,
        )
        assert_not_discarded(result, f"CLI analytics batch for project {project!r}")

    def ingest_cli_evidence_hooks(
        self, events: list[dict], project: str, evidence_headers: dict
    ) -> None:
        """Send CLI hook events as the client's own user with the classification headers
        the CLI adds to a session it holds evidence for (see ingest_cli_event_hooks).

        Posted raw, because the SDK sends no headers but X-CodeMie-Project. Like the
        other ingest helpers, ``project_context_required`` is retried for the cache
        propagation window (the BE drops replayed events); any other discard fails at
        once.
        """
        body = "".join(json.dumps(event) + "\n" for event in events).encode()

        def _send():
            """The reply and its parsed discard; no discard for a non-200 reply,
            which assert_accepted then fails on its status."""
            response = IngestClient(self.client).post_signal(
                "event-hooks",
                body,
                CT_NDJSON,
                project=project,
                extra_headers=evidence_headers,
            )
            if response.status_code != 200:
                return response, None
            return response, parse_discard_response(response, "event-hooks", CT_NDJSON)

        response, discard = poll_until(
            _send,
            lambda reply: reply[1] is None
            or reply[1].reason != "project_context_required",
            timeout=CLI_PROJECT_CONTEXT_TIMEOUT,
            interval=2,
        )
        if discard is None:
            assert_accepted(response, "event-hooks", CT_NDJSON)
        else:
            assert_nothing_discarded(response, "event-hooks", discard)

    def ingest_cli_otlp_logs(self, payload: dict, project: str | None = None) -> None:
        """Send OTLP logs (JSON form) as the client's own user (see ingest_cli_event_hooks).

        Posted raw, because the SDK method returns nothing that could show a discard. Like
        the hook events, ``project_context_required`` is retried for the cache propagation
        window; any other discard fails at once, quoting reason and partial_success.
        """
        body = json.dumps(payload).encode()

        def _send():
            """The reply and its parsed discard; no discard for a non-200 reply,
            which assert_accepted then fails on its status."""
            response = IngestClient(self.client).post_signal(
                "logs", body, CT_JSON, project=project
            )
            if response.status_code != 200:
                return response, None
            return response, parse_discard_response(response, "logs", CT_JSON)

        response, discard = poll_until(
            _send,
            lambda reply: reply[1] is None
            or reply[1].reason != "project_context_required",
            timeout=CLI_PROJECT_CONTEXT_TIMEOUT,
            interval=2,
        )
        if discard is None:
            assert_accepted(response, "logs", CT_JSON)
        else:
            assert_nothing_discarded(response, "logs", discard)

    def ingest_cli_otlp_traces(self, payload: dict, project: str | None = None) -> None:
        """Send OTLP traces (JSON form) as the client's own user (see ingest_cli_otlp_logs)."""
        body = json.dumps(payload).encode()

        def _send():
            response = IngestClient(self.client).post_signal(
                "traces", body, CT_JSON, project=project
            )
            if response.status_code != 200:
                return response, None
            return response, parse_discard_response(response, "traces", CT_JSON)

        response, discard = poll_until(
            _send,
            lambda reply: reply[1] is None
            or reply[1].reason != "project_context_required",
            timeout=CLI_PROJECT_CONTEXT_TIMEOUT,
            interval=2,
        )
        if discard is None:
            assert_accepted(response, "traces", CT_JSON)
        else:
            assert_nothing_discarded(response, "traces", discard)

    def get_cli_session_detail(self, trace_id: str) -> dict | None:
        """The raw session detail body (``data`` and ``metadata``), or None while the
        session is not rolled up (404). The SDK model lacks several of its fields (the
        Timeline rows, turns, unpriced models), so the raw JSON is read."""
        response = CliAnalyticsApi(self.client).read(f"/sessions/{trace_id}")
        if response.status_code == 404:
            return None
        assert_that(
            response.status_code,
            equal_to(200),
            f"session detail of {trace_id}: {response.text[:200]}",
        )
        return response.json()

    def wait_for_cli_session_detail(
        self,
        trace_id: str,
        ready: Callable[[dict], bool],
        timeout: float = CLI_SESSION_ROLLUP_TIMEOUT,
    ) -> dict | None:
        """Poll the raw session detail until `ready(detail)` holds. Returns the last
        detail whether or not it held (None if the session never rolled up); the caller
        asserts."""
        return poll_until(
            lambda: self.get_cli_session_detail(trace_id),
            lambda detail: detail is not None and ready(detail),
            timeout=timeout,
            interval=5,
        )

    def get_cli_session_turns(self, trace_id: str) -> int | None:
        """Turns of a session from the raw session detail, or None while the session is
        not rolled up or the detail has no `turns`."""
        detail = self.get_cli_session_detail(trace_id)
        return None if detail is None else detail.get("data", {}).get("turns")

    def get_cli_session_unpriced_models(self, trace_id: str) -> list[str] | None:
        """Models of a session the platform catalog has no price for
        (``metadata.unpriced_models`` of the raw session detail), or None while the
        session is not rolled up or the detail has no such field."""
        detail = self.get_cli_session_detail(trace_id)
        if detail is None:
            return None
        return detail.get("metadata", {}).get("unpriced_models")

    def get_cli_skills_invoked(
        self, project: str, start_date: str, end_date: str
    ) -> dict[str, int]:
        """Tools & Models > Skills invoked of a project between two ISO dates (the
        endpoint refuses an end in the future), as {skill name: count}. The SDK has no
        model for the tools endpoint, so the raw JSON is read."""
        response = CliAnalyticsApi(self.client).read(
            "/tools", projects=project, start_date=start_date, end_date=end_date
        )
        assert_that(response.status_code, equal_to(200), response.text[:200])
        return {
            row["name"]: row["count"]
            for row in response.json()["data"]["skills_invoked"]
        }

    def get_cli_overview(self, project: str) -> dict:
        """The Overview of a project (``data`` of ``GET /overview``). The SDK model drops
        the funding buckets and the split of cost into API spend and subscription usage,
        so the raw JSON is read."""
        response = CliAnalyticsApi(self.client).read("/overview", projects=project)
        assert_that(
            response.status_code,
            equal_to(200),
            f"overview of project {project}: {response.text[:200]}",
        )
        return response.json()["data"]

    def wait_for_cli_session_turns(
        self,
        trace_id: str,
        reached: Callable[[int], bool],
        timeout: float = CLI_SESSION_ROLLUP_TIMEOUT,
    ) -> int | None:
        """Poll the turns of a session until `reached(turns)` holds. Returns the last
        value whether or not it held; the caller asserts."""
        return poll_until(
            lambda: self.get_cli_session_turns(trace_id),
            lambda turns: turns is not None and reached(turns),
            timeout=timeout,
            interval=5,
        )

    def get_cli_analytics_cost(self, **filters) -> CliAnalyticsCostResponse:
        """Totals. filters: start_date, end_date, time_period, users, projects."""
        return self.client.analytics.get_cli_analytics_cost(
            CliAnalyticsQueryParams(**filters)
        )

    def get_cli_analytics_users(self, **filters) -> CliAnalyticsUsersResponse:
        """Per-user rows. filters: start_date, end_date, time_period, users, projects."""
        return self.client.analytics.get_cli_analytics_users(
            CliAnalyticsQueryParams(**filters)
        )

    def get_cli_analytics_sessions(self, **filters) -> CliAnalyticsSessionsResponse:
        """One page of sessions. filters: as for cost, plus page, per_page,
        is_unattributed."""
        return self.client.analytics.get_cli_analytics_sessions(
            CliAnalyticsSessionsQueryParams(**filters)
        )

    def get_cli_analytics_repositories(
        self, **filters
    ) -> CliAnalyticsRepositoriesResponse:
        """Every repository branch. filters: as for cost."""
        return self.client.analytics.get_cli_analytics_repositories(
            CliAnalyticsQueryParams(**filters)
        )

    def find_cli_analytics_session(
        self, trace_id: str
    ) -> CliAnalyticsSessionRow | None:
        """Session detail, or None while the backend answers 404 for it: the
        session is not rolled up yet. Any other error is raised."""
        try:
            return self.client.analytics.get_cli_analytics_session(trace_id).data
        except HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return None
            raise

    def wait_for_cli_session(
        self, trace_id: str, timeout: float = CLI_SESSION_ROLLUP_TIMEOUT
    ) -> CliAnalyticsSessionRow:
        """Wait until an ingested session is rolled up with its token usage.

        Raises:
            AssertionError: If the session is not available within timeout.
        """
        return self._wait_for_cli_session(
            trace_id, lambda session: session.input_tokens > 0, "usage", timeout
        )

    def wait_for_cli_session_cost(
        self,
        trace_id: str,
        cost_usd: float,
        tolerance: float,
        timeout: float = CLI_SESSION_ROLLUP_TIMEOUT,
    ) -> float | None:
        """Poll the cost of a session until it is ``cost_usd``. Returns the last cost
        whether or not it was (None if the session never rolled up); the caller asserts."""
        session = poll_until(
            lambda: self.find_cli_analytics_session(trace_id),
            lambda row: row is not None and abs(row.cost_usd - cost_usd) <= tolerance,
            timeout=timeout,
            interval=5,
        )
        return None if session is None else session.cost_usd

    def wait_for_cli_session_end(
        self, trace_id: str, timeout: float = CLI_SESSION_ROLLUP_TIMEOUT
    ) -> CliAnalyticsSessionRow:
        """Wait until the rollup of a session includes its last real-work event (the
        turn stop at its end).

        Raises:
            AssertionError: If the session has no duration within timeout.
        """
        return self._wait_for_cli_session(
            trace_id, lambda session: session.duration_ms > 0, "its end", timeout
        )

    def _wait_for_cli_session(
        self,
        trace_id: str,
        is_rolled_up: Callable[[CliAnalyticsSessionRow], bool],
        awaited: str,
        timeout: float,
    ) -> CliAnalyticsSessionRow:
        def _ready(session: CliAnalyticsSessionRow | None) -> bool:
            return session is not None and is_rolled_up(session)

        session = poll_until(
            lambda: self.find_cli_analytics_session(trace_id),
            _ready,
            timeout=timeout,
            interval=5,
        )
        if not _ready(session):
            raise AssertionError(
                f"Seeded CLI session '{trace_id}' was not rolled up with {awaited} "
                f"within {timeout}s"
            )
        return session
