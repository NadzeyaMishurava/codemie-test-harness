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

"""Page object for the Insights tab of the Analytics page.

URL: /analytics, with the filters in the query: ``time_period=last_hour`` and one ``users``
parameter per user.

The page carries no data-testid, so every widget is found by the role and name of its heading
(a table is the first table after the heading of its widget, a donut chart is the nearest
ancestor of its heading that holds its canvas) and every value by the text of its cell or
legend entry. Locators follow the live page walked on 2026-11-17: a metric card holds a label
paragraph, a value paragraph and a description paragraph; a table body row holds one cell
per column and the last row of some tables is the 'Total' row. Requests by Model, CLI Requests
by Model and Top LLMs by Cost are donut charts, not tables: a canvas and a legend of entries,
each with a title attribute ``<label>: <value>``, a label div and a value div.
"""

import re
from urllib.parse import urlencode

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    INSIGHTS_MIN_VISIBLE_SPEND,
    INSIGHTS_MONEY_TOLERANCE,
    INSIGHTS_PERIOD,
)
from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.utils.analytics_utils import wait_until_stable
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.ui.test_data.analytics_insights_test_data import (
    INSIGHTS_TAB_NAME,
    Cell,
    Money,
    SUMMARY_METRICS,
)


# An amount as the page writes it: dollar sign, thousands separators, any number of decimals.
MONEY_TEXT = re.compile(r"^\$[\d,]+(\.\d+)?$")
# How often a money cell is read again while it has not reached its expected value.
MONEY_POLL_INTERVAL = 1.0
# Longest a card may keep changing before its amount is taken as read (s).
MONEY_SETTLE_TIMEOUT = 30.0
# Longest one read of a cell may take (ms); the wait as a whole is bounded by LOAD_TIMEOUT.
MONEY_READ_TIMEOUT = 5_000
# What a read of a cell gives when the cell cannot be read at that moment (it is being redrawn).
UNREADABLE = "(not readable)"


def xpath_literal(text: str) -> str:
    """``text`` as an XPath string literal, whatever quotes it holds."""
    if "'" not in text:
        return f"'{text}'"
    if '"' not in text:
        return f'"{text}"'
    parts = text.split("'")
    return "concat(" + ', "\'", '.join(f"'{part}'" for part in parts) + ")"


def read_money(text: str) -> tuple[float, int]:
    """The number in an amount text such as '$1,234.56' and the decimals the text shows."""
    digits = text.strip().removeprefix("$").replace(",", "")
    decimals = len(digits.split(".")[1]) if "." in digits else 0
    return float(digits), decimals


def money_tolerance(text: str) -> float:
    """Half a unit of the last decimal the amount text shows, plus the 0.0001 the figures agree within."""
    _, decimals = read_money(text)
    return 0.5 * 10**-decimals + INSIGHTS_MONEY_TOLERANCE


def money_reached(text: str, expected: float) -> bool:
    """Whether the amount text is an amount equal to ``expected`` to the precision the text shows.

    The tolerance follows the decimals of the text, so a text that dropped them would excuse
    any amount. A charge of at least ``INSIGHTS_MIN_VISIBLE_SPEND`` is therefore never
    reached by a text with fewer than two decimals (the page writes at least cents) or one
    that shows less than that minimum, such as ``$0`` or ``$0.00``.
    """
    if not MONEY_TEXT.match(text.strip()):
        return False
    actual, decimals = read_money(text)
    if expected >= INSIGHTS_MIN_VISIBLE_SPEND and (
        decimals < 2 or actual < INSIGHTS_MIN_VISIBLE_SPEND - INSIGHTS_MONEY_TOLERANCE
    ):
        return False
    return abs(actual - expected) <= money_tolerance(text)


class InsightsTab(BasePage):
    """The Insights tab of the Analytics Dashboard: summary cards, charts and tables."""

    PATH = "/analytics"
    # Every widget fetches its own data after the page opens.
    LOAD_TIMEOUT = 60_000

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def page_heading(self) -> Locator:
        """'Analytics Dashboard' main heading."""
        return self.page.get_by_role("heading", name="Analytics Dashboard", level=1)

    @property
    def insights_tab(self) -> Locator:
        """The 'Insights' tab (not 'CLI Insights')."""
        return self.page.get_by_role("tab", name=INSIGHTS_TAB_NAME, exact=True)

    def section(self, heading: str) -> Locator:
        """The section of the tab that holds the widget headed ``heading``."""
        return self.page.locator("section").filter(
            has=self.page.get_by_role("heading", name=heading, exact=True)
        )

    def table(self, title: str) -> Locator:
        """The table of the widget titled ``title``: the first table after its heading."""
        return self.page.get_by_role("heading", name=title, exact=True).locator(
            "xpath=following::table[1]"
        )

    def donut_widget(self, title: str) -> Locator:
        """The container of the donut chart widget headed ``title``.

        It is the nearest ancestor of the heading that also contains a canvas, which does not
        depend on styling classes. While the chart has not drawn yet that ancestor can be a
        larger one, so callers check that it holds exactly one canvas.
        """
        return self.page.get_by_role("heading", name=title, exact=True).locator(
            "xpath=ancestor::*[.//canvas][1]"
        )

    @staticmethod
    def legend_entries(widget: Locator) -> Locator:
        """The legend entries of a donut chart widget: the elements with a title attribute."""
        return widget.locator("div[title]")

    def metric_value(self, label: str) -> Locator:
        """The value paragraph of the Summary Metrics card labelled ``label``.

        The card shows the label in capitals by style, so the label is matched without regard
        to case; the value paragraph follows the header that holds the label.
        """
        card_label = self.section(SUMMARY_METRICS).get_by_text(
            re.compile(rf"^{re.escape(label)}$", re.IGNORECASE)
        )
        return card_label.locator("xpath=../following-sibling::p[1]")

    def rows_with_cells(
        self, title: str, cell_texts: list[str], cells: list[Cell] | None = None
    ) -> Locator:
        """The rows of the table titled ``title`` that hold a cell with each of the texts and,
        for each of the ``cells``, that text in the column the cell names."""
        rows = self.table(title).get_by_role("row")
        for text in cell_texts:
            rows = rows.filter(has=self.page.get_by_role("cell", name=text, exact=True))
        for cell in cells or []:
            position = self.column_index(title, cell.column) + 1
            rows = rows.filter(
                has=self.page.locator(
                    f"xpath=./*[{position}][normalize-space(.)={xpath_literal(cell.text)}]"
                )
            )
        return rows

    def column_index(self, title: str, column: str) -> int:
        """The position of the column headed ``column`` in the table titled ``title``.

        The header must be written as ``column`` (any case); when none is, the first header
        that holds it counts. Until the widget has drawn its own table the lookup can land on
        the table of a widget below it, so the headers are read again until the column is
        found, or LOAD_TIMEOUT.
        """
        wanted = column.strip().lower()

        def read_headers() -> list[str]:
            return [
                header.strip()
                for header in self.table(title)
                .get_by_role("columnheader")
                .all_inner_texts()
            ]

        def position_of(headers: list[str]) -> int | None:
            for position, header in enumerate(headers):
                if header.lower() == wanted:
                    return position
            for position, header in enumerate(headers):
                if wanted in header.lower():
                    return position
            return None

        headers = poll_until(
            read_headers,
            lambda value: position_of(value) is not None,
            timeout=self.LOAD_TIMEOUT / 1000,
            interval=0.5,
        )
        index = position_of(headers)
        assert index is not None, (
            f"'{title}' has no column '{column}', its columns are {headers}"
        )
        return index

    def money_cell(self, title: str, row: Locator, column: str) -> Locator:
        """The cell of ``row`` in the column of the table titled ``title`` headed ``column``."""
        return row.get_by_role("cell").nth(self.column_index(title, column))

    def wait_for_money(self, what: str, cell: Locator, expected: Money):
        """Verify the amount in ``cell`` reaches ``expected.value`` to the precision the text shows.

        The widgets fetch their data after the page opens and the analytics follow the ledger a
        little later, so a cell can show an earlier or partial amount first. The cell is read
        again about every second, without reloading the page, until its amount is within half a
        unit of the last decimal it shows plus 0.0001 of the expected value, or LOAD_TIMEOUT.
        On timeout the failure names the cell, the expected value, the tolerance of the last
        text and every distinct text read, in order.
        """
        reads: list[str] = []

        def read() -> str:
            try:
                text = cell.inner_text(timeout=MONEY_READ_TIMEOUT).strip()
            except PlaywrightError:
                text = UNREADABLE
            if text not in reads:
                reads.append(text)
            return text

        text = poll_until(
            read,
            lambda value: money_reached(value, expected.value),
            timeout=self.LOAD_TIMEOUT / 1000,
            interval=MONEY_POLL_INTERVAL,
        )
        if money_reached(text, expected.value):
            return
        tolerance = (
            money_tolerance(text)
            if MONEY_TEXT.match(text)
            else INSIGHTS_MONEY_TOLERANCE
        )
        raise AssertionError(
            f"{what} should show {expected.value} within {tolerance:.6f}, "
            f"it shows '{text}'. Texts read while waiting: {reads}"
        )

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def open_for_users(self, user_ids: list[str]):
        """Open the Insights tab for the last hour, narrowed to the users with these ids."""
        query = urlencode(
            [("time_period", INSIGHTS_PERIOD), *[("users", uid) for uid in user_ids]]
        )
        self.page.goto(f"{self.PATH}?{query}")
        expect(self.page_heading).to_be_visible(timeout=self.LOAD_TIMEOUT)
        expect(self.insights_tab).to_have_attribute(
            "aria-selected", "true", timeout=self.LOAD_TIMEOUT
        )
        return self

    @step
    def open_for_period(self, time_period: str):
        """Open the Insights tab for a period, for all users."""
        self.page.goto(f"{self.PATH}?time_period={time_period}")
        expect(self.page_heading).to_be_visible(timeout=self.LOAD_TIMEOUT)
        expect(self.insights_tab).to_have_attribute(
            "aria-selected", "true", timeout=self.LOAD_TIMEOUT
        )
        return self

    @step
    def read_money_cards(self, labels: list[str]) -> dict[str, float]:
        """The amounts of the cards with the given labels, once each card shows an amount that two reads agree on."""
        amounts = {}
        for label in labels:
            card = self.metric_value(label)
            expect(card, f"'{label}' should show an amount").to_have_text(
                MONEY_TEXT, timeout=self.LOAD_TIMEOUT
            )
            amounts[label] = wait_until_stable(
                lambda: read_money(card.inner_text())[0],
                lambda amount: amount is not None,
                timeout=MONEY_SETTLE_TIMEOUT,
                interval=MONEY_POLL_INTERVAL,
            )
        return amounts

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_show_summary_metrics(self, expected: dict[str, str | Money]):
        """Verify each Summary Metrics card shows its expected value.

        Args:
            expected: Card label to the text the card should show (a count, e.g. '6,718')
                or to the ``Money`` it should show, compared as a number
        """
        for label, value in expected.items():
            card = self.metric_value(label)
            if isinstance(value, Money):
                expect(card, f"'{label}' should show an amount").to_have_text(
                    MONEY_TEXT, timeout=self.LOAD_TIMEOUT
                )
                self.wait_for_money(f"'{label}'", card, value)
            else:
                expect(card, f"'{label}' should show {value}").to_have_text(
                    value, timeout=self.LOAD_TIMEOUT
                )
        return self

    @step
    def should_list_row(self, title: str, cells: list[str | Cell | Money]):
        """Verify the table titled ``title`` has a row with the cells.

        The row is found by its text cells: a plain text anywhere in the row, a ``Cell`` in
        the column it names. Each ``Money`` cell is then read from the column it names, again
        and again until it reaches its amount (see ``wait_for_money``).
        """
        texts = [cell for cell in cells if isinstance(cell, str)]
        located = [cell for cell in cells if isinstance(cell, Cell)]
        described = texts + [f"{cell.column}={cell.text}" for cell in located]
        row = self.rows_with_cells(title, texts, located).first
        expect(row, f"'{title}' should list a row with {described}").to_be_visible(
            timeout=self.LOAD_TIMEOUT
        )
        for amount in (cell for cell in cells if isinstance(cell, Money)):
            cell = self.money_cell(title, row, amount.column)
            expect(
                cell, f"'{title}' row {described} should show an amount"
            ).to_have_text(MONEY_TEXT, timeout=self.LOAD_TIMEOUT)
            self.wait_for_money(
                f"'{title}' row {described} column '{amount.column}'", cell, amount
            )
        return self

    @step
    def should_list_legend_entry(self, title: str, label: str, value: str):
        """Verify the donut chart widget headed ``title`` has a legend entry of ``label`` and ``value``.

        The entry is found by its title attribute ``<label>: <value>``, and its visible label
        and value texts are checked too, so a title that disagrees with the text fails. The
        widget must resolve to exactly one container with exactly one canvas. A failure lists
        the legend entries the page really showed.

        Args:
            title: Heading of the widget, e.g. 'Requests by Model'
            label: Label of the entry, e.g. the model name
            value: Value the entry shows, e.g. '1'
        """
        heading = self.page.get_by_role("heading", name=title, exact=True)
        widget = self.donut_widget(title)
        expect(heading, f"Exactly one widget should be headed '{title}'").to_have_count(
            1, timeout=self.LOAD_TIMEOUT
        )
        expect(
            widget.locator("canvas"),
            f"The widget '{title}' should resolve to one container with one canvas",
        ).to_have_count(1, timeout=self.LOAD_TIMEOUT)
        expect(
            widget, f"The widget '{title}' should resolve to exactly one container"
        ).to_have_count(1, timeout=self.LOAD_TIMEOUT)

        entry = widget.get_by_title(f"{label}: {value}", exact=True)
        try:
            expect(entry).to_have_count(1, timeout=self.LOAD_TIMEOUT)
            parts = entry.locator(":scope > div")
            expect(parts.nth(1)).to_have_text(label, timeout=self.LOAD_TIMEOUT)
            expect(parts.nth(2)).to_have_text(value, timeout=self.LOAD_TIMEOUT)
        except AssertionError as error:
            found = self.legend_entries(widget).evaluate_all(
                "elements => elements.map(element => element.getAttribute('title'))"
            )
            raise AssertionError(
                f"'{title}' should list a legend entry '{label}' with value {value}; "
                f"its legend entries are {found}. {error}"
            ) from error
        return self

    @step
    def should_not_list_row(self, title: str, cell_texts: list[str]):
        """Verify the table titled ``title`` has no row with a cell for each of the texts.

        Call it after ``should_list_row`` on the same table, so the table is loaded.
        """
        expect(
            self.rows_with_cells(title, cell_texts),
            f"'{title}' should not list a row with {cell_texts}",
        ).to_have_count(0, timeout=self.LOAD_TIMEOUT)
        return self

    @step
    def should_list_tables(self, tables: dict[str, list[list[str | Cell | Money]]]):
        """Verify each table lists a row for each of its expected rows of cells.

        Args:
            tables: Widget title to the rows it should list, each row as its cells: texts,
                ``Cell`` for a text in a named column, or ``Money`` for an amount
        """
        for title, rows in tables.items():
            for cells in rows:
                self.should_list_row(title, cells)
        return self
