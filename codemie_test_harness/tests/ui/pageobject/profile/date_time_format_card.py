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

"""Page object for the 'Date & Time' card of the personal settings page.

URL: /settings/profile

The card holds one PrimeReact Select (aria-label 'Date and time format') with the seven
formats, each option written '<label> – <example>'. The card carries the onboarding attribute
`date-time-format`; its wrapper intercepts a plain click on the Select input, so the dropdown
root is clicked with `force` (seen on the preview build). The chosen id is kept in
localStorage under `app-date-format`; an unavailable storage shows a warning toast and the
format still applies for the session (DateTimeFormatCard.tsx, dateFormatPreference.ts).
"""

import re

from hamcrest import assert_that, equal_to
from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.test_data.date_format_test_data import (
    ALL_FORMATS,
    STORAGE_KEY,
    STORAGE_WARNING,
    DateFormat,
)

# Makes localStorage.setItem throw for the format key only, as a browser with blocked storage does.
_BLOCK_FORMAT_WRITES_JS = """(key) => {
    const original = Storage.prototype.setItem;
    Storage.prototype.setItem = function (name, value) {
        if (name === key) throw new DOMException('blocked', 'QuotaExceededError');
        return original.call(this, name, value);
    };
}"""

_FIRST_OPEN_TIMEOUT_MS = 3000
_OPEN_TIMEOUT_MS = 10000


class DateTimeFormatCard(BasePage):
    """Profile page, 'Date & Time' card."""

    PATH = "/settings/profile"
    HEADING = "Date & Time"

    # ── Locators ────────────────────────────────────────────────────────────────

    @property
    def card(self) -> Locator:
        """The card, found by its onboarding attribute."""
        return self.page.locator('[data-onboarding="date-time-format"]')

    @property
    def heading(self) -> Locator:
        """'Date & Time' heading of the card."""
        return self.page.get_by_role("heading", name=self.HEADING, exact=True)

    @property
    def select_root(self) -> Locator:
        """PrimeReact dropdown root of the format Select."""
        return self.card.locator('[data-pc-name="dropdown"]')

    @property
    def select_input(self) -> Locator:
        """Read-only input of the Select; its value is the selected option's text."""
        return self.card.locator('input[aria-label="Date and time format"]')

    @property
    def options(self) -> Locator:
        """Options of the open Select list."""
        return self.page.get_by_role("listbox").get_by_role("option")

    def option(self, text: str) -> Locator:
        """The option whose text starts with the label of a format."""
        return self.options.filter(has_text=text)

    # ── Actions ──────────────────────────────────────────────────────────────────

    @step
    def navigate_to(self):
        """Open the Profile page and wait for the Date & Time card."""
        self.page.goto(self.PATH)
        expect(self.heading).to_be_visible(timeout=30000)
        return self

    @step
    def choose_format(self, date_format: DateFormat):
        """Open the Profile page and pick the format, as a user does before visiting other screens."""
        self.navigate_to()
        return self.select_format(date_format)

    @step
    def reload(self):
        """Reload the Profile page and wait for the Date & Time card."""
        self.page.reload()
        expect(self.heading).to_be_visible(timeout=30000)
        return self

    @step
    def open_options(self):
        """Open the format list.

        The click is forced (the card wrapper intercepts a plain one), so Playwright does not
        wait for the page to be ready: wait for the card and the Select first. A click that
        still lands before the page hydrates is lost, so the open action is retried once,
        only while the list is not open (a second click on an open list would close it).
        """
        expect(self.heading).to_be_visible(timeout=30000)
        expect(self.select_root).to_be_visible(timeout=30000)
        expect(self.select_root).to_be_enabled(timeout=30000)
        expect(self.select_input).to_be_visible(timeout=30000)
        self.select_root.click(force=True)
        try:
            expect(self.options.first).to_be_visible(timeout=_FIRST_OPEN_TIMEOUT_MS)
        except AssertionError:
            if not self.options.first.is_visible():
                self.select_root.click(force=True)
            expect(self.options.first).to_be_visible(timeout=_OPEN_TIMEOUT_MS)
        return self

    @step
    def select_format(self, date_format: DateFormat):
        """Pick a format in the list and wait until the Select shows it."""
        self.open_options()
        self.option(date_format.label).click()
        expect(self.select_input).to_have_value(
            re.compile(rf"^{re.escape(date_format.label)} ")
        )
        return self

    @step
    def block_format_storage(self):
        """Make the browser refuse to store the format from now on, until the next page load."""
        self.page.evaluate(_BLOCK_FORMAT_WRITES_JS, STORAGE_KEY)
        return self

    @step
    def store_raw_format(self, value: str):
        """Write a raw value under the format key, as an older build or another tab would."""
        self.page.evaluate(
            "([k, v]) => localStorage.setItem(k, v)", [STORAGE_KEY, value]
        )
        return self

    @step
    def clear_stored_format(self):
        """Remove the stored format, so the page opens with the default."""
        self.page.evaluate("(k) => localStorage.removeItem(k)", STORAGE_KEY)
        return self

    # ── Assertions ────────────────────────────────────────────────────────────────

    @step
    def should_list_formats(self):
        """The open list holds exactly the seven formats, each as '<label> – <example>'."""
        expect(self.options).to_have_count(len(ALL_FORMATS))
        texts = [text.strip() for text in self.options.all_inner_texts()]
        assert_that(
            texts,
            equal_to([date_format.option_text for date_format in ALL_FORMATS]),
            "The Date & Time list should hold the seven formats with their examples",
        )
        return self

    @step
    def should_show_selected(self, date_format: DateFormat):
        """The Select shows the format as selected."""
        expect(
            self.select_input,
            f"The Select should show '{date_format.label}'",
        ).to_have_value(date_format.option_text)
        return self

    @step
    def should_store_format(self, expected_id: str | None):
        """The format key in localStorage holds the id, or is absent when None."""
        stored = self.page.evaluate("(k) => localStorage.getItem(k)", STORAGE_KEY)
        assert_that(
            stored,
            equal_to(expected_id),
            f"localStorage '{STORAGE_KEY}' should hold the chosen format id",
        )
        return self

    @step
    def should_warn_storage_unavailable(self):
        """The warning toast says the format will not be remembered."""
        self.toast.should_show(STORAGE_WARNING, variants=("warn",))
        return self


__all__ = ["DateTimeFormatCard"]
