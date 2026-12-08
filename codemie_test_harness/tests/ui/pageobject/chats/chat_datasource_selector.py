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

"""
Datasource selector of the chat, in its two places.

- Configuration: the "Datasource Context" multiselect in the General block of the chat
  Configuration panel (applies each change at once).
- Toolbar: the "Datasources" button after the Skills button; it opens the
  "Select Datasource Context" modal, which applies its draft on Confirm.

Selectors come from the frontend: ChatConfigContextSelector.tsx, ChatPromptDatasourcesButton.tsx,
ChatDatasourcesSelector.tsx and DatasourceSelectorList.tsx.
"""

import json
import re
import time
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.test_data.chat_datasource_selector_test_data import (
    TOOLBAR,
)

AVAILABILITY_CHECK_TIMEOUT_MS = 30000
# The controls render only after the availability check answered, so waits for them are long
CONTROL_RENDER_TIMEOUT_MS = 30000
# The Configuration control shows before its datasource list (GET /v1/index?per_page=10000)
# is loaded, and a click on it does nothing until then, so the click is retried until the
# panel opens
DROPDOWN_OPEN_TIMEOUT_MS = 30000
DROPDOWN_OPEN_ATTEMPT_MS = 1500


def is_availability_check(url: str) -> bool:
    """True for the request the controls wait for: the datasource index asked for one row,
    filtered to completed datasources (the order of the query parameters does not matter)."""
    parsed = urlparse(url)
    if not parsed.path.endswith("/v1/index"):
        return False
    query = parse_qs(parsed.query)
    if query.get("per_page") != ["1"]:
        return False
    try:
        filters = json.loads(query.get("filters", ["{}"])[0])
    except ValueError:
        return False
    return isinstance(filters, dict) and filters.get("status") == "completed"


class ChatDatasourceSelector:
    """Both datasource controls of a chat, addressed by place (`configuration` or `toolbar`)."""

    def __init__(self, page):
        self.page = page

    # ==================== CONFIGURATION PLACE ====================

    @property
    def configuration_selector(self) -> Locator:
        """Wrapper of the Datasource Context selector in the Configuration panel."""
        return self.page.get_by_test_id("chat-config-context-selector")

    @property
    def configuration_dropdown(self) -> Locator:
        """The multiselect of the Configuration selector."""
        return self.configuration_selector.locator("#context-selector")

    @property
    def configuration_panel_list(self) -> Locator:
        """Open option list of the multiselect."""
        return self.page.locator(".p-multiselect-panel")

    @property
    def configuration_clear_link(self) -> Locator:
        """'Clear' link, shown only while something is selected."""
        return self.configuration_selector.get_by_role(
            "button", name="Clear", exact=True
        )

    @property
    def default_badge(self) -> Locator:
        """'Default' / 'Default: <names>' badge, shown in Configuration while nothing is selected."""
        return self.page.get_by_test_id("context-default-badge")

    # ==================== TOOLBAR PLACE ====================

    @property
    def toolbar_button(self) -> Locator:
        """The 'Datasources' button of the chat input toolbar."""
        return self.page.locator('[data-onboarding="chat-datasources-button"]')

    @property
    def toolbar_button_after_skills(self) -> Locator:
        """The Datasources button, matched only when it directly follows the Skills button."""
        return self.page.locator(
            '[data-onboarding="chat-skills-button"] + [data-onboarding="chat-datasources-button"]'
        )

    @property
    def toolbar_count_badge(self) -> Locator:
        """Count of selected datasources on the toolbar button; absent while nothing is selected."""
        return self.toolbar_button.get_by_test_id("datasources-count")

    @property
    def modal(self) -> Locator:
        """'Select Datasource Context' modal."""
        return self.page.get_by_role("dialog", name="Select Datasource Context")

    @property
    def modal_search(self) -> Locator:
        """Search field of the modal."""
        return self.modal.get_by_placeholder("Search datasources...")

    @property
    def modal_default_hint(self) -> Locator:
        """Default hint inside the open modal, shown while the draft is empty."""
        return self.modal.get_by_test_id("datasources-default-hint")

    @property
    def modal_confirm_button(self) -> Locator:
        """'Confirm (N)' button of the modal."""
        return self.modal.get_by_role("button", name=re.compile(r"^Confirm \(\d+\)$"))

    @property
    def modal_clear_all_button(self) -> Locator:
        """'Clear All' button of the modal."""
        return self.modal.get_by_role("button", name="Clear All")

    @property
    def tooltip(self) -> Locator:
        """The shared react-tooltip bubble."""
        return self.page.get_by_role("tooltip")

    @property
    def _modal_rows(self) -> Locator:
        """Datasource rows of the modal list: the labels that hold a checkbox."""
        return self.modal.locator("label").filter(has=self.page.get_by_role("checkbox"))

    def _modal_row(self, name: str) -> Locator:
        return self._modal_rows.filter(has_text=name)

    def _entries(self, place: str) -> Locator:
        if place == TOOLBAR:
            return self._modal_rows
        return self.configuration_panel_list.get_by_role("option")

    def _option(self, place: str, name: str) -> Locator:
        if place == TOOLBAR:
            return self._modal_row(name)
        return self.configuration_panel_list.get_by_role("option").filter(has_text=name)

    def _first_entry(self, place: str) -> Locator:
        return self._entries(place).first

    # ==================== INTERACTIONS ====================

    @step
    def open(self, place: str):
        """Open the dropdown (Configuration) or the modal (toolbar)."""
        if place == TOOLBAR:
            self.toolbar_button.click()
            expect(self.modal).to_be_visible()
        else:
            self._open_configuration_dropdown()
        return self

    def _open_configuration_dropdown(self):
        """Click the multiselect root until its panel opens, within a bounded time. A click
        that lands before the datasource list has loaded is ignored; the panel is checked
        before every click so an open panel is never toggled shut."""
        deadline = time.monotonic() + DROPDOWN_OPEN_TIMEOUT_MS / 1000
        while True:
            if self.configuration_panel_list.is_visible():
                return
            self.configuration_dropdown.click()
            try:
                expect(self.configuration_panel_list).to_be_visible(
                    timeout=DROPDOWN_OPEN_ATTEMPT_MS
                )
                return
            except AssertionError:
                if time.monotonic() >= deadline:
                    raise

    @step
    def close(self, place: str):
        """Close the dropdown with Escape, or the modal with Cancel (the draft is dropped)."""
        if place == TOOLBAR:
            self.modal.get_by_role("button", name="Cancel").click()
            expect(self.modal).to_be_hidden()
        else:
            self.page.keyboard.press("Escape")
            expect(self.configuration_panel_list).to_be_hidden()
        return self

    @step
    def search(self, place: str, text: str):
        """Type into the search field of the open dropdown or modal."""
        field = (
            self.modal_search
            if place == TOOLBAR
            else self.configuration_panel_list.get_by_role("searchbox")
        )
        field.fill(text)
        return self

    @step
    def clear_search(self, place: str):
        """Empty the search field of the open dropdown or modal."""
        return self.search(place, "")

    @step
    def toggle(self, place: str, name: str):
        """Tick or untick a datasource in the open dropdown or modal."""
        self._option(place, name).click()
        return self

    @step
    def find_and_toggle(self, place: str, name: str):
        """Search for the datasource by name, then tick it (the dropdown or modal stays open)."""
        self.search(place, name)
        expect(self._option(place, name)).to_be_visible()
        return self.toggle(place, name)

    @step
    def confirm_toolbar(self):
        """Confirm the modal, which applies its draft, and wait until it is gone."""
        self.modal_confirm_button.click()
        expect(self.modal).to_be_hidden()
        return self

    @step
    def select(self, place: str, *names: str):
        """Select the datasources in the given place. The toolbar needs the Confirm click, which
        this does, so the selection is applied in both places when it returns."""
        self.open(place)
        for name in names:
            self.find_and_toggle(place, name)
        if place == TOOLBAR:
            self.confirm_toolbar()
        else:
            self.close(place)
        return self

    @step
    def clear(self, place: str):
        """Clear the selection: the Clear link in Configuration; Clear All plus Confirm in the toolbar."""
        if place == TOOLBAR:
            self.open(TOOLBAR)
            self.modal_clear_all_button.click()
            self.confirm_toolbar()
        else:
            self.configuration_clear_link.click()
        return self

    @step
    def hover_toolbar_button(self):
        """Hover the toolbar button so its tooltip shows."""
        self.toolbar_button.hover()
        return self

    # ==================== VERIFICATIONS ====================

    @step
    def should_have_configuration_selector_visible(self):
        """The Datasource Context selector is in the Configuration panel."""
        expect(self.configuration_selector).to_be_visible(
            timeout=CONTROL_RENDER_TIMEOUT_MS
        )
        expect(self.configuration_selector).to_contain_text("Datasource Context")
        return self

    @step
    def should_have_toolbar_button_directly_after_skills(self):
        """The Datasources button is shown and is the next sibling of the Skills button."""
        expect(self.toolbar_button_after_skills).to_be_visible(
            timeout=CONTROL_RENDER_TIMEOUT_MS
        )
        expect(self.toolbar_button_after_skills).to_contain_text("Datasources")
        return self

    @step
    def should_not_be_in_dom(self):
        """Neither control is in the DOM (the toolbar button and the Configuration selector)."""
        expect(self.toolbar_button).to_have_count(0)
        expect(self.configuration_selector).to_have_count(0)
        return self

    @step
    def should_have_toolbar_button_visible(self):
        """The toolbar button is shown."""
        expect(self.toolbar_button).to_be_visible(timeout=CONTROL_RENDER_TIMEOUT_MS)
        return self

    @step
    def should_list(self, place: str, name: str, badge: str = None):
        """The open dropdown or modal lists the datasource, with its context type badge when given."""
        option = self._option(place, name)
        expect(option).to_be_visible()
        if badge:
            # The badge is shown upper-case by CSS, so the match ignores case
            expect(option).to_contain_text(re.compile(re.escape(badge), re.IGNORECASE))
        return self

    @step
    def should_not_list(self, place: str, name: str):
        """The open dropdown or modal does not list the datasource."""
        expect(self._option(place, name)).to_have_count(0)
        return self

    @step
    def should_be_ticked(self, place: str, name: str):
        """The datasource is ticked in the open dropdown or modal."""
        option = self._option(place, name)
        if place == TOOLBAR:
            expect(option.get_by_role("checkbox")).to_be_checked()
        else:
            expect(option).to_have_attribute("aria-selected", "true")
        return self

    @step
    def should_not_list_first(self, place: str, name: str):
        """The first entry of the open dropdown or modal is not the given datasource."""
        expect(self._first_entry(place)).to_be_visible(
            timeout=CONTROL_RENDER_TIMEOUT_MS
        )
        expect(self._first_entry(place)).not_to_contain_text(name)
        return self

    @step
    def should_keep_selection(self, place: str, *names: str):
        """After the search is cleared the datasources are still ticked: the modal's confirm
        count in the toolbar; the field's label once the dropdown is closed in Configuration."""
        if place == TOOLBAR:
            self.should_have_confirm_count(len(names))
        else:
            self.close(place)
            self.should_show_selection(place, *names)
        return self

    @step
    def should_have_confirm_count(self, count: int):
        """The modal's confirm button shows the number of ticked datasources."""
        expect(self.modal_confirm_button).to_have_text(f"Confirm ({count})")
        return self

    @step
    def should_list_unfiltered(self, place: str):
        """The search field is empty and the list holds more than one entry, so the order
        checked next is not that of a list still narrowed to one datasource."""
        field = (
            self.modal_search
            if place == TOOLBAR
            else self.configuration_panel_list.get_by_role("searchbox")
        )
        expect(field).to_have_value("")
        # The list reloads on every open: wait for a row so a still-loading list cannot pass
        expect(self._first_entry(place)).to_be_visible(
            timeout=CONTROL_RENDER_TIMEOUT_MS
        )
        expect(self._entries(place)).not_to_have_count(1)
        return self

    @step
    def should_list_selected_first(self, place: str, name: str):
        """The first entry of the open dropdown or modal is the given (selected) datasource."""
        expect(self._first_entry(place)).to_contain_text(
            name, timeout=CONTROL_RENDER_TIMEOUT_MS
        )
        return self

    @step
    def should_show_selection(self, place: str, *names: str):
        """The place shows exactly these datasources as selected: names in the Configuration
        field and a Clear link, or the count on the toolbar button."""
        if place == TOOLBAR:
            expect(self.toolbar_count_badge).to_have_text(str(len(names)))
        else:
            for name in names:
                expect(self.configuration_dropdown).to_contain_text(name)
            expect(self.configuration_clear_link).to_be_visible()
        return self

    @step
    def should_show_default(self, place: str):
        """The place shows the Default indication: the Default badge in Configuration, no
        count badge on the toolbar button."""
        if place == TOOLBAR:
            expect(self.toolbar_button).to_be_visible()
            expect(self.toolbar_count_badge).to_have_count(0)
        else:
            expect(self.default_badge).to_be_visible()
            expect(self.configuration_clear_link).to_have_count(0)
        return self

    @step
    def should_have_default_badge_text(self, text: str):
        """The Configuration Default badge reads exactly `text`."""
        expect(self.default_badge).to_have_text(text)
        return self

    @step
    def should_have_default_in_tooltip(self, *names: str):
        """The hovered toolbar button's tooltip names the assistant's datasources."""
        for name in names:
            expect(self.tooltip).to_contain_text(name)
        expect(self.tooltip).to_contain_text("Default:")
        return self

    @step
    def should_have_default_hint_in_modal(self, text: str):
        """The open modal shows the Default hint with exactly `text`."""
        expect(self.modal_default_hint).to_have_text(text)
        return self

    @step
    def should_find_by_search(self, place: str, name: str, badge: str = None):
        """Search the open dropdown or modal for the name; the datasource is listed (with its
        context type badge when given). Searching keeps a long list from hiding the row."""
        self.search(place, name)
        return self.should_list(place, name, badge)

    @step
    def should_narrow_to(self, place: str, listed: str, hidden: str):
        """Searching for `listed` keeps it in the open list and drops `hidden`."""
        self.search(place, listed)
        self.should_list(place, listed)
        return self.should_not_list(place, hidden)

    # ==================== AVAILABILITY CHECK ====================

    @step
    def watch_availability_checks(self) -> list:
        """Start recording the availability-check requests of the page; call before navigating.
        Returns the list that fills as they are sent."""
        checks = []
        self.page.on(
            "request",
            lambda request: checks.append(request)
            if is_availability_check(request.url)
            else None,
        )
        return checks

    @step
    def should_not_be_in_dom_once_settled(self, checks: list):
        """Neither control is in the DOM after every availability check the page sent has
        been answered and the page is idle. Without that wait the count-0 check would pass
        before the controls could have rendered."""
        for request in list(checks):
            request.response()
        self.page.wait_for_load_state("networkidle", timeout=CONTROL_RENDER_TIMEOUT_MS)
        # Two animation frames let the app render what the last response changed
        self.page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )
        return self.should_not_be_in_dom()

    @step
    def should_report_no_completed_datasource(self, availability_response):
        """The availability check answered with no completed datasource for the user."""
        assert availability_response.ok, (
            f"availability check failed: {availability_response.status}"
        )
        assert availability_response.json()["data"] == [], (
            "the user must have no completed datasource for this check"
        )
        return self

    @step
    def open_chat_and_get_availability_check(self, chat_page, chat_id: str):
        """Open the chat and return the response of the availability check the controls wait
        for (one completed datasource, no project filter), so an absent control is not just
        one that has not rendered yet."""
        with self.page.expect_response(
            lambda response: is_availability_check(response.url),
            timeout=AVAILABILITY_CHECK_TIMEOUT_MS,
        ) as response_info:
            chat_page.navigate_to(chat_id)
        return response_info.value
