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

"""The "Send to hosted applications" dialog of the agent workspace popup.

It packs a workspace file, folder or the whole workspace into a new hosted application or a new
version of one the user manages.
"""

import re

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.test_data.workspace_send_test_data import (
    REFERENCES_WARNING,
    SEND_DIALOG_TITLE,
    SEND_FOLDER_INSTEAD,
    UPLOADED_TO_CHAT_MARK,
)


class HostedSendDialog(BasePage):
    """Dialog that sends a chat workspace artifact to hosted applications."""

    # ====================
    # ELEMENTS
    # ====================

    @property
    def dialog(self) -> Locator:
        """The dialog titled "Send to hosted applications"."""
        return self.page.get_by_role("dialog").filter(
            has=self.page.get_by_role("heading", name=SEND_DIALOG_TITLE)
        )

    @property
    def mode_select(self) -> Locator:
        """The "Send as" select: New application or New version."""
        return self.dialog.locator("#hosted-send-mode")

    @property
    def name_input(self) -> Locator:
        """The "Application name" field of a new application."""
        return self.dialog.get_by_role("textbox", name="Application name")

    @property
    def description_input(self) -> Locator:
        """The required "Description" field of a new application."""
        return self.dialog.locator("#hosted-send-description")

    @property
    def description_label(self) -> Locator:
        """The label of the Description field, with its asterisk and its tooltip button."""
        return self.dialog.locator('label[for="hosted-send-description"]')

    @property
    def project_selector(self) -> Locator:
        """The project selector of a new application."""
        return self.dialog.get_by_role("combobox", name="Project", exact=True)

    @property
    def project_trigger(self) -> Locator:
        """The PrimeReact multiselect that opens the project list.

        The combobox input of ``project_selector`` is read-only and sits under the label container,
        so a click has to go to the component itself, as the assistant form does.
        """
        return self.dialog.locator("div#project-selector.p-multiselect")

    @property
    def application_picker(self) -> Locator:
        """The "Application" picker of a new version."""
        return self.dialog.locator("#hosted-send-app")

    @property
    def confirm_button(self) -> Locator:
        """The Send button."""
        return self.page.locator('[data-testid="hosted-send-confirm"]')

    @property
    def cancel_button(self) -> Locator:
        """The Cancel button."""
        return self.page.locator('[data-testid="hosted-send-cancel"]')

    @property
    def file_checklist(self) -> Locator:
        """The "Files to send" checklist of a folder or the root."""
        return self.page.locator('[data-testid="hosted-send-files"]')

    @property
    def references_warning(self) -> Locator:
        """The warning that a single page links files that will not be sent."""
        return self.page.locator('[data-testid="hosted-send-references-warning"]')

    @property
    def alerts(self) -> Locator:
        """The alerts of the dialog: a field error or the refusal of the send."""
        return self.dialog.get_by_role("alert")

    def file_checkbox(self, workspace_path: str) -> Locator:
        """Checkbox of the file with this workspace path in the checklist."""
        return self.page.locator(f'[data-testid="hosted-send-file-{workspace_path}"]')

    def file_label(self, workspace_path: str) -> Locator:
        """The label of that checkbox: the path shown relative to the folder, and its marks."""
        return self.file_checkbox(workspace_path).locator("xpath=ancestor::label")

    def project_option(self, project: str) -> Locator:
        """Option of the open project list for exactly this project, whatever its display name."""
        return self.page.get_by_role(
            "option", name=re.compile(rf"^{re.escape(project)}( \(.*\))?$")
        )

    def application_option(self, name: str) -> Locator:
        """Option of the open application picker with exactly this application name."""
        return self.page.get_by_role("option", name=name, exact=True)

    # ====================
    # ACTIONS
    # ====================

    @step
    def choose_mode(self, label: str):
        """Pick "New application" or "New version" in "Send as"."""
        self.mode_select.click()
        self.page.get_by_role("option", name=label, exact=True).click()
        return self

    @step
    def fill_name(self, name: str):
        """Type the name of the new application."""
        self.name_input.fill(name)
        return self

    @step
    def fill_description(self, description: str):
        """Type the description of the new application."""
        self.description_input.fill(description)
        return self

    @step
    def choose_project(self, project: str):
        """Pick the project of the new application by searching the project list."""
        self.project_trigger.click()
        self.page.get_by_role("searchbox", name="Search for project").fill(project)
        self.project_option(project).click()
        expect(self.project_selector).to_have_value(re.compile(re.escape(project)))
        return self

    @step
    def pick_offered_application(self, name: str):
        """Pick an application in the open picker of a new version."""
        self.application_option(name).click()
        return self

    @step
    def uncheck_files(self, workspace_paths: list[str]):
        """Leave these files out of the send."""
        for path in workspace_paths:
            self.file_checkbox(path).uncheck()
        return self

    @step
    def check_files(self, workspace_paths: list[str]):
        """Put these files back into the send."""
        for path in workspace_paths:
            self.file_checkbox(path).check()
        return self

    @step
    def confirm(self):
        """Press Send."""
        self.confirm_button.click()
        return self

    @step
    def cancel(self):
        """Press Cancel and wait until the dialog is gone."""
        self.cancel_button.click()
        expect(self.dialog).to_be_hidden()
        return self

    @step
    def send_the_folder_instead(self):
        """Press the button of the references warning that offers the folder."""
        self.references_warning.get_by_role(
            "button", name=SEND_FOLDER_INSTEAD, exact=True
        ).click()
        return self

    @step
    def open_application_picker(self):
        """Open the list of the applications a new version can go to."""
        self.application_picker.click()
        return self

    # ====================
    # VERIFICATIONS
    # ====================

    @step
    def should_be_open(self, timeout: int = 15000):
        """Verify the dialog is open."""
        expect(self.dialog).to_be_visible(timeout=timeout)
        return self

    @step
    def should_have_mode(self, label: str):
        """Verify what "Send as" shows."""
        expect(self.mode_select).to_contain_text(label)
        return self

    @step
    def should_have_name(self, name: str):
        """Verify the application name field holds this text."""
        expect(self.name_input).to_have_value(name)
        return self

    @step
    def should_require_a_description(self):
        """Verify Description is a required field: red asterisk, a tooltip button and the required flag."""
        expect(self.description_label.locator("span.text-text-error")).to_have_text("*")
        expect(
            self.description_label.get_by_role("button", name="More information")
        ).to_be_visible()
        expect(self.description_input).to_have_js_property("required", True)
        expect(self.description_input).to_have_value("")
        return self

    @step
    def should_have_project(self, project: str):
        """Verify the project selector shows this project."""
        expect(self.project_selector).to_have_value(re.compile(re.escape(project)))
        return self

    @step
    def should_have_no_project(self):
        """Verify the project selector shows no project once the page has stopped loading."""
        self.page.wait_for_load_state("networkidle")
        expect(self.project_selector).to_be_visible()
        expect(self.project_selector).to_have_value("")
        return self

    @step
    def should_show_alert(self, text: str):
        """Verify the dialog shows an alert with this text and stays open."""
        expect(self.alerts.filter(has_text=text)).to_be_visible()
        expect(self.dialog).to_be_visible()
        return self

    @step
    def should_have_confirm_enabled(self):
        """Verify Send can be pressed."""
        expect(self.confirm_button).to_be_enabled()
        return self

    @step
    def should_have_confirm_disabled(self):
        """Verify Send cannot be pressed."""
        expect(self.confirm_button).to_be_disabled()
        return self

    @step
    def should_list_files(self, relative_paths: list[str], selected: int, total: int):
        """Verify the checklist shows exactly these file labels and the count of its legend."""
        expect(self.file_checklist.locator("legend")).to_have_text(
            f"Files to send ({selected} of {total})"
        )
        expect(self.file_checklist.locator("label")).to_have_count(len(relative_paths))
        for relative in relative_paths:
            expect(
                self.file_checklist.locator("label").filter(
                    has=self.page.locator("span.break-all").filter(
                        has_text=re.compile(rf"^{re.escape(relative)}$")
                    )
                )
            ).to_be_visible()
        return self

    @step
    def should_not_list_file(self, workspace_path: str):
        """Verify the checklist has no entry for this workspace path."""
        expect(self.file_checkbox(workspace_path)).to_have_count(0)
        return self

    @step
    def should_have_files_checked(self, workspace_paths: list[str]):
        """Verify these files start selected."""
        for path in workspace_paths:
            expect(self.file_checkbox(path)).to_be_checked()
        return self

    @step
    def should_mark_as_uploaded_and_unselected(self, workspace_path: str):
        """Verify the file is marked "(uploaded to chat)" and starts unselected."""
        expect(self.file_label(workspace_path)).to_contain_text(UPLOADED_TO_CHAT_MARK)
        expect(self.file_checkbox(workspace_path)).not_to_be_checked()
        return self

    @step
    def should_have_no_uploaded_mark(self):
        """Verify no file of the checklist is marked as uploaded to the chat."""
        expect(self.file_checklist).to_be_visible()
        expect(self.file_checklist.get_by_text(UPLOADED_TO_CHAT_MARK)).to_have_count(0)
        return self

    @step
    def should_warn_about_references(self, referenced_files: list[str]):
        """Verify the warning names the files the page links and offers the folder."""
        expect(self.references_warning).to_contain_text(REFERENCES_WARNING)
        for name in referenced_files:
            expect(
                self.references_warning.get_by_role("listitem").filter(
                    has_text=re.compile(rf"^{re.escape(name)}$")
                )
            ).to_be_visible()
        expect(
            self.references_warning.get_by_role(
                "button", name=SEND_FOLDER_INSTEAD, exact=True
            )
        ).to_be_visible()
        return self

    @step
    def should_offer_application(self, name: str):
        """Verify the open picker lists this application."""
        expect(self.application_option(name)).to_be_visible()
        return self

    @step
    def should_not_offer_application(self, name: str):
        """Verify the open picker does not list this application."""
        picker_options = self.page.get_by_role("listbox").get_by_role("option")
        expect(picker_options.first).to_be_visible()
        expect(self.application_option(name)).to_have_count(0)
        return self
