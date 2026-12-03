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

"""Page object for the Usage tab of the details page of a hosted application."""

import re

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.test_data.hosted_usage_test_data import (
    BUCKET_CAPTION,
    TRACKING_NOTE,
    UsageView,
    VIEW_LABELS,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_page_base import (
    HostedPageBase,
)

READY_TIMEOUT_MS = 60_000


class HostedUsageTab(HostedPageBase):
    """The Usage tab: view switch, period tiles, bucket chart and the since-tracking figures."""

    @property
    def tab(self) -> Locator:
        """The Usage tab of the details page."""
        return self.page.get_by_role("tab", name="Usage", exact=True)

    @property
    def panel(self) -> Locator:
        """The usage panel."""
        return self.page.get_by_test_id("hosted-usage-tab")

    @property
    def view_group(self) -> Locator:
        """The group of the two view buttons."""
        return self.panel.get_by_role("group", name="Usage view")

    def view_button(self, label: str) -> Locator:
        """One button of the view switch."""
        return self.view_group.get_by_role("button", name=label, exact=True)

    @step
    def open_tab(self):
        """Press the Usage tab and wait for its panel."""
        self.tab.click()
        expect(self.panel).to_be_visible()
        expect(self.view_group).to_be_visible(timeout=READY_TIMEOUT_MS)
        return self

    @step
    def choose_view(self, view: UsageView):
        """Switch to the view; its chart region appears."""
        self.view_button(VIEW_LABELS[0 if view.interval == "day" else 1]).click()
        expect(self.chart(view)).to_be_visible(timeout=READY_TIMEOUT_MS)
        return self

    def chart(self, view: UsageView) -> Locator:
        """The bucket chart region of the view."""
        return self.panel.get_by_role(
            "region", name=f"Opens and unique users per {view.interval}"
        )

    @step
    def should_offer_exactly_the_two_views(self):
        """The view switch holds the two views and no other."""
        expect(self.view_group.get_by_role("button")).to_have_text(list(VIEW_LABELS))
        return self

    @step
    def should_show_tiles_for(self, view: UsageView, opens: int, unique_users: int):
        """The Opens and Unique users tiles show these figures under the window of the view."""
        opens_tile = self.panel.get_by_text(f"Total opens · {view.window}", exact=True)
        users_tile = self.panel.get_by_text(
            f"Distinct users · {view.window}", exact=True
        )
        expect(opens_tile.locator("xpath=preceding-sibling::p[1]")).to_have_text(
            str(opens), timeout=READY_TIMEOUT_MS
        )
        expect(users_tile.locator("xpath=preceding-sibling::p[1]")).to_have_text(
            str(unique_users)
        )
        return self

    @step
    def should_show_since_tracking_figures(self, unique_users: int):
        """The all-time tile shows the distinct users, and Last open names a date with its UTC time."""
        caption = self.panel.get_by_text(
            "Opened since usage tracking started", exact=True
        )
        expect(caption.locator("xpath=preceding-sibling::p[1]")).to_have_text(
            str(unique_users)
        )
        expect(self.panel.get_by_text(re.compile(r"\d\d:\d\d UTC"))).to_be_visible()
        return self

    @step
    def should_explain_the_figures(self):
        """The caption under the chart and the fixed tracking note are shown."""
        expect(self.panel.get_by_text(BUCKET_CAPTION, exact=True)).to_be_visible()
        expect(
            self.panel.get_by_role("note").filter(has_text=TRACKING_NOTE)
        ).to_be_visible()
        return self

    @step
    def should_show_no_usage_tab(self, app_name: str):
        """The details page of ``app_name`` has loaded and has no Usage tab."""
        expect(
            self.page.get_by_role("heading", level=1, name=app_name, exact=True)
        ).to_be_visible()
        expect(self.tab).to_have_count(0)
        return self
