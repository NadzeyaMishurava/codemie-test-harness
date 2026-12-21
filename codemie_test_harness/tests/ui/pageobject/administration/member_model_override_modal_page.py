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

"""Page object for the member 'Model Override' popup on the Project Details page.

Opened from the model override sign of a member's row, from the row action "Override models"
and from the "Bulk Actions" item of the same name. The title names the user ("Model Override
— <name>"); the popup lists each model by its label, with a checkbox on the ones the user
may use, and a "Default model" field.
"""

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.test_data.project_members_model_override_test_data import (
    POPUP_TITLE_PREFIX,
)


class MemberModelOverridePopupPage(BasePage):
    """Popup that edits the models of one project member (or of several users)."""

    def __init__(self, page, user_name: str):
        super().__init__(page)
        self.user_name = user_name

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def dialog(self):
        """The 'Model Override — <user>' dialog, found by its exact title."""
        return self.page.get_by_role(
            "dialog", name=f"{POPUP_TITLE_PREFIX} {self.user_name}", exact=True
        )

    @property
    def close_button(self):
        """Header 'Close' button (the footer has 'Cancel')."""
        return self.dialog.get_by_role("button", name="Close", exact=True)

    @property
    def default_model_field(self):
        """The 'Default model' select, by the id its label points to."""
        return self.dialog.locator("#project-default-model")

    def model_row(self, label: str):
        """Row of the model table that shows the model under this label."""
        return self.dialog.get_by_role("row").filter(
            has=self.page.get_by_text(label, exact=True)
        )

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def close(self):
        """Close the popup without saving."""
        self.close_button.click()
        expect(self.dialog).to_be_hidden()
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_be_open_for_user(self):
        """Verify the popup is open and its title names this user alone."""
        expect(self.dialog).to_be_visible(timeout=15000)
        return self

    @step
    def should_show_models_enabled(self, labels):
        """Verify each model is listed under its label with its checkbox checked."""
        for label in labels:
            expect(self.model_row(label)).to_have_count(1, timeout=15000)
            expect(self.model_row(label).get_by_role("checkbox")).to_be_checked()
        return self

    @step
    def should_show_default_model(self, label: str):
        """Verify the 'Default model' field shows the model under this label."""
        expect(self.default_model_field).to_contain_text(label, timeout=15000)
        return self
