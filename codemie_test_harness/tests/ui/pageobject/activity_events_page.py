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

"""Page object for the Activity Events admin page.

Locators derived from playwright-cli inspection of the
/settings/administration/activity-events page. A row is expanded through its
'Expand row' control (shared Table component); the expanded detail is a list of
'<Label>: <value>' lines.
"""

import re

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.test_data.date_format_test_data import (
    ACTIVITY_EVENT_PICKER_VALUE,
    ACTIVITY_EVENT_TIMESTAMP,
)

# A humanized attribute label of the expanded detail: 'Project name: ', never 'project_name: '
HUMANIZED_LABEL = re.compile(r"[A-Z][A-Za-z]*( [A-Za-z]+)*: ")
RAW_KEY_LABEL = re.compile(r"[a-z]+_[a-z_]+: ")
JSON_BRACES = re.compile(r"[{}]")


class ActivityEventsPage(BasePage):
    """Activity Events administration page object.

    URL: /settings/administration/activity-events
    """

    page_url = "/settings/administration/activity-events"

    # ------------------------------------------------------------------
    # Element locators (always @property — never accessed from test code)
    # ------------------------------------------------------------------

    @property
    def heading(self):
        """'Activity events' page heading."""
        return self.page.get_by_role("heading", name="Activity events")

    @property
    def table(self):
        """Events table."""
        return self.page.locator("table")

    @property
    def table_rows(self):
        """Table body rows."""
        return self.table.locator("tbody tr")

    @property
    def domain_filter(self):
        """Domain multi-select combobox (labeled 'Domain')."""
        return self.page.get_by_label("Domain").first

    @property
    def domain_listbox(self):
        """Domain filter dropdown listbox opened after clicking the combobox."""
        return self.page.get_by_role("listbox")

    def domain_option(self, domain: str):
        """A specific option inside the Domain filter listbox.

        Args:
            domain: Option text to select, e.g. 'user_management'.
        """
        return self.page.get_by_role("option", name=domain)

    def date_picker_input(self, label: str):
        """Text input of the 'From' or 'To' date picker (the label wraps the input)."""
        return (
            self.page.locator("label")
            .filter(has=self.page.get_by_text(label, exact=True))
            .locator("input")
        )

    @property
    def first_row(self):
        """First event row of the table."""
        return self.table_rows.first

    @property
    def first_row_detail(self):
        """Expanded detail of the first event row: the row right after it."""
        return self.first_row.locator("xpath=following-sibling::tr[1]")

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    @step
    def navigate_to(self):
        """Navigate to the Activity Events admin page and wait for the table."""
        self.page.goto(self.page_url)
        self.page.wait_for_load_state("domcontentloaded", timeout=30000)
        expect(self.heading).to_be_visible(timeout=15000)
        return self

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    @step
    def apply_domain_filter(self, domain: str):
        """Open the Domain filter and select the given domain value.

        Presses Escape afterwards to close the dropdown and trigger the filter.

        Args:
            domain: Domain value to select, e.g. 'user_management'.
        """
        self.domain_filter.click()
        expect(self.domain_listbox).to_be_visible(timeout=5000)
        self.domain_option(domain).click()
        self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(500)
        return self

    @step
    def expand_first_row(self):
        """Expand the first event row through its 'Expand row' control."""
        self.first_row.get_by_role("button", name="Expand row").click()
        return self

    def get_first_row_identifier(self) -> str:
        """Return the 'When' timestamp text of the first visible table row.

        Used as a stable identifier to compare pages before/after pagination.
        """
        return self.table_rows.first.locator("td").first.inner_text()

    # ------------------------------------------------------------------
    # Assertions  (all in should_* methods; never in test functions)
    # ------------------------------------------------------------------

    @step
    def should_show_events_table_with_rows(self, min_count: int = 1):
        """Assert the events table is visible and has at least min_count rows.

        Args:
            min_count: Minimum expected row count.  Defaults to 1.
        """
        expect(self.table).to_be_visible(timeout=15000)
        expect(self.table_rows.nth(min_count - 1)).to_be_visible(timeout=15000)
        return self

    @step
    def should_show_only_domain_events(self, domain: str):
        """Assert every currently visible table row contains the given domain text.

        Args:
            domain: Expected domain value in every row, e.g. 'user_management'.
        """
        self.page.wait_for_timeout(500)
        rows = self.table_rows.all()
        for row in rows:
            expect(row.get_by_text(domain, exact=True)).to_be_visible(timeout=5000)
        return self

    @step
    def should_show_readable_first_row_detail(self):
        """Assert the expanded first row lists humanized, labelled attributes, with no raw
        JSON and no raw attribute keys."""
        expect(self.first_row_detail).to_be_visible(timeout=10000)
        expect(self.first_row_detail).to_contain_text(HUMANIZED_LABEL)
        expect(self.first_row_detail).not_to_contain_text(RAW_KEY_LABEL)
        expect(self.first_row_detail).not_to_contain_text(JSON_BRACES)
        return self

    @step
    def should_show_timestamps_in_fixed_format(self):
        """Every 'When' cell reads 'MM/DD/YYYY, HH:mm:ss', whatever date format the user chose."""
        expect(self.table_rows.first).to_be_visible(timeout=15000)
        expect(self.first_row).to_contain_text(ACTIVITY_EVENT_TIMESTAMP)
        expect(
            self.table_rows.filter(has_not_text=ACTIVITY_EVENT_TIMESTAMP),
            "Every row should show its timestamp in the fixed format",
        ).to_have_count(0)
        return self

    @step
    def should_keep_picker_format(self):
        """After a date is picked, the 'From' picker reads 'MM/DD/YYYY HH:mm' (24 h)."""
        field = self.date_picker_input("From")
        field.click()
        self.page.locator(".react-datepicker__time-list-item").first.click()
        expect(field).to_have_value(ACTIVITY_EVENT_PICKER_VALUE)
        return self

    @step
    def should_show_different_first_row(self, previous_first_id: str):
        """Assert the first visible row identifier differs from a previous page.

        Call get_first_row_identifier() before clicking next-page, then pass
        the returned string here to verify pagination actually moved.

        Args:
            previous_first_id: Row identifier captured before page navigation.
        """
        self.page.wait_for_timeout(500)
        current_first_id = self.get_first_row_identifier()
        assert current_first_id != previous_first_id, (
            f"Expected first row to change after pagination, but both pages "
            f"show the same first row: {current_first_id!r}"
        )
        return self
