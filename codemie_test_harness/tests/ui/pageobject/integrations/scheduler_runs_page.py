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

"""Page objects for a scheduler's Run History and Run Details pages.

Grounding (frontend): src/pages/schedulers/SchedulerRunDetailsPage.tsx:145-168 (Overview
properties rendered as "<label>:" followed by the value, DetailsProperty.tsx), :200-215 (Result
link), :222-250 (Logs); SchedulerRunHistoryPage.tsx:101 (Trigger cell, capitalised by CSS only,
so its text stays the API value).
"""

import re

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage

PAGE_LOAD_TIMEOUT_MS = 30000


# noinspection PyArgumentList
class SchedulerRunDetailsPage(BasePage):
    """Run Details of one scheduler run: /schedulers/<scheduler id>/runs/<run id>."""

    def property_row(self, label: str) -> Locator:
        """The Overview property block whose label is '<label>:'."""
        return self.page.get_by_text(f"{label}:", exact=True).locator("xpath=..")

    def section(self, title: str) -> Locator:
        """The page section under the title (Result, Logs)."""
        return self.page.locator("section").filter(
            has=self.page.get_by_text(title, exact=True)
        )

    @property
    def run_id(self) -> str:
        """The run id, the last segment of the page URL."""
        return self.page.url.split("?")[0].rstrip("/").rsplit("/", 1)[-1]

    @step
    def should_be_open_for(self, scheduler_id: str):
        """The browser is on the Run Details page of a run of this scheduler."""
        expect(self.page).to_have_url(
            re.compile(rf"/schedulers/{re.escape(scheduler_id)}/runs/[^/?#]+")
        )
        expect(self.property_row("Trigger")).to_be_visible(timeout=PAGE_LOAD_TIMEOUT_MS)
        return self

    @step
    def reload(self):
        """Load the page again; it reads the run once, when it opens."""
        self.page.reload()
        expect(self.property_row("Trigger")).to_be_visible(timeout=PAGE_LOAD_TIMEOUT_MS)
        return self

    @step
    def should_show_property(self, label: str, value: str):
        """The Overview property shows exactly this value."""
        expect(self.property_row(label)).to_have_text(
            re.compile(rf"^{re.escape(label)}:\s*{re.escape(value)}$")
        )
        return self

    @step
    def should_show_logs_in_order(self, messages: list[str]):
        """The Logs section shows the messages in this order."""
        pattern = r"[\s\S]*".join(re.escape(message) for message in messages)
        expect(self.section("Logs")).to_contain_text(re.compile(pattern))
        return self

    @step
    def should_link_result_to(self, label: str, href: str):
        """The Result section links to the run's result with this label and href."""
        expect(
            self.section("Result").get_by_role("link", name=label)
        ).to_have_attribute("href", href)
        return self


# noinspection PyArgumentList
class SchedulerRunHistoryPage(BasePage):
    """Run History of one scheduler: /schedulers/<scheduler id>/runs."""

    @step
    def navigate_to(self, scheduler_id: str):
        """Open the scheduler's Run History."""
        self.page.goto(f"/schedulers/{scheduler_id}/runs")
        expect(self.page.get_by_role("columnheader", name="Trigger")).to_be_visible(
            timeout=PAGE_LOAD_TIMEOUT_MS
        )
        return self

    @step
    def should_show_run_with_trigger(self, trigger: str):
        """A run row's Trigger cell reads the trigger (shown capitalised, any case here)."""
        expect(
            self.page.get_by_role(
                "cell", name=re.compile(rf"^{trigger}$", re.IGNORECASE)
            )
        ).to_have_count(1)
        return self
