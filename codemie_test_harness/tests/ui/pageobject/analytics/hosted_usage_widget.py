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

"""Page object for the Hosted Applications Usage widget of Analytics > Insights."""

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.test_data.hosted_usage_test_data import (
    NO_VALUE,
    PRIVATE_APPLICATION,
)
from codemie_test_harness.tests.ui.pageobject.base_page import BasePage

WIDGET_TIMEOUT_MS = 60_000
OPENS_COLUMN = 3
UNIQUE_USERS_COLUMN = 4


class HostedUsageWidget(BasePage):
    """The widget with its table of applications, opens and unique users."""

    PATH = "/analytics"

    @property
    def table(self) -> Locator:
        """The table of the widget."""
        return self.page.get_by_role("table", name="Hosted applications usage")

    def row(self, name: str) -> Locator:
        """The row whose application cell holds this name."""
        return self.table.get_by_role("row").filter(has_text=name)

    @step
    def open(self):
        """Open Analytics; Insights is its default tab."""
        self.page.goto(self.PATH, wait_until="domcontentloaded")
        expect(self.table).to_be_visible(timeout=WIDGET_TIMEOUT_MS)
        return self

    @step
    def should_list(self, name: str, opens: int, unique_users: int, linked: bool):
        """The application has a row with these figures; its name links to the details page only for a manager."""
        row = self.row(name)
        expect(row).to_be_visible(timeout=WIDGET_TIMEOUT_MS)
        cells = row.get_by_role("cell")
        expect(cells.nth(OPENS_COLUMN)).to_have_text(str(opens))
        expect(cells.nth(UNIQUE_USERS_COLUMN)).to_have_text(str(unique_users))
        expect(row.get_by_role("link", name=name, exact=True)).to_have_count(
            1 if linked else 0
        )
        return self

    @step
    def should_list_private_row(self, opens: int, unique_users: int):
        """A row reads 'Private application' with no link, no project and no owner, and these figures."""
        row = self.row(PRIVATE_APPLICATION)
        expect(row).to_be_visible(timeout=WIDGET_TIMEOUT_MS)
        expect(row.get_by_role("link")).to_have_count(0)
        cells = row.get_by_role("cell")
        expect(cells.nth(1)).to_have_text(NO_VALUE)
        expect(cells.nth(2)).to_have_text(NO_VALUE)
        expect(cells.nth(OPENS_COLUMN)).to_have_text(str(opens))
        expect(cells.nth(UNIQUE_USERS_COLUMN)).to_have_text(str(unique_users))
        return self
