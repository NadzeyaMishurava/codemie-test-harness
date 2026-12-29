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

"""Page object for the Model management administration page.

URL: /settings/administration/models ("Global model management")

The page lists every platform model with its provider, capabilities, cost and status.
A status is changed in the row select (``#model-status-<base_name>``) or, for selected
rows, with the Bulk Actions menu; both only stage a change, and nothing is stored until
"Apply changes" is clicked.

Locators follow the live walks of the page and of its list filters (recon of 2026-11-16).
"""

import re
from typing import Iterable

from hamcrest import assert_that, empty
from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.administration.retire_model_dialog import (
    RetireModelDialog,
)
from codemie_test_harness.tests.ui.test_data.model_management_test_data import (
    ADMIN_MODEL_LIST_URL,
    MODELS_MANAGEMENT_HEADING,
    MODELS_MANAGEMENT_PATH,
    RETIRE_MENU_ITEM,
    SETTINGS_UPDATED_TOAST,
)
from codemie_test_harness.tests.ui.test_data.model_management_pagination_test_data import (
    DEFAULT_PAGE_SIZE,
    EMPTY_LIST_TEXT,
    page_count,
    page_of,
    page_size_label,
    page_slice,
)
from codemie_test_harness.tests.ui.pageobject.components.toast import ALL_VARIANTS

_LOAD_TIMEOUT_MS = 30000


class ModelsManagementPage(BasePage):
    """Settings → Administration → Model management."""

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def page_heading(self) -> Locator:
        """Page heading 'Global model management'."""
        return self.page.get_by_role("heading", name=MODELS_MANAGEMENT_HEADING)

    @property
    def apply_changes_button(self) -> Locator:
        """'Apply changes' button; enabled only while a change is staged."""
        return self.page.get_by_role("button", name="Apply changes")

    @property
    def discard_changes_button(self) -> Locator:
        """'Discard changes' button; enabled only while a change is staged."""
        return self.page.get_by_role("button", name="Discard changes")

    @property
    def summary(self) -> Locator:
        """Summary line '<n> of <m> models · <p> premium · <d> disabled · <x> deprecated'."""
        return self.page.get_by_text(re.compile(r"\d+ of \d+ models"))

    @property
    def search_input(self) -> Locator:
        """'Search models' text box of the list filters."""
        return self.page.get_by_placeholder("Search models")

    @property
    def provider_filter(self) -> Locator:
        """Provider text box of the list filters, showing 'All providers' by default."""
        return self.page.get_by_role("textbox", name="Provider")

    @property
    def provider_dropdown(self) -> Locator:
        """Clickable root of the Provider dropdown; its text box is hidden and opens nothing."""
        return self.provider_filter.locator(
            'xpath=ancestor::*[@data-pc-name="dropdown"][1]'
        )

    @property
    def provider_options(self) -> Locator:
        """Open list of providers."""
        return self.page.get_by_role("listbox", name="Option List")

    @property
    def status_filter(self) -> Locator:
        """Status multi-select of the list filters, showing 'All statuses' by default."""
        return self.page.get_by_role("combobox", name="Status")

    @property
    def status_filter_control(self) -> Locator:
        """Clickable root of the Status multi-select; its label covers the combobox input."""
        return self.status_filter.locator(
            'xpath=ancestor::*[@data-pc-name="multiselect"][1]'
        )

    def _status_filter_option(self, label: str) -> Locator:
        """Option (with a checkbox) of the open Status filter."""
        return self.page.get_by_role("listbox").get_by_role(
            "option", name=label, exact=True
        )

    @property
    def bulk_actions_button(self) -> Locator:
        """'Bulk Actions' button of the selection bar (shown once a row is selected)."""
        return self.page.get_by_role("button", name="Bulk Actions")

    @property
    def model_table(self) -> Locator:
        """The model table."""
        return self.page.get_by_role("table")

    @property
    def data_rows(self) -> Locator:
        """Model rows of the table, without the header row and the 'No data available' row.

        The table shows that placeholder row while the list is still loading, too.
        """
        return self.model_table.get_by_role("row").filter(
            has=self.page.get_by_role("cell"), has_not_text=EMPTY_LIST_TEXT
        )

    def column_header(self, name: str) -> Locator:
        """Column header whose title contains `name` (the cost title continues with "(in / out)")."""
        return self.model_table.get_by_role("columnheader", name=name)

    def row_for_model(self, base_name: str) -> Locator:
        """Row of the model; every row shows its base name under the label."""
        return self.data_rows.filter(has=self.page.get_by_text(base_name, exact=True))

    def unsaved_change_marker(self, base_name: str) -> Locator:
        """'Unsaved change' icon in the model-name cell of a row with a staged change.

        It carries the label only as an attribute (aria-label and an SVG title), not as text.
        """
        return self.row_for_model(base_name).get_by_label("Unsaved change", exact=True)

    def status_select(self, base_name: str) -> Locator:
        """Status select of the model row (attribute selector: base names contain dots)."""
        return self.page.locator(f'[id="model-status-{base_name}"]')

    def _status_option(self, label: str) -> Locator:
        """Option of the open status select.

        Scoped to the open list: every row also holds a hidden native select with the
        same option names.
        """
        return self.page.get_by_role("listbox", name="Option List").get_by_role(
            "option", name=label, exact=True
        )

    def _bulk_action_item(self, label: str) -> Locator:
        """Item of the open Bulk Actions menu."""
        return self.page.get_by_role("menuitem", name=label, exact=True)

    def row_actions_trigger(self, base_name: str) -> Locator:
        """'...' trigger of the row actions menu; rendered only for a Deprecated chat model.

        A staged status edit counts: a row staged away from Deprecated renders no trigger.
        """
        return self.row_for_model(base_name).locator("button[aria-haspopup]")

    @property
    def retire_menu_item(self) -> Locator:
        """'Retire model' item of the open row actions menu."""
        return self.page.get_by_role("menuitem", name=RETIRE_MENU_ITEM, exact=True)

    def row_status_text(self, base_name: str, label: str) -> Locator:
        """Status shown as plain text (a badge) in the row, where no status select is rendered."""
        return self.row_for_model(base_name).get_by_text(label, exact=True)

    def row_checkbox(self, base_name: str) -> Locator:
        """Selection checkbox of the row."""
        return self.row_for_model(base_name).get_by_role("checkbox")

    @property
    def retire_dialog(self) -> RetireModelDialog:
        """The Retire model popup."""
        return RetireModelDialog(self.page)

    # ── Pagination ────────────────────────────────────────────────────────────

    def page_button(self, page_number: int) -> Locator:
        """Page button 'Page <n>' of the list pagination; the current one has aria-current='page'."""
        return self.page.get_by_role("button", name=f"Page {page_number}", exact=True)

    @property
    def page_buttons(self) -> Locator:
        """Every 'Page <n>' button; none is rendered when the list fits one page."""
        return self.page.get_by_role("button", name=re.compile(r"^Page \d+$"))

    @property
    def page_size_dropdown(self) -> Locator:
        """Clickable root of the page-size control; its combobox input opens nothing."""
        return self.page.locator('[id="per-page"]')

    def _page_size_option(self, label: str) -> Locator:
        """Option of the open page-size list ('10 items', '20 items', ...)."""
        return self.page.get_by_role("listbox", name="Items per page").get_by_role(
            "option", name=label, exact=True
        )

    @property
    def select_all_checkbox(self) -> Locator:
        """Select-all checkbox in the table header; selects the current page only."""
        return self.model_table.get_by_role("columnheader").get_by_role("checkbox")

    def selection_indicator(self, count: int) -> Locator:
        """'<n> selected' text of the selection bar."""
        return self.page.get_by_text(re.compile(rf"^{count} selected$"))

    @property
    def any_selection_indicator(self) -> Locator:
        """'<n> selected' text of the selection bar, whatever the count."""
        return self.page.get_by_text(re.compile(r"^\d+ selected$"))

    @property
    def empty_list_message(self) -> Locator:
        """Empty-state text of the table body."""
        return self.model_table.get_by_text(EMPTY_LIST_TEXT)

    # ── Navigation and actions ────────────────────────────────────────────────

    @step
    def navigate_to(self):
        """Open the page by URL and wait for the model rows."""
        self.page.goto(MODELS_MANAGEMENT_PATH)
        expect(self.page_heading).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        expect(self.data_rows.first).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def serve_model_list_with(self, overrides: dict[str, dict]):
        """Serve the page an admin model list with some fields of some rows rewritten.

        `overrides` maps a base name to the fields to set on its entry. Nothing changes
        on the platform: only this page sees the rewritten list. Call before navigating.
        """

        def _rewrite(route):
            if route.request.method != "GET":
                route.fallback()
                return
            response = route.fetch()
            body = response.json()
            entries = body["data"] if isinstance(body, dict) else body
            for entry in entries:
                entry.update(overrides.get(entry["base_name"], {}))
            route.fulfill(response=response, json=body)

        self.page.route(ADMIN_MODEL_LIST_URL, _rewrite)
        return self

    @step
    def open_row_actions(self, base_name: str):
        """Open the row actions menu ('...') of a model row."""
        self.row_actions_trigger(base_name).click()
        return self

    @step
    def choose_retire_model(self) -> RetireModelDialog:
        """Click 'Retire model' in the open row actions menu; returns the popup."""
        self.retire_menu_item.click()
        return self.retire_dialog.should_be_open()

    @step
    def open_status_select(self, base_name: str):
        """Open the status select of a model row."""
        self.status_select(base_name).click()
        return self

    @step
    def choose_status(self, label: str):
        """Pick a status in the open status select."""
        self._status_option(label).click()
        return self

    @step
    def select_model_row(self, base_name: str):
        """Tick the checkbox of a model row."""
        self.row_for_model(base_name).get_by_role("checkbox").click()
        return self

    @step
    def open_bulk_actions(self):
        """Open the Bulk Actions menu."""
        self.bulk_actions_button.click()
        return self

    @step
    def choose_bulk_action(self, label: str):
        """Pick an item of the open Bulk Actions menu."""
        self._bulk_action_item(label).click()
        return self

    @step
    def apply_changes(self):
        """Store the staged changes."""
        self.apply_changes_button.click()
        return self

    @step
    def discard_staged_changes(self):
        """Drop the staged changes, when there are any; nothing is stored."""
        if self.discard_changes_button.is_enabled():
            self.discard_changes_button.click()
        return self

    @step
    def search_models(self, text: str):
        """Filter the list by a search text."""
        self.search_input.fill(text)
        return self

    @step
    def select_provider(self, provider_label: str):
        """Filter the list by a provider, named as the filter spells it."""
        self.provider_dropdown.click()
        self.provider_options.get_by_role(
            "option", name=provider_label, exact=True
        ).click()
        return self

    @step
    def select_provider_of_model(self, base_name: str):
        """Filter the list by the provider a model row shows, spelled as the filter spells it."""
        row = self.row_for_model(base_name)
        expect(row).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        headers = self.model_table.get_by_role("columnheader").all_inner_texts()
        provider_column = next(
            index for index, header in enumerate(headers) if "Provider" in header
        )
        provider_label = row.get_by_role("cell").nth(provider_column).inner_text()
        return self.select_provider(provider_label.strip())

    @step
    def toggle_status_filter_option(self, label: str):
        """Check or uncheck a status in the Status filter, then close the list."""
        self.status_filter_control.click()
        self._status_filter_option(label).click()
        self.page.keyboard.press("Escape")
        return self

    @step
    def go_to_page(self, page_number: int):
        """Open a page of the list with its 'Page <n>' button and wait until it is current.

        The pagination elides middle pages behind '...' (from page 1 it shows 1-7 and the
        last page). From the last page every page button is shown, so a hidden target is
        reached through the last page.
        """
        # The buttons can render after the rows, and is_visible() does not wait.
        expect(self.page_buttons.first).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        if not self.page_button(page_number).is_visible():
            self.page_buttons.last.click()
        self.page_button(page_number).click()
        expect(self.page_button(page_number)).to_have_attribute(
            "aria-current", "page", timeout=_LOAD_TIMEOUT_MS
        )
        return self

    @step
    def go_to_page_of_model(
        self, base_names: list[str], base_name: str, per_page: int = DEFAULT_PAGE_SIZE
    ):
        """Open the page that holds the model's row.

        `base_names` is the list in the order the page lists it; the page is computed
        from the model's index. With a single page there is no page button to click.
        """
        if page_count(len(base_names), per_page) > 1:
            self.go_to_page(page_of(base_names, base_name, per_page))
        return self

    @step
    def set_page_size(self, per_page: int):
        """Choose the number of rows per page; the list returns to its first page."""
        self.page_size_dropdown.click()
        self._page_size_option(page_size_label(per_page)).click()
        expect(self.page_size_dropdown).to_contain_text(page_size_label(per_page))
        return self

    @step
    def select_all_on_page(self):
        """Tick the select-all checkbox of the table header."""
        self.select_all_checkbox.click()
        return self

    # ── Verifications ─────────────────────────────────────────────────────────

    @step
    def should_be_on_models_management_page(self):
        """Assert the URL and the page heading of Model management."""
        expect(self.page).to_have_url(
            re.compile(rf"{re.escape(MODELS_MANAGEMENT_PATH)}$"),
            timeout=_LOAD_TIMEOUT_MS,
        )
        expect(self.page_heading).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def should_show_columns(self, names: Iterable[str]):
        """Assert each column header is shown."""
        for name in names:
            expect(self.column_header(name)).to_be_visible()
        return self

    @step
    def should_list_exactly_models(
        self, base_names: list[str], per_page: int = DEFAULT_PAGE_SIZE
    ):
        """Assert the paged list holds one row per given base name and no other row.

        Walks every page of `per_page` rows: the page buttons end at the last page the
        count needs, each page holds its share of the rows, and together the pages show
        every given model. Order is not checked here (`should_page_through_models` does).
        """
        last_page = page_count(len(base_names), per_page)
        if last_page > 1:
            self.should_have_last_page(last_page)
        else:
            self.should_show_no_page_buttons()
        texts: list[str] = []
        for page_number in range(1, last_page + 1):
            if last_page > 1:
                self.go_to_page(page_number)
            on_page = len(page_slice(base_names, page_number, per_page))
            expect(self.data_rows).to_have_count(on_page, timeout=15000)
            texts.extend(self.data_rows.all_inner_texts())
        missing = [
            base_name
            for base_name in base_names
            if not any(
                re.search(rf"(^|\s){re.escape(base_name)}(\s|$)", text)
                for text in texts
            )
        ]
        assert_that(missing, empty(), "models of the list that have no row")
        return self

    @step
    def should_offer_status_options(self, labels: Iterable[str]):
        """Assert the open status select offers each status."""
        for label in labels:
            expect(self._status_option(label)).to_be_visible()
        return self

    @step
    def should_offer_bulk_actions(self, labels: Iterable[str]):
        """Assert the open Bulk Actions menu offers each action."""
        for label in labels:
            expect(self._bulk_action_item(label)).to_be_visible()
        return self

    @step
    def should_show_settings_updated_toast(self):
        """Assert the 'Model settings updated' toast is shown."""
        self.toast.should_show(SETTINGS_UPDATED_TOAST, ALL_VARIANTS)
        return self

    @step
    def should_show_row_status(self, base_name: str, label: str):
        """Assert the status select of a model row shows the status."""
        expect(self.status_select(base_name)).to_contain_text(label)
        return self

    @step
    def should_show_summary(self, expected: str):
        """Assert the summary line contains the expected counts."""
        expect(self.summary.first).to_contain_text(expected)
        return self

    @step
    def should_show_status_filter_value(self, text: str):
        """Assert the Status filter reads `text` ('All statuses' or the checked labels)."""
        expect(self.status_filter_control).to_contain_text(text)
        return self

    @step
    def should_show_models_page(
        self, base_names: list[str], page_number: int, per_page: int
    ):
        """Assert the list shows page `page_number` of `base_names`: its rows, in order, and nothing else.

        `base_names` is the whole (filtered) list in the order the page lists it. With
        more than one page, the page's button is the current one; with one page, no
        page button is rendered.
        """
        expected = page_slice(base_names, page_number, per_page)
        if page_count(len(base_names), per_page) > 1:
            expect(self.page_button(page_number)).to_have_attribute(
                "aria-current", "page", timeout=_LOAD_TIMEOUT_MS
            )
        else:
            expect(self.page_buttons).to_have_count(0, timeout=_LOAD_TIMEOUT_MS)
        expect(self.data_rows).to_have_count(len(expected), timeout=_LOAD_TIMEOUT_MS)
        for index, base_name in enumerate(expected):
            expect(
                self.data_rows.nth(index).get_by_text(base_name, exact=True).first
            ).to_be_visible()
        return self

    @step
    def should_page_through_models(self, base_names: list[str], per_page: int):
        """Open every page in turn and assert each shows the next `per_page` models.

        Together the pages show every model once, in list order. The last page has no
        'Page <last+1>' button after it.
        """
        last_page = page_count(len(base_names), per_page)
        for page_number in range(1, last_page + 1):
            self.go_to_page(page_number)
            self.should_show_models_page(base_names, page_number, per_page)
        self.should_have_last_page(last_page)
        return self

    @step
    def should_have_last_page(self, last_page: int):
        """Assert 'Page <last>' is rendered and no 'Page <last+1>' button exists."""
        expect(self.page_button(last_page)).to_be_visible()
        expect(self.page_button(last_page + 1)).to_have_count(0)
        return self

    @step
    def should_show_no_page_buttons(self):
        """Assert no 'Page <n>' button is rendered."""
        expect(self.page_buttons).to_have_count(0, timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def should_show_empty_list(self):
        """Assert the table shows its empty state and no model row."""
        expect(self.empty_list_message).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def should_show_selected_count(self, count: int):
        """Assert the selection bar reads '<count> selected'."""
        expect(self.selection_indicator(count)).to_be_visible()
        return self

    @step
    def should_show_no_selection(self):
        """Assert no '<n> selected' indicator is shown."""
        expect(self.any_selection_indicator).to_have_count(0)
        return self

    @step
    def should_have_apply_changes_enabled(self):
        """Assert 'Apply changes' is enabled, i.e. a change is still staged."""
        expect(self.apply_changes_button).to_be_enabled()
        return self

    @step
    def should_show_unsaved_change_marker(self, base_name: str):
        """Assert the row of the model shows the 'Unsaved change' marker."""
        expect(self.unsaved_change_marker(base_name)).to_be_visible()
        return self

    @step
    def should_not_show_unsaved_change_marker(self, base_name: str):
        """Assert the row of the model is shown without the 'Unsaved change' marker."""
        expect(self.row_for_model(base_name)).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        expect(self.unsaved_change_marker(base_name)).to_have_count(0)
        return self

    @step
    def should_offer_retire_action(self):
        """Assert the open row actions menu offers an enabled 'Retire model' item."""
        expect(self.retire_menu_item).to_be_visible()
        expect(self.retire_menu_item).to_be_enabled()
        return self

    @step
    def should_not_render_row_actions(self, base_name: str):
        """Assert the row is shown with no actions menu trigger and no 'Retire model' item anywhere."""
        expect(self.row_for_model(base_name)).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        expect(self.row_actions_trigger(base_name)).to_have_count(0)
        expect(self.retire_menu_item).to_have_count(0)
        return self

    @step
    def should_show_status_badge_without_select(self, base_name: str, label: str):
        """Assert the row shows the status as a badge and renders no status select."""
        expect(self.row_status_text(base_name, label)).to_be_visible(
            timeout=_LOAD_TIMEOUT_MS
        )
        expect(self.status_select(base_name)).to_have_count(0)
        return self

    @step
    def should_not_allow_selecting_row(self, base_name: str):
        """Assert the row checkbox is disabled and stays unticked."""
        expect(self.row_checkbox(base_name)).to_be_disabled()
        expect(self.row_checkbox(base_name)).not_to_be_checked()
        return self
