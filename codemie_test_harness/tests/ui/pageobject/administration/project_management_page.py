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

"""Page object for the Projects Management administration page.

URL: /settings/administration/projects
"""

import re
from itertools import permutations
from urllib.parse import parse_qs, quote, urlparse

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage


COST_CENTER_PLACEHOLDER = "All cost centers"
ALL_BUDGET_CATEGORIES = "All categories"
# `budget_category` value the list request carries for each option of the Budget category
# filter (src/types/entity/budget.ts); "All categories" sends none.
BUDGET_CATEGORY_QUERY_VALUES = {
    "Platform": "platform",
    "CLI": "cli",
    "Premium models": "premium_models",
}
NO_COST_CENTER_MATCH_TEXT = "No cost centers match your search"


class ProjectManagementPage(BasePage):
    """Administration > Projects Management table page."""

    PATH = "/settings/administration/projects"

    # The text last typed into the search box by `search_for`; None after a page load.
    _search_term: str | None = None

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def page_heading(self):
        """'Projects management' page heading."""
        return self.page.get_by_role("heading", name="Projects management")

    @property
    def create_project_button(self):
        """'Create' button that opens the project creation modal (top-right)."""
        return self.page.get_by_role("button", name="Create", exact=True)

    @property
    def search_input(self):
        """Search input to filter the projects table."""
        return self.page.get_by_placeholder("Search")

    @property
    def project_table(self):
        """The projects data table."""
        return self.page.locator("table").first

    @property
    def project_rows(self):
        """All data rows inside the projects table."""
        return self.page.locator("tbody tr")

    def _project_row_by_name(self, project_name: str):
        """A specific project row identified by its technical name (visible in Name column)."""
        return self.page.locator("tbody tr").filter(has_text=project_name)

    def _project_name_button(self, project_name: str):
        """The name button in the first column of a project row.

        When the project has a display_name, the button renders it as the primary
        label with the technical name as a muted subtitle (see `_project_name_subtitle`).
        """
        return (
            self._project_row_by_name(project_name)
            .locator("td")
            .first.locator("button")
        )

    def _project_name_subtitle(self, project_name: str):
        """The muted subtitle span (technical name) nested inside the name button."""
        return self._project_name_button(project_name).locator(
            "span.text-text-quaternary"
        )

    def _row_action_menu_button(self, project_name: str):
        """Three-dot (⋮) action menu button in the last column of a project row."""
        return self._project_row_by_name(project_name).locator("td:last-child button")

    @property
    def _action_menu(self):
        """The currently open 3-dot action dropdown menu."""
        return self.page.locator('[role="menu"]').first

    @property
    def _change_ownership_item(self):
        """The 'Change ownership' item of the currently open 3-dot action menu."""
        return self._action_menu.locator("button").filter(has_text="Change ownership")

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def navigate_to(self):
        """Navigate directly to the Projects Management page and wait for content."""
        self.page.goto(self.PATH)
        # A fresh page load starts with an empty search box.
        self._search_term = None
        self.page.wait_for_load_state("networkidle", timeout=30000)
        # Wait for the page heading to confirm the page has fully rendered
        expect(self.page_heading).to_be_visible(timeout=15000)
        return self

    @step
    def search_for(self, project_name: str):
        """Type a name into the search box to filter the projects table."""
        search = self.search_input
        expect(search).to_be_visible(timeout=5000)
        search.clear()
        search.fill(project_name)
        self._search_term = project_name
        self.page.wait_for_timeout(800)
        return self

    @step
    def click_create_project(self):
        """Open the create-project modal by clicking the Create button."""
        expect(self.create_project_button).to_be_visible(timeout=10000)
        self.create_project_button.click()
        self.page.wait_for_timeout(500)
        return self

    @step
    def open_row_action_menu(self, project_name: str):
        """Search for a project then open its 3-dot action menu."""
        btn = self._row_action_menu_button(project_name)
        # The search runs server-side over every project on the stand and can keep the
        # table in its "Loading" state for up to ~10 s, so wait for the row itself.
        expect(btn).to_be_visible(timeout=15000)
        btn.click()
        # Wait for the dropdown menu to appear — let TimeoutError propagate so
        # failures here produce a clear "menu never opened" diagnostic rather than
        # a confusing downstream locator error.
        self._action_menu.wait_for(state="visible", timeout=5000)
        return self

    @step
    def click_row_action(self, action_text: str):
        """Click an action item in the currently open 3-dot menu."""
        self._action_menu.locator("button").filter(has_text=action_text).click(
            force=True
        )
        self.page.wait_for_timeout(500)
        return self

    @step
    def click_change_ownership(self, project_name: str):
        """Open the project's 3-dot action menu and click 'Change ownership'."""
        self.open_row_action_menu(project_name)
        self.click_row_action("Change ownership")
        return self

    @step
    def open_project(self, project_name: str):
        """Open a project's details page by clicking its name in the projects table."""
        button = self._project_name_button(project_name)
        expect(button).to_be_visible(timeout=15000)
        button.click()
        return self

    @step
    def view_project(self, project_name: str):
        """Open the project's row action menu and choose 'View' (the exact item, not
        'View analytics')."""
        self.open_row_action_menu(project_name)
        view_item = self._action_menu.get_by_role("menuitem", name="View", exact=True)
        expect(view_item).to_be_visible(timeout=5000)
        view_item.click()
        return self

    @step
    def click_edit_project(self, project_name: str):
        """Search for a project, open its action menu, and click Edit."""
        self.open_row_action_menu(project_name)
        self.click_row_action("Edit")
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_see_create_button(self):
        """Verify the Create button is visible."""
        expect(self.create_project_button).to_be_visible()
        return self

    @step
    def should_see_project_table(self):
        """Verify the projects table is present on the page."""
        expect(self.project_table).to_be_visible()
        return self

    @step
    def should_see_project_display_name(self, project_name: str, display_name: str):
        """Search for project and verify display_name is the primary label, with the
        technical name shown as a muted subtitle inside the same button."""
        self.search_for(display_name)
        button = self._project_name_button(project_name)
        expect(button).to_contain_text(display_name, timeout=15000)
        expect(self._project_name_subtitle(project_name)).to_have_text(
            project_name, timeout=15000
        )
        return self

    # ── Row actions of a project ────────
    # FE: src/pages/settings/administration/projectsManagement/ProjectsManagementFull.tsx:518-575
    # The row menu always has 'View' (when user management is on); 'Edit' is added only when
    # canManageProject(item) = isAdmin || project admin of that row (:246-257).

    @step
    def should_list_project(self, project_name: str):
        """Search for the project and verify its row is shown."""
        self.search_for(project_name)
        expect(self._project_row_by_name(project_name)).to_be_visible(timeout=15000)
        return self

    @step
    def should_not_list_project(self, project_name: str):
        """Search for the project and verify no row matches.

        The absence is only meaningful next to a positive control for the same user (a row of
        theirs that IS listed), because an empty result also looks like an unfinished load.
        """
        self.search_for(project_name)
        self.page.wait_for_load_state("networkidle", timeout=15000)
        self.page.wait_for_timeout(1000)
        expect(self._project_row_by_name(project_name)).to_have_count(0)
        return self

    @step
    def should_offer_edit_action(self, project_name: str):
        """Open the row menu and verify it offers 'Edit', then dismiss it."""
        self.open_row_action_menu(project_name)
        expect(
            self._action_menu.locator("button").filter(has_text="Edit")
        ).to_be_visible(timeout=5000)
        self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(300)
        return self

    @step
    def should_not_offer_edit_action(self, project_name: str):
        """Open the row menu and verify it has 'View' but no 'Edit' (same locator as
        should_offer_edit_action, so a regression of the locator shows up in the positive case)."""
        self.open_row_action_menu(project_name)
        expect(
            self._action_menu.locator("button").filter(has_text="View")
        ).to_be_visible(timeout=5000)
        expect(
            self._action_menu.locator("button").filter(has_text="Edit")
        ).to_have_count(0)
        self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(300)
        return self

    @step
    def should_see_project_technical_name_only(self, project_name: str):
        """Search for project and verify its technical name appears in the row."""
        self.search_for(project_name)
        row = self._project_row_by_name(project_name)
        expect(row).to_be_visible(timeout=15000)
        expect(row).to_contain_text(project_name)
        return self

    @step
    def should_not_see_write_controls(self, project_name: str):
        """Assert no project write controls are exposed for the auditor role.

        Opens the 3-dot action menu for *project_name* and verifies that only a
        read-only 'View' item is present — no Edit, Delete, or Manage members items.

        Args:
            project_name: Technical name of a project whose action menu to inspect.
        """
        self.open_row_action_menu(project_name)
        menu = self._action_menu
        # Write actions must be absent
        expect(menu.locator("button").filter(has_text="Edit")).to_have_count(0)
        expect(menu.locator("button").filter(has_text="Delete")).to_have_count(0)
        expect(menu.locator("button").filter(has_text="Manage members")).to_have_count(
            0
        )
        # At minimum the read-only View option is present
        expect(menu.locator("button").filter(has_text="View")).to_be_visible(
            timeout=5000
        )
        # Dismiss the menu
        self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(300)
        return self

    @step
    def should_offer_change_ownership(self, visible: bool):
        """Verify the open 3-dot menu does (visible=True) or does not (visible=False)
        contain the 'Change ownership' item, then dismiss the menu."""
        expect(self._change_ownership_item).to_have_count(1 if visible else 0)
        self.page.keyboard.press("Escape")
        return self

    @step
    def should_see_ownership_transferred_toast(self, new_owner_name: str):
        """Verify the 'Ownership transferred to <name>' toast is shown."""
        self.toast.should_show(f"Ownership transferred to {new_owner_name}", ("info",))
        return self

    # ── Users badge ───────────────────────────────────────────────────────────
    # FE: src/pages/settings/administration/projectsManagement/ProjectsManagementFull.tsx:161,195,521
    #     src/pages/settings/administration/projectsManagement/ResourceCounterBadge.tsx:35,42
    # The 'Users' column stays; its cell holds a badge (aria-label 'Users', svg icon, count).
    # The badge of a shared project is a link to the project's Members tab (route
    # 'projects-management-members', ProjectsManagementFull.tsx:buildUsersLink) for every role that can
    # see the list; the badge of a personal project is shown without a link.

    @property
    def users_column_header(self):
        """'Users' column header of the projects table."""
        return self.page.get_by_role("columnheader", name="Users", exact=True)

    def _users_badge(self, project_name: str):
        """The Users badge (aria-label 'Users') of a project row, link or plain."""
        return self._project_row_by_name(project_name).get_by_label("Users", exact=True)

    def _users_badge_links(self, project_name: str):
        """The Users badge of a project row when it is rendered as a link."""
        return self._project_row_by_name(project_name).get_by_role(
            "link", name="Users", exact=True
        )

    def _users_column_index(self) -> int:
        """Zero-based position of the 'Users' column, read from the table header."""
        index = self.project_table.locator("thead th").evaluate_all(
            "els => els.findIndex(e => e.textContent.trim() === 'Users')"
        )
        assert index >= 0, "The projects table has no 'Users' column header"
        return index

    def _users_cell(self, project_name: str):
        """The cell of the 'Users' column in a project row."""
        return (
            self._project_row_by_name(project_name)
            .locator("td")
            .nth(self._users_column_index())
        )

    @step
    def click_users_badge(self, project_name: str):
        """Click the Users badge of a project row (navigates to the project's Members tab)."""
        badge = self._users_badge_links(project_name)
        expect(badge).to_be_visible(timeout=15000)
        badge.click()
        return self

    @step
    def should_see_users_badge(
        self, project_name: str, count: int, as_link: bool = True
    ):
        """Verify the row's Users cell holds a badge (svg icon + count) and not plain text,
        that the 'Users' column header remains, and that the badge is a link or not."""
        expect(self.users_column_header).to_be_visible(timeout=15000)
        badge = self._users_badge(project_name)
        expect(badge).to_have_count(1, timeout=15000)
        expect(
            self._users_cell(project_name).get_by_label("Users", exact=True)
        ).to_have_count(1)
        expect(badge.locator("svg")).to_be_visible()
        expect(badge).to_have_text(str(count), timeout=15000)
        expect(self._users_badge_links(project_name)).to_have_count(1 if as_link else 0)
        return self

    @step
    def should_link_users_badge_to_members_tab(self, project_name: str):
        """Verify the row's Users badge is a link whose target is the Members tab of the
        same project (`<PATH>/<project name>/members`)."""
        encoded_name = quote(project_name, safe="")
        expect(self._users_badge_links(project_name)).to_have_attribute(
            "href",
            re.compile(re.escape(f"{self.PATH}/{encoded_name}/members") + r"/?$"),
            timeout=15000,
        )
        return self

    @step
    def should_see_users_badge_without_link(self, project_name: str):
        """Verify the row's Users cell holds the badge (aria-label 'Users', svg icon) and that
        it is not a link."""
        badge = self._users_badge(project_name)
        expect(badge).to_have_count(1, timeout=15000)
        expect(badge.locator("svg")).to_be_visible()
        expect(self._users_badge_links(project_name)).to_have_count(0)
        return self

    # ── Cost center filter ────────────────────────────────────────────────────
    # FE: src/pages/settings/administration/projectsManagement/components/CostCenterFilter.tsx
    #     src/components/Filters/FilterMultiSelect.tsx
    # A checkbox multi-select with a search box. The selection is sent to the list as one
    # repeated `cost_center_ids` query parameter per id and kept in the stored project filters.

    @property
    def cost_center_filter(self):
        """Root of the Cost center multi-select (a DIV with an id, not a test id)."""
        return self.page.locator("#cost-center-filter")

    @property
    def cost_center_filter_combobox(self):
        """The combobox named 'Cost center' inside the filter."""
        return self.cost_center_filter.get_by_role("combobox", name="Cost center")

    @property
    def cost_center_search_input(self):
        """Search box of the open Cost center dropdown."""
        return self.page.get_by_role("searchbox", name="Search cost centers")

    @property
    def cost_center_clear_button(self):
        """Inline clear (cross) control, present only while a cost center is selected."""
        return self.page.locator(".multiselect-clear")

    def _cost_center_option(self, name: str):
        """The option of the open dropdown whose label is the cost center name."""
        return self.page.get_by_role("option", name=name)

    def _dropdown_label(self, select_id: str, text: str):
        """The visible label of the single-select dropdown `select_id` while it shows `text`.
        Scoped by id because several filters share a placeholder ('All projects' is both the
        Budgets and the AI Attribution placeholder); a bare text match also hits the same
        text as a native <option> inside the hidden <select>."""
        return self.page.locator(f"#{select_id} span.p-dropdown-label").filter(
            has_text=re.compile(rf"^{re.escape(text)}$")
        )

    @property
    def _cost_center_panel(self):
        """The open Cost center dropdown panel: the multi-select overlay holding the search box."""
        return self.page.locator(".p-multiselect-panel").filter(
            has=self.cost_center_search_input
        )

    @property
    def _no_cost_center_match_message(self):
        """Empty-filter message of the open dropdown."""
        return self.page.get_by_text(NO_COST_CENTER_MATCH_TEXT, exact=True)

    @property
    def _no_data_cell(self):
        """Empty-state cell of the projects table."""
        return self.page.get_by_role("cell", name="No data available")

    @staticmethod
    def _is_projects_list_request(request) -> bool:
        return request.method == "GET" and urlparse(request.url).path.endswith(
            "/v1/projects"
        )

    @staticmethod
    def _requested_cost_center_ids(request) -> list[str]:
        return sorted(parse_qs(urlparse(request.url).query).get("cost_center_ids", []))

    def _is_list_request_for(self, cost_center_ids):
        """Predicate: a project list request carrying exactly these cost center ids, one
        `cost_center_ids` parameter per id (none at all for an empty list)."""
        expected = sorted(str(cost_center_id) for cost_center_id in cost_center_ids)
        return lambda request: (
            self._is_projects_list_request(request)
            and self._requested_cost_center_ids(request) == expected
        )

    @step
    def reload(self):
        """Reload the page and wait for it to render."""
        self.page.reload()
        self.page.wait_for_load_state("networkidle", timeout=30000)
        expect(self.page_heading).to_be_visible(timeout=15000)
        return self

    @step
    def open_cost_center_filter(self):
        """Open the Cost center dropdown."""
        expect(self.cost_center_filter).to_be_visible(timeout=15000)
        self.cost_center_filter.click()
        expect(self.cost_center_search_input).to_be_visible(timeout=5000)
        return self

    @step
    def close_cost_center_filter(self):
        """Close the Cost center dropdown."""
        self.page.keyboard.press("Escape")
        expect(self.cost_center_search_input).to_be_hidden(timeout=5000)
        return self

    @step
    def search_cost_centers(self, text: str):
        """Replace the text of the dropdown search box."""
        expect(self.cost_center_search_input).to_be_visible(timeout=5000)
        self.cost_center_search_input.fill(text)
        return self

    @step
    def clear_cost_center_search(self):
        """Empty the dropdown search box."""
        return self.search_cost_centers("")

    @step
    def select_cost_center(self, name: str):
        """Check the option of an open dropdown and wait for it to show as checked."""
        option = self._cost_center_option(name)
        expect(option).to_be_visible(timeout=15000)
        option.click()
        expect(option.get_by_role("checkbox")).to_be_checked()
        return self

    @step
    def deselect_cost_center(self, name: str):
        """Uncheck the option of an open dropdown and wait for it to show as unchecked."""
        option = self._cost_center_option(name)
        expect(option).to_be_visible(timeout=15000)
        option.click()
        expect(option.get_by_role("checkbox")).not_to_be_checked()
        return self

    @step
    def filter_by_cost_centers(self, names: list[str], cost_center_ids: list):
        """Open the filter, search for and check each cost center, close the filter, and
        wait for the list request that carries exactly these ids."""
        with self.page.expect_request(self._is_list_request_for(cost_center_ids)):
            self.open_cost_center_filter()
            for name in names:
                self.search_cost_centers(name)
                self.select_cost_center(name)
            self.close_cost_center_filter()
        return self

    @step
    def remove_cost_center_from_filter(self, name: str, remaining_ids: list):
        """Open the filter, uncheck one cost center, close the filter, and wait for the
        list request that carries exactly the remaining ids."""
        with self.page.expect_request(self._is_list_request_for(remaining_ids)):
            self.open_cost_center_filter()
            self.search_cost_centers(name)
            self.deselect_cost_center(name)
            self.close_cost_center_filter()
        return self

    @step
    def clear_cost_center_filter(self):
        """Click the clear (cross) control and wait for a list request without any
        `cost_center_ids` parameter."""
        with self.page.expect_request(self._is_list_request_for([])):
            expect(self.cost_center_clear_button).to_be_visible(timeout=5000)
            self.cost_center_clear_button.click()
        return self

    @step
    def should_see_search_and_budget_filters(self):
        """Verify the Search box and the Budgets / Budget category filters (shown with their
        'All ...' placeholders while nothing is selected) are in the filter row."""
        expect(self.search_input).to_be_visible(timeout=15000)
        expect(
            self._dropdown_label("budget-assignment-filter", "All projects")
        ).to_be_visible()
        expect(
            self._dropdown_label("budget-category-filter", "All categories")
        ).to_be_visible()
        return self

    # ── Budget category filter and Budgets column ─────────────────────────────
    # FE: src/pages/settings/administration/projectsManagement/ProjectsManagementFull.tsx
    #     src/pages/settings/administration/components/BudgetSpendCell.tsx
    # A single-select dropdown (PrimeReact, options rendered in a body-level overlay). There
    # is no clear button: choosing 'All categories' clears it. The Budgets cell has no test
    # ids: a 'Total' row first, then one row per category, each `$<spend> / $<hard limit>`
    # (en-US, 2 decimals, thousands separators; spend is '-' while absent).

    @property
    def budget_category_filter(self):
        """The Budget category dropdown (a DIV with an id, not a test id)."""
        return self.page.locator("#budget-category-filter")

    def _budget_category_option(self, label: str):
        """The option of the open Budget category overlay with this label."""
        return self.page.get_by_role("option", name=label, exact=True)

    def _is_list_request_for_budget_category(self, label: str):
        """Predicate: a project list request carrying the `budget_category` of this option
        label, or none at all for 'All categories'."""
        expected = (
            []
            if label == ALL_BUDGET_CATEGORIES
            else [BUDGET_CATEGORY_QUERY_VALUES[label]]
        )
        return lambda request: (
            self._is_projects_list_request(request)
            and parse_qs(urlparse(request.url).query).get("budget_category", [])
            == expected
        )

    def _budgets_column_index(self) -> int:
        """Zero-based position of the 'Budgets' column, read from the table header."""
        index = self.project_table.locator("thead th").evaluate_all(
            "els => els.findIndex(e => e.textContent.trim() === 'Budgets')"
        )
        assert index >= 0, "The projects table has no 'Budgets' column header"
        return index

    def _budgets_cell(self, project_name: str):
        """The cell of the 'Budgets' column in a project row."""
        return (
            self._project_row_by_name(project_name)
            .locator("td")
            .nth(self._budgets_column_index())
        )

    def _budget_row(self, project_name: str, label: str):
        """The row of a Budgets cell whose label is `label` ('Total', 'Platform', ...)."""
        return (
            self._budgets_cell(project_name)
            .get_by_text(label, exact=True)
            .locator("xpath=..")
        )

    @step
    def select_budget_category(self, label: str):
        """Open the Budget category dropdown, pick the option, and wait for the list request
        that carries that category (none for 'All categories') and for the shown label."""
        expect(self.budget_category_filter).to_be_visible(timeout=15000)
        with self.page.expect_request(self._is_list_request_for_budget_category(label)):
            self.budget_category_filter.click()
            option = self._budget_category_option(label)
            expect(option).to_be_visible(timeout=5000)
            option.click()
        expect(self._dropdown_label("budget-category-filter", label)).to_be_visible(
            timeout=5000
        )
        return self

    @step
    def clear_budget_category_filter(self):
        """Clear the Budget category filter by choosing 'All categories'."""
        return self.select_budget_category(ALL_BUDGET_CATEGORIES)

    @step
    def should_show_budget_rows(self, project_name: str, hard_limits: dict):
        """Verify the project's Budgets cell holds a row for each label of `hard_limits`
        ('Total' and the categories) showing `$<spend> / $<hard limit>` with that hard limit
        formatted as the page does. The spend is not asserted: it is `-` or `$0.00` for a
        project that has made no request."""
        for label, hard_limit in hard_limits.items():
            limit_text = re.escape(f"${hard_limit:,.2f}")
            expect(self._budget_row(project_name, label)).to_have_text(
                re.compile(
                    rf"^{re.escape(label)}\s*(\$[\d,]+\.\d{{2}}|-)\s*/\s*{limit_text}$"
                ),
                timeout=15000,
            )
        return self

    @step
    def should_find_no_project_named(self, project_name: str):
        """Search for the name and verify the list shows its 'No data available' state and
        no row of that project. Meaningful next to a positive control listed under the same
        filter."""
        self.search_for(project_name)
        expect(self._no_data_cell).to_be_visible(timeout=15000)
        expect(self._project_row_by_name(project_name)).to_have_count(0)
        return self

    @step
    def should_see_cost_center_filter(self):
        """Verify the Cost center multi-select is shown with its label and its
        'All cost centers' placeholder."""
        expect(self.cost_center_filter).to_be_visible(timeout=15000)
        expect(self.cost_center_filter_combobox).to_be_visible()
        expect(self.cost_center_filter).to_contain_text(COST_CENTER_PLACEHOLDER)
        return self

    @step
    def should_offer_cost_center_option(self, name: str):
        """Verify the open dropdown lists the cost center."""
        expect(self._cost_center_option(name)).to_be_visible(timeout=15000)
        return self

    @step
    def should_not_offer_cost_center_option(self, name: str):
        """Verify the open dropdown does not list the cost center."""
        expect(self._cost_center_option(name)).to_have_count(0, timeout=15000)
        return self

    @step
    def should_see_no_cost_center_match_message(self):
        """Verify the open dropdown shows the empty-search message and no options."""
        expect(self._no_cost_center_match_message).to_be_visible(timeout=15000)
        expect(self._cost_center_panel).to_be_visible()
        expect(self._cost_center_panel.get_by_role("option")).to_have_count(0)
        return self

    @step
    def should_show_selected_cost_centers(self, names: list[str]):
        """Verify the filter input shows the selected names as comma-separated text, in
        either order (the order is the component's, not the selection's)."""
        joined = "|".join(
            ", ".join(re.escape(name) for name in order)
            for order in permutations(names)
        )
        expect(self.cost_center_filter).to_contain_text(
            re.compile(joined), timeout=15000
        )
        return self

    @step
    def should_show_no_cost_center_selected(self):
        """Verify the filter shows its 'All cost centers' placeholder: nothing is selected."""
        expect(self.cost_center_filter).to_contain_text(
            COST_CENTER_PLACEHOLDER, timeout=15000
        )
        expect(self.cost_center_clear_button).to_have_count(0)
        return self

    @step
    def should_list_only_projects(self, project_names: list[str]):
        """Verify the table holds exactly these projects, one row each."""
        expect(self.project_rows).to_have_count(len(project_names), timeout=15000)
        for project_name in project_names:
            expect(self._project_row_by_name(project_name)).to_be_visible()
        return self

    @step
    def should_list_more_than(self, count: int):
        """Verify the table holds more than `count` project rows."""
        expect(self.project_rows.nth(count)).to_be_visible(timeout=15000)
        expect(self._no_data_cell).to_have_count(0)
        return self

    @step
    def should_see_projects_listed(self):
        """Verify the table loaded and holds projects, not its empty state."""
        expect(self.project_table).to_be_visible(timeout=15000)
        expect(self._no_data_cell).to_have_count(0, timeout=15000)
        expect(self.project_rows.first).to_be_visible(timeout=15000)
        return self

    # ── Arrival from the Cost centers list ────────────────────────────────────
    # The project-count badge of a cost center row links here with `?cost_center_ids=<id>`;
    # the filter is applied from the URL on load, with no manual selection.

    @step
    def should_be_open(self):
        """Verify the Projects management page is shown."""
        expect(self.page_heading).to_be_visible(timeout=15000)
        return self

    @step
    def should_have_cost_center_in_url(self, cost_center_id):
        """Verify the page URL carries `cost_center_ids=<id>`."""
        expect(self.page).to_have_url(
            re.compile(
                rf"{re.escape(self.PATH)}\?(.*&)?cost_center_ids={re.escape(str(cost_center_id))}(&|$)"
            ),
            timeout=15000,
        )
        return self

    @step
    def should_not_have_cost_center_in_url(self):
        """Verify the page URL carries no `cost_center_ids` parameter."""
        expect(self.page).not_to_have_url(re.compile(r"cost_center_ids"), timeout=15000)
        return self

    @step
    def should_show_empty_project_list_without_error(self):
        """Verify the table shows its 'No data available' state and the page content shows no alert.

        An installation can show an app-level banner, also an alert, outside the page content.
        """
        expect(self._no_data_cell).to_be_visible(timeout=15000)
        expect(self.page.get_by_role("main").get_by_role("alert")).to_have_count(0)
        return self

    @step
    def should_list_cost_center_projects(self, project_names: list[str]):
        """Verify the table holds exactly the projects of a cost center, or, for a cost
        center without projects, shows its empty state and no alert."""
        if project_names:
            return self.should_list_only_projects(project_names)
        return self.should_show_empty_project_list_without_error()

    # ── AI Attribution column and filter ──────────────────────────────────────
    # FE: src/pages/settings/administration/projectsManagement/ProjectsManagementFull.tsx
    # The column shows 'Enabled' / 'Disabled', or an 'N/A' button with an access tooltip when the
    # list row carries no status for the viewer. The single-select filter `#ai-attribution-filter`
    # offers 'All projects' and 'AI Attribution enabled' (sent as `cli_analytics_enabled=true`
    # from page 0) and is kept in the stored project filters.

    AI_ATTRIBUTION_COLUMN = "AI Attribution"
    AI_ATTRIBUTION_ENABLED_OPTION = "AI Attribution enabled"
    ALL_PROJECTS_OPTION = "All projects"
    AI_ATTRIBUTION_NO_ACCESS_TOOLTIP = "You don't have access to this setting"

    @property
    def ai_attribution_column_header(self):
        """'AI Attribution' column header of the projects table."""
        return self.page.get_by_role(
            "columnheader", name=self.AI_ATTRIBUTION_COLUMN, exact=True
        )

    @property
    def ai_attribution_filter(self):
        """Root of the AI Attribution single-select (`#ai-attribution-filter`); click it to open."""
        return self.page.locator("#ai-attribution-filter")

    @property
    def ai_attribution_filter_value(self):
        """The label of the AI Attribution filter: the option currently selected."""
        return self.ai_attribution_filter.locator("span.p-dropdown-label")

    def _ai_attribution_option(self, label: str):
        """The visible option of the open AI Attribution panel. `[role=option]` also matches
        the hidden native <option> elements, so the visible <p> of the panel is used."""
        return self.page.locator(f'p:text-is("{label}"):visible')

    def _ai_attribution_column_index(self) -> int:
        """Zero-based position of the 'AI Attribution' column, read from the table header.

        The header is awaited first: right after a filter request the table can still be
        loading or re-rendering without its `thead`, and the index read is not retried."""
        expect(self.ai_attribution_column_header).to_be_visible(timeout=15000)
        index = self.project_table.locator("thead th").evaluate_all(
            "(els, title) => els.findIndex(e => e.textContent.trim() === title)",
            self.AI_ATTRIBUTION_COLUMN,
        )
        assert index >= 0, "The projects table has no 'AI Attribution' column header"
        return index

    @property
    def _ai_attribution_cells(self):
        """The AI Attribution cell of every listed row (`td:nth-child` of the header's position)."""
        return self.project_rows.locator(
            f"td:nth-child({self._ai_attribution_column_index() + 1})"
        )

    def _ai_attribution_cell(self, project_name: str):
        """The AI Attribution cell of a project row."""
        return (
            self._project_row_by_name(project_name)
            .locator("td")
            .nth(self._ai_attribution_column_index())
        )

    def _ai_attribution_no_access_button(self, project_name: str):
        """The 'N/A' button of a row whose status the viewer may not see."""
        return self._ai_attribution_cell(project_name).get_by_role(
            "button",
            name=f"N/A. {self.AI_ATTRIBUTION_NO_ACCESS_TOOLTIP}",
            exact=True,
        )

    @staticmethod
    def _requested_query(request) -> dict:
        return parse_qs(urlparse(request.url).query)

    def _is_list_request_with_ai_attribution(self, enabled: bool):
        """Predicate: a project list request from the first page that carries
        `cli_analytics_enabled=true` (enabled) or no `cli_analytics_enabled` at all (and, when
        the page object typed a search term, that same term). A request of another list
        load (a debounced earlier search, a project switcher) must not satisfy it."""

        def matches(request) -> bool:
            if not self._is_projects_list_request(request):
                return False
            query = self._requested_query(request)
            if enabled:
                return query.get("cli_analytics_enabled") == ["true"] and query.get(
                    "page"
                ) == ["0"]
            return (
                "cli_analytics_enabled" not in query
                and query.get("page") == ["0"]
                and (
                    self._search_term is None
                    or query.get("search") == [self._search_term]
                )
            )

        return matches

    @step
    def choose_ai_attribution_filter(self, label: str, enabled: bool):
        """Open the AI Attribution filter, choose the option and wait for the list request it
        sends: `cli_analytics_enabled=true` from page 0 when `enabled`, none otherwise."""
        with self.page.expect_request(
            self._is_list_request_with_ai_attribution(enabled)
        ):
            expect(self.ai_attribution_filter).to_be_visible(timeout=15000)
            self.ai_attribution_filter.click()
            option = self._ai_attribution_option(label)
            expect(option).to_be_visible(timeout=5000)
            option.click()
        return self

    @step
    def filter_by_ai_attribution_enabled(self):
        """Choose 'AI Attribution enabled' in the filter."""
        return self.choose_ai_attribution_filter(
            self.AI_ATTRIBUTION_ENABLED_OPTION, enabled=True
        )

    @step
    def show_all_projects_in_ai_attribution_filter(self):
        """Choose 'All projects' in the AI Attribution filter."""
        return self.choose_ai_attribution_filter(
            self.ALL_PROJECTS_OPTION, enabled=False
        )

    @step
    def return_to_list_with_ai_attribution_filter_applied(self):
        """Open the list page again and wait for the list request that carries
        `cli_analytics_enabled=true`, sent from the stored filter without any selection."""
        with self.page.expect_request(self._is_list_request_with_ai_attribution(True)):
            self.navigate_to()
        return self

    @step
    def should_see_ai_attribution_column(self):
        """Verify the table has the 'AI Attribution' column header."""
        expect(self.ai_attribution_column_header).to_be_visible(timeout=15000)
        return self

    @step
    def should_see_ai_attribution_filter(self, selected: str):
        """Verify the AI Attribution filter is shown and has `selected` as its current option."""
        expect(self.ai_attribution_filter).to_be_visible(timeout=15000)
        expect(self.ai_attribution_filter_value).to_have_text(selected, timeout=15000)
        return self

    @step
    def should_show_ai_attribution(self, project_name: str, status: str):
        """Verify the project's AI Attribution cell reads `status` ('Enabled' or 'Disabled')."""
        expect(self._ai_attribution_cell(project_name)).to_have_text(
            status, timeout=15000
        )
        return self

    @step
    def should_show_ai_attribution_not_available(self, project_name: str):
        """Verify the project's AI Attribution cell is the 'N/A' button with the access tooltip
        and shows neither 'Enabled' nor 'Disabled'."""
        cell = self._ai_attribution_cell(project_name)
        button = self._ai_attribution_no_access_button(project_name)
        expect(button).to_be_visible(timeout=15000)
        expect(button).to_have_text("N/A")
        expect(button).to_have_attribute(
            "data-tooltip-content", self.AI_ATTRIBUTION_NO_ACCESS_TOOLTIP
        )
        expect(cell).not_to_contain_text("Enabled")
        expect(cell).not_to_contain_text("Disabled")
        return self

    @step
    def should_list_only_ai_attribution(self, status: str):
        """Verify the table lists rows and every one of them reads `status` in the AI
        Attribution column ('Enabled' or 'Disabled')."""
        expect(self._ai_attribution_cells.first).to_be_visible(timeout=15000)
        expect(self._ai_attribution_cells.filter(has_not_text=status)).to_have_count(
            0, timeout=15000
        )
        return self
