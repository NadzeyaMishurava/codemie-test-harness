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

"""Workflow Configuration Panel component page object."""

import re

import yaml
from playwright.sync_api import Locator, Page, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.components.expanded_yaml_dialog import (
    ExpandedYamlDialog,
)
from codemie_test_harness.tests.ui.pageobject.components.headroom_settings import (
    HeadroomSettings,
)
from codemie_test_harness.tests.ui.pageobject.components.toast import Toast
from codemie_test_harness.tests.ui.pageobject.workflows.conversation_starters_field import (
    ConversationStartersField,
)
from codemie_test_harness.tests.ui.pageobject.workflows.workflow_findings_common import (
    expect_runtime_validation_hint,
)
from codemie_test_harness.tests.ui.pageobject.workflows.workflow_version_history_popup import (
    WorkflowVersionHistoryPopup,
)

# Workflow-level 'Runtime validation' select (contractModes.ts WORKFLOW_RUNTIME_SELECT_ID);
# shown while runtime contract checks are on.
WORKFLOW_RUNTIME_VALIDATION_SELECT_ID = "workflow_runtime_validation_select"


class WorkflowConfigPanel:
    """Component representing the workflow configuration panel on the right side."""

    def __init__(self, page: Page):
        """
        Initialize workflow config panel component.

        Args:
            page: Playwright page object
        """
        self.page = page

    # ==============================================
    # PROPERTIES - UI ELEMENTS
    # ==============================================

    @property
    def config_panel(self) -> Locator:
        """Right side configuration panel."""
        return self.page.get_by_role("complementary").filter(
            has=self.page.get_by_text("Workflow configuration")
        )

    @property
    def config_panel_close_button(self) -> Locator:
        """Close button for config panel."""
        return self.page.get_by_role("button", name="Collapse panel")

    # ------ Tab Elements ------
    @property
    def yaml_tab(self) -> Locator:
        """YAML tab in config panel."""
        return self.page.get_by_role("tab", name="YAML")

    @property
    def basic_tab(self) -> Locator:
        """Basic tab in config panel."""
        return self.page.get_by_role("tab", name="Basic")

    @property
    def advanced_tab(self) -> Locator:
        """Advanced tab in config panel."""
        return self.page.get_by_role("tab", name="Advanced")

    # ------ Project Selection Elements (in Basic Tab) ------
    @property
    def project_dropdown(self) -> Locator:
        """Project selection dropdown in config panel."""
        return self.page.get_by_role("combobox", name="Project name")

    @property
    def project_label(self) -> Locator:
        """Selected project value display."""
        return self.project_dropdown

    # ------ Shared Switch Elements (in Basic Tab) ------
    @property
    def shared_switch_label(self) -> Locator:
        """Shared with Project Team checkbox/label."""
        return self.page.get_by_text("Shared with Project Team")

    @property
    def shared_switch_checkbox(self) -> Locator:
        """Hidden checkbox input for the shared switch (uses Tailwind 'peer' pattern)."""
        # The checkbox uses class "sr-only peer" (screen-reader-only, accessible but visually hidden)
        return self.page.locator('input[type="checkbox"]#shared')

    # ------ Name Field Elements (in Basic Tab) ------
    @property
    def name_input(self) -> Locator:
        """Name input field."""
        return self.page.get_by_role("textbox", name="Name")

    # ------ Description Field Elements (in Basic Tab) ------
    @property
    def description_textarea(self) -> Locator:
        """Description textarea field."""
        return self.page.get_by_role("textbox", name="Description")

    # ------ Icon URL Field Elements (in Basic Tab) ------
    @property
    def icon_url_input(self) -> Locator:
        """Icon URL input field."""
        return self.page.get_by_role("textbox", name="Icon URL")

    # ------ Icon Upload Elements (in Basic Tab) ------
    @property
    def icon_upload_button(self) -> Locator:
        """The 'Upload logo' button that opens the icon file chooser.

        The round avatar next to it is a second control labelled 'Upload image' while the icon is
        empty; the text button is the one present in both states, so it is the one targeted.
        """
        return self.config_panel.get_by_role("button", name="Upload logo", exact=True)

    @property
    def icon_delete_button(self) -> Locator:
        """Removes the icon from the field."""
        return self.config_panel.get_by_role("button", name="Delete logo")

    @property
    def icon_preview(self) -> Locator:
        """Preview image of the chosen icon."""
        return self.config_panel.get_by_alt_text("Preview", exact=True)

    @property
    def icon_hint(self) -> Locator:
        """Upload limits hint under the icon input."""
        return self.config_panel.get_by_text(
            "Must be PNG, JPEG or SVG and max size 512kb"
        )

    # ------ Categories Field Elements (in Basic Tab) ------
    @property
    def categories_dropdown(self) -> Locator:
        """Categories multiselect (below Icon URL) in config panel."""
        return self.config_panel.locator('div.p-multiselect[aria-label="Categories"]')

    @property
    def categories_listbox(self) -> Locator:
        """Options list of the opened Categories multiselect (rendered in a portal)."""
        return self.page.get_by_role("listbox")

    def category_option(self, name: str) -> Locator:
        """Option for the given category; options also contain a description text."""
        return self.categories_listbox.get_by_role("option").filter(
            has=self.page.get_by_text(name, exact=True)
        )

    @property
    def max_categories_error(self) -> Locator:
        """Error shown when more than 3 categories are selected."""
        return self.page.get_by_role("alert").filter(
            has_text="You can select maximum 3 categories"
        )

    # ------ Start Hint and Conversation Starters (in Basic Tab) ------
    @property
    def start_hint_textarea(self) -> Locator:
        """Start Hint textarea (GeneralConfigTab.tsx, id=start_hint)."""
        return self.config_panel.locator("#start_hint")

    @property
    def conversation_starters(self) -> ConversationStartersField:
        """Conversation starters field of the Basic tab."""
        return ConversationStartersField(self.page, self.config_panel)

    # ------ YAML Configuration Elements (in YAML Tab) ------
    @property
    def yaml_config_header(self) -> Locator:
        """YAML Configuration section header."""
        return self.page.get_by_text("YAML Configuration").first

    @property
    def yaml_documentation_link(self) -> Locator:
        """Documentation link in YAML tab."""
        return self.page.get_by_role("link", name="Documentation")

    @property
    def yaml_editor_text_layer(self):
        """YAML Configuration text layer - contains all text content"""
        return self.page.locator(".ace_text-layer")

    @property
    def yaml_editor_text_input(self):
        """YAML Configuration text input"""
        return self.page.locator(".ace_text-input")

    # ------ Version History Header Button (new popup-based UI) ------
    @property
    def version_history_button(self) -> Locator:
        """'Version History' button in the YAML editor header actions.

        Clicking this button opens WorkflowVersionHistoryPopup.
        aria-label = 'Version History'  (WorkflowYamlHeaderActions.tsx:55).
        Use exact=True to avoid matching 'Version History (visual editor)'.
        """
        return self.page.get_by_role("button", name="Version History", exact=True)

    @property
    def version_history_yaml_button(self) -> Locator:
        """'Version History (YAML)' button in the YamlPanel header.

        Present when the visual editor's YAML panel is open.  Opens the
        *text* diff WorkflowVersionHistoryPopup (Previous Version /
        Current Version comparison buttons).
        aria-label = 'Version History (YAML)' (YamlPanel.tsx:166).

        NOTE: this button used to carry the aria-label
        'Version History (visual editor)'; that label now belongs to the
        editor-toolbar button which opens the *graph* diff popup instead.
        """
        return self.page.get_by_role(
            "button", name="Version History (YAML)", exact=True
        )

    @property
    def version_history_visual_editor_button(self) -> Locator:
        """'Version History (visual editor)' button in the editor toolbar.

        Opens WorkflowVisualVersionHistoryPopup — the ReactFlow graph diff
        (Added / Modified / Removed legend), which has no
        Previous Version / Current Version comparison buttons
        (EditorActions.tsx:134).
        """
        return self.page.get_by_role(
            "button", name="Version History (visual editor)", exact=True
        )

    @property
    def expand_yaml_button(self) -> Locator:
        """'Expand' button in the YAML editor header actions.

        aria-label = 'Expand YAML editor' (WorkflowYamlHeaderActions.tsx).
        """
        return self.page.get_by_role("button", name="Expand YAML editor")

    # ------ YAML Editor Tabs ------
    @property
    def edit_current_version_tab(self) -> Locator:
        """Edit mode tab in YAML editor (previously named 'Edit Current Version')."""
        return self.page.get_by_role("tab", name="Edit mode")

    # ------ Execution Elements (in Advanced Tab) ------
    # The switch id is "expose_codemie_execution"; it writes the top-level YAML key of that name.
    @property
    def execution_accordion(self) -> Locator:
        """'Execution' accordion header of the Advanced tab; collapsed by default."""
        return self.config_panel.get_by_role("button", name="Execution", exact=True)

    @property
    def expose_execution_metadata_switch(self) -> Locator:
        """'Expose execution metadata' switch."""
        return self.config_panel.get_by_role("switch", name="Expose execution metadata")

    @property
    def expose_execution_metadata_label(self) -> Locator:
        """Visible label of the switch; the input itself is visually hidden (sr-only)."""
        return self.config_panel.get_by_text("Expose execution metadata", exact=True)

    @property
    def expose_execution_metadata_hint(self) -> Locator:
        """Help text under the 'Expose execution metadata' switch."""
        return self.config_panel.get_by_text(
            re.compile(r"Makes execution metadata available")
        )

    # ------ Headroom Elements (in Advanced Tab) ------
    @property
    def headroom_accordion(self) -> Locator:
        """'Context compression (Headroom)' accordion button; collapsed by default."""
        return self.config_panel.get_by_role(
            "button", name=re.compile(r"Context compression \(Headroom\)")
        )

    @property
    def headroom_region(self) -> Locator:
        """Region the expanded Headroom accordion shows (switch, checkboxes, Strategy)."""
        return self.config_panel.get_by_role(
            "region", name="Context compression (Headroom)"
        )

    @property
    def headroom(self) -> HeadroomSettings:
        """Workflow-level Headroom controls."""
        return HeadroomSettings(self.page, self.headroom_region)

    # ------ Contracts Elements (in Advanced Tab) ------
    # Evidence (frontend): AdvancedConfigTab.tsx "Contracts" accordion, collapsed by default;
    # contractModes.ts WORKFLOW_MODE_SELECT_ID; switch id "require_input_contracts".
    @property
    def contracts_accordion(self) -> Locator:
        """'Contracts' accordion header of the Advanced tab; collapsed by default."""
        return self.config_panel.get_by_role("button", name="Contracts", exact=True)

    @property
    def workflow_save_validation_select(self) -> Locator:
        """Workflow-level 'Save validation' select."""
        return self.config_panel.locator("#workflow_validation_mode_select")

    @property
    def require_input_contracts_switch(self) -> Locator:
        """'Require input contracts' switch."""
        return self.config_panel.get_by_role("switch", name="Require input contracts")

    def save_validation_option(self, label: str) -> Locator:
        """Option of the opened 'Save validation' list; the list renders at page level."""
        return self.page.get_by_role("option", name=label, exact=True)

    # ------ Retry Policy Elements (in Advanced Tab) ------
    # Evidence (frontend): AdvancedConfigTab.tsx "Retry Policy" accordion, collapsed by
    # default; Max Attempts input id "retry_policy_max_attempts".
    @property
    def retry_policy_accordion(self) -> Locator:
        """'Retry Policy' accordion header of the Advanced tab; collapsed by default."""
        return self.config_panel.get_by_role(
            "button", name=re.compile(r"^retry policy$", re.IGNORECASE)
        )

    @property
    def retry_max_attempts_input(self) -> Locator:
        """Workflow-level 'Max Attempts' input of the Retry Policy accordion."""
        return self.config_panel.locator("#retry_policy_max_attempts")

    @property
    def retry_initial_interval_input(self) -> Locator:
        """Workflow-level 'Initial Interval (sec)' input of the Retry Policy accordion."""
        return self.config_panel.locator("#retry_policy_initial_interval")

    @property
    def retry_max_interval_input(self) -> Locator:
        """Workflow-level 'Max Interval (sec)' input of the Retry Policy accordion."""
        return self.config_panel.locator("#retry_policy_max_interval")

    @property
    def retry_backoff_factor_input(self) -> Locator:
        """Workflow-level 'Backoff Factor' input of the Retry Policy accordion."""
        return self.config_panel.locator("#retry_policy_backoff_factor")

    # ------ Footer Buttons (in Config Panel) ------
    @property
    def save_button(self) -> Locator:
        """Save button at the bottom of config panel."""
        return self.config_panel.get_by_role("button", name="Save")

    @property
    def cancel_button(self) -> Locator:
        """Cancel button at the bottom of config panel."""
        return self.config_panel.get_by_role("button", name="Cancel")

    # ==============================================
    # METHODS - ACTIONS & INTERACTIONS
    # ==============================================

    @step
    def is_visible(self) -> bool:
        """Check if the configuration panel is currently visible."""
        return self.config_panel.is_visible()

    @step
    def close(self):
        """Close the workflow config panel if open."""
        if self.is_visible():
            self.config_panel_close_button.click()
            expect(self.config_panel).not_to_be_visible()

    @step
    def switch_to_yaml_tab(self):
        """Switch to YAML tab in config panel."""
        self.yaml_tab.focus()
        self.yaml_tab.press("Enter")

    @step
    def switch_to_basic_tab(self):
        """Switch to Basic tab in config panel."""
        self.basic_tab.focus()
        self.basic_tab.press("Enter")

    @step
    def switch_to_advanced_tab(self):
        """Switch to Advanced tab in config panel."""
        self.advanced_tab.focus()
        self.advanced_tab.press("Enter")

    @step
    def open_yaml_panel(self, yaml_button: Locator):
        """
        Open YAML config panel.

        Args:
            yaml_button: YAML button locator from parent page
        """
        yaml_button.click()
        self.wait_for_opened()

    @step
    def save_yaml_config(self):
        """Click Save button in YAML editor panel to save the configuration."""
        yaml_panel_save_button = self.page.get_by_role("tabpanel").get_by_role(
            "button", name="Save"
        )
        yaml_panel_save_button.click(force=True)
        self.wait_for_closed()

    @step
    def wait_for_closed(self):
        """Wait for the config panel to close."""
        self.config_panel.wait_for(state="hidden", timeout=5000)

    @step
    def wait_for_opened(self):
        """Wait for the config panel to open."""
        self.config_panel.wait_for(state="visible", timeout=5000)
        self.page.wait_for_selector(".ace_text-layer", state="visible", timeout=5000)

    # ------ Project Selection Actions ------
    @step
    def select_project(self, project_name: str):
        """Select a project from the dropdown."""
        # Focus and open the dropdown with keyboard (to bypass overlapping elements)
        self.project_dropdown.focus()
        self.project_dropdown.press("Enter")
        self.page.get_by_role("listbox").wait_for(state="visible")
        self.page.keyboard.type(project_name)
        option = self.page.get_by_role("option", name=project_name, exact=True)
        option.wait_for(state="visible")
        option.click()

    # ------ Shared Switch Actions ------
    @step
    def toggle_shared_switch(self):
        """Toggle the 'Shared with Project Team' switch."""
        self.shared_switch_label.click()

    # ------ Form Field Actions ------
    @step
    def fill_name(self, name: str):
        """Fill the workflow name field."""
        self.name_input.fill(name)

    @step
    def clear_name(self):
        """Clear the workflow name field."""
        self.name_input.clear()

    @step
    def get_name_value(self) -> str:
        """Get the current value of the workflow name field."""
        return self.name_input.input_value()

    @step
    def fill_description(self, description: str):
        """Fill the workflow description field."""
        self.description_textarea.fill(description)

    @step
    def fill_icon_url(self, icon_url: str):
        """Fill the icon URL field."""
        self.icon_url_input.fill(icon_url)

    @step
    def upload_icon(self, file_path):
        """Choose an icon file through the file chooser of the icon upload button."""
        with self.page.expect_file_chooser() as chooser_info:
            self.icon_upload_button.click()
        chooser_info.value.set_files(str(file_path))

    @step
    def remove_icon(self):
        """Remove the icon with the 'Delete logo' button."""
        self.icon_delete_button.click()

    # ------ Categories Actions ------
    @step
    def select_categories(self, names: list[str]):
        """Open the Categories multiselect, click each named option and close it."""
        self.categories_dropdown.click()
        self.categories_listbox.wait_for(state="visible")
        for name in names:
            self.category_option(name).click()
        self.page.keyboard.press("Escape")
        self.categories_listbox.wait_for(state="hidden")

    # ------ YAML Configuration Actions ------
    @step
    def expand_yaml_editor(self) -> ExpandedYamlDialog:
        """Press 'Expand' in the YAML editor header and return the expanded dialog."""
        self.expand_yaml_button.click()
        return ExpandedYamlDialog(self.page).should_be_visible()

    @step
    def fill_yaml_config(self, yaml_content: str):
        """
        Fill YAML configuration in the ACE editor.

        Uses the ACE editor JavaScript API (``editor.setValue()``) to set
        content reliably.  The ACE editor stores its content internally and
        does not reflect it in the hidden textarea's ``.value`` property, so
        Playwright's ``.fill()`` on the textarea does not propagate changes to
        the editor model.  Using the JS API is the only reliable approach.
        """
        # Wait for the editor to be visible before setting content
        expect(self.yaml_editor_text_layer).to_be_visible()

        # Use the ACE editor JavaScript API to set content
        self.page.evaluate(
            """(content) => {
                const aceEditors = document.querySelectorAll('.ace_editor');
                for (const editor of aceEditors) {
                    if (editor.env && editor.env.editor && !editor.env.editor.getReadOnly()) {
                        editor.env.editor.setValue(content, -1);
                        return;
                    }
                }
            }""",
            yaml_content,
        )
        self.page.wait_for_function(
            """(content) => {
                const aceEditors = document.querySelectorAll('.ace_editor');
                for (const editor of aceEditors) {
                    if (editor.env && editor.env.editor && !editor.env.editor.getReadOnly()) {
                        return editor.env.editor.getValue() === content;
                    }
                }
                return false;
            }""",
            arg=yaml_content,
        )

    @step
    def get_yaml_content(self) -> str:
        """
        Get the YAML content from the editor.

        Uses the ACE editor JavaScript API (``editor.getValue()``) to retrieve
        the full and correctly-formatted YAML content.  This is more reliable than
        reading ``inner_text()`` from the DOM text layer, which can drop indentation
        or truncate nested structures when the editor content is not fully scrolled
        into view.

        Returns:
            str: The cleaned YAML content (with meta_states section removed)
        """
        # Wait for YAML editor to be visible
        expect(self.yaml_editor_text_layer).to_be_visible()

        # Use the ACE editor JavaScript API to get the full, properly-formatted content.
        # The ACE editor stores its content in a session object accessible via the
        # DOM element's ``env.editor`` property.  This avoids the indentation/truncation
        # issues that arise when reading the rendered text layer with inner_text().
        yaml_content = self.page.evaluate("""() => {
            const aceEditors = document.querySelectorAll('.ace_editor');
            for (const editor of aceEditors) {
                if (editor.env && editor.env.editor && !editor.env.editor.getReadOnly()) {
                    return editor.env.editor.getValue();
                }
            }
            // Fallback: return content of the first ace editor found
            if (aceEditors.length > 0) {
                const first = aceEditors[0];
                if (first.env && first.env.editor) {
                    return first.env.editor.getValue();
                }
            }
            return '';
        }""")

        # Remove meta_states section from actual content (added by visual editor)
        yaml_content_cleaned = re.sub(
            r"(\n|^)meta_states:.*", "", yaml_content, flags=re.DOTALL
        )

        # The visual editor also computes graph reachability from the entry state
        # and buckets any state with no incoming transition into a separate
        # top-level orphaned_states list (so it can gray them out / warn about
        # them on the canvas), instead of leaving them inline in states.  This is
        # a real, valid state — not dropped content — so merge it back into
        # states rather than discarding it, to compare equal against the raw
        # template yaml_config (which has no such bucketing). Unlike meta_states,
        # orphaned_states is not guaranteed to be the last top-level key, so a
        # simple regex would swallow unrelated keys after it — parse instead.
        try:
            parsed = yaml.safe_load(yaml_content_cleaned)
        except yaml.YAMLError:
            parsed = None
        if isinstance(parsed, dict) and "orphaned_states" in parsed:
            orphaned = parsed.pop("orphaned_states") or []
            parsed.setdefault("states", []).extend(orphaned)
            yaml_content_cleaned = yaml.dump(
                parsed, sort_keys=False, default_flow_style=False
            )

        return yaml_content_cleaned.strip()

    # ------ YAML Editor Tab Actions ------
    @step
    def click_edit_current_version_tab(self):
        """Click the Edit Current Version tab in YAML editor."""
        self.edit_current_version_tab.click()

    @step
    def open_version_history_popup(self) -> WorkflowVersionHistoryPopup:
        """Click the 'Version History' button and return the popup component.

        Clicks the header-actions 'Version History' button in the YAML editor,
        waits for the popup to be visible, and returns a
        :class:`WorkflowVersionHistoryPopup` instance for further interaction.

        Returns:
            WorkflowVersionHistoryPopup: The popup component instance.
        """
        # Two buttons open the *text* diff popup: 'Version History' (standalone YAML
        # editor, default aria-label) and 'Version History (YAML)' (visual editor's
        # YAML panel).  Click whichever is visible in the current context.
        # Deliberately NOT 'Version History (visual editor)' since
        # that toolbar button opens the graph diff popup, which has no
        # Previous/Current Version comparison buttons.
        btn = self.version_history_button.or_(self.version_history_yaml_button)
        btn.first.click()
        popup = WorkflowVersionHistoryPopup(self.page)
        popup.wait_for_visible()
        return popup

    # ------ Headroom Actions ------
    @step
    def open_headroom_settings(self) -> HeadroomSettings:
        """Open the Advanced tab, expand the Headroom accordion and return its controls."""
        self.switch_to_advanced_tab()
        expect(self.headroom_accordion).to_be_visible()
        if self.headroom_accordion.get_attribute("aria-expanded") != "true":
            self.headroom_accordion.click()
        expect(self.headroom_accordion).to_have_attribute("aria-expanded", "true")
        self.headroom.should_be_visible()
        return self.headroom

    @step
    def open_execution_settings(self):
        """Open the Advanced tab and expand its 'Execution' accordion."""
        self.switch_to_advanced_tab()
        expect(self.execution_accordion).to_be_visible()
        if self.execution_accordion.get_attribute("aria-expanded") != "true":
            self.execution_accordion.click()
        expect(self.execution_accordion).to_have_attribute("aria-expanded", "true")
        return self

    @step
    def set_expose_execution_metadata(self, enabled: bool):
        """Put the 'Expose execution metadata' switch in the given state."""
        if self.expose_execution_metadata_switch.is_checked() != enabled:
            self.expose_execution_metadata_label.click()
        return self.should_have_expose_execution_metadata(enabled)

    @step
    def should_have_expose_execution_metadata(self, enabled: bool):
        """The 'Expose execution metadata' switch is on or off."""
        expect(self.expose_execution_metadata_switch).to_be_checked(checked=enabled)
        return self

    @step
    def should_show_expose_execution_metadata_hint(self):
        """The help text says the metadata is available at runtime and off by default."""
        expect(self.expose_execution_metadata_hint).to_contain_text(
            "available to this workflow at runtime"
        )
        expect(self.expose_execution_metadata_hint).to_contain_text("Off by default")
        return self

    @step
    def cancel_configuration(self):
        """Cancel the panel and wait for it to close; unsaved changes are discarded."""
        self.click_cancel()
        self.wait_for_closed()
        return self

    @step
    def open_contracts_settings(self):
        """Open the Advanced tab and expand its 'Contracts' accordion."""
        self.switch_to_advanced_tab()
        expect(self.contracts_accordion).to_be_visible()
        if self.contracts_accordion.get_attribute("aria-expanded") != "true":
            self.contracts_accordion.click()
        expect(self.contracts_accordion).to_have_attribute("aria-expanded", "true")
        return self

    @step
    def open_retry_policy_settings(self):
        """Open the Advanced tab and expand its 'Retry Policy' accordion."""
        self.switch_to_advanced_tab()
        expect(self.retry_policy_accordion).to_be_visible()
        if self.retry_policy_accordion.get_attribute("aria-expanded") != "true":
            self.retry_policy_accordion.click()
        expect(self.retry_max_attempts_input).to_be_visible()
        return self

    @step
    def fill_retry_max_attempts(self, value: int):
        """Type the workflow-level Max Attempts without saving the panel."""
        self.retry_max_attempts_input.fill(str(value))
        return self

    @step
    def should_have_retry_max_attempts(self, value: int):
        """Verify the workflow-level Max Attempts input shows ``value``."""
        expect(self.retry_max_attempts_input).to_have_value(str(value))
        return self

    @step
    def clear_retry_max_attempts_with_backspace(self):
        """Clear the workflow-level Max Attempts the way a user does: focus the input,
        move the caret to the end and press Backspace until the saved value is gone."""
        value = self.retry_max_attempts_input.input_value()
        self.retry_max_attempts_input.focus()
        self.retry_max_attempts_input.press("End")
        for _ in value:
            self.retry_max_attempts_input.press("Backspace")
        return self

    @step
    def should_have_retry_max_attempts_empty(self, placeholder: int):
        """Verify the workflow-level Max Attempts input is empty and shows ``placeholder``."""
        expect(self.retry_max_attempts_input).to_have_value("")
        expect(self.retry_max_attempts_input).to_have_attribute(
            "placeholder", str(placeholder)
        )
        return self

    @step
    def should_have_retry_interval_settings(
        self, initial_interval: int, max_interval: int, backoff_factor: int
    ):
        """Verify the workflow-level Initial Interval, Max Interval and Backoff Factor
        inputs show the given values."""
        expect(self.retry_initial_interval_input).to_have_value(str(initial_interval))
        expect(self.retry_max_interval_input).to_have_value(str(max_interval))
        expect(self.retry_backoff_factor_input).to_have_value(str(backoff_factor))
        return self

    @step
    def select_workflow_save_validation(self, label: str):
        """Choose a workflow-level 'Save validation' option."""
        self.workflow_save_validation_select.click()
        self.save_validation_option(label).click()
        return self

    @step
    def save_configuration(self):
        """Save the panel and wait for its confirmation; the panel closes."""
        self.save_button.click()
        Toast(self.page).should_show("Workflow configuration has been saved", ("info",))
        self.wait_for_closed()

    @step
    def save_basic_configuration(self):
        """Save the Basic tab; it shows no toast and only closes the panel.

        The change is stored by the edit page's own Save afterwards.
        """
        self.save_button.click()
        self.wait_for_closed()

    # ------ Footer Button Actions ------
    @step
    def click_save(self):
        """Click the Save button in config panel."""
        self.save_button.click()

    @step
    def click_cancel(self):
        """Click the Cancel button in config panel."""
        self.cancel_button.click()

    # ==============================================
    # METHODS - VERIFICATION & ASSERTIONS
    # ==============================================

    # ------ Project Selection Verifications ------
    @step
    def should_see_project_selected(self, project_name: str):
        """Verify the currently selected project name."""
        expect(self.project_dropdown).to_have_value(project_name)

    @step
    def should_have_project_dropdown_visible(self):
        """Verify that the project dropdown is visible."""
        expect(self.project_dropdown).to_be_visible()

    @step
    def should_have_project_selected(self, project_name: str):
        """Verify that the specified project is selected."""
        expect(self.project_label).to_have_text(project_name)

    # ------ Shared Switch Verifications ------
    @step
    def should_have_shared_switch_checked(self):
        """Verify that the shared switch is checked."""
        # Check the hidden checkbox's checked state
        expect(self.shared_switch_checkbox).to_be_checked()

    @step
    def should_have_shared_switch_unchecked(self):
        """Verify that the shared switch is unchecked."""
        # Check the hidden checkbox's checked state
        expect(self.shared_switch_checkbox).not_to_be_checked()

    # ------ Form Field Verifications ------
    @step
    def should_have_name_field_value(self, expected_value: str):
        """Verify that the name field has the expected value."""
        expect(self.name_input).to_have_value(expected_value)

    @step
    def should_have_empty_name_field(self):
        """Verify that the name field is empty."""
        expect(self.name_input).to_have_value("")

    @step
    def should_have_description_field_value(self, expected_value: str):
        """Verify that the description field has the expected value."""
        expect(self.description_textarea).to_have_value(expected_value)

    @step
    def should_have_start_hint_value(self, expected_value: str):
        """Verify that the Start Hint box holds the expected text."""
        expect(self.start_hint_textarea).to_have_value(expected_value)

    @step
    def should_have_empty_description_field(self):
        """Verify that the description field is empty."""
        expect(self.description_textarea).to_have_value("")

    @step
    def should_have_icon_url_field_value(self, expected_value: str):
        """Verify that the icon URL field has the expected value."""
        expect(self.icon_url_input).to_have_value(expected_value)

    @step
    def should_show_icon_preview(self):
        """Verify the chosen icon is previewed."""
        expect(self.icon_preview).to_be_visible()

    @step
    def should_not_show_icon_preview(self):
        """Verify no icon preview is shown."""
        expect(self.icon_preview).to_have_count(0)

    @step
    def should_have_uploaded_icon_name(self, extension: str):
        """Verify the icon field holds the server-generated file name with the extension."""
        expect(self.icon_url_input).to_have_value(
            re.compile(rf"^[0-9a-f]{{32}}\.{extension}$")
        )

    @step
    def should_have_icon_hint(self):
        """Verify the icon input shows the PNG, JPEG, SVG and 512 KB limits."""
        expect(self.icon_hint).to_be_visible()

    @step
    def should_show_icon_error(self, message: str):
        """Verify an icon upload error message is shown (inline or in a toast)."""
        expect(self.page.get_by_text(message).first).to_be_visible()

    @step
    def should_have_empty_icon_url_field(self):
        """Verify that the icon URL field is empty."""
        expect(self.icon_url_input).to_have_value("")

    @step
    def should_have_name_is_required_message(self):
        """Verify that 'Name is required' validation message is displayed."""
        validation_message = self.page.get_by_text("Name is required")
        expect(validation_message).to_be_visible()

    @step
    def should_have_valid_icon_url_is_required_message(self):
        """Verify that 'Icon URL must be a valid URL' validation message is displayed."""
        validation_message = self.page.get_by_text("Icon URL must be a valid URL")
        expect(validation_message).to_be_visible()

    # ------ Categories Verifications ------
    @step
    def should_have_categories_below_icon_url(self):
        """Verify that the Categories field is displayed below the Icon URL field."""
        expect(self.icon_url_input).to_be_visible()
        expect(self.categories_dropdown).to_be_visible()
        self.page.wait_for_function(
            "([categories, icon]) => categories.getBoundingClientRect().top"
            " > icon.getBoundingClientRect().bottom - 1",
            arg=[
                self.categories_dropdown.element_handle(),
                self.icon_url_input.element_handle(),
            ],
        )

    @step
    def should_have_categories_selected(self, names: list[str]):
        """Verify that exactly the given categories are selected in the multiselect."""
        self.categories_dropdown.click()
        expect(self.categories_listbox).to_be_visible()
        expect(
            self.categories_listbox.get_by_role("option", selected=True)
        ).to_have_count(len(names))
        for name in names:
            expect(self.category_option(name)).to_have_attribute(
                "aria-selected", "true"
            )
        self.page.keyboard.press("Escape")
        expect(self.categories_listbox).to_be_hidden()

    @step
    def should_see_max_categories_error(self):
        """Verify that the 'You can select maximum 3 categories' error is displayed."""
        expect(self.max_categories_error).to_be_visible()

    # ------ YAML Configuration Verifications ------
    @step
    def should_have_yaml_editor_visible(self):
        """Verify that the YAML editor is visible."""
        expect(self.yaml_config_header).to_be_visible()
        expect(self.yaml_editor_text_layer).to_be_visible()

    @step
    def should_have_yaml_editor_containing(self, text: str):
        """Verify that the inline YAML editor document contains ``text`` (read through the Ace API)."""
        expect(self.yaml_editor_text_layer).to_be_visible()
        self.page.wait_for_function(
            """(text) => {
                const el = document.querySelector('[data-name="yaml_config"]');
                return !!(el && el.env && el.env.editor && el.env.editor.getValue().includes(text));
            }""",
            arg=text,
        )

    @step
    def should_have_yaml_editor_with_content(self, expected_config):
        """Verify that the YAML editor has content."""
        yaml_content_cleaned = self.get_yaml_content()

        # Normalize whitespace for comparison
        expected_lines = [
            line.strip() for line in expected_config.strip().split("\n") if line.strip()
        ]
        actual_lines = [
            line.strip()
            for line in yaml_content_cleaned.strip().split("\n")
            if line.strip()
        ]

        assert expected_lines == actual_lines, (
            f"YAML content mismatch.\nExpected:\n{expected_config}\n\nActual:\n{yaml_content_cleaned}"
        )

    @step
    def should_have_yaml_tab_selected(self):
        """The panel shows its YAML tab."""
        expect(self.config_panel).to_be_visible()
        expect(self.yaml_tab).to_have_attribute("aria-selected", "true")
        return self

    @step
    def should_have_yaml_cursor_on_line_containing(self, text: str):
        """The YAML editor cursor sits on a line that contains ``text`` (read through the Ace API)."""
        expect(self.yaml_editor_text_layer).to_be_visible()
        self.page.wait_for_function(
            """(text) => {
                const el = document.querySelector('[data-name="yaml_config"]');
                if (!(el && el.env && el.env.editor)) return false;
                const editor = el.env.editor;
                const row = editor.getCursorPosition().row;
                return editor.session.getLine(row).includes(text);
            }""",
            arg=text,
        )
        return self

    # ------ Contracts Verifications ------
    @step
    def should_have_contracts_controls(self):
        """The workflow-level 'Save validation' select and 'Require input contracts' switch are shown."""
        expect(self.workflow_save_validation_select).to_be_visible()
        expect(
            self.config_panel.get_by_text("Save validation", exact=True)
        ).to_be_visible()
        # The switch input is visually hidden (sr-only), so count it in the DOM.
        expect(self.require_input_contracts_switch).to_have_count(1)
        expect(
            self.config_panel.get_by_text("Require input contracts", exact=True)
        ).to_be_visible()
        return self

    @step
    def should_have_runtime_validation_hint(self, hint: str):
        """The workflow 'Runtime validation' select is shown and its help reads ``hint``."""
        expect_runtime_validation_hint(
            self.config_panel, WORKFLOW_RUNTIME_VALIDATION_SELECT_ID, hint
        )
        return self

    # ------ Config Panel Verifications ------
    @step
    def should_be_visible(self):
        """Verify that config panel is visible."""
        expect(self.config_panel).to_be_visible()

    @step
    def should_be_hidden(self):
        """Verify that config panel is hidden."""
        expect(self.config_panel).not_to_be_visible()

    # ------ Footer Button Verifications ------
    @step
    def should_have_save_button_visible(self):
        """Verify that Save button is visible."""
        expect(self.save_button).to_be_visible()

    @step
    def should_have_save_button_enabled(self):
        """Verify that Save button is enabled."""
        expect(self.save_button).to_be_enabled()

    @step
    def should_have_save_button_disabled(self):
        """Verify that Save button is disabled."""
        expect(self.save_button).to_be_disabled()

    @step
    def should_have_cancel_button_visible(self):
        """Verify that Cancel button is visible."""
        expect(self.cancel_button).to_be_visible()

    # ------ YAML Editor Tab Verifications ------
    @step
    def should_have_yaml_tabs_visible(self):
        """Verify that YAML editor header controls are visible.

        The old tab-based UI (Edit mode / Version History tabs) was replaced by a
        popup.  This method now checks for the Version History
        button (either 'Version History' in the standalone YAML editor or
        'Version History (YAML)' in the visual editor's YAML panel).
        """
        expect(
            self.version_history_button.or_(self.version_history_yaml_button).first
        ).to_be_visible()
        return self

    @step
    def should_have_current_version_tab_active(self):
        """Verify that Edit Current Version tab is active."""
        # Active tabs have bold font and primary border color
        # They also have cursor-default instead of cursor-pointer
        expect(self.edit_current_version_tab).to_have_css("font-weight", "600")
        expect(self.edit_current_version_tab).to_have_css("cursor", "default")
        return self
