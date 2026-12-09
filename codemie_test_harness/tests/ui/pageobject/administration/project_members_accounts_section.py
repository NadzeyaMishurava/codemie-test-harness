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

"""Page object for the account type aspect of the Members tab of the Project Details page.

URL: /settings/administration/projects/{project_name}/members

Project managers get an "Account type" filter, a "Service account" badge on service account
rows and a "View analytics" row action that opens the Analytics page for the member. Other
viewers get none of the filter and the badge.
"""

import re
from urllib.parse import parse_qs, quote, urlparse

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.analytics.analytics_page import (
    AnalyticsPage,
)
from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.components.options_menu import (
    OptionsMenu,
)
from codemie_test_harness.tests.ui.test_data.project_members_service_accounts_test_data import (
    SERVICE_ACCOUNT_BADGE,
    SERVICE_ACCOUNT_OPTION,
    VIEW_ANALYTICS_ITEM,
)


def _query_has(key: str, value: str) -> str:
    """Lookahead that holds when the URL query carries exactly key=value."""
    return rf"(?=(?:[^#]*&)?{re.escape(key)}={re.escape(value)}(?:&|#|$))"


def _query_has_value(key: str) -> str:
    """Lookahead that holds when the URL query has a non-empty value for the key."""
    return rf"(?=(?:[^#]*&)?{re.escape(key)}=[^&#])"


def _query_has_no_value(key: str) -> str:
    """Lookahead that holds when the URL query has no non-empty value for the key."""
    return rf"(?!(?:[^#]*&)?{re.escape(key)}=[^&#])"


class ProjectMembersAccountsSection(BasePage):
    """Members tab of the Project Details page, service account aspect."""

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def account_type_filter(self):
        """'Account type' multi-select above the members table."""
        return self.page.locator("#account-type-filter")

    @property
    def account_type_panel(self):
        """Option panel of the open 'Account type' multi-select, found by its options so another
        open multi-select panel on the page is not matched."""
        return self.page.locator(".p-multiselect-panel").filter(
            has=self.page.get_by_text(SERVICE_ACCOUNT_OPTION, exact=True)
        )

    @property
    def service_account_badges(self):
        """Every 'Service account' badge in the members table."""
        return self.page.get_by_role("status", name=SERVICE_ACCOUNT_BADGE, exact=True)

    def member_row(self, email: str):
        """Row of the members table whose text holds the member's e-mail."""
        return self.page.get_by_role("row").filter(has_text=email)

    def row_actions_button(self, email: str):
        """'More options' button of the member's row (scoped to the row: the page has others)."""
        return self.member_row(email).get_by_role(
            "button", name=re.compile(r"^More options")
        )

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def toggle_account_types(self, *options: str):
        """Open the 'Account type' filter, toggle each option once and close the panel."""
        self.account_type_filter.click()
        expect(self.account_type_panel).to_be_visible()
        for option in options:
            self.account_type_panel.get_by_text(option, exact=True).click()
        self.page.keyboard.press("Escape")
        expect(self.account_type_panel).to_be_hidden()
        return self

    @step
    def open_view_analytics(self, email: str):
        """Open the member's row actions and choose 'View analytics', once it is enabled."""
        expect(self.row_actions_button(email)).to_be_visible(timeout=15000)
        self.row_actions_button(email).click()
        menu = OptionsMenu(self.page)
        menu.should_have_item_enabled(VIEW_ANALYTICS_ITEM)
        menu.choose_item(VIEW_ANALYTICS_ITEM)
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_offer_account_type_filter(self):
        """Verify the 'Account type' filter is shown."""
        expect(self.account_type_filter).to_be_visible(timeout=15000)
        return self

    @step
    def should_not_offer_account_type_filter(self):
        """Verify there is no 'Account type' filter."""
        expect(self.account_type_filter).to_have_count(0)
        return self

    @step
    def should_show_service_account_badge(self, email: str):
        """Verify the member's row carries the 'Service account' badge."""
        expect(
            self.member_row(email).get_by_role(
                "status", name=SERVICE_ACCOUNT_BADGE, exact=True
            )
        ).to_be_visible(timeout=15000)
        return self

    @step
    def should_not_show_service_account_badge(self):
        """Verify no row of the members table carries the 'Service account' badge."""
        expect(self.service_account_badges).to_have_count(0)
        return self

    @step
    def should_be_on_analytics_for_member(self, project_name: str, user_id: str):
        """Verify the Analytics page opened on the Insights tab for this project and member and
        its dashboard rendered."""
        expect(self.page).to_have_url(
            re.compile(
                r"/analytics\?"
                + _query_has("tab", "insights")
                + _query_has("projects", quote(project_name, safe=""))
                + _query_has("users", user_id)
            ),
            timeout=30000,
        )
        AnalyticsPage(self.page).should_be_on_analytics_page()
        return self

    @step
    def should_use_start_of_current_month(self):
        """Verify the Analytics link starts at the first day of the current month in the browser's
        timezone and carries neither an end date nor a time period."""
        expect(self.page).to_have_url(
            re.compile(
                r"/analytics\?"
                + _query_has_value("start_date")
                + _query_has_no_value("end_date")
                + _query_has_no_value("time_period")
            ),
            timeout=30000,
        )
        start_date = parse_qs(urlparse(self.page.url).query)["start_date"][0]
        # The frontend builds the date in the browser's timezone, so the expectation is built there too.
        month_start = self.page.evaluate(
            "() => { const now = new Date();"
            " return new Date(now.getFullYear(), now.getMonth(), 1).toISOString(); }"
        )
        assert start_date == month_start, (
            f"start_date {start_date!r} is not the start of the current month {month_start!r}"
        )
        return self
