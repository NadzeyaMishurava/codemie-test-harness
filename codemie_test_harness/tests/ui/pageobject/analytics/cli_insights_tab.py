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

"""Page object for the CLI Insights tab of the Analytics page.

URL: /analytics?tab=cliInsights, with the filters in the query: ``time_period=last_hour``, one
``users`` parameter per user and one ``projects`` parameter per project.

The tab follows the Insights tab: no data-testid, a widget is found by the role and name of its
heading. The overview cards hold a label paragraph and a value paragraph (the DAU and MAU labels
sit in a wrapper next to a period note). Usage Patterns, Most Used Tools and the two Top ... by
Cost widgets are charts drawn on a canvas, so their values are read through the API and the page
is checked for the chart. Coding Agents, Requests by Model and the enrichment widgets are donuts
with a legend of ``<label>: <value>`` entries. A user name in Top Spenders and All Users is a
button that opens the dialog 'CLI User: <e-mail>'.
"""

import re
from urllib.parse import urlencode

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.utils.base_utils import poll_until

from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    INSIGHTS_PERIOD,
)
from codemie_test_harness.tests.ui.pageobject.analytics.insights_tab import (
    MONEY_TEXT,
    InsightsTab,
)
from codemie_test_harness.tests.ui.test_data.analytics_insights_test_data import Money
from codemie_test_harness.tests.ui.test_data.cli_insights_test_data import (
    CLI_INSIGHTS_QUERY_TAB,
    CLI_INSIGHTS_TAB_NAME,
    NO_DATA_TEXT,
)


# A duration of the dialog as the page writes it: minutes with a decimal, then the unit.
AVG_SESSION_TEXT = re.compile(r"^(\d+(?:\.\d+)?)m$")


# A share of the dialog as the page writes it: a number followed by the percent sign.
SIGNAL_STRENGTH_TEXT = re.compile(r"^(\d+(?:\.\d+)?)%$")


class CliInsightsTab(InsightsTab):
    """The CLI Insights tab of the Analytics Dashboard: overview cards, charts and user tables."""

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def cli_insights_tab(self) -> Locator:
        """The 'CLI Insights' tab."""
        return self.page.get_by_role("tab", name=CLI_INSIGHTS_TAB_NAME, exact=True)

    def metric_value(self, label: str) -> Locator:
        """The value paragraph of the overview card labelled ``label``.

        The value follows the label paragraph, or the wrapper of the label for the DAU and MAU
        cards, whose label sits beside a period note.
        """
        card_label = self.page.get_by_role("tabpanel").get_by_text(label, exact=True)
        return card_label.locator(
            "xpath=(following-sibling::p | ../following-sibling::p)[1]"
        )

    def widget(self, title: str) -> Locator:
        """The container of the widget headed ``title``: the nearest ancestor of its heading that
        holds a chart, a legend or the empty-state text."""
        return self.page.get_by_role("heading", name=title, exact=True).locator(
            "xpath=ancestor::*[.//canvas or .//*[normalize-space(.)="
            f"'{NO_DATA_TEXT}']][1]"
        )

    @property
    def user_dialog(self) -> Locator:
        """The user detail dialog that is open."""
        return self.page.get_by_role("dialog")

    def user_button(self, table_title: str, user_name: str) -> Locator:
        """The button with the user's name in the table titled ``table_title``."""
        return self.rows_with_cells(table_title, [user_name]).get_by_role(
            "button", name=user_name, exact=True
        )

    def dialog_metric_value(self, label: str) -> Locator:
        """The value paragraph of the Key Metrics card labelled ``label`` in the user dialog."""
        return self.user_dialog.get_by_text(label, exact=True).locator(
            "xpath=(following-sibling::p | ../following-sibling::p)[1]"
        )

    def dialog_legend_section(self, heading: str) -> Locator:
        """The section of the user dialog headed ``heading`` that holds a legend of
        ``<label>: <value>`` entries (the entries are divs with a title attribute)."""
        return self.user_dialog.get_by_role("heading", name=heading).locator(
            "xpath=ancestor::*[.//div[@title]][1]"
        )

    def dialog_table_section(self, heading: re.Pattern) -> Locator:
        """The section of the user dialog headed ``heading`` (a pattern, as the heading carries
        a count: 'Repositories (14)') that holds a table."""
        return self.user_dialog.get_by_role("heading", name=heading).locator(
            "xpath=ancestor::*[.//table][1]"
        )

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def open_for(
        self, user_ids: list[str] | None = None, projects: list[str] | None = None
    ):
        """Open the CLI Insights tab for the last hour, narrowed to the users and the projects."""
        query = urlencode(
            [
                ("tab", CLI_INSIGHTS_QUERY_TAB),
                ("time_period", INSIGHTS_PERIOD),
                *[("users", user_id) for user_id in user_ids or []],
                *[("projects", project) for project in projects or []],
            ]
        )
        self.page.goto(f"{self.PATH}?{query}")
        expect(self.page_heading).to_be_visible(timeout=self.LOAD_TIMEOUT)
        expect(self.cli_insights_tab).to_have_attribute(
            "aria-selected", "true", timeout=self.LOAD_TIMEOUT
        )
        return self

    @step
    def open_for_period(self, time_period: str):
        """Open the CLI Insights tab for a period, for all users."""
        self.page.goto(
            f"{self.PATH}?tab={CLI_INSIGHTS_QUERY_TAB}&time_period={time_period}"
        )
        expect(self.page_heading).to_be_visible(timeout=self.LOAD_TIMEOUT)
        expect(self.cli_insights_tab).to_have_attribute(
            "aria-selected", "true", timeout=self.LOAD_TIMEOUT
        )
        return self

    @step
    def open_unfiltered(self):
        """Open the CLI Insights tab with no filter in the address."""
        self.page.goto(f"{self.PATH}?tab={CLI_INSIGHTS_QUERY_TAB}")
        expect(self.page_heading).to_be_visible(timeout=self.LOAD_TIMEOUT)
        expect(self.cli_insights_tab).to_have_attribute(
            "aria-selected", "true", timeout=self.LOAD_TIMEOUT
        )
        return self

    @step
    def select_time_period(self, label: str):
        """Choose a period (e.g. 'Last Hour') in the TIME PERIOD filter."""
        region = self.page.get_by_role("region", name="TIME PERIOD")
        region.locator(".p-dropdown").click()
        self.page.get_by_role("option", name=label, exact=True).click()
        return self

    @step
    def select_user(self, email: str):
        """Add the user with this e-mail in the USERS filter, found by the search box."""
        region = self.page.get_by_role("region", name="USERS")
        region.locator(".p-multiselect").click()
        self.page.get_by_role("searchbox", name="Search users").fill(email)
        option = self.page.get_by_role(
            "option", name=re.compile(re.escape(email), re.I)
        )
        expect(option.first, f"The USERS filter should offer {email}").to_be_visible(
            timeout=self.LOAD_TIMEOUT
        )
        option.first.click()
        self.page.keyboard.press("Escape")
        return self

    @step
    def open_user_detail(self, table_title: str, user_name: str):
        """Click the user's name in the table titled ``table_title``; the dialog opens."""
        button = self.user_button(table_title, user_name)
        expect(
            button, f"'{table_title}' should list the user {user_name}"
        ).to_be_visible(timeout=self.LOAD_TIMEOUT)
        button.click()
        return self

    @step
    def close_user_detail(self):
        """Close the user detail dialog."""
        self.user_dialog.get_by_role("button", name="Close", exact=True).click()
        expect(self.user_dialog).to_have_count(0, timeout=self.LOAD_TIMEOUT)
        return self

    @step
    def show_enrichment_as(self, view: str):
        """Switch User Enrichment to 'Charts' or 'Table'."""
        self.page.get_by_role("button", name=view, exact=True).click()
        expect(
            self.page.get_by_role("button", name=view, exact=True)
        ).to_have_attribute("aria-pressed", "true", timeout=self.LOAD_TIMEOUT)
        return self

    @step
    def choose_enrichment_mode(self, widget_title: str, mode: str):
        """Switch an enrichment widget that has a Count/Cost toggle to ``mode``."""
        button = self.widget(widget_title).get_by_role("button", name=mode, exact=True)
        button.click()
        expect(button).to_have_attribute(
            "aria-pressed", "true", timeout=self.LOAD_TIMEOUT
        )
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_show_overview(self, expected: dict[str, str | Money]):
        """Verify each overview card shows its value (a count text, or a ``Money`` amount)."""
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
    def should_show_chart(self, title: str):
        """Verify the widget headed ``title`` draws a chart (its values are not readable)."""
        expect(
            self.widget(title).locator("canvas"),
            f"'{title}' should draw a chart",
        ).to_have_count(1, timeout=self.LOAD_TIMEOUT)
        return self

    @step
    def should_show_no_data(self, title: str):
        """Verify the widget headed ``title`` shows the empty-state text and draws nothing."""
        widget = self.widget(title)
        expect(
            widget.get_by_text(NO_DATA_TEXT, exact=True),
            f"'{title}' should show '{NO_DATA_TEXT}'",
        ).to_be_visible(timeout=self.LOAD_TIMEOUT)
        expect(
            widget.locator("canvas"), f"'{title}' should draw no chart"
        ).to_have_count(0, timeout=self.LOAD_TIMEOUT)
        return self

    @step
    def should_show_empty_table(self, title: str):
        """Verify the table titled ``title`` has no data row, only the empty-state text."""
        expect(
            self.table(title).get_by_role("cell", name=NO_DATA_TEXT, exact=True),
            f"'{title}' should show '{NO_DATA_TEXT}'",
        ).to_be_visible(timeout=self.LOAD_TIMEOUT)
        return self

    @step
    def should_show_user_dialog(self, email: str):
        """Verify the user detail dialog is open and shows the e-mail of the user.

        The title carries the name of the row the dialog was opened from, so the user is
        recognised by the e-mail the dialog shows under the title.
        """
        dialog = self.page.get_by_role("dialog", name=re.compile(r"^CLI User: "))
        expect(dialog, "The user dialog should be open").to_be_visible(
            timeout=self.LOAD_TIMEOUT
        )
        expect(
            dialog.get_by_text(email, exact=True),
            f"The dialog should show the e-mail {email}",
        ).to_be_visible(timeout=self.LOAD_TIMEOUT)
        return self

    @step
    def should_show_dialog_metrics(self, expected: dict[str, str | Money]):
        """Verify each Key Metrics card of the user dialog shows its value."""
        for label, value in expected.items():
            card = self.dialog_metric_value(label)
            if isinstance(value, Money):
                expect(card, f"'{label}' should show an amount").to_have_text(
                    MONEY_TEXT, timeout=self.LOAD_TIMEOUT
                )
                self.wait_for_money(f"Dialog '{label}'", card, value)
            else:
                expect(card, f"Dialog '{label}' should show {value}").to_have_text(
                    value, timeout=self.LOAD_TIMEOUT
                )
        return self

    @step
    def should_show_dialog_heading_counts(self, counts: dict[str, int]):
        """Verify the headings that carry a count, e.g. {'Projects': 2, 'Repositories': 14}."""
        for name, count in counts.items():
            expect(
                self.user_dialog.get_by_role(
                    "heading", name=f"{name} ({count})", exact=True
                ),
                f"The dialog should show '{name} ({count})'",
            ).to_be_visible(timeout=self.LOAD_TIMEOUT)
        return self

    def _read_number(self, card: Locator, pattern: re.Pattern, what: str) -> float:
        expect(card, f"{what} should show a number with its unit").to_have_text(
            pattern, timeout=self.LOAD_TIMEOUT
        )
        return float(pattern.match(card.inner_text()).group(1))

    @step
    def read_dialog_avg_session(self) -> float:
        """The number of minutes the Avg Session card of the user dialog shows."""
        return self._read_number(
            self.dialog_metric_value("Avg Session"), AVG_SESSION_TEXT, "Avg Session"
        )

    @step
    def should_show_workflow_intent(self):
        """Verify the user dialog has a Workflow Intent section with a primary intent."""
        expect(
            self.user_dialog.get_by_role("heading", name="Workflow Intent"),
            "The dialog should show Workflow Intent",
        ).to_be_visible(timeout=self.LOAD_TIMEOUT)
        expect(
            self.user_dialog.get_by_text("Primary Intent", exact=True),
            "Workflow Intent should show a Primary Intent",
        ).to_be_visible(timeout=self.LOAD_TIMEOUT)
        return self

    @step
    def should_show_widget_heading(self, title: str):
        """Verify the widget headed ``title`` is on the page."""
        expect(
            self.page.get_by_role("heading", name=title, exact=True),
            f"The page should show the widget '{title}'",
        ).to_be_visible(timeout=self.LOAD_TIMEOUT)
        return self

    @step
    def should_list_widget_entry(self, title: str, label: str, value: str):
        """Verify the legend of the widget headed ``title`` has the entry '<label>: <value>'.

        Unlike ``should_list_legend_entry`` it does not insist on one canvas, because the
        enrichment widgets draw more than one; the entries are the divs with a title attribute.
        """
        widget = self.page.get_by_role("heading", name=title, exact=True).locator(
            "xpath=ancestor::*[.//div[@title]][1]"
        )
        try:
            expect(widget.get_by_title(f"{label}: {value}", exact=True)).to_have_count(
                1, timeout=self.LOAD_TIMEOUT
            )
        except AssertionError as error:
            found = widget.locator("div[title]").evaluate_all(
                "elements => elements.map(element => element.getAttribute('title'))"
            )
            raise AssertionError(
                f"'{title}' should list '{label}: {value}'; its entries are {found}. {error}"
            ) from error
        return self

    @step
    def read_dialog_signal_strength(self) -> float:
        """The number the Signal Strength of Workflow Intent shows, before its percent sign."""
        return self._read_number(
            self.dialog_metric_value("Signal Strength"),
            SIGNAL_STRENGTH_TEXT,
            "Signal Strength",
        )

    @step
    def should_show_dialog_primary_intent(self, intent: str):
        """Verify the Primary Intent of the user dialog is ``intent``."""
        expect(
            self.user_dialog.get_by_text(intent, exact=True),
            f"Primary Intent should be '{intent}'",
        ).to_be_visible(timeout=self.LOAD_TIMEOUT)
        return self

    def dialog_repository_rows(self) -> list[tuple[str, ...]]:
        """The rows of the Repositories table of the user dialog, as the texts of their cells."""
        table = self.dialog_table_section(
            re.compile(r"^Repositories \(\d+\)$")
        ).locator("table")
        rows = table.locator("tbody tr").evaluate_all(
            "rows => rows.map(row => [...row.cells].map(cell => cell.innerText.trim()))"
        )
        return [tuple(row) for row in rows]

    @step
    def should_list_exactly_dialog_repositories(self, expected: list[list[str]]):
        """Verify the Repositories table of the user dialog has exactly these rows (in any order),
        each as the texts of Repository, Branch, Client, Sessions and Net Lines."""
        wanted = sorted(tuple(row) for row in expected)
        shown = poll_until(
            lambda: sorted(self.dialog_repository_rows()),
            lambda rows: rows == wanted,
            timeout=self.LOAD_TIMEOUT / 1000,
            interval=1,
        )
        assert shown == wanted, (
            f"The dialog should list exactly the repository rows {wanted}, it lists {shown}"
        )
        return self

    @step
    def should_have_row_count(self, title: str, count: int):
        """Verify the table titled ``title`` has exactly ``count`` data rows."""
        expect(
            self.table(title).locator("tbody tr"),
            f"'{title}' should have {count} rows",
        ).to_have_count(count, timeout=self.LOAD_TIMEOUT)
        return self

    def _wait_for_legend(self, read, entries: dict[str, str], what: str):
        wanted = sorted(f"{label}: {value}" for label, value in entries.items())
        shown = poll_until(
            read,
            lambda titles: titles == wanted,
            timeout=self.LOAD_TIMEOUT / 1000,
            interval=1,
        )
        assert shown == wanted, (
            f"{what} should list exactly the entries {wanted}, it lists {shown}"
        )

    @step
    def should_list_exactly_legend(self, title: str, entries: dict[str, str]):
        """Verify the donut widget headed ``title`` lists exactly these legend entries
        (label to value), in any order."""
        self._wait_for_legend(
            lambda: sorted(
                self.legend_entries(self.donut_widget(title)).evaluate_all(
                    "els => els.map(e => e.getAttribute('title'))"
                )
            ),
            entries,
            f"'{title}'",
        )
        return self

    @step
    def should_list_exactly_dialog_legend(self, section: str, entries: dict[str, str]):
        """Verify the section of the user dialog headed ``section`` lists exactly these legend
        entries (label to value), in any order."""
        self._wait_for_legend(
            lambda: sorted(
                self.dialog_legend_section(section)
                .locator("div[title]")
                .evaluate_all("els => els.map(e => e.getAttribute('title'))")
            ),
            entries,
            f"The dialog '{section}'",
        )
        return self
