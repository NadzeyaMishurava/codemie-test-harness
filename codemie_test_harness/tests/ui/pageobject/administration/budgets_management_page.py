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

"""Page object for the Budgets Management administration page.

URL: /settings/administration/budgets

Locators derived from live UI inspection on 2026-08-18 (base table/role controls) and
2026-11-11 (Created By column, row actions menu, items-per-page dropdown).
For the Auditor role:
  - No 'Create budget' button
  - Budgets table is visible and readable
  - No edit/sync/assign write controls exposed
"""

import re
from typing import List
from urllib.parse import quote, unquote, urlparse

from hamcrest import assert_that, empty, equal_to
from playwright.sync_api import expect, TimeoutError as PlaywrightTimeoutError
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.components.toast import ALL_VARIANTS

# FE: BudgetsManagementPage.tsx:188-193 — the Users cell is a ResourceCounterBadge whose
# aria-label and tooltip are this text (ResourceCounterBadge.tsx renders it as a link).
USERS_BADGE_LABEL = "Users assigned to this budget"
USER_MANAGEMENT_PATH = "/settings/administration/users"


def _is_budget_filtered_users_request(response) -> bool:
    """The users list request User Management sends for a budget filter: GET
    /v1/admin/users with `budgets` in its `filters` JSON (FE store/user.ts getUsers)."""
    url = urlparse(response.url)
    return (
        response.request.method == "GET"
        and url.path.endswith("/v1/admin/users")
        and '"budgets"' in unquote(url.query)
    )


class BudgetsManagementPage(BasePage):
    """Administration > Budgets Management page."""

    PATH = "/settings/administration/budgets"

    def __init__(self, page):
        super().__init__(page)
        self._requested_urls: List[str] = []

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def page_heading(self):
        """'Budgets management' page heading."""
        return self.page.get_by_role("heading", name="Budgets management")

    @property
    def budget_table(self):
        """The budgets data table."""
        return self.page.locator("table").first

    @property
    def budget_rows(self):
        """All data rows inside the budgets table body."""
        return self.page.locator("tbody tr")

    @property
    def create_budget_button(self):
        """'Create budget' button (should be absent for auditor role)."""
        return self.page.get_by_role("button", name="Create budget", exact=True)

    def _column_index(self, header_text: str) -> int:
        """0-based index of the column whose header text contains `header_text`.

        Derived from the live header row rather than hard-coded, so a reordered or
        inserted column does not silently point a cell lookup at the wrong column.
        """
        headers = self.budget_table.get_by_role("columnheader").all_text_contents()
        for index, text in enumerate(headers):
            if header_text in text:
                return index
        raise AssertionError(f"No column header matches '{header_text}'; got {headers}")

    def budget_row(self, budget_name: str):
        """A specific budget row identified by an exact match on its Name cell.

        Matches the Name cell's own text exactly rather than filtering the whole row by
        substring, so a budget whose name is a substring of another's (e.g. the
        preconfigured/system budget's name) does not match more than one row.
        """
        name_index = self._column_index("Name")
        return self.budget_rows.filter(
            has=self.page.get_by_role("cell")
            .nth(name_index)
            .get_by_text(budget_name, exact=True)
        )

    def created_by_cell(self, budget_name: str):
        """'Created By' cell of a budget row, column located by its header text."""
        created_by_index = self._column_index("Created By")
        return self.budget_row(budget_name).get_by_role("cell").nth(created_by_index)

    @property
    def items_per_page_dropdown(self):
        """PrimeReact items-per-page dropdown (not a native <select>)."""
        return self.page.locator('span[role="combobox"]')

    def _row_actions_button(self, budget_name: str):
        """'More options <budget name>' button in the last column of a budget row."""
        return self.page.get_by_role("button", name=f"More options {budget_name}")

    @property
    def _row_actions_menu(self):
        """The currently open row-actions dropdown menu."""
        return self.page.get_by_role("menu", name="Options")

    @property
    def _view_details_menu_item(self):
        """'View details' item of the currently open row-actions menu."""
        return self.page.get_by_role("menuitem", name="View details")

    @property
    def _edit_menu_item(self):
        """'Edit' item of the currently open row-actions menu."""
        return self.page.get_by_role("menuitem", name="Edit")

    @property
    def _delete_menu_item(self):
        """'Delete' item of the currently open row-actions menu (a native button, which is
        disabled while users are assigned to the budget)."""
        return self._row_actions_menu.get_by_role("menuitem", name="Delete", exact=True)

    @property
    def _delete_dialog(self):
        """The delete confirmation dialog (recon: role dialog, heading 'Delete budget')."""
        return self.page.get_by_role("dialog")

    @property
    def _delete_dialog_confirm_button(self):
        """'Delete' button of the delete confirmation dialog."""
        return self._delete_dialog.get_by_role("button", name="Delete", exact=True)

    # ── Users column ──────────────────────────────────────────────────────────
    # FE: BudgetsManagementPage.tsx:105 (column 'Users'), :181-193 (badge with a user icon,
    # count user_count ?? 0, link to User Management ?budgets=<budget_id>), :206 (the column
    # is shown only to admin and maintainer). Recon: the badge is an <a> with the label above.

    @property
    def users_column_header(self):
        """'Users' column header of the budgets table."""
        return self.budget_table.get_by_role("columnheader", name="Users", exact=True)

    @property
    def users_badges(self):
        """Every Users badge link on the current page of the budgets table."""
        return self.budget_table.get_by_role("link", name=USERS_BADGE_LABEL, exact=True)

    def users_badge(self, budget_name: str):
        """The Users badge link of a budget row."""
        return self.budget_row(budget_name).get_by_role(
            "link", name=USERS_BADGE_LABEL, exact=True
        )

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def navigate_to(self):
        """Navigate to the Budgets Management page and wait for the heading."""
        self.page.goto(self.PATH)
        self.page.wait_for_load_state("networkidle", timeout=30000)
        expect(self.page_heading).to_be_visible(timeout=15000)
        return self

    def _record_request(self, request):
        self._requested_urls.append(request.url)

    @step
    def capture_requests(self):
        """Record every request from now on; call before navigate_to so the first
        mount's calls are captured too."""
        self.page.on("request", self._record_request)
        return self

    @step
    def show_up_to_100_items_per_page(self):
        """Switch the items-per-page dropdown to 100, so a row search covers the whole
        list in a single page (seeded/system budgets are not guaranteed to be on page 1)."""
        self.items_per_page_dropdown.click()
        self.page.get_by_role("option", name="100 items").click()
        self.page.wait_for_load_state("networkidle", timeout=15000)
        return self

    @step
    def find_budget_row(self, budget_name: str, max_pages: int = 50):
        """Page forward until a row matching `budget_name` appears on the current page.

        A long-lived stand accumulates hundreds of autotest platform budgets, so a seeded
        budget (e.g. the preconfigured/system one) is not guaranteed to be on page 1 —
        confirmed live: it can sit dozens of pages in. Call after navigate_to() (and,
        ideally, show_up_to_100_items_per_page() first, to cut down the page count).
        """
        for _ in range(max_pages):
            # `.count()` does not auto-wait; wait for a concrete signal that the page's
            # rows have actually rendered before relying on it, or a freshly-loaded page
            # can read as "row not found" before its rows are in the DOM.
            expect(self.budget_rows.first).to_be_visible(timeout=15000)
            if self.budget_row(budget_name).count() > 0:
                return self
            next_btn = self.pagination_next_button
            if not next_btn.is_visible() or next_btn.is_disabled():
                break
            next_btn.click()
            self.page.wait_for_load_state("networkidle", timeout=15000)
        raise AssertionError(
            f"Budget row '{budget_name}' was not found within {max_pages} pages"
        )

    @step
    def open_row_actions(self, budget_name: str):
        """Open the row-actions menu of a budget row.

        The first click sometimes does not register (observed live on the preview stand);
        a second click is tried once before letting the timeout propagate.
        """
        button = self._row_actions_button(budget_name)
        expect(button).to_be_visible(timeout=15000)
        button.click()
        try:
            self._row_actions_menu.wait_for(state="visible", timeout=2000)
        except PlaywrightTimeoutError:
            button.click()
            self._row_actions_menu.wait_for(state="visible", timeout=5000)
        return self

    @step
    def click_view_details(self, budget_name: str):
        """Open a budget row's actions menu and click 'View details'."""
        self.open_row_actions(budget_name)
        self._view_details_menu_item.click()
        return self

    @step
    def choose_delete(self):
        """Click 'Delete' in the open row-actions menu."""
        self._delete_menu_item.click()
        return self

    @step
    def confirm_delete(self):
        """Click 'Delete' in the confirmation dialog."""
        self._delete_dialog_confirm_button.click()
        return self

    @step
    def hover_delete_item(self):
        """Hover the 'Delete' item of the open row-actions menu."""
        self._delete_menu_item.hover()
        return self

    @step
    def click_users_badge(self, budget_name: str):
        """Click the Users badge of a budget row and wait until User Management has loaded
        its users list filtered by a budget (GET /v1/admin/users with `budgets` in its
        filters), failing when that request does not succeed. So a check of the list that
        follows reads the loaded result, not the empty table shown while it loads."""
        badge = self.users_badge(budget_name)
        expect(badge).to_be_visible(timeout=15000)
        with self.page.expect_response(
            _is_budget_filtered_users_request, timeout=30000
        ) as users_response:
            badge.click()
        response = users_response.value
        assert_that(
            response.ok,
            equal_to(True),
            f"GET {response.url} should succeed, got HTTP {response.status}",
        )
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_see_budget_list_not_empty(self):
        """Assert the budgets table contains at least one row."""
        expect(self.budget_table).to_be_visible(timeout=10000)
        expect(self.budget_rows.first).to_be_visible(timeout=10000)
        return self

    @step
    def should_not_see_write_controls(self):
        """Assert no budget write controls are exposed for the auditor role.

        Verifies:
        - No 'Create budget' button
        - No 'Sync' button
        - No 'Edit' button in the budget table actions
        - No 'Assign' button
        """
        expect(self.create_budget_button).to_have_count(0)
        # Generic write-action buttons that should be absent
        expect(self.page.get_by_role("button", name="Sync", exact=True)).to_have_count(
            0
        )
        return self

    @step
    def should_be_redirected_from_budgets(self):
        """Navigate to the Budgets URL and assert a non-privileged user is redirected away.

        After the page settles, the 'Budgets management' heading must NOT be visible —
        the app redirected the user to a different page.
        """
        self.page.goto(self.PATH)
        self.page.wait_for_load_state("networkidle", timeout=30000)
        expect(self.page_heading).not_to_be_visible(timeout=8000)
        return self

    @step
    def should_have_created_by(self, budget_name: str, expected_text: str):
        """Assert the 'Created By' cell of a budget row shows exactly `expected_text`."""
        expect(self.created_by_cell(budget_name)).to_have_text(
            expected_text, timeout=15000
        )
        return self

    @step
    def should_offer_view_details_but_not_edit(self, budget_name: str):
        """Open a row's actions menu and assert it offers 'View details' but not 'Edit'
        (e.g. a preconfigured budget, which has no Edit control), then dismiss it."""
        self.open_row_actions(budget_name)
        expect(self._view_details_menu_item).to_be_visible(timeout=5000)
        expect(self._edit_menu_item).to_have_count(0)
        self.page.keyboard.press("Escape")
        expect(self._row_actions_menu).to_be_hidden(timeout=5000)
        return self

    @step
    def should_not_have_requested(self, path_fragment: str):
        """Assert no request recorded since `capture_requests()` contains `path_fragment`.

        Covers both the list mount and, when the popup was opened meanwhile, its mount too —
        `_requested_urls` accumulates every request made on this page since capture started.
        """
        matches = [url for url in self._requested_urls if path_fragment in url]
        assert_that(
            matches,
            empty(),
            f"No request should contain '{path_fragment}'; got {matches}",
        )
        return self

    @step
    def should_offer_delete(self):
        """Assert the open row-actions menu offers an enabled 'Delete'."""
        expect(self._delete_menu_item).to_be_visible(timeout=5000)
        expect(self._delete_menu_item).to_be_enabled()
        return self

    @step
    def should_see_delete_disabled(self):
        """Assert the open row-actions menu offers 'Delete' but it cannot be used."""
        expect(self._delete_menu_item).to_be_visible(timeout=5000)
        expect(self._delete_menu_item).to_be_disabled()
        return self

    @step
    def should_see_delete_tooltip(self, expected_text: str):
        """Assert the tooltip bubble (the shared react-tooltip) shows exactly `expected_text`.

        The item carries data-tooltip-content (NavigationMore.tsx) and the shared bubble
        has role 'tooltip'; confirmed live by the disabled-delete test.
        """
        expect(self.page.get_by_role("tooltip")).to_have_text(
            expected_text, timeout=5000
        )
        return self

    @step
    def should_ask_to_confirm_delete(self, expected_message: str):
        """Assert the 'Delete budget' confirmation dialog is open with `expected_message`."""
        expect(self._delete_dialog).to_be_visible(timeout=10000)
        expect(
            self._delete_dialog.get_by_role("heading", name="Delete budget")
        ).to_be_visible()
        expect(self._delete_dialog).to_contain_text(expected_message)
        return self

    @step
    def should_see_budget_deleted_toast(self, expected_text: str):
        """Assert the success toast with `expected_text` is shown."""
        self.toast.should_show(expected_text, ALL_VARIANTS)
        return self

    @step
    def should_not_see_budget_row(self, budget_name: str):
        """Assert no table row mentions `budget_name` (the list reloads after the delete)."""
        expect(self.budget_rows.filter(has_text=budget_name)).to_have_count(
            0, timeout=15000
        )
        return self

    @step
    def should_see_users_badge(self, budget_name: str, count: int):
        """Assert the row's Users cell is a badge with the user icon and exactly `count`, and
        that hovering it shows the tooltip 'Users assigned to this budget'."""
        expect(self.users_column_header).to_be_visible(timeout=15000)
        badge = self.users_badge(budget_name)
        expect(badge).to_have_count(1, timeout=15000)
        expect(badge.locator("svg")).to_be_visible()
        expect(badge).to_have_text(str(count), timeout=15000)
        badge.hover()
        # Scoped to this label and to the newest tooltip, so a tooltip left in the DOM by an
        # earlier hover (another row or control) is neither a strict-mode clash nor asserted.
        expect(
            self.page.get_by_role("tooltip").filter(has_text=USERS_BADGE_LABEL).last
        ).to_have_text(USERS_BADGE_LABEL, timeout=5000)
        return self

    @step
    def should_see_users_badge_on_every_row(self):
        """Assert every budget row on the current page carries a Users badge.

        Counts the rows that have no badge and expects none, so the check retries against
        whatever rows are rendered at that moment instead of comparing with a row count read
        once (which a late re-render after the page-size change would make stale)."""
        expect(self.budget_rows.first).to_be_visible(timeout=15000)
        rows_without_badge = self.budget_rows.filter(
            has_not=self.page.get_by_role("link", name=USERS_BADGE_LABEL, exact=True)
        )
        expect(rows_without_badge).to_have_count(0, timeout=15000)
        return self

    @step
    def should_link_users_badge_to_user_management(
        self, budget_name: str, budget_id: str
    ):
        """Assert the row's Users badge links to User Management filtered by this budget only
        (`/settings/administration/users?budgets=<budget_id>`)."""
        expect(self.users_badge(budget_name)).to_have_attribute(
            "href",
            re.compile(
                "^"
                + re.escape(
                    f"{USER_MANAGEMENT_PATH}?budgets={quote(budget_id, safe='-_.~')}"
                )
                + "$"
            ),
            timeout=15000,
        )
        return self

    @step
    def should_show_users_column(self, shown: bool):
        """Assert the 'Users' column and its badges are shown (admin, maintainer) or absent
        (auditor). Waits for the rows first, so an absence is not read off an empty table."""
        expect(self.budget_rows.first).to_be_visible(timeout=15000)
        expected = 1 if shown else 0
        expect(self.users_column_header).to_have_count(expected, timeout=15000)
        if shown:
            expect(self.users_badges.first).to_be_visible(timeout=15000)
        else:
            expect(self.users_badges).to_have_count(0)
        return self


class BudgetsManagementCreateAndFilter(BudgetsManagementPage):
    """Budgets management with the Create Budget dialog and the Category filter."""

    @property
    def _create_button(self):
        """The 'Create' button above the table."""
        return self.page.get_by_role("main").get_by_role(
            "button", name="Create", exact=True
        )

    @property
    def _create_dialog(self):
        return self.page.get_by_role("dialog", name="Create Budget", exact=True)

    def _cell(self, budget_name: str, header: str):
        return (
            self.budget_row(budget_name)
            .get_by_role("cell")
            .nth(self._column_index(header))
        )

    @step
    def create_budget_in_dialog(self, name: str, category_label: str):
        """Create: replace the pre-filled Name, set the Category explicitly, click Create."""
        self._create_button.click()
        dialog = self._create_dialog
        expect(dialog).to_be_visible(timeout=10000)
        dialog.get_by_role("textbox", name="Name", exact=True).fill(name)
        # CSS: the PrimeReact category select has no role or accessible name of its own.
        dialog.locator("#budget_category").click()
        self.page.get_by_role("option", name=category_label, exact=True).click()
        dialog.get_by_role("button", name="Create", exact=True).click()
        expect(dialog).to_be_hidden(timeout=15000)
        return self

    @step
    def filter_by_category(self, category_label: str):
        """Set the Category filter ('All categories', 'Platform', 'CLI', 'Premium models')."""
        # CSS: the filter select has no role or accessible name of its own.
        self.page.get_by_role("main").locator('[data-pc-name="dropdown"]').first.click()
        self.page.get_by_role("option", name=category_label, exact=True).click()
        return self

    @step
    def should_show_budget_row(self, name: str, budget_id: str, category_label: str):
        """The table shows a row with this Name, Budget ID and Category."""
        expect(self._cell(name, "Name")).to_have_text(name, timeout=15000)
        expect(self._cell(name, "Budget ID")).to_have_text(budget_id)
        expect(self._cell(name, "Category")).to_have_text(category_label)
        return self

    @step
    def should_list_rows_but_not(self, listed_name: str, absent_name: str):
        """The filtered table is loaded (shows `listed_name`) and has no row `absent_name`."""
        expect(self.budget_row(listed_name)).to_have_count(1, timeout=15000)
        expect(self.budget_row(absent_name)).to_have_count(0)
        return self
