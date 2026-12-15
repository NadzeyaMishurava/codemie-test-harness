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

"""Conversation starters field of the workflow forms.

The same field (WorkflowConversationStartersField.tsx over InputArray.tsx) sits in the
editor's Workflow Config panel, Basic tab, and in the details page Configure form. Each
row is a textbox named 'Conversation starter <n>' with its own 'Delete' button; 'Add
conversation starter' adds a row up to four, and the notes region
(data-testid=starters-notes) says why Add stopped and that blank rows are not saved.
"""

from typing import Union

from playwright.sync_api import Locator, Page, expect
from reportportal_client import step


class ConversationStartersField:
    """Conversation starters field inside ``scope`` (a form or panel, or the whole page)."""

    def __init__(self, page: Page, scope: Union[Page, Locator]):
        self.page = page
        self.scope = scope

    # ==================== PROPERTIES ====================

    @property
    def label(self) -> Locator:
        """'Conversation starters' field label."""
        return self.scope.get_by_text("Conversation starters", exact=True)

    @property
    def add_button(self) -> Locator:
        """'Add conversation starter' button; at four rows it adds nothing."""
        return self.scope.get_by_role("button", name="Add conversation starter")

    @property
    def hint_button(self) -> Locator:
        """'More information' button next to the label; its tooltip holds the field hint.

        Taken from the label's own wrapper (InputArray renders the label and its
        TooltipButton side by side in one div), because the other fields of the form have
        their own 'More information' buttons.
        """
        return self.label.locator("..").get_by_role("button", name="More information")

    @property
    def rows(self) -> Locator:
        """Every starter row input, in order."""
        return self.scope.locator('input[name="conversation_starters"]')

    def row(self, number: int) -> Locator:
        """Input of starter row ``number`` (1-based)."""
        return self.scope.get_by_role(
            "textbox", name=f"Conversation starter {number}", exact=True
        )

    def row_delete_button(self, number: int) -> Locator:
        """'Delete' button of starter row ``number``: the one in the row's own container."""
        return (
            self.row(number)
            .locator("xpath=ancestor::div[.//button[@aria-label='Delete']][1]")
            .get_by_role("button", name="Delete", exact=True)
        )

    @property
    def notes(self) -> Locator:
        """Live region with the limit and blank-row notes."""
        return self.scope.get_by_test_id("starters-notes")

    # ==================== ACTIONS ====================

    @step
    def click_add(self):
        """Click 'Add conversation starter'."""
        self.add_button.click()
        return self

    @step
    def fill_row(self, number: int, text: str):
        """Replace the text of starter row ``number``."""
        self.row(number).fill(text)
        return self

    @step
    def fill_starters(self, starters: list[str]):
        """Make the field hold exactly ``starters``, in order.

        Adds rows while there are fewer than needed, fills them in order, then deletes the
        rows left over at the end.
        """
        while self.rows.count() < len(starters):
            current = self.rows.count()
            self.click_add()
            expect(self.rows).to_have_count(current + 1)
        for number, text in enumerate(starters, start=1):
            self.fill_row(number, text)
        while self.rows.count() > len(starters):
            current = self.rows.count()
            self.row_delete_button(current).click()
            expect(self.rows).to_have_count(current - 1)
        return self

    # ==================== VERIFICATIONS ====================

    @step
    def should_be_visible(self):
        """The field label and its Add button are shown."""
        expect(self.label).to_be_visible()
        expect(self.add_button).to_be_visible()
        return self

    @step
    def should_have_hint(self, hint: str):
        """The field's 'More information' tooltip holds ``hint``."""
        expect(self.hint_button).to_have_attribute("data-tooltip-content", hint)
        return self

    @step
    def should_have_starters(self, starters: list[str]):
        """The field holds exactly ``starters``, one row each, in order."""
        expect(self.rows).to_have_count(len(starters))
        for number, text in enumerate(starters, start=1):
            expect(self.row(number)).to_have_value(text)
        return self

    @step
    def should_show_note(self, note: str):
        """The notes region shows ``note``."""
        expect(self.notes).to_contain_text(note)
        return self

    @step
    def should_show_row_error(self, error: str):
        """A starter row shows the validation ``error`` in its alert under the row."""
        expect(self.scope.get_by_role("alert").filter(has_text=error)).to_be_visible()
        return self
