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

"""Page object for the MCPs catalog management page (Settings > Administration).

URL: /settings/administration/mcps

Selectors come from the codemie-ui sources (route in src/router.tsx, row menu in
NavigationMore.tsx, columns in MCPManagementPage.tsx) and the MCP clone
change analysis (Clone menu item, "Clone MCP Server" dialog, "Clone Server"
button, "Name is required" message) and from the MCPServerModal / MCPServerDetails
components (Add/Edit MCP Server dialog, environment variable rows, details panel). They
have not been checked against a browser walk. The search box, its Clear search button,
the no-match empty state and the numbered pager buttons were checked against a browser walk;
the list error banner (test id ``mcp-list-error``) and its Retry button come from
MCPManagementPage.tsx and TableLoadErrorBanner.tsx.
"""

import re
from urllib.parse import parse_qs, urlparse

from hamcrest import assert_that, contains_string, equal_to, has_entry
from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.test_data.mcp_catalog_search_test_data import (
    LIST_ERROR_TITLE,
    NO_MATCH_MESSAGE,
)
from codemie_test_harness.tests.ui.test_data.mcp_catalog_test_data import (
    CatalogServerFormData,
)

_URL = "/settings/administration/mcps"


def _is_list_url(url: str) -> bool:
    """URL of the catalogue list request (``.../v1/mcp-configs``), not of a single config."""
    return urlparse(url).path.rstrip("/").endswith("/v1/mcp-configs")


class McpManagementPage(BasePage):
    """Page object for Settings -> Administration -> MCPs catalog management."""

    # PUT request captured by submit_update(); read by should_have_sent_empty_env_vars().
    last_update_request = None
    # List request captured by open_keeping_list_request() / sort_by_assignments() /
    # sort_by_name(); read by should_have_requested_sort() / should_have_requested_name_sort().
    last_list_request = None
    # Response of the last list load this page object waited for (search, clear search,
    # Next page, Retry, a sort header click, reload_catalog); server_names_across_pages()
    # waits until the rows show its names.
    last_list_response = None

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def add_server_button(self):
        """'Add MCP Server' button in the page header."""
        return self.page.get_by_role("button", name="Add MCP Server")

    def server_name_button(self, name: str):
        """Name cell of the list row for the MCP server called ``name``."""
        return self.page.get_by_role("button", name=name, exact=True)

    def row_actions_button(self, name: str):
        """Row 'More options' button; its accessible name is 'More options <server name>'."""
        return self.page.get_by_role("button", name=f"More options {name}", exact=True)

    @property
    def clone_menu_item(self):
        """'Clone' item of the opened row actions menu."""
        return self.page.get_by_role("menuitem", name="Clone", exact=True)

    @property
    def clone_dialog(self):
        """'Clone MCP Server' dialog."""
        return self.page.get_by_role("dialog", name="Clone MCP Server")

    @property
    def clone_name_input(self):
        """'Name' field of the clone dialog."""
        return self.clone_dialog.get_by_role("textbox", name=re.compile(r"^Name\b"))

    @property
    def clone_documentation_link_input(self):
        """'Link to MCP documentation' field of the clone dialog."""
        return self.clone_dialog.get_by_role(
            "textbox", name=re.compile("Link to MCP documentation")
        )

    @property
    def clone_server_button(self):
        """'Clone Server' submit button of the clone dialog."""
        return self.clone_dialog.get_by_role("button", name="Clone Server")

    @property
    def name_required_error(self):
        """'Name is required' validation message inside the clone dialog."""
        return self.clone_dialog.get_by_text("Name is required")

    @property
    def per_page_100_option(self):
        """'100 items' option of the per-page dropdown."""
        return self.page.get_by_role("option", name="100 items")

    @property
    def edit_menu_item(self):
        """'Edit' item of the opened row actions menu."""
        return self.page.get_by_role("menuitem", name="Edit", exact=True)

    @property
    def add_dialog(self):
        """'Add MCP Server' dialog."""
        return self.page.get_by_role("dialog", name="Add MCP Server")

    @property
    def edit_dialog(self):
        """'Edit MCP Server' dialog."""
        return self.page.get_by_role("dialog", name="Edit MCP Server")

    @property
    def _server_dialog(self):
        """Whichever of the Add / Edit MCP Server dialogs is open."""
        return self.page.get_by_role("dialog").filter(
            has=self.page.get_by_placeholder("Server Name")
        )

    @property
    def dialog_name_input(self):
        """'Name' field of the Add/Edit MCP Server dialog."""
        return self._server_dialog.get_by_placeholder("Server Name")

    @property
    def dialog_description_input(self):
        """'Description' field of the Add/Edit MCP Server dialog."""
        return self._server_dialog.get_by_placeholder(
            "Describe what this MCP server does"
        )

    @property
    def dialog_documentation_link_input(self):
        """'Link to MCP documentation' field of the Add/Edit MCP Server dialog."""
        return self._server_dialog.get_by_placeholder("https://example.com/docs")

    @property
    def dialog_source_link_input(self):
        """'Link to Source code' field of the Add/Edit MCP Server dialog."""
        return self._server_dialog.get_by_placeholder("https://github.com/user/repo")

    @property
    def dialog_config_json_input(self):
        """'Configuration JSON' field of the Add/Edit MCP Server dialog."""
        return self._server_dialog.get_by_role(
            "textbox", name=re.compile("Configuration JSON")
        )

    @property
    def add_variable_button(self):
        """'Add Variable' button of the Environment Variables section."""
        return self._server_dialog.get_by_role("button", name="Add Variable")

    @property
    def remove_variable_buttons(self):
        """One 'Remove variable' button per environment variable row in the dialog."""
        return self._server_dialog.get_by_role("button", name="Remove variable")

    @property
    def variable_name_inputs(self):
        """'VARIABLE_NAME' field of every environment variable row in the dialog."""
        return self._server_dialog.get_by_placeholder("VARIABLE_NAME")

    @property
    def variable_description_inputs(self):
        """Description field of every environment variable row in the dialog."""
        return self._server_dialog.get_by_placeholder("Description", exact=True)

    @property
    def no_variables_in_dialog_text(self):
        """Empty-state text of the dialog's Environment Variables section."""
        return self._server_dialog.get_by_text("No environment variables defined")

    @property
    def create_server_button(self):
        """'Create Server Configuration' submit button of the Add MCP Server dialog."""
        return self.add_dialog.get_by_role("button", name="Create Server Configuration")

    @property
    def update_server_button(self):
        """'Update Server' submit button of the Edit MCP Server dialog."""
        return self.edit_dialog.get_by_role("button", name="Update Server")

    @property
    def dialog_cancel_button(self):
        """'Cancel' button of the Add/Edit MCP Server dialog."""
        return self._server_dialog.get_by_role("button", name="Cancel")

    @property
    def details_close_button(self):
        """'Close details' button of the details side panel."""
        return self.page.get_by_role("button", name="Close details")

    def details_heading(self, name: str):
        """Server name heading of the details side panel."""
        return self.page.get_by_role("heading", name=name, level=2)

    @property
    def details_variables_heading(self):
        """'Variables (N)' / 'Variables' heading of the details side panel."""
        return self.page.get_by_role("heading", name=re.compile(r"^Variables\b"))

    @property
    def details_no_variables_text(self):
        """'No variables configured' text of the details side panel."""
        return self.page.get_by_text("No variables configured", exact=True)

    @property
    def details_variables_overview_value(self):
        """Overview 'Variables' value of the details panel ('N variables' or 'No variables')."""
        return self.page.get_by_text(re.compile(r"^(\d+ variables|No variables)$"))

    @property
    def details_updated_label(self):
        """'Updated:' label of the details panel's Timestamps section."""
        return self.page.get_by_text("Updated:", exact=True)

    def details_variable_name(self, variable_name: str):
        """Variable card of the details side panel, found by the variable name."""
        return self.page.get_by_text(variable_name, exact=True)

    @property
    def data_rows(self):
        """List rows of real servers; the empty-state placeholder row has no actions button."""
        return self.page.locator("tbody tr").filter(
            has=self.page.get_by_role("button", name=re.compile(r"^More options "))
        )

    def server_row(self, name: str):
        """List row of the MCP server called ``name``."""
        return self.page.locator("tbody tr").filter(has=self.server_name_button(name))

    def row_count_badge(self, name: str, badge: str):
        """Assignments count badge (``Assistants`` / ``Skills`` / ``Workflows``) of a row.

        A link whose accessible name is the badge tooltip, ``"<badge>: <note>"``.
        """
        return self.server_row(name).get_by_role(
            "link", name=re.compile(rf"^{re.escape(badge)}:")
        )

    @property
    def details_linked_resources(self):
        """'Linked resources' property of the details panel's USAGE section."""
        return self.page.get_by_text(re.compile(r"^Linked resources:?$")).locator(
            "xpath=.."
        )

    def details_count_badge(self, badge: str):
        """Count badge of the details panel's 'Linked resources'."""
        return self.details_linked_resources.get_by_role(
            "link", name=re.compile(rf"^{re.escape(badge)}:")
        )

    @property
    def tooltip(self):
        """The tooltip currently shown."""
        return self.page.get_by_role("tooltip")

    @property
    def next_page_button(self):
        """'Next page' button of the list pagination."""
        return self.page.get_by_role("button", name="Next page")

    @property
    def assignments_sort_button(self):
        """Sortable 'Assignments' column header."""
        return self.page.locator("th").get_by_role("button", name="Assignments")

    @property
    def name_sort_button(self):
        """Sortable 'Name' column header; clicks cycle the name sort asc -> desc -> none -> asc,
        and a click while another column sorts the list starts at asc."""
        return self.page.locator("th").get_by_role("button", name="Name", exact=True)

    @property
    def delete_menu_item(self):
        """'Delete' item of the opened row actions menu."""
        return self.page.get_by_role("menuitem", name="Delete", exact=True)

    @property
    def delete_dialog(self):
        """'Delete MCP Server?' confirmation dialog."""
        return self.page.get_by_role("dialog").filter(has_text="Delete MCP Server?")

    def rows_named_with(self, prefix: str):
        """Name buttons of the rows whose server name starts with ``prefix``, in list order."""
        return self.page.locator("tbody tr").get_by_role(
            "button", name=re.compile(rf"^{re.escape(prefix)}")
        )

    @property
    def search_input(self):
        """'Search' box above the catalog table; the list follows it after a debounce."""
        return self.page.get_by_role("textbox", name="Search", exact=True)

    @property
    def clear_search_button(self):
        """'Clear search' button inside the search box, shown while it holds text."""
        return self.page.get_by_role("button", name="Clear search", exact=True)

    @property
    def no_match_message(self):
        """Table empty state shown when a search matches no MCP server."""
        return self.page.locator("tbody").get_by_text(NO_MATCH_MESSAGE, exact=True)

    @property
    def list_error_banner(self):
        """Banner shown above the table when the list request failed."""
        return self.page.get_by_test_id("mcp-list-error")

    @property
    def retry_button(self):
        """'Retry' button of the list error banner; it repeats the failed list request."""
        return self.list_error_banner.get_by_role("button", name="Retry", exact=True)

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def navigate_to(self):
        """Open the MCPs catalog management page."""
        self.page.goto(_URL)
        expect(self.add_server_button).to_be_visible(timeout=15000)
        return self

    @step
    def open_keeping_list_request(self):
        """Open the MCPs page and keep the list request it sends on mount."""
        with self.page.expect_request(self._is_list_request) as request_info:
            self.page.goto(_URL)
        self.last_list_request = request_info.value
        expect(self.add_server_button).to_be_visible(timeout=15000)
        return self

    @step
    def open_without_waiting_for_content(self):
        """Open the MCPs page URL without expecting the admin header to render."""
        self.page.goto(_URL)
        return self

    @step
    def should_see_not_found(self):
        """Assert the MCPs page is not available to the current user."""
        expect(self.page.get_by_text("Not found", exact=True)).to_be_visible(
            timeout=15000
        )
        expect(self.add_server_button).to_have_count(0)
        return self

    @step
    def show_100_items_per_page(self):
        """Switch the list to 100 rows per page so a freshly created row is on the page."""
        self.show_per_page_dropdown.click()
        self.per_page_100_option.click()
        return self

    @step
    def open_row_actions_menu(self, server_name: str):
        """Open the actions menu of the ``server_name`` row.

        The row menu closes itself on any ancestor scroll (floating-ui ``useDismiss``).
        Clicking a row below the fold makes Playwright scroll it into view and the
        scroll event closes the menu right after it opens. So the row is scrolled into
        view first and two animation frames are flushed to let the scroll events fire
        before the click.
        """
        actions_button = self.row_actions_button(server_name)
        actions_button.scroll_into_view_if_needed()
        self.page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )
        actions_button.click()
        expect(actions_button).to_have_attribute("aria-expanded", "true")
        return self

    @step
    def reload_catalog(self):
        """Reload the page so the list shows what the backend stored, with all rows on one page."""
        # The table shows the list loaded with per_page=100 (mcp.ts indexConfigs sends
        # per_page): the reload's own request when the page size is kept, else the one sent
        # by choosing 100 per page.
        with self.page.expect_response(
            lambda response: self._is_list_request(response.request)
            and parse_qs(urlparse(response.url).query).get("per_page") == ["100"]
        ) as response_info:
            self.page.reload()
            expect(self.add_server_button).to_be_visible(timeout=15000)
            self.show_100_items_per_page()
        self.last_list_response = response_info.value
        return self

    @step
    def open_add_server_dialog(self):
        """Click 'Add MCP Server'."""
        self.add_server_button.click()
        return self

    @step
    def fill_server_form(self, server: CatalogServerFormData):
        """Fill the required fields of the Add MCP Server dialog."""
        self.dialog_name_input.fill(server.name)
        self.dialog_description_input.fill(server.description)
        self.dialog_documentation_link_input.fill(server.documentation_url)
        self.dialog_source_link_input.fill(server.source_url)
        self.dialog_config_json_input.fill(server.config_json)
        return self

    @step
    def add_environment_variable(self, name: str, description: str):
        """Add one environment variable row to the open dialog and fill it."""
        self.add_variable_button.click()
        self.variable_name_inputs.last.fill(name)
        self.variable_description_inputs.last.fill(description)
        return self

    @step
    def remove_environment_variable(self):
        """Click 'Remove variable' on the first environment variable row."""
        self.remove_variable_buttons.first.click()
        return self

    @step
    def submit_create(self):
        """Click 'Create Server Configuration'."""
        self.create_server_button.click()
        return self

    @step
    def submit_update(self):
        """Click 'Update Server' and keep the PUT request the page sends."""
        with self.page.expect_request(
            lambda request: request.method == "PUT" and "mcp-configs" in request.url
        ) as request_info:
            self.update_server_button.click()
        self.last_update_request = request_info.value
        return self

    @step
    def open_edit_dialog(self, server_name: str):
        """Choose Edit from the actions menu of the ``server_name`` row."""
        self.open_row_actions_menu(server_name)
        self.edit_menu_item.click()
        return self

    @step
    def open_details(self, server_name: str):
        """Click the name of the ``server_name`` row to open its details side panel."""
        self.server_name_button(server_name).click()
        expect(self.details_heading(server_name)).to_be_visible(timeout=10000)
        return self

    @step
    def close_details(self, server_name: str):
        """Close the details side panel; it overlays the list rows and blocks clicks on them."""
        self.details_close_button.click()
        expect(self.details_heading(server_name)).to_be_hidden(timeout=10000)
        return self

    @step
    def cancel_dialog(self):
        """Click 'Cancel' in the open Add/Edit MCP Server dialog."""
        self.dialog_cancel_button.click()
        return self

    @step
    def go_to_page_with_server(self, server_name: str):
        """Search the list for ``server_name`` so its row is shown on the first page.

        The list is in name order and other tests on the shared stand add and remove
        servers, so the row's page is not fixed; the search box narrows the list to it.
        """
        self.search(server_name)
        expect(self.server_name_button(server_name)).to_be_visible(timeout=15000)
        return self

    def _is_list_request_with_search(self, search):
        """Matcher for the list request sent for ``search``; ``None`` means no search param."""
        expected = [search] if search else None

        def matches(request) -> bool:
            query = parse_qs(urlparse(request.url).query)
            return self._is_list_request(request) and query.get("search") == expected

        return matches

    @step
    def search(self, text: str):
        """Type ``text`` into the search box and wait for the list loaded for it.

        The box applies its text after a debounce pause, with no Enter, and the page then
        requests the list with ``search=<text>``.
        """
        with self.page.expect_response(
            lambda response: self._is_list_request_with_search(text)(response.request)
        ) as response_info:
            self.search_input.fill(text)
        self.last_list_response = response_info.value
        return self

    @step
    def clear_search(self):
        """Click 'Clear search' and wait for the list loaded without a search."""
        with self.page.expect_response(
            lambda response: self._is_list_request_with_search(None)(response.request)
        ) as response_info:
            self.clear_search_button.click()
        self.last_list_response = response_info.value
        return self

    @step
    def go_to_next_page(self):
        """Click 'Next page' and wait for the list request of that page."""
        with self.page.expect_response(
            lambda response: self._is_list_request(response.request)
        ) as response_info:
            self.pagination_next_button.click()
        self.last_list_response = response_info.value
        return self

    @step
    def fail_list_requests(self):
        """Make every catalogue list request fail at the network level until restored."""
        self.page.route(_is_list_url, lambda route: route.abort("failed"))
        return self

    @step
    def restore_list_requests(self):
        """Let the catalogue list requests reach the backend again."""
        self.page.unroute(_is_list_url)
        return self

    @step
    def search_while_list_fails(self, text: str):
        """Type ``text`` into the search box and wait until its list request was sent.

        Used while ``fail_list_requests`` is active: the request never gets a response.
        """
        with self.page.expect_request(self._is_list_request_with_search(text)):
            self.search_input.fill(text)
        return self

    @step
    def retry_list_load(self):
        """Click 'Retry' in the list error banner and keep the list request it sends."""
        with self.page.expect_response(
            lambda response: self._is_list_request(response.request)
        ) as response_info:
            self.retry_button.click()
        self.last_list_response = response_info.value
        self.last_list_request = response_info.value.request
        return self

    @step
    def hover_count_badge(self, server_name: str, badge: str):
        """Hover a row's count badge so its tooltip opens."""
        self.row_count_badge(server_name, badge).hover()
        return self

    @step
    def click_count_badge(self, server_name: str, badge: str):
        """Click a row's count badge; it opens the list filtered by that server."""
        self.row_count_badge(server_name, badge).click()
        return self

    @step
    def open_delete_dialog(self, server_name: str):
        """Choose Delete from the actions menu of the ``server_name`` row."""
        self.open_row_actions_menu(server_name)
        self.delete_menu_item.click()
        expect(self.delete_dialog).to_be_visible(timeout=10000)
        return self

    @step
    def confirm_delete(self):
        """Click 'Delete' in the confirmation dialog."""
        self.delete_dialog.get_by_role("button", name="Delete", exact=True).click()
        return self

    @step
    def cancel_delete(self):
        """Click 'Cancel' in the confirmation dialog."""
        self.delete_dialog.get_by_role("button", name="Cancel", exact=True).click()
        expect(self.delete_dialog).to_be_hidden(timeout=10000)
        return self

    @step
    def sort_by_assignments(self):
        """Click the 'Assignments' header and keep the list request it sends."""
        return self._click_sort_header(self.assignments_sort_button)

    @step
    def sort_by_name(self):
        """Click the 'Name' header and keep the list request it sends.

        Every click reloads the list from its first page with the next name sort state.
        """
        return self._click_sort_header(self.name_sort_button)

    @staticmethod
    def _is_list_request(request) -> bool:
        """The catalogue list request itself (``GET .../v1/mcp-configs``), not a
        single-config request (``.../v1/mcp-configs/<id>``) sent at the same moment."""
        path = urlparse(request.url).path.rstrip("/")
        return request.method == "GET" and path.endswith("/v1/mcp-configs")

    def _click_sort_header(self, header_button):
        """Click a sort header and keep the list response it loads (and its request)."""
        with self.page.expect_response(
            lambda response: self._is_list_request(response.request)
        ) as response_info:
            header_button.click()
        self.last_list_response = response_info.value
        self.last_list_request = response_info.value.request
        return self

    @step
    def open_clone_dialog(self, server_name: str):
        """Choose Clone from the actions menu of the ``server_name`` row."""
        self.open_row_actions_menu(server_name)
        self.clone_menu_item.click()
        return self

    @step
    def fill_clone_name(self, name: str):
        """Type ``name`` into the Name field of the clone dialog."""
        self.clone_name_input.fill(name)
        return self

    @step
    def submit_clone(self):
        """Click 'Clone Server'."""
        self.clone_server_button.click()
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_see_server_in_list(self, name: str):
        """Assert a list row for ``name`` is shown."""
        expect(self.server_name_button(name)).to_be_visible(timeout=15000)
        return self

    @step
    def should_see_server_count_in_list(self, name: str, count: int):
        """Assert exactly ``count`` list rows are called ``name``."""
        expect(self.server_name_button(name)).to_have_count(count)
        return self

    @step
    def should_see_server_dialog_closed(self):
        """Assert neither the Add nor the Edit MCP Server dialog is open."""
        expect(self.add_dialog).to_be_hidden(timeout=15000)
        expect(self.edit_dialog).to_be_hidden(timeout=15000)
        return self

    @step
    def should_see_edit_dialog(self):
        """Assert the 'Edit MCP Server' dialog is open."""
        expect(self.edit_dialog).to_be_visible(timeout=10000)
        return self

    @step
    def should_see_dialog_environment_variable_count(self, count: int):
        """Assert the dialog lists exactly ``count`` environment variable rows."""
        expect(self.remove_variable_buttons).to_have_count(count)
        expect(self.variable_name_inputs).to_have_count(count)
        return self

    @step
    def should_see_dialog_environment_variable(self, name: str):
        """Assert the dialog's first environment variable row carries ``name``."""
        expect(self.variable_name_inputs.first).to_have_value(name)
        return self

    @step
    def should_see_no_environment_variables_in_dialog(self):
        """Assert the dialog shows its 'No environment variables defined' empty state."""
        expect(self.no_variables_in_dialog_text).to_be_visible()
        return self

    @step
    def should_have_sent_empty_env_vars(self):
        """Assert the captured update request body carries ``required_env_vars: []``."""
        assert_that(
            self.last_update_request.post_data_json,
            has_entry("required_env_vars", []),
            "The update request must send an empty required_env_vars list, "
            "not omit the key",
        )
        return self

    @step
    def should_see_details_variable_count(self, count: int):
        """Assert the details panel's Overview shows ``count`` variables."""
        expected = f"{count} variables" if count else "No variables"
        expect(self.details_variables_overview_value).to_have_text(expected)
        return self

    @step
    def should_see_details_variable(self, name: str):
        """Assert the details panel lists the variable ``name``."""
        expect(self.details_variable_name(name)).to_have_count(1)
        return self

    @step
    def should_not_see_details_variable(self, name: str):
        """Assert the details panel does not list the variable ``name``."""
        expect(self.details_variable_name(name)).to_have_count(0)
        return self

    @step
    def should_see_no_variables_in_details(self):
        """Assert the details panel's Variables section shows its empty state."""
        expect(self.details_variables_heading).to_have_text("Variables")
        expect(self.details_no_variables_text).to_be_visible()
        return self

    @step
    def should_see_details_updated_timestamp(self):
        """Assert the details panel shows an 'Updated:' timestamp (only present once the server was updated)."""
        expect(self.details_updated_label).to_be_visible()
        return self

    @step
    def should_see_clone_dialog(self):
        """Assert the 'Clone MCP Server' dialog is open."""
        expect(self.clone_dialog).to_be_visible(timeout=10000)
        return self

    @step
    def should_not_see_clone_dialog(self):
        """Assert the 'Clone MCP Server' dialog is closed."""
        expect(self.clone_dialog).to_be_hidden(timeout=10000)
        return self

    @step
    def should_have_empty_clone_name(self):
        """Assert the Name field of the clone dialog is empty."""
        expect(self.clone_name_input).to_have_value("")
        return self

    @step
    def should_have_clone_documentation_link(self, url: str):
        """Assert the documentation link field is pre-filled from the source."""
        expect(self.clone_documentation_link_input).to_have_value(url)
        return self

    @step
    def should_see_name_required_error(self):
        """Assert 'Name is required' is shown in the clone dialog."""
        expect(self.name_required_error).to_be_visible()
        return self

    @step
    def should_see_error_toast_with_text(self, text: str):
        """Assert an error toast is shown and its text contains ``text``."""
        self.toast.should_show_error_text(text)
        return self

    @step
    def should_see_row_counts(self, server_name: str, counts: dict):
        """Assert the row's Assistants / Skills / Workflows badges show ``counts``."""
        for badge, count in counts.items():
            expect(self.row_count_badge(server_name, badge)).to_have_text(str(count))
        return self

    @step
    def should_see_count_tooltip(self, badge: str, note: str):
        """Assert the open tooltip reads ``"<badge>: <note>"``."""
        expect(self.tooltip).to_have_text(f"{badge}: {note}", timeout=10000)
        return self

    @step
    def should_see_details_counts(self, counts: dict):
        """Assert the details panel's Linked resources badges show ``counts``."""
        for badge, count in counts.items():
            expect(self.details_count_badge(badge)).to_have_text(str(count))
        return self

    @step
    def should_not_see_text_in_details(self, text: str):
        """Assert ``text`` (e.g. the removed 'Usage Count' row) is nowhere on the page."""
        expect(self.page.get_by_text(text, exact=True)).to_have_count(0)
        return self

    @step
    def should_see_delete_dialog(self):
        """Assert the delete confirmation dialog is still open."""
        expect(self.delete_dialog).to_be_visible()
        return self

    def _wait_for_rows_of_last_list_response(self, prefix: str):
        """Wait until the rows named with ``prefix`` show, in order, the names of the last
        list response (``MCPConfigListResponse.configs[].name``, models/mcp_config.py:403).

        The table re-renders after the response arrives, so the rows of the previous load
        (or the 'No data available' placeholder) can still be on screen; the retrying
        expectation waits for the new ones instead of reading them too early.
        """
        assert self.last_list_response is not None, (
            "no list response captured; load the list through search, a sort header, "
            "Next page or reload_catalog first"
        )
        expected = [
            config["name"]
            for config in self.last_list_response.json()["configs"]
            if config["name"].startswith(prefix)
        ]
        expect(self.rows_named_with(prefix)).to_have_text(expected, timeout=15000)

    def server_names_across_pages(self, prefix: str) -> list:
        """Names starting with ``prefix``, in list order, read from the current page to the
        last one. A sort click and a reload both start the list on its first page.

        Each page is read only after its rows show the names of the list response that
        loaded it.
        """
        self._wait_for_rows_of_last_list_response(prefix)
        names = list(self.rows_named_with(prefix).all_inner_texts())
        while self.next_page_button.count() > 0 and self.next_page_button.is_enabled():
            self.go_to_next_page()
            self._wait_for_rows_of_last_list_response(prefix)
            names.extend(self.rows_named_with(prefix).all_inner_texts())
        return [name.strip() for name in names]

    @step
    def should_list_servers_in_order(self, prefix: str, names: list):
        """Assert the servers named with ``prefix`` appear across all pages in this order."""
        assert_that(self.server_names_across_pages(prefix), equal_to(names))
        return self

    @step
    def should_have_requested_sort(self, direction):
        """Assert the last list request sent ``sort_by_usage=<direction>``, or none."""
        url = self.last_list_request.url
        if direction is None:
            assert_that("sort_by_usage=" in url, equal_to(False), url)
        else:
            assert_that(url, contains_string(f"sort_by_usage={direction}"))
        return self

    @step
    def should_have_requested_name_sort(self, direction):
        """Assert the last list request sent ``sort_by=name&sort_order=<direction>``, or,
        for ``None``, neither ``sort_by`` nor ``sort_order``."""
        url = self.last_list_request.url
        query = parse_qs(urlparse(url).query)
        sort_params = {key: query.get(key) for key in ("sort_by", "sort_order")}
        expected = (
            {"sort_by": None, "sort_order": None}
            if direction is None
            else {"sort_by": ["name"], "sort_order": [direction]}
        )
        assert_that(sort_params, equal_to(expected), url)
        return self

    @step
    def should_see_search_box(self):
        """Assert the empty 'Search' box is shown above the catalog table."""
        expect(self.search_input).to_be_visible(timeout=15000)
        expect(self.search_input).to_have_value("")
        expect(self.search_input).to_have_attribute("placeholder", "Search")
        catalog_table = self.page.locator("table").filter(
            has=self.page.locator("tbody")
        )
        expect(catalog_table).to_be_visible(timeout=15000)
        search_box = self.search_input.bounding_box()
        table = catalog_table.bounding_box()
        assert_that(
            search_box["y"] < table["y"],
            equal_to(True),
            f"search box {search_box} is not above the table {table}",
        )
        return self

    @step
    def should_have_search_text(self, text: str):
        """Assert the search box holds ``text``."""
        expect(self.search_input).to_have_value(text)
        return self

    @step
    def should_not_see_server_in_list(self, name: str):
        """Assert no list row is called ``name``."""
        expect(self.server_name_button(name)).to_have_count(0, timeout=15000)
        return self

    @step
    def should_see_row_count(self, count: int):
        """Assert the current page lists exactly ``count`` servers."""
        expect(self.data_rows).to_have_count(count, timeout=15000)
        return self

    @step
    def should_see_only_rows_named_with(self, prefix: str, count: int):
        """Assert the current page lists exactly ``count`` servers, all named with ``prefix``."""
        expect(self.rows_named_with(prefix)).to_have_count(count, timeout=15000)
        expect(self.data_rows).to_have_count(count, timeout=15000)
        return self

    @step
    def should_see_result_pages(self, count: int):
        """Assert the pager offers exactly ``count`` pages (numbered page buttons)."""
        expect(self.pagination_page_button(count)).to_be_visible(timeout=15000)
        expect(self.pagination_page_button(count + 1)).to_have_count(0)
        return self

    @step
    def should_see_single_result_page(self):
        """Assert the result fits one page: the pager shows no second page and no 'Next page'."""
        expect(self.pagination_page_button(2)).to_be_hidden(timeout=15000)
        expect(self.pagination_next_button).to_be_hidden(timeout=15000)
        return self

    @step
    def should_see_no_match_message(self):
        """Assert the table shows the no-match empty state."""
        expect(self.no_match_message).to_be_visible(timeout=15000)
        return self

    @step
    def should_not_see_no_match_message(self):
        """Assert the no-match empty state is gone."""
        expect(self.no_match_message).to_be_hidden(timeout=15000)
        return self

    @step
    def should_see_list_error(self):
        """Assert the list error banner with its title is shown and the table lists no server."""
        expect(self.list_error_banner).to_be_visible(timeout=15000)
        expect(
            self.list_error_banner.get_by_text(LIST_ERROR_TITLE, exact=True)
        ).to_be_visible()
        expect(self.data_rows).to_have_count(0)
        return self

    @step
    def should_not_see_list_error(self):
        """Assert the list error banner is gone."""
        expect(self.list_error_banner).to_be_hidden(timeout=15000)
        return self

    @step
    def should_have_requested_search(self, text: str):
        """Assert the last kept list request carried ``search=<text>``."""
        query = parse_qs(urlparse(self.last_list_request.url).query)
        assert_that(query, has_entry("search", [text]))
        return self
