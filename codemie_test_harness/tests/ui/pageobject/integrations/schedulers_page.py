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

"""Page object for the Schedulers page and the scheduler forms its Create menu opens."""

import re
from urllib.parse import urlencode

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.components.options_menu import (
    OptionsMenu,
)

PAGE_URL = "/schedulers"
# The request the Run now confirmation sends (frontend src/store/schedulers.ts:186).
RUN_NOW_REQUEST_URL = "**/v1/schedulers/*/run"
# The Schedulers list, with or without its filter query, and no deeper page.
LIST_URL_PATTERN = re.compile(r"/schedulers/?(\?[^/]*)?$")


# noinspection PyArgumentList
class SchedulersPage(BasePage):
    """Schedulers list with its Create menu (user and project schedulers)."""

    @property
    def create_menu_button(self) -> Locator:
        """'Create' button that opens the scheduler menu."""
        return self.page.get_by_role("button", name="Create", exact=True)

    def scheduler_menu_item(self, kind: str) -> Locator:
        """Menu item 'Create User Scheduler' or 'Create Project Scheduler'."""
        return self.page.get_by_role("menuitem", name=f"Create {kind} Scheduler")

    def form_heading(self, kind: str) -> Locator:
        """Heading 'New User Scheduler' or 'New Project Scheduler'."""
        return self.page.get_by_role("heading", name=f"New {kind} Scheduler")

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
    def navigate_to(self, search: str = None):
        """Open the Schedulers page, filtered by the search text when one is given."""
        url = f"{PAGE_URL}?{urlencode({'search': search})}" if search else PAGE_URL
        self.page.goto(url)
        expect(self.create_menu_button).to_be_visible(timeout=30000)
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
        """Create a scheduler of the kind, 'User' or 'Project', from the Create menu."""
        self.create_menu_button.click()
        self.scheduler_menu_item(kind).click()
        return self

    @step
    def should_show_form(self, kind: str):
        """The scheduler form of the kind is open."""
        expect(self.form_heading(kind)).to_be_visible()
        return self

    @step
    def should_have_no_scope_field(self):
        """The scheduler form has no Scope field: no label and no User/Project toggle."""
        expect(self.page.get_by_text("Scope", exact=True)).to_have_count(0)
        expect(self.page.get_by_role("button", name="User", exact=True)).to_have_count(
            0
        )
        return self
