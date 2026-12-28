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

"""The Scope toggle ('User' or 'Project') that the integration and scheduler forms share."""

from playwright.sync_api import Locator, expect
from reportportal_client import step


# noinspection PyArgumentList
class ScopeToggleMixin:
    """Locators, action and check of the Scope toggle, for a page object with ``self.page``."""

    def scope_button(self, label: str) -> Locator:
        """Scope toggle button 'User' or 'Project'."""
        return self.page.get_by_role("button", name=label, exact=True)

    def selected_scope_button(self, label: str) -> Locator:
        """Scope toggle button that is the pressed (current) one."""
        return self.page.get_by_role("button", name=label, exact=True, pressed=True)

    @step
    def select_scope(self, label: str):
        """Choose 'User' or 'Project' in the Scope toggle."""
        self.scope_button(label).click()
        return self

    @step
    def should_have_scope_selected(self, label: str):
        """The Scope toggle shows 'User' or 'Project' as current."""
        expect(self.selected_scope_button(label)).to_be_visible()
        return self
