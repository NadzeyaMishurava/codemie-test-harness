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

"""Page object for Settings > Categories management.

URL: /settings/administration/categories

Selectors come from the recon walk of the page and CategoriesManagementPage.tsx: the name cell
``#category-name-<id>``, the 'Usage' column header, the usage counters (a button named
``Open <n> <tooltip lowercased> in <name>`` when its list can be opened, else an image named
``<n> <tooltip lowercased> in <name>``; the tooltip is ``data-tooltip-content``), the row
menu button ``More options <name>`` with its 'Options' menu, the 'Delete Category?'
confirmation and the list-failed alert.
"""

import json
import re
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.components.options_menu import (
    OptionsMenu,
)
from codemie_test_harness.tests.ui.test_data.category_usage_test_data import (
    DELETE_DIALOG_HEADING,
    DELETE_MENU_ITEM,
    EDIT_MENU_ITEM,
    NO_USAGE_TEXT,
    USAGE_COLUMN_HEADER,
    USAGE_UNAVAILABLE_TEXT,
)

_URL = "/settings/administration/categories"
_LIST_REQUEST = re.compile(r"/v1/assistants/categories/list")
# The stand holds far fewer categories than this many pages of 100.
_MAX_PAGES = 20
_PER_PAGE = 100
_LOAD_TIMEOUT_MS = 15000


class CategoriesManagementPage(BasePage):
    """The categories admin list: name, description, Usage counters and row actions."""

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def usage_column_header(self):
        """'Usage' column header of the categories table."""
        return self.page.get_by_role("columnheader", name=USAGE_COLUMN_HEADER)

    @property
    def per_page_100_option(self):
        """'100 items' option of the per-page dropdown."""
        return self.page.get_by_role("option", name="100 items")

    @property
    def list_failed_alert(self):
        """Alert shown when the category list could not be loaded.

        Scoped to the page content: an installation can show an app-level banner, also an
        alert, above it.
        """
        return self.page.get_by_role("main").get_by_role("alert")

    @property
    def options_menu(self) -> OptionsMenu:
        """The 'Options' menu a row's More options button opens."""
        return OptionsMenu(self.page)

    @property
    def dialog(self):
        """The open dialog: the edit modal or the delete confirmation."""
        return self.page.get_by_role("dialog")

    def category_name_cell(self, category_id: str):
        """Name cell of the category, ``#category-name-<id>``."""
        return self.page.locator(f"#category-name-{category_id}")

    @property
    def category_name_cells(self):
        """Every category name cell of the shown page, ``#category-name-<id>``."""
        return self.page.locator('[id^="category-name-"]')

    def category_row(self, category_id: str):
        """Table row holding the category's name cell."""
        return self.page.get_by_role("row").filter(
            has=self.category_name_cell(category_id)
        )

    def usage_counter(self, category_name: str, tooltip: str, count: int):
        """Usage counter of a category, clickable or not, found by its accessible name."""
        label = f"{count} {tooltip.lower()} in {category_name}"
        return self.page.locator(f'[aria-label="Open {label}"], [aria-label="{label}"]')

    def usage_counter_button(self, category_name: str, tooltip: str, count: int):
        """Clickable usage counter that opens the list it counts."""
        return self.page.get_by_role(
            "button",
            name=f"Open {count} {tooltip.lower()} in {category_name}",
            exact=True,
        )

    def row_actions_button(self, category_name: str):
        """Row 'More options' button; its accessible name is 'More options <category name>'."""
        return self.page.get_by_role(
            "button", name=f"More options {category_name}", exact=True
        )

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def navigate_to(self):
        """Open the page and wait until the category table is shown."""
        self.page.goto(_URL)
        expect(self.usage_column_header).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def navigate_in_app(self):
        """Open the page through the app's router, without reloading the app.

        A history push plus ``popstate`` reaches the page as in-app navigation does, so the
        state a list kept in the app survives into the counter click.
        """
        self.page.evaluate(
            """(url) => {
                window.history.pushState({}, '', url)
                window.dispatchEvent(new PopStateEvent('popstate', { state: {} }))
            }""",
            _URL,
        )
        expect(self.usage_column_header).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def open_without_waiting_for_rows(self):
        """Open the page URL without waiting for the table, for a list that fails to load."""
        self.page.goto(_URL)
        return self

    @step
    def go_to_page_with_category(self, category_id: str):
        """Show 100 rows per page and page forward until the category's row is listed.

        The list is in name order and other tests add and remove categories, so the row's
        page is not fixed. Each wait is tied to the list request its own click triggers,
        matched by ``page`` and ``per_page=100``: the first 10-row request of the page load
        can still arrive after the per-page switch, so a bare list-response wait may pair
        the table with the wrong page. ``count()`` and ``is_enabled()`` do not auto-wait, so
        the table is first awaited until it shows that response's rows, and the decision to
        page on is taken from the response, so a disabled Next is never clicked.
        """
        with self.page.expect_response(self._list_response_for(0)) as listed:
            self.show_per_page_dropdown.click()
            self.per_page_100_option.click()
        for page_number in range(_MAX_PAGES):
            ids, more = self._wait_for_listed_page(listed.value, page_number)
            if category_id in ids or not ids:
                break
            if more is None:
                more = self._next_enabled()
            if not more:
                break
            with self.page.expect_response(
                self._list_response_for(page_number + 1)
            ) as listed:
                self.pagination_next_button.click()
        expect(self.category_name_cell(category_id)).to_be_visible(
            timeout=_LOAD_TIMEOUT_MS
        )
        return self

    @staticmethod
    def _list_response_for(page_number: int):
        """Predicate for the GET of the list page ``page_number`` at 100 rows per page.

        Not a create, edit or delete call, and not the 10-row request of the page load.
        """

        def _matches(response) -> bool:
            if response.request.method != "GET" or not _LIST_REQUEST.search(
                response.url
            ):
                return False
            query = parse_qs(urlparse(response.url).query)
            return query.get("per_page") == [str(_PER_PAGE)] and query.get("page") == [
                str(page_number)
            ]

        return _matches

    def _wait_for_listed_page(self, response, page_number: int):
        """Wait until the table renders the page `response` returned.

        The signal is the rendered name cells: the first carries the first returned
        category's id and the last the last returned one's, so a previous page or the
        10-row page fails it; no row count is compared, which the shared stand can change
        between requests. Returns the page's category ids and whether a later page exists
        (from ``pages`` or ``total`` in the response; None when it has neither).
        """
        body = response.json()
        ids = [category["id"] for category in body.get("categories", [])]
        if ids:
            expect(self.category_name_cells.first).to_have_id(
                f"category-name-{ids[0]}", timeout=_LOAD_TIMEOUT_MS
            )
            expect(self.category_name_cells.last).to_have_id(
                f"category-name-{ids[-1]}", timeout=_LOAD_TIMEOUT_MS
            )
        if body.get("pages") is not None:
            return ids, page_number + 1 < body["pages"]
        if body.get("total") is not None:
            return ids, (page_number + 1) * _PER_PAGE < body["total"]
        return ids, None

    def _next_enabled(self) -> bool:
        """Next page button is shown and enabled; read after the page has rendered."""
        next_button = self.pagination_next_button
        return next_button.is_visible() and next_button.is_enabled()

    @step
    def serve_failed_list(self):
        """Answer the category list request with a server error. Call before navigating.

        Nothing changes on the platform: only this page sees the failed request.
        """

        def _fail(route):
            if route.request.method != "GET":
                route.fallback()
                return
            route.fulfill(
                status=500,
                content_type="application/json",
                body=json.dumps({"error": {"message": "Internal Server Error"}}),
            )

        self.page.route(_LIST_REQUEST, _fail)
        return self

    @step
    def serve_list_without_count(self, count_key: str):
        """Serve the real category list with one count key removed from every category.

        Nothing changes on the platform: only this page sees the rewritten list. Call before
        navigating.
        """

        def _rewrite(route):
            if route.request.method != "GET":
                route.fallback()
                return
            response = route.fetch()
            body = response.json()
            for category in body.get("categories", []):
                category.pop(count_key, None)
            route.fulfill(response=response, json=body)

        self.page.route(_LIST_REQUEST, _rewrite)
        return self

    @step
    def seed_saved_category_filters(
        self, user_id: str, filter_keys: list[str], category_id: str
    ):
        """Save a category filter for the given lists, as picking it in their filter would.

        The app keeps a saved list filter in localStorage as ``<userId>_filters_<key>`` with
        the value ``{"categories": [ids]}``.
        """
        self.page.evaluate(
            """([prefix, keys, value]) => {
                for (const key of keys) localStorage.setItem(`${prefix}_filters_${key}`, value)
            }""",
            [user_id, filter_keys, json.dumps({"categories": [category_id]})],
        )
        return self

    @step
    def open_row_actions_menu(self, category_name: str):
        """Open the row menu of the category.

        The row menu closes itself on any ancestor scroll, so the row is scrolled into view
        and two animation frames are flushed before the click.
        """
        actions_button = self.row_actions_button(category_name)
        actions_button.scroll_into_view_if_needed()
        self.page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )
        actions_button.click()
        self.options_menu.should_be_open()
        return self

    @step
    def close_row_actions_menu(self):
        """Close the open row menu."""
        self.options_menu.close()
        return self

    @step
    def open_edit_dialog(self, category_name: str):
        """Open the row menu and choose Edit."""
        self.open_row_actions_menu(category_name)
        self.options_menu.choose_item(EDIT_MENU_ITEM)
        expect(self.dialog).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def cancel_dialog(self):
        """Close the open dialog with Cancel."""
        self.dialog.get_by_role("button", name="Cancel").click()
        expect(self.dialog).to_be_hidden()
        return self

    @step
    def open_delete_dialog(self, category_name: str):
        """Open the row menu and choose Delete."""
        self.open_row_actions_menu(category_name)
        self.options_menu.choose_item(DELETE_MENU_ITEM)
        expect(self.dialog).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def confirm_delete(self):
        """Confirm the deletion with the dialog's Delete button."""
        self.dialog.get_by_role("button", name=DELETE_MENU_ITEM, exact=True).click()
        expect(self.dialog).to_be_hidden(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def click_usage_counter(self, category_name: str, tooltip: str, count: int):
        """Click a usage counter to open the list it counts."""
        self.usage_counter_button(category_name, tooltip, count).click()
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_show_usage_column(self):
        """The table has the 'Usage' column."""
        expect(self.usage_column_header).to_be_visible()
        return self

    @step
    def should_show_usage_counter(self, category_name: str, tooltip: str, count: int):
        """The category's counter labelled by ``tooltip`` shows ``count``."""
        counter = self.usage_counter(category_name, tooltip, count)
        expect(counter).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        expect(counter).to_have_attribute("data-tooltip-content", tooltip)
        expect(counter).to_have_text(str(count))
        return self

    @step
    def should_show_usage_counters(self, category_name: str, counters: list):
        """The category shows each counter (``tooltip`` and ``count``) in its Usage cell."""
        for counter in counters:
            self.should_show_usage_counter(
                category_name, counter.tooltip, counter.count
            )
        return self

    @step
    def should_show_no_usage(self, category_id: str):
        """The category's Usage cell shows '-' (nothing uses it)."""
        expect(
            self.category_row(category_id).get_by_text(NO_USAGE_TEXT, exact=True)
        ).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def should_show_usage_unavailable(self, category_id: str):
        """The category's Usage cell says the usage is unavailable."""
        expect(
            self.category_row(category_id).get_by_text(
                USAGE_UNAVAILABLE_TEXT, exact=True
            )
        ).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def should_have_delete_enabled(self):
        """The open row menu offers Delete."""
        self.options_menu.should_have_item_enabled(DELETE_MENU_ITEM)
        return self

    @step
    def should_have_delete_disabled_with_tooltip(self, tooltip: str):
        """The open row menu has Delete disabled, explaining why in its tooltip."""
        self.options_menu.should_have_item_disabled_with_tooltip(
            DELETE_MENU_ITEM, tooltip
        )
        return self

    @step
    def should_show_dialog_text(self, text: str):
        """The open dialog shows ``text``."""
        expect(self.dialog.get_by_text(text, exact=True)).to_be_visible()
        return self

    @step
    def should_show_delete_dialog(self, message: str):
        """The 'Delete Category?' confirmation asks about this category."""
        expect(
            self.dialog.get_by_text(DELETE_DIALOG_HEADING, exact=True)
        ).to_be_visible()
        expect(self.dialog.get_by_text(message, exact=True)).to_be_visible()
        return self

    @step
    def should_not_list_category(self, category_id: str):
        """The category's row is gone."""
        expect(self.category_name_cell(category_id)).to_have_count(
            0, timeout=_LOAD_TIMEOUT_MS
        )
        return self

    @step
    def should_show_list_failed_alert(self, text: str):
        """The page says the usage is unavailable because the list did not load."""
        expect(self.list_failed_alert).to_contain_text(text, timeout=_LOAD_TIMEOUT_MS)
        return self
