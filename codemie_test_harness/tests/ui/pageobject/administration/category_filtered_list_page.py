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

"""Page object for the lists a category usage counter opens, filtered by that category.

A project or marketplace assistant counter opens ``/assistants/project`` or
``/assistants/marketplace`` and a project workflow counter ``/workflows/all``, each with the
category saved as the list's Categories filter. A project hosted-app counter opens
``/apps/project?is_global=false&category=<id>``, whose filter strip shows the removable
'Project-created apps only' chip (``Remove <label>`` button). Routes and the chip come from the
recon walk; the Categories filter is the sidebar multiselect named 'Categories'
(``div.p-multiselect[aria-label="Categories"]``, as in ``WorkflowSidebar``), whose selection
is shown as its text. The saved filters live in localStorage as ``<userId>_filters_<key>``.
A marketplace workflow counter opens ``/workflows/marketplace`` with the filter saved under
``workflows.marketplace`` (not in the URL); a marketplace hosted-app counter opens
``/apps/marketplace?category=<id>``. The Assistants and Workflows lists share the
``input[placeholder="Search"]`` box, reflected in the URL (``?search=`` on Assistants).
"""

import re
import time

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.workflows.workflows_page import (
    WorkflowsPage,
)

_LOAD_TIMEOUT_MS = 15000
_HOSTED_PROJECT_URL = "/apps/project"
_ASSISTANTS_PROJECT_URL = "/assistants/project"
_CREATED_BY_OPTIONS_URL = re.compile(r"/v1/assistants/users(\?|$)")
_OPTIONS_TIMEOUT_MS = 30000


class CategoryFilteredListPage(BasePage):
    """An assistants, workflows or hosted-apps list, as a category usage counter opens it."""

    def __init__(self, page):
        super().__init__(page)
        self._held_options_routes = []

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def category_filter(self):
        """'Categories' multiselect of the list's filters."""
        return self.page.locator('div.p-multiselect[aria-label="Categories"]')

    @property
    def search_input(self):
        """'Search' box of the Assistants or Workflows list."""
        return self.page.locator('input[placeholder="Search"]').first

    def listed_item(self, name: str):
        """Text of a list item named ``name``."""
        return self.page.get_by_text(name, exact=True)

    def filter_chip_remove_button(self, label: str):
        """'Remove <label>' button of a filter chip."""
        return self.page.get_by_role("button", name=f"Remove {label}", exact=True)

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def open_hosted_project_tab(self):
        """Open the hosted apps Project tab with no query, as a plain visit does."""
        self.page.goto(_HOSTED_PROJECT_URL)
        self.page.wait_for_load_state("networkidle")
        return self

    @step
    def open_assistants_project_tab(self):
        """Open the Assistants Project tab by its URL."""
        self.page.goto(_ASSISTANTS_PROJECT_URL)
        self.page.wait_for_load_state("networkidle")
        return self

    @step
    def search(self, term: str):
        """Type ``term`` into the Assistants Search box and submit it.

        The page clears the box when a filter list finishes loading after the typing (known bug,
        see ``test_assistants_search_text_survives_filter_loading``), so a lost term is typed again.
        Only for Assistants: the Workflows list puts the term in another URL parameter.
        """
        applied = re.compile(rf"[?&]search={re.escape(term)}(&|$)")
        for _ in range(3):
            self.search_input.fill(term)
            self.page.keyboard.press("Enter")
            try:
                self.page.wait_for_url(applied, timeout=5000, wait_until="commit")
                break
            except PlaywrightTimeoutError:
                continue
        return self

    @step
    def open_assistants_with_created_by_options_held(self):
        """Open the Assistants Project tab and hold the answer with the "Created by" options."""
        self.page.clock.install()
        self.page.route(
            _CREATED_BY_OPTIONS_URL,
            lambda route: self._held_options_routes.append(route),
        )
        with self.page.expect_request(_CREATED_BY_OPTIONS_URL):
            self.page.goto(_ASSISTANTS_PROJECT_URL, wait_until="domcontentloaded")
        self.search_input.wait_for()
        return self

    @step
    def type_search_while_created_by_options_arrive(self, term: str):
        """Type ``term``, then let the held "Created by" options in before the search is applied.

        The page applies the search 1 s after the typing. Its timers are paused until the options
        have arrived, so the order does not depend on how fast the test or the server is.
        """
        self.page.clock.pause_at(time.time() + 1)
        self.search_input.fill(term)
        held, self._held_options_routes = self._held_options_routes, []
        if not held:
            raise RuntimeError('No "Created by" options request was held')
        for route in held:
            with self.page.expect_response(
                _CREATED_BY_OPTIONS_URL, timeout=_OPTIONS_TIMEOUT_MS
            ) as options:
                route.continue_()
            options.value.finished()
        self.page.unroute(_CREATED_BY_OPTIONS_URL)
        self.page.clock.resume()
        return self

    @step
    def go_to_assistants_in_app(self):
        """Open Assistants from the main menu, without reloading the app."""
        self.menu.navigate_to_assistants()
        self.page.wait_for_load_state("networkidle")
        return self

    @step
    def go_to_all_workflows_in_app(self):
        """Open Workflows from the main menu, then All Workflows, without reloading the app."""
        self.menu.navigate_to_workflows()
        WorkflowsPage(self.page).sidebar.navigate_to_all_workflows()
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_be_on_path(self, path: str):
        """The browser shows the list at ``path`` (any query)."""
        expect(self.page).to_have_url(
            re.compile(rf"{re.escape(path)}(\?|$)"), timeout=_LOAD_TIMEOUT_MS
        )
        return self

    @step
    def should_have_query_param(self, name: str, value: str):
        """The list URL carries ``name=value``."""
        expect(self.page).to_have_url(
            re.compile(rf"[?&]{re.escape(name)}={re.escape(value)}(&|$)"),
            timeout=_LOAD_TIMEOUT_MS,
        )
        return self

    @step
    def should_not_have_query_param(self, name: str):
        """The list URL carries no ``name`` parameter."""
        expect(self.page).not_to_have_url(
            re.compile(rf"[?&]{re.escape(name)}="), timeout=_LOAD_TIMEOUT_MS
        )
        return self

    @step
    def should_show_search_value(self, value: str):
        """The Search box holds ``value``."""
        expect(self.search_input).to_have_value(value, timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def should_show_text(self, text: str):
        """The list shows ``text``, e.g. its empty-state message."""
        expect(self.page.get_by_text(text, exact=True).first).to_be_visible(
            timeout=_LOAD_TIMEOUT_MS
        )
        return self

    @step
    def should_list_item(self, name: str):
        """An item named ``name`` is listed."""
        expect(self.listed_item(name).first).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        return self

    @step
    def should_be_filtered_by_category(self, category_name: str):
        """The Categories filter shows the category as selected."""
        expect(self.category_filter.first).to_contain_text(
            category_name, timeout=_LOAD_TIMEOUT_MS
        )
        return self

    @step
    def should_not_be_filtered_by_category(self, category_name: str):
        """The Categories filter is shown and none of its instances shows the category."""
        self.page.wait_for_load_state("networkidle")
        expect(self.category_filter.first).to_be_visible(timeout=_LOAD_TIMEOUT_MS)
        for category_filter in self.category_filter.all():
            expect(category_filter).not_to_contain_text(
                category_name, timeout=_LOAD_TIMEOUT_MS
            )
        return self

    @step
    def should_show_filter_chip(self, label: str):
        """A removable filter chip named ``label`` is shown."""
        expect(self.filter_chip_remove_button(label)).to_be_visible(
            timeout=_LOAD_TIMEOUT_MS
        )
        return self

    @step
    def should_not_show_filter_chip(self, label: str):
        """No filter chip named ``label`` is shown."""
        expect(self.filter_chip_remove_button(label)).to_have_count(0)
        return self

    @step
    def should_have_saved_category(
        self, user_id: str, filter_key: str, category_id: str
    ):
        """The list's saved filter holds the category id."""
        self.page.wait_for_function(
            """([storageKey, categoryId]) =>
                (localStorage.getItem(storageKey) || '').includes(categoryId)""",
            arg=[f"{user_id}_filters_{filter_key}", category_id],
            timeout=_LOAD_TIMEOUT_MS,
        )
        return self

    @step
    def should_have_dropped_saved_category(
        self, user_id: str, filter_key: str, category_id: str
    ):
        """The list's saved filter no longer holds the category id.

        Waits for the list to rewrite its saved filter after it has loaded the categories.
        """
        self.page.wait_for_function(
            """([storageKey, categoryId]) =>
                !(localStorage.getItem(storageKey) || '').includes(categoryId)""",
            arg=[f"{user_id}_filters_{filter_key}", category_id],
            timeout=_LOAD_TIMEOUT_MS,
        )
        return self
