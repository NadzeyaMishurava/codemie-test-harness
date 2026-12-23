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

"""Page object for the model override aspect of the Members tab of the Project Details page.

URL: /settings/administration/projects/{project_name}/members

A member that has a model override shows a sign in its row, a button named "Open model
override for <name or e-mail>". It opens the 'Model Override' popup for that member alone and
does not select the row. The same popup opens from the row action "Override models" and from
the item of that name in the "Bulk Actions" menu of the selection bar.
"""

import re

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.administration.member_model_override_modal_page import (
    MemberModelOverridePopupPage,
)
from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.components.options_menu import (
    OptionsMenu,
)
from codemie_test_harness.tests.ui.test_data.project_members_model_override_test_data import (
    BULK_ACTIONS_TEXT,
    OVERRIDE_MODELS_ITEM,
    SIGN_NAME_PREFIX,
)


class ProjectMembersModelOverrideSection(BasePage):
    """Members tab of the Project Details page, model override aspect."""

    # ── Locators ──────────────────────────────────────────────────────────────

    def member_row(self, email: str):
        """Row of the members table whose text holds the member's e-mail."""
        return self.page.get_by_role("row").filter(has_text=email)

    def model_override_sign(self, email: str, display_name: str):
        """The sign in the member's row, named after the member's display name."""
        return self.member_row(email).get_by_role(
            "button", name=f"{SIGN_NAME_PREFIX} {display_name}", exact=True
        )

    def row_actions_button(self, email: str):
        """'More options' button of the member's row (scoped to the row: the page has others)."""
        return self.member_row(email).get_by_role(
            "button", name=re.compile(r"^More options")
        )

    def selection_checkbox(self, email: str):
        """Selection checkbox of the member's row."""
        return self.member_row(email).get_by_role("checkbox").first

    @property
    def clear_selection_button(self):
        """'Clear selection' button, which the selection bar shows while a row is selected."""
        return self.page.get_by_role("button", name="Clear selection")

    @property
    def bulk_actions_bar(self):
        """The 'N selected' bar, located as the parent of its 'Clear selection' button."""
        return self.clear_selection_button.locator("xpath=..")

    @property
    def bulk_actions_menu_button(self):
        """'Bulk Actions' menu trigger inside the selection bar (its name is 'More options')."""
        return self.bulk_actions_bar.get_by_role("button", name="More options").filter(
            has_text=BULK_ACTIONS_TEXT
        )

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def open_popup_from_sign(
        self, email: str, display_name: str
    ) -> MemberModelOverridePopupPage:
        """Click the member's model override sign, once it is shown and enabled."""
        sign = self.model_override_sign(email, display_name)
        expect(sign).to_be_visible(timeout=30000)
        expect(sign).to_be_enabled()
        sign.click()
        return MemberModelOverridePopupPage(self.page, display_name)

    @step
    def open_popup_from_row_action(
        self, email: str, display_name: str
    ) -> MemberModelOverridePopupPage:
        """Open the member's row actions and choose 'Override models'."""
        expect(self.row_actions_button(email)).to_be_visible(timeout=30000)
        self.row_actions_button(email).click()
        menu = OptionsMenu(self.page)
        menu.should_have_item_enabled(OVERRIDE_MODELS_ITEM)
        menu.choose_item(OVERRIDE_MODELS_ITEM)
        return MemberModelOverridePopupPage(self.page, display_name)

    @step
    def open_popup_from_bulk_actions(
        self, email: str, display_name: str
    ) -> MemberModelOverridePopupPage:
        """Select the member's row, then choose 'Bulk Actions' > 'Override models'."""
        expect(self.selection_checkbox(email)).to_be_visible(timeout=30000)
        self.selection_checkbox(email).click()
        expect(self.bulk_actions_bar).to_contain_text("1 selected")
        self.bulk_actions_menu_button.click()
        menu = OptionsMenu(self.page)
        menu.should_have_item_enabled(OVERRIDE_MODELS_ITEM)
        menu.choose_item(OVERRIDE_MODELS_ITEM)
        return MemberModelOverridePopupPage(self.page, display_name)

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_show_enabled_model_override_sign(self, email: str, display_name: str):
        """Verify the member's row shows the model override sign and it can be clicked."""
        sign = self.model_override_sign(email, display_name)
        expect(sign).to_be_visible(timeout=30000)
        expect(sign).to_be_enabled()
        return self

    @step
    def should_have_row_not_selected(self, email: str):
        """Verify the member's row is not selected and the selection bar is gone."""
        expect(self.selection_checkbox(email)).not_to_be_checked()
        expect(self.clear_selection_button).to_have_count(0)
        return self
