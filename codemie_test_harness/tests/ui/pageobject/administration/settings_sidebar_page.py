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

"""Page object for the Settings sidebar navigation.

Provides assertions for the Administration section items:
  - Projects management
  - Users management
  - Budgets management

Locators derived from live UI inspection on 2026-08-18.
The sidebar renders as a complementary landmark with nested navigation lists.
"""

import re

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage


def _exact(labels: list[str]) -> re.Pattern:
    """Pattern matching an element whose whole text is one of ``labels``."""
    return re.compile(rf"^\s*({'|'.join(map(re.escape, labels))})\s*$")


class SettingsSidebarPage(BasePage):
    """Settings sidebar shared component — Administration navigation items."""

    # The Settings page itself: '/settings/administration' alone is not a page, the
    # sidebar with the Administration items is rendered on the profile tab.
    PATH = "/settings/profile"

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def settings_heading(self):
        """'Settings' heading at the top of the sidebar."""
        return self.page.get_by_role("heading", name="Settings", exact=True, level=2)

    @property
    def profile_user_id(self):
        """User id line of the profile card on the Profile tab. It is empty until the current
        user (GET v1/user) is loaded; the role flags the sidebar is built from arrive in the
        same response."""
        return self.page.locator('[data-onboarding="profile-card"]').locator("p")

    @property
    def administration_section_button(self):
        """'Administration' expandable group button in the sidebar."""
        return self.page.get_by_role("button", name="Administration")

    @property
    def budgets_item(self):
        """'Budgets management' navigation button in the Administration section."""
        return self.page.get_by_role("button", name="Budgets management")

    @property
    def projects_item(self):
        """'Projects management' navigation button in the Administration section."""
        return self.page.get_by_role("button", name="Projects management")

    @property
    def users_item(self):
        """'Users management' navigation button in the Administration section."""
        return self.page.get_by_role("button", name="Users management")

    @property
    def customer_configuration_item(self):
        """'Customer Configuration' navigation button in the Administration section."""
        return self.page.get_by_role("button", name="Customer Configuration")

    @property
    def model_management_item(self):
        """'Model management' navigation button in the Administration section."""
        return self.page.get_by_role("button", name="Model management")

    @property
    def sidebar_sections(self):
        """Top-level sidebar sections (Profile, Administration), each an
        ``li[data-onboarding="sidebar-nav-<section>"]``."""
        return self.page.locator('li[data-onboarding^="sidebar-nav-"]')

    @property
    def sidebar_items(self):
        """Every page item of the sidebar: the Profile button and the item buttons of each
        section. A section header such as 'Administration' is an ``<a role="button">`` and is
        left out."""
        return self.sidebar_sections.locator("button")

    @property
    def sidebar_groups(self):
        """Expandable group headers of the sidebar sections, such as 'Administration'
        (``<a role="button" aria-expanded>``). A collapsed group keeps its pages out of the
        DOM, so the groups are checked on their own."""
        return self.sidebar_sections.locator("[aria-expanded]")

    def _sidebar_item(self, item_name: str):
        """Locate a sidebar navigation button by its exact label."""
        return self.page.get_by_role("button", name=item_name)

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def navigate_to(self):
        """Open the Settings page and wait for its sidebar and for the current user.

        Before the user is loaded the sidebar already lists 'Projects management' (it is
        added for every role), so the role-dependent items can only be checked, present or
        absent, once the profile card shows the user id.
        """
        self.page.goto(self.PATH)
        expect(self.settings_heading).to_be_visible(timeout=15000)
        expect(self.profile_user_id).to_have_text(re.compile(r"\S"), timeout=15000)
        return self

    @step
    def open_sidebar_item(self, item: str):
        """Click a named sidebar item, e.g. 'Users management'."""
        expect(self._sidebar_item(item)).to_be_visible(timeout=10000)
        self._sidebar_item(item).click()
        return self

    @step
    def expand_administration_section(self):
        """Expand the Administration section if it is collapsed."""
        btn = self.administration_section_button
        if btn.get_attribute("aria-expanded") == "false":
            btn.click()
            expect(self.customer_configuration_item).to_be_visible(timeout=5000)
        return self

    @step
    def open_with_administration_expanded(self):
        """Open the Settings page and expand Administration, so every item it holds is in the
        DOM: a collapsed section leaves its items out, which an absence check would pass on."""
        self.navigate_to()
        btn = self.administration_section_button
        expect(btn).to_be_visible(timeout=10000)
        if btn.get_attribute("aria-expanded") == "false":
            btn.click()
        expect(btn).to_have_attribute("aria-expanded", "true")
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_see_sidebar_item(self, item: str):
        """Assert a named sidebar item is visible.

        Args:
            item: Exact label of the sidebar button, e.g. 'Projects management'.
        """
        expect(self._sidebar_item(item)).to_be_visible(timeout=10000)
        return self

    @step
    def should_not_see_sidebar_item(self, item: str):
        """Assert a named sidebar item is NOT present in the DOM.

        Args:
            item: Exact label of the sidebar button.
        """
        expect(self._sidebar_item(item)).to_have_count(0)
        return self

    @step
    def should_have_sidebar_items(self, items: list[str]):
        """Each of ``items`` is a visible sidebar item. Matched inside the sidebar sections by
        exact label, so the left menu's own Profile button does not count."""
        for item in items:
            expect(
                self.sidebar_items.filter(
                    has_text=re.compile(rf"^\s*{re.escape(item)}\s*$")
                )
            ).to_be_visible(timeout=10000)
        return self

    @step
    def should_have_no_item_outside(
        self, known_items: list[str], known_groups: list[str]
    ):
        """Every sidebar item is one of ``known_items`` and every expandable group is one of
        ``known_groups``: a new item or a new group fails the check.

        A new group is rejected by its header, because its pages are not in the DOM while
        it is collapsed. Run after open_with_administration_expanded."""
        expect(self.sidebar_items.first).to_be_visible(timeout=10000)
        expect(self.sidebar_items.filter(has_not_text=_exact(known_items))).to_have_count(
            0
        )
        expect(self.sidebar_groups.first).to_be_visible(timeout=10000)
        expect(
            self.sidebar_groups.filter(has_not_text=_exact(known_groups))
        ).to_have_count(0)
        return self

    @step
    def navigate_to_customer_configuration(self):
        """Click the 'Customer Configuration' item in the Administration section.

        Returns:
            ``self`` for chaining.
        """
        self.expand_administration_section()
        self.customer_configuration_item.click()
        return self

    @step
    def navigate_to_model_management(self):
        """Click the 'Model management' item in the Administration section.

        Expands the Administration group first when it is collapsed.

        Returns:
            ``self`` for chaining.
        """
        self.expand_administration_section()
        expect(self.model_management_item).to_be_visible(timeout=5000)
        self.model_management_item.click()
        return self
