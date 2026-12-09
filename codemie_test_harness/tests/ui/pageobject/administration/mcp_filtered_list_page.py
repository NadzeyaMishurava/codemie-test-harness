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

"""Page object for an Assistants, Skills or Workflows list opened filtered by an MCP server.

A count badge on the MCPs page opens ``/assistants/project``, ``/skills/project`` or
``/workflows/all`` with ``?mcp_config_ids=<id>&filters_only=true`` (repeated key; the
bracket form names no server). Selectors come from the recon walk of the assistants list:
the Filters sidebar has a 'Search' textbox, an 'MCP servers' multiselect and 'Clear all'.
"""

import re

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage

_LIST_PATHS = {
    "assistant": "/assistants/project",
    "skill": "/skills/project",
    "workflow": "/workflows/all",
}


class McpFilteredListPage(BasePage):
    """An asset list of one type, as opened from an MCP count badge."""

    def __init__(self, page, asset_type: str):
        super().__init__(page)
        self.path = _LIST_PATHS[asset_type]

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def search_input(self):
        """'Search' textbox of the Filters sidebar."""
        return self.page.get_by_role("textbox", name="Search")

    @property
    def mcp_filter(self):
        """'MCP servers' multiselect of the Filters sidebar."""
        return self.page.get_by_role("combobox", name="MCP servers")

    @property
    def clear_all_button(self):
        """'Clear all' button of the Filters sidebar."""
        return self.page.get_by_role("button", name="Clear all")

    @property
    def marketplace_tab(self):
        """'Marketplace' tab of the assistants sidebar."""
        return self.page.locator("aside").get_by_role("button", name="Marketplace")

    def asset_name(self, name: str):
        """Card title of the asset called ``name``."""
        return self.page.get_by_text(name, exact=True)

    def unknown_server_message(self, text: str):
        """Empty-state text of a list filtered by an unknown MCP id."""
        return self.page.get_by_text(text, exact=True)

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def open_filtered_by(self, config_id: str):
        """Open the list URL filtered by ``config_id`` the way a count badge does."""
        self.page.goto(f"{self.path}?mcp_config_ids={config_id}&filters_only=true")
        self.page.wait_for_load_state("networkidle")
        return self

    @step
    def search(self, text: str):
        """Type ``text`` into the sidebar search."""
        self.search_input.fill(text)
        self.page.keyboard.press("Enter")
        self.page.wait_for_load_state("networkidle")
        return self

    @step
    def clear_all_filters(self):
        """Click 'Clear all' in the Filters sidebar."""
        self.clear_all_button.click()
        self.page.wait_for_load_state("networkidle")
        return self

    @step
    def reload(self):
        """Reload the page; saved list filters are applied again on load."""
        self.page.reload()
        self.page.wait_for_load_state("networkidle")
        return self

    @step
    def switch_to_marketplace_tab(self):
        """Leave the All tab for the Marketplace tab (assistants only)."""
        self.marketplace_tab.click()
        self.page.wait_for_load_state("networkidle")
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_be_filtered_by_url(self, config_id: str):
        """Assert the list URL carries ``mcp_config_ids=<config_id>``."""
        expect(self.page).to_have_url(
            re.compile(rf"[?&]mcp_config_ids={re.escape(config_id)}(&|$)"),
            timeout=15000,
        )
        return self

    @step
    def should_not_have_mcp_filter_in_url(self):
        """Assert the list URL carries no ``mcp_config_ids``."""
        expect(self.page).not_to_have_url(re.compile(r"[?&]mcp_config_ids="))
        return self

    @step
    def should_show_mcp_filter(self, server_name: str):
        """Assert the 'MCP servers' filter shows ``server_name`` as selected.

        The filter is a readonly combobox ``<input>``: the selection is its value, not
        its text content.
        """
        expect(self.mcp_filter).to_have_value(
            re.compile(re.escape(server_name)), timeout=15000
        )
        return self

    @step
    def should_not_show_mcp_filter(self, server_name: str):
        """Assert no 'MCP servers' filter has ``server_name`` as its value.

        Passes when the filter is gone or no filter input's value contains the name (the
        selection is the input's value, not its text content).
        """
        self.page.wait_for_load_state("networkidle")
        for mcp_filter in self.mcp_filter.all():
            expect(mcp_filter).not_to_have_value(
                re.compile(re.escape(server_name)), timeout=15000
            )
        return self

    @step
    def should_show_assets(self, names: list):
        """Assert every asset in ``names`` is listed."""
        for name in names:
            expect(self.asset_name(name).first).to_be_visible(timeout=15000)
        return self

    @step
    def should_not_show_assets(self, names: list):
        """Assert no asset in ``names`` is listed."""
        for name in names:
            expect(self.asset_name(name)).to_have_count(0)
        return self

    @step
    def should_show_unknown_server_message(self, text: str):
        """Assert the empty state for an unknown MCP id is shown."""
        expect(self.unknown_server_message(text)).to_be_visible(timeout=15000)
        return self

    @step
    def should_not_show_unknown_server_message(self, text: str):
        """Assert the unknown-server empty state is not shown."""
        expect(self.unknown_server_message(text)).to_have_count(0)
        return self
