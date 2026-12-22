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


"""Page object for what a signed-in user without an administrator role can reach of the
Administration pages that hold Assign Budgets (Users management) and budgets data (Budgets
management), opened by their direct URLs.

Only 'not available' is checked. How the application refuses (a redirect, a toast, a
'Not found' page, a hidden menu) is recorded as an observation, never asserted.
"""

from urllib.parse import urlparse

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.administration.budgets_management_page import (
    BudgetsManagementPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.user_management_page import (
    UserManagementPage,
)
from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.navigation.navigation_menu_page import (
    NavigationMenuPage,
)

USERS_PATH = "/settings/administration/users"
BUDGETS_PATH = "/settings/administration/budgets"


class NonAdminAdministrationAccess(BasePage):
    """Direct-URL access to the Users and Budgets management pages as a plain user."""

    def __init__(self, page):
        super().__init__(page)
        self._admin_responses: list[str] = []
        page.on("response", self._record_admin_response)

    def _record_admin_response(self, response):
        """Remember the admin API answers the pages receive (method, path, status)."""
        if "/v1/admin/" in response.url:
            path = urlparse(response.url).path.split("/v1/")[-1]
            self._admin_responses.append(
                f"{response.request.method} {path} -> {response.status}"
            )

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def _profile_card(self):
        return self.page.locator('[data-onboarding="profile-card"]')

    @property
    def _menu_profile_button(self):
        return NavigationMenuPage(self.page).profile_button

    # The handles below are the ones of the admin page objects (UserManagementPage,
    # BudgetsManagementPage), so an absence here means the same elements an administrator
    # gets are missing. Assign Budgets is the 'Assign Budgets' link of the open Bulk Actions
    # menu (AssignBudgetsDialog.open_for_users).

    @property
    def _users_page(self):
        return UserManagementPage(self.page)

    @property
    def _budgets_page(self):
        return BudgetsManagementPage(self.page)

    @property
    def _users_heading(self):
        return self._users_page.page_heading

    @property
    def _bulk_actions_button(self):
        return self._users_page.bulk_actions_button

    @property
    def _assign_budgets_item(self):
        return self.page.get_by_role("link", name="Assign Budgets", exact=True)

    @property
    def _users_table(self):
        return self._users_page.user_table

    @property
    def _budgets_heading(self):
        return self._budgets_page.page_heading

    @property
    def _create_budget_button(self):
        # The admin page object's `create_budget_button` ("Create budget") matches nothing on
        # the live page for an administrator; the button is named "Create".
        return self.page.get_by_role("button", name="Create", exact=True)

    @property
    def _budgets_table(self):
        return self._budgets_page.budget_table

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def open_profile(self):
        """Open the Profile tab and wait until the signed-in user is loaded into it."""
        self.page.goto("/settings/profile")
        expect(self._profile_card).to_be_visible(timeout=20000)
        return self

    @step
    def open_by_url(self, path: str):
        """Open an Administration page by its direct URL and let it settle: the page's own
        requests are finished and the application shell shows, so an absence check below
        does not pass before the page has had its chance to render."""
        self.page.goto(path)
        self.page.wait_for_load_state("networkidle", timeout=30000)
        expect(self._menu_profile_button).to_be_visible(timeout=15000)
        return self

    def observation(self, path: str) -> str:
        """What the user is shown after opening ``path``: final URL, page text, admin
        answers received so far. Recorded for the report, never asserted."""
        text = " | ".join(self.page.locator("body").inner_text().split("\n")[:40])
        return (
            f"opened {path}; final url {urlparse(self.page.url).path}; "
            f"admin responses {self._admin_responses or 'none'}; "
            f"text: {text[:300]}"
        )

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_show_user(self, user_id: str):
        """The Profile card shows the signed-in user's id."""
        expect(self._profile_card).to_contain_text(user_id, timeout=15000)
        return self

    @step
    def should_not_offer_assign_budgets(self):
        """No Users management page: no heading, no Bulk Actions (the menu that holds
        'Assign Budgets'), no users table, no Assign Budgets item."""
        expect(self._users_heading).to_have_count(0)
        expect(self._bulk_actions_button).to_have_count(0)
        expect(self._assign_budgets_item).to_have_count(0)
        expect(self._users_table).to_have_count(0)
        return self

    @step
    def should_not_show_budgets_data(self):
        """No Budgets management page: no heading, no Create budget, no budgets table."""
        expect(self._budgets_heading).to_have_count(0)
        expect(self._create_budget_button).to_have_count(0)
        expect(self._budgets_table).to_have_count(0)
        return self

    @step
    def open_bulk_actions_menu(self):
        """Tick the first user row and open 'Bulk Actions' (the button shows once a row is
        ticked), so the 'Assign Budgets' link is in the page."""
        expect(self._users_table).to_be_visible(timeout=15000)
        self._users_page.row_checkboxes.first.click()
        self._bulk_actions_button.click()
        return self

    @step
    def wait_for_budgets_table(self):
        """Wait until the budgets table of an administrator is shown."""
        expect(self._budgets_table).to_be_visible(timeout=15000)
        return self

    def users_handle_counts(self) -> dict[str, int]:
        """How many elements each handle of should_not_offer_assign_budgets resolves to."""
        return {
            "users heading": self._users_heading.count(),
            "bulk actions button": self._bulk_actions_button.count(),
            "assign budgets link": self._assign_budgets_item.count(),
            "users table": self._users_table.count(),
        }

    def budgets_handle_counts(self) -> dict[str, int]:
        """How many elements each handle of should_not_show_budgets_data resolves to."""
        return {
            "budgets heading": self._budgets_heading.count(),
            "create button": self._create_budget_button.count(),
            "budgets table": self._budgets_table.count(),
        }
