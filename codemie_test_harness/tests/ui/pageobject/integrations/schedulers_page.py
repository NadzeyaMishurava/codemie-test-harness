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

"""Page object for the Schedulers page: one list of User and Project schedulers with a Scope
filter and column, and the Create button that opens the New Scheduler form."""

import re
import time
from typing import Optional
from urllib.parse import parse_qs, urlencode, urlparse

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.components.options_menu import (
    OptionsMenu,
)
from codemie_test_harness.tests.ui.pageobject.integrations.integrations_list_page import (
    labelled,
    multiselect_label_container,
)
from codemie_test_harness.tests.ui.pageobject.integrations.scheduler_form_page import (
    SchedulerFormPage,
)

PAGE_URL = "/schedulers"
# The request the Run now confirmation sends (frontend src/store/schedulers.ts:186).
RUN_NOW_REQUEST_URL = "**/v1/schedulers/*/run"
# The Schedulers list, with or without its filter query, and no deeper page.
LIST_URL_PATTERN = re.compile(r"/schedulers/?(\?[^/]*)?$")
# The list request itself; the filter-options request has a deeper path.
LIST_REQUEST_PATH = "/v1/schedulers"
# The most the page may take to send the list request the test holds, and the polling step.
HELD_REQUEST_TIMEOUT_MS = 15000
HELD_REQUEST_POLL_MS = 100


def is_list_request_for_scope(url: str, scope: str) -> bool:
    """True for a GET /v1/schedulers request whose ownerType is the scope (any case)."""
    parsed = urlparse(url)
    if not parsed.path.endswith(LIST_REQUEST_PATH):
        return False
    owner_types = parse_qs(parsed.query).get("ownerType", [])
    return any(owner_type.lower() == scope.lower() for owner_type in owner_types)


# noinspection PyArgumentList
class SchedulersPage(BasePage):
    """Schedulers list: User and Project schedulers in one table, filtered by Scope."""

    def __init__(self, page):
        super().__init__(page)
        self._held_list_requests = []
        self._scope_held = None

    @property
    def create_button(self) -> Locator:
        """The single 'Create' button of the page header."""
        return self.page.get_by_role("button", name="Create", exact=True)

    @property
    def search_input(self) -> Locator:
        """Search box of the Filters sidebar."""
        return self.page.get_by_role("textbox", name="Search schedulers")

    @property
    def scope_radios(self) -> Locator:
        """Every radio of the Scope filter; none for a person who cannot use project scope."""
        return self.page.locator("input[name='scope']")

    @property
    def status_radios(self) -> Locator:
        """Every radio of the Status filter."""
        return self.page.locator("input[name='status']")

    @property
    def scope_column_header(self) -> Locator:
        """The 'Scope' column header of the table."""
        return self.page.get_by_role("columnheader", name="Scope", exact=True)

    @property
    def resource_filter(self) -> Locator:
        """Resource combobox of the Filters sidebar."""
        return self.page.get_by_role("combobox", name="Resource", exact=True)

    @property
    def project_filter(self) -> Locator:
        """Project combobox of the Filters sidebar."""
        return self.page.get_by_role("combobox", name="Project", exact=True)

    @property
    def confirm_delete_button(self) -> Locator:
        """The 'Delete' button of the 'Confirm Delete' dialog."""
        return self.page.get_by_role("dialog").get_by_role(
            "button", name="Delete", exact=True
        )

    def scope_radio(self, label: str) -> Locator:
        """Scope filter radio 'All', 'User' or 'Project'."""
        return self.page.get_by_role("radio", name=label, exact=True).and_(
            self.scope_radios
        )

    def status_radio(self, label: str) -> Locator:
        """Status filter radio 'All', 'Enabled' or 'Disabled'."""
        return self.page.get_by_role("radio", name=label, exact=True).and_(
            self.status_radios
        )

    def filter_option(self, label: str) -> Locator:
        """Option of the open Resource or Project filter with the label."""
        return labelled(self.page.get_by_role("option"), label)

    @property
    def row_menu(self) -> OptionsMenu:
        """The actions menu a scheduler row opens."""
        return OptionsMenu(self.page)

    def scheduler_row(self, name: str) -> Locator:
        """The table row of the scheduler, found by the name button in its Name cell."""
        return self.page.get_by_role("row").filter(
            has=self.page.get_by_role("button", name=name, exact=True)
        )

    def row_actions_button(self, name: str) -> Locator:
        """The actions button in the last (Actions) cell of the scheduler's row."""
        return self.scheduler_row(name).get_by_role("cell").last.get_by_role("button")

    @property
    def run_now_dialog(self) -> Locator:
        """The 'Run scheduler now' confirmation dialog."""
        return self.page.get_by_role("dialog").filter(has_text="Run scheduler now")

    @property
    def run_now_confirm_button(self) -> Locator:
        """The dialog's 'Run now' button, not the row menu item of the same name."""
        return self.run_now_dialog.get_by_role("button", name="Run now", exact=True)

    @step
    def navigate_to(
        self,
        search: Optional[str] = None,
        filters: Optional[dict] = None,
        first_visit: bool = False,
    ):
        """Open the Schedulers page, filtered by the search text and the address filters given.

        ``filters`` are the keys the list reads from its address, such as ``scope`` and
        ``status``. ``first_visit`` clears the guided tour a fresh user sees first.
        """
        query = {**({"search": search} if search else {}), **(filters or {})}
        self.page.goto(f"{PAGE_URL}?{urlencode(query)}" if query else PAGE_URL)
        expect(self.create_button).to_be_visible(timeout=30000)
        if first_visit:
            self.dismiss_guided_tour_if_shown()
        return self

    @step
    def click_create(self):
        """Press the Create button, which opens the New Scheduler form."""
        self.create_button.click()
        return self

    @step
    def select_scope(self, label: str):
        """Select 'All', 'User' or 'Project' in the Scope filter."""
        self.scope_radio(label).check()
        return self

    @step
    def select_status(self, label: str):
        """Select 'All', 'Enabled' or 'Disabled' in the Status filter."""
        self.status_radio(label).check()
        return self

    @step
    def open_row_actions(self, name: str):
        """Open the actions menu of the scheduler's row.

        On narrow viewports the Actions cell sits outside the table's horizontally
        scrolling container. A click there scrolls the container, and the menu closes
        on any ancestor scroll, so the button is scrolled into view before the click.
        """
        expect(self.scheduler_row(name)).to_be_visible(timeout=30000)
        actions_button = self.row_actions_button(name)
        actions_button.scroll_into_view_if_needed()
        actions_button.click()
        self.row_menu.should_be_open()
        return self

    @step
    def choose_run_now(self):
        """Choose 'Run now' in the open row menu."""
        self.row_menu.choose_item("Run now")
        return self

    @step
    def confirm_run_now(self):
        """Confirm the run in the 'Run scheduler now' dialog."""
        self.run_now_confirm_button.click()
        return self

    @step
    def abort_run_now_requests(self):
        """Make every Run now request fail in the browser, with no HTTP response."""
        self.page.route(RUN_NOW_REQUEST_URL, lambda route: route.abort())
        return self

    @step
    def should_show_run_now_dialog(self, header: str):
        """The confirmation dialog shows the header and its 'Run now' button."""
        expect(self.run_now_dialog).to_be_visible()
        expect(self.run_now_dialog.get_by_text(header, exact=True)).to_be_visible()
        expect(self.run_now_confirm_button).to_be_visible()
        return self

    @step
    def should_show_run_now_disabled_with_tooltip(self, tooltip: str):
        """'Run now' cannot be chosen, and hovering it shows the tooltip that says why."""
        self.row_menu.should_have_item_disabled_with_tooltip("Run now", tooltip)
        self.row_menu.item("Run now").hover()
        expect(self.page.get_by_role("tooltip")).to_have_text(tooltip)
        return self

    @step
    def should_stay_on_the_list(self):
        """The browser is still on the Schedulers list, not on a run page."""
        expect(self.page).to_have_url(LIST_URL_PATTERN)
        return self

    @step
    def open_scheduler_form(self, kind: str):
        """Create a scheduler of the kind, 'User' or 'Project'.

        Create opens the form on Project only while the Project scope is chosen in the
        filter; at All or User it opens on User (SchedulersPage.tsx createScheduler).
        """
        if kind == "Project":
            self.select_scope("Project")
        self.click_create()
        return self

    @step
    def should_show_form(self, kind: str):
        """The New Scheduler form is open with the kind, 'User' or 'Project', selected."""
        SchedulerFormPage(self.page).should_show_new_form().should_have_scope_selected(
            kind
        )
        return self

    @step
    def open_filter_options(self, combobox: Locator):
        """Open the option list of a multiselect filter.

        The combobox is the multiselect's read-only input; its label container lies over it
        and takes the pointer, so the click goes to the container.
        """
        multiselect_label_container(combobox).click()
        return self

    @step
    def close_filter_options(self):
        """Close the open option list of a filter."""
        self.page.keyboard.press("Escape")
        return self

    @step
    def delete_row(self, name: str):
        """Delete the scheduler's row: open its actions, choose Delete and confirm."""
        self.open_row_actions(name)
        self.row_menu.choose_item("Delete")
        self.confirm_delete_button.click()
        return self

    @step
    def toggle_row(self, name: str, item: str):
        """Choose 'Disable' or 'Enable' in the actions menu of the scheduler's row."""
        self.open_row_actions(name)
        self.row_menu.choose_item(item)
        return self

    @step
    def edit_row(self, name: str):
        """Choose 'Edit' in the actions menu of the scheduler's row."""
        self.open_row_actions(name)
        self.row_menu.choose_item("Edit")
        return self

    @step
    def hold_list_requests_for_scope(self, scope: str):
        """Hold every list request of the scope in the browser until they are released.

        The request leaves only when ``release_held_list_requests`` is called, so its response
        reaches the page after the responses of the requests sent later. The filter-options
        request has another path and is not held.
        """
        self.page.route(
            lambda url: is_list_request_for_scope(url, scope),
            lambda route: self._held_list_requests.append(route),
        )
        self._scope_held = scope
        return self

    def _wait_until_a_list_request_is_held(self):
        """Poll, pumping browser events, until a list request of the held scope is held."""
        deadline = time.monotonic() + HELD_REQUEST_TIMEOUT_MS / 1000
        while not self._held_list_requests:
            if time.monotonic() >= deadline:
                raise AssertionError(
                    f"No list request for scope '{self._scope_held}' was held within "
                    f"{HELD_REQUEST_TIMEOUT_MS} ms: the route did not match, so the late "
                    "response the test relies on never happened"
                )
            self.page.wait_for_timeout(HELD_REQUEST_POLL_MS)

    @step
    def release_held_list_requests(self):
        """Send the held list requests, and wait until the page has received their responses.

        Each response is waited for up to its last byte, because the page acts on the body,
        not on the headers. Two animation frames follow the last one so the page has rendered
        what it did with it before the next check looks.

        Fails when no request was held within ``HELD_REQUEST_TIMEOUT_MS``: the page then never
        sent the held list request, so a response arriving late would prove nothing.
        """
        self._wait_until_a_list_request_is_held()
        for route in self._held_list_requests:
            with self.page.expect_response(
                lambda response: is_list_request_for_scope(
                    response.url, self._scope_held
                )
            ) as response_info:
                route.continue_()
            response_info.value.finished()
        self._held_list_requests.clear()
        self.page.evaluate(
            "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
        )
        return self

    @step
    def should_be_back_on_the_list(self):
        """The browser is on the Schedulers list again, with its Create button."""
        self.should_stay_on_the_list()
        expect(self.create_button).to_be_visible()
        return self

    @step
    def should_have_scope_column(self):
        """The table has a 'Scope' column."""
        expect(self.scope_column_header).to_be_visible()
        return self

    @step
    def should_offer_scope_filter(self):
        """The Filters sidebar offers the Scope filter with All, User and Project."""
        expect(self.scope_radios).to_have_count(3)
        return self

    @step
    def should_not_offer_scope_filter(self):
        """The Filters sidebar is shown and has no Scope filter."""
        expect(self.search_input).to_be_visible()
        expect(self.scope_radios).to_have_count(0)
        return self

    @step
    def should_have_scope_selected(self, label: str):
        """The Scope filter has the option selected."""
        expect(self.scope_radio(label)).to_be_checked()
        return self

    @step
    def should_have_status_selected(self, label: str):
        """The Status filter has the option selected."""
        expect(self.status_radio(label)).to_be_checked()
        return self

    @step
    def should_list_schedulers(self, names: list[str]):
        """Every scheduler is in the table."""
        for name in names:
            expect(self.scheduler_row(name)).to_be_visible(timeout=30000)
        return self

    @step
    def should_not_list_schedulers(self, names: list[str]):
        """None of the schedulers is in the table."""
        for name in names:
            expect(self.scheduler_row(name)).to_have_count(0)
        return self

    @step
    def should_show_scope(self, name: str, label: str):
        """The scheduler's row shows the Scope badge 'User' or 'Project', and not the other one."""
        row = self.scheduler_row(name)
        other = "Project" if label == "User" else "User"
        expect(row.get_by_text(label, exact=True)).to_be_visible(timeout=30000)
        expect(row.get_by_text(other, exact=True)).to_have_count(0)
        return self

    @step
    def should_show_status(self, name: str, label: str):
        """The scheduler's row shows the Status badge 'Enabled' or 'Disabled'."""
        expect(self.scheduler_row(name).get_by_text(label, exact=True)).to_be_visible()
        return self

    @step
    def should_offer_row_actions(self, name: str, items: list[str]):
        """The actions menu of the scheduler's row lists every item; the menu is closed again."""
        self.open_row_actions(name)
        for item in items:
            self.row_menu.should_list_item(item)
        self.row_menu.close()
        return self

    @step
    def should_offer_resources(self, names: list[str]):
        """The Resource filter offers every resource."""
        self.open_filter_options(self.resource_filter)
        for name in names:
            expect(self.filter_option(name)).to_be_visible()
        self.close_filter_options()
        return self

    @step
    def should_not_offer_resources(self, names: list[str]):
        """The Resource filter has options, and none of them is one of the resources."""
        self.open_filter_options(self.resource_filter)
        expect(self.page.get_by_role("option").first).to_be_visible()
        for name in names:
            expect(self.filter_option(name)).to_have_count(0)
        self.close_filter_options()
        return self

    @step
    def should_offer_projects(self, names: list[str]):
        """The Project filter offers every project."""
        self.open_filter_options(self.project_filter)
        for name in names:
            expect(self.filter_option(name)).to_be_visible()
        self.close_filter_options()
        return self

    @step
    def should_not_offer_projects(self, names: list[str]):
        """The Project filter has options, and none of them is one of the projects."""
        self.open_filter_options(self.project_filter)
        expect(self.page.get_by_role("option").first).to_be_visible()
        for name in names:
            expect(self.filter_option(name)).to_have_count(0)
        self.close_filter_options()
        return self
