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

"""Page object for the State Settings of any node configuration panel.

The Tool, Sub-workflow, Custom, Assistant and Transform panels share the same
State Settings block (State ID, Task, four switches) and a "Contracts" block (Input
contract, Output contract, Save validation). Which of their fields are rendered depends
on the node type; this class asserts that.

Contracts evidence (frontend): ContractFields.tsx (labels, placeholders, select id
``node_validation_mode_select``), CommonStateFields.tsx (the "Contracts" accordion,
expanded by default), Textarea.tsx / FieldAnnouncer.tsx (amber warning and red error
styling of a field).

Runtime validation (frontend): ContractFields.tsx select id
``node_runtime_validation_select``, shown only while runtime contract checks are on and a
check runs on the node (CommonStateFields.tsx); its help is the "More information" button
next to the label (Select.tsx, TooltipButton.tsx ``data-tooltip-content``).

Retry Policy (frontend): CommonStateFields.tsx, the "Retry Policy" accordion (collapsed
by default) with the Attempts input ``name="retry_policy.max_attempts"``; an empty input's
placeholder is the workflow-level Max Attempts, or 10 when the workflow sets none.

Transform mappings (frontend): MappingBuilder.tsx / MappingRow.tsx, each mapping row starts
collapsed behind a "Toggle <output field>" button; a constant mapping shows its value in the
"Constant Value" field (StructuredValueField.tsx): a saved list or object in a multi-line
box as ``JSON.stringify(value, null, 2)``, any other value in a single-line text input.
"""

import json
import re
from typing import Any, Optional

from playwright.sync_api import Locator, Page, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.workflows.workflow_findings_common import (
    expect_runtime_validation_hint,
)

CUSTOM_NODE_TYPE_PLACEHOLDER = "Select a custom node type"
REQUIRED_FIELD_ERROR = "Field is required"
NODE_SAVE_VALIDATION_SELECT_ID = "node_validation_mode_select"
NODE_RUNTIME_VALIDATION_SELECT_ID = "node_runtime_validation_select"
FIELD_WARNING_BORDER_CLASS = "border-aborted-secondary"
FIELD_ERROR_BORDER_CLASS = "border-border-error"
FIELD_WARNING_TEXT_CLASS = "text-aborted-primary"
FIELD_ERROR_TEXT_CLASS = "text-text-error"


class NodeStateSettingsPanel(BasePage):
    """Node configuration side panel, focused on its State Settings fields."""

    def __init__(self, page: Page):
        super().__init__(page)

    # ==============================================
    # PROPERTIES - UI ELEMENTS
    # ==============================================

    @property
    def config_panel(self) -> Locator:
        """The node configuration side panel."""
        return self.page.get_by_role("complementary").filter(
            has=self.page.get_by_role("heading", name="Node configuration")
        )

    @property
    def state_id_input(self) -> Locator:
        """State ID input of State Settings."""
        return self.config_panel.get_by_placeholder("e.g., analyze_code", exact=True)

    @property
    def task_textarea(self) -> Locator:
        """Task textarea of State Settings."""
        return self.config_panel.get_by_placeholder(
            "Describe the task for this node", exact=True
        )

    @property
    def output_schema_textarea(self) -> Locator:
        """Output Schema textarea of State Settings."""
        return self.config_panel.get_by_placeholder(
            "Expected output format (JSON Schema)", exact=True
        )

    @property
    def input_contract_textarea(self) -> Locator:
        """Input contract textarea of the Contracts block."""
        return self.config_panel.get_by_placeholder(
            "Expected input format (JSON Schema)", exact=True
        )

    @property
    def save_validation_select(self) -> Locator:
        """Node-level 'Save validation' select of the Contracts block."""
        return self.config_panel.locator(f"#{NODE_SAVE_VALIDATION_SELECT_ID}")

    @property
    def runtime_validation_select(self) -> Locator:
        """Node-level 'Runtime validation' select of the Contracts block."""
        return self.config_panel.locator(f"#{NODE_RUNTIME_VALIDATION_SELECT_ID}")

    @property
    def contracts_heading(self) -> Locator:
        """Heading of the 'Contracts' accordion."""
        return self.config_panel.get_by_role("heading", name="Contracts", exact=True)

    @property
    def field_warnings(self) -> Locator:
        """Amber inline warning messages under the panel fields."""
        return self.config_panel.locator(f".{FIELD_WARNING_TEXT_CLASS}")

    @property
    def field_errors(self) -> Locator:
        """Inline error messages under the panel fields."""
        return self.config_panel.get_by_role("alert")

    @property
    def tool_field_errors(self) -> Locator:
        """Inline error paragraphs under the Tool node form fields (the MCP server field
        included); rendered as a plain ``<p class="text-text-error">``, without a role."""
        return self.config_panel.locator(f"p.{FIELD_ERROR_TEXT_CLASS}")

    @property
    def other_state_settings_switches(self) -> list[Locator]:
        """The four State Settings switches that follow Task and Output Schema:
        Interrupt Before, Finish Iteration, Resolve Dynamic Values in Prompt,
        Result as Human Message."""
        return [
            self.config_panel.get_by_role("switch", name=name)
            for name in (
                "Interrupt Before",
                "Finish Iteration",
                "Resolve Dynamic Values in Prompt",
                "Result as Human Message",
            )
        ]

    @property
    def custom_node_type_selector(self) -> Locator:
        """'Custom node type' selector of the Custom panel."""
        return self.config_panel.locator("#custom-node-selector")

    @property
    def output_template_textarea(self) -> Locator:
        """Output Template textarea, the required config field of the state-processor custom node."""
        return self.config_panel.get_by_placeholder("Enter Output Template", exact=True)

    @property
    def required_field_errors(self) -> Locator:
        """'Field is required' messages shown under required custom node config fields."""
        return self.config_panel.get_by_text(REQUIRED_FIELD_ERROR, exact=True)

    @property
    def retry_policy_header(self) -> Locator:
        """Header of the 'Retry Policy' accordion (an accordion link on Assistant, a
        button on Custom, Tool and Sub-workflow panels)."""
        return self.config_panel.get_by_text("Retry Policy", exact=True)

    @property
    def retry_attempts_input(self) -> Locator:
        """'Attempts' number input of the Retry Policy accordion."""
        return self.config_panel.locator('input[name="retry_policy.max_attempts"]')

    @property
    def retry_initial_interval_input(self) -> Locator:
        """'Initial (s)' number input of the Retry Policy accordion."""
        return self.config_panel.locator('input[name="retry_policy.initial_interval"]')

    @property
    def retry_backoff_factor_input(self) -> Locator:
        """'Backoff' number input of the Retry Policy accordion."""
        return self.config_panel.locator('input[name="retry_policy.backoff_factor"]')

    @property
    def retry_max_interval_input(self) -> Locator:
        """'Max (s)' number input of the Retry Policy accordion."""
        return self.config_panel.locator('input[name="retry_policy.max_interval"]')

    @property
    def save_button(self) -> Locator:
        """Save button in the footer of the node configuration panel."""
        return self.config_panel.get_by_role("button", name="Save")

    @property
    def constant_value_field(self) -> Locator:
        """'Constant Value' control of the expanded constant mapping row (textarea in JSON
        mode, single-line input otherwise)."""
        return self.config_panel.get_by_label("Constant Value")

    @property
    def node_save_button(self) -> Locator:
        """Exact-name Save button of the panel footer (not 'Save validation')."""
        return self.config_panel.get_by_role("button", name="Save", exact=True)

    def mapping_row_toggle(self, output_field: str) -> Locator:
        """Expand/collapse button of the Transform mapping row of ``output_field``."""
        return self.config_panel.get_by_role("button", name=f"Toggle {output_field}")

    def node_section_header(self, title: str) -> Locator:
        """Accordion header of the node-specific configuration section (e.g. 'Tool Configuration')."""
        return self.config_panel.get_by_role("button", name=title).first

    def custom_node_type_option(self, label: str) -> Locator:
        """Option of the opened 'Custom node type' list; the list renders at page level."""
        return self.page.get_by_role("option", name=label, exact=True)

    # ==============================================
    # METHODS - ACTIONS
    # ==============================================

    @step
    def select_runtime_validation(self, mode: str):
        """Choose a 'Runtime validation' option ('warn' or 'strict') without saving."""
        self.runtime_validation_select.click()
        self.page.get_by_role("option", name=mode, exact=True).click()
        expect(self.runtime_validation_select).to_contain_text(mode)
        return self

    @step
    def select_custom_node_type(self, label: str):
        """Choose a custom node type in the selector without saving the node."""
        self.custom_node_type_selector.click()
        self.custom_node_type_option(label).click()
        return self

    @step
    def fill_state_id(self, state_id: str):
        """Replace the State ID."""
        self.state_id_input.fill(state_id)
        return self

    @step
    def fill_input_contract(self, schema: str):
        """Replace the Input contract text."""
        self.input_contract_textarea.fill(schema)
        return self

    @step
    def expand_retry_policy(self):
        """Expand the collapsed 'Retry Policy' accordion and wait for its Attempts input."""
        self.retry_policy_header.click()
        expect(self.retry_attempts_input).to_be_visible()
        return self

    @step
    def clear_retry_attempts_with_backspace(self):
        """Clear the Retry Policy Attempts the way a user does: focus the input, move the
        caret to the end and press Backspace until the saved value is gone."""
        value = self.retry_attempts_input.input_value()
        self.retry_attempts_input.focus()
        self.retry_attempts_input.press("End")
        for _ in value:
            self.retry_attempts_input.press("Backspace")
        return self

    @step
    def click_save(self):
        """Click Save in the node configuration panel footer."""
        self.save_button.click()
        return self

    @step
    def expand_mapping_row(self, output_field: str):
        """Expand the collapsed Transform mapping row of ``output_field`` and wait for its
        'Constant Value' field."""
        toggle = self.mapping_row_toggle(output_field)
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        expect(self.constant_value_field).to_be_visible()
        return self

    @step
    def fill_constant_value(self, text: str):
        """Replace the text of the 'Constant Value' field."""
        self.constant_value_field.fill(text)
        expect(self.constant_value_field).to_have_value(text)
        return self

    @step
    def save_node(self):
        """Click the panel's Save and verify the panel closed (the node was accepted)."""
        self.node_save_button.click()
        expect(self.config_panel).to_be_hidden()
        return self

    @step
    def click_node_save(self):
        """Click the panel's Save without expecting it to close."""
        self.node_save_button.click()
        return self

    # ==============================================
    # METHODS - VERIFICATION & ASSERTIONS
    # ==============================================

    @staticmethod
    def _expect_presence(locator: Locator, present: bool):
        """Assert the element is visible (present=True) or not rendered at all (present=False)."""
        if present:
            expect(locator.first).to_be_visible()
        else:
            expect(locator).to_have_count(0)

    @step
    def should_be_visible(self):
        """Verify the panel is open and its State Settings rendered (State ID visible).

        Call this before any 'absent' assertion so a panel that has not rendered yet
        cannot make a missing-field check pass.
        """
        expect(self.config_panel).to_be_visible()
        expect(self.state_id_input).to_be_visible()
        return self

    @step
    def should_show_node_section(self, title: str):
        """Verify the node-specific configuration section is present (right node-type panel)."""
        expect(self.node_section_header(title)).to_be_visible()
        return self

    @step
    def should_have_task_visibility(self, visible: bool):
        """Verify the Task textarea is shown (visible=True) or absent (visible=False)."""
        self._expect_presence(self.task_textarea, visible)
        return self

    @step
    def should_have_output_schema_visibility(self, visible: bool):
        """Verify the Output Schema textarea is shown (visible=True) or absent (visible=False)."""
        self._expect_presence(self.output_schema_textarea, visible)
        return self

    @step
    def should_have_output_schema_value(self, value: str):
        """Verify the Output contract textarea is shown with ``value``."""
        expect(self.output_schema_textarea).to_have_value(value)
        return self

    @step
    def should_have_retry_attempts(self, value: str, placeholder: str):
        """Verify the Retry Policy Attempts input shows ``value`` ("" when empty) and
        ``placeholder``."""
        expect(self.retry_attempts_input).to_have_value(value)
        expect(self.retry_attempts_input).to_have_attribute("placeholder", placeholder)
        return self

    @step
    def should_have_retry_interval_settings(
        self, initial_interval: int, backoff_factor: int, max_interval: int
    ):
        """Verify the Retry Policy Initial, Backoff and Max inputs show the given values."""
        expect(self.retry_initial_interval_input).to_have_value(str(initial_interval))
        expect(self.retry_backoff_factor_input).to_have_value(str(backoff_factor))
        expect(self.retry_max_interval_input).to_have_value(str(max_interval))
        return self

    @step
    def should_have_input_contract_visibility(self, visible: bool):
        """Verify the Input contract textarea is shown (visible=True) or absent (visible=False)."""
        self._expect_presence(self.input_contract_textarea, visible)
        return self

    @step
    def should_have_save_validation_visibility(self, visible: bool):
        """Verify the node 'Save validation' select is shown (visible=True) or absent."""
        self._expect_presence(self.save_validation_select, visible)
        if visible:
            expect(
                self.config_panel.get_by_text("Save validation", exact=True)
            ).to_be_visible()
        return self

    @step
    def should_have_contracts_accordion_expanded(self):
        """Verify the 'Contracts' accordion is shown and expanded (its Input contract is visible)."""
        expect(self.contracts_heading).to_be_visible()
        expect(self.input_contract_textarea).to_be_visible()
        return self

    @step
    def should_have_no_contract_controls(self):
        """Verify the panel has no Contracts accordion, Input contract, Output contract,
        Save validation or Runtime validation."""
        expect(self.contracts_heading).to_have_count(0)
        expect(self.input_contract_textarea).to_have_count(0)
        expect(self.output_schema_textarea).to_have_count(0)
        expect(self.save_validation_select).to_have_count(0)
        expect(self.runtime_validation_select).to_have_count(0)
        return self

    @step
    def should_have_runtime_validation_hint(self, hint: str):
        """The 'Runtime validation' select is shown and its help reads exactly ``hint``."""
        expect_runtime_validation_hint(
            self.config_panel, NODE_RUNTIME_VALIDATION_SELECT_ID, hint
        )
        return self

    @step
    def should_show_panel_text(self, text: str):
        """Verify the panel shows ``text``; proves the panel of the expected node type rendered."""
        expect(self.config_panel).to_contain_text(text)
        return self

    @step
    def should_have_task_warning(self, message: str):
        """Verify the Task field has the amber warning border and the amber inline ``message``."""
        expect(self.task_textarea).to_be_visible()
        expect(self.task_textarea).to_have_class(
            re.compile(re.escape(FIELD_WARNING_BORDER_CLASS))
        )
        expect(self.field_warnings.filter(has_text=message).first).to_be_visible()
        return self

    @step
    def should_have_input_contract_error(self, message: str):
        """Verify the Input contract field has the red error border and the inline ``message``."""
        expect(self.input_contract_textarea).to_be_visible()
        expect(self.input_contract_textarea).to_have_class(
            re.compile(re.escape(FIELD_ERROR_BORDER_CLASS))
        )
        expect(self.field_errors.filter(has_text=message).first).to_be_visible()
        return self

    @step
    def should_have_other_state_settings_visibility(self, visible: bool):
        """Verify the four State Settings switches after Output Schema are all present or all absent."""
        # Switch inputs are visually hidden (sr-only), so count them in the DOM instead.
        for switch in self.other_state_settings_switches:
            expect(switch).to_have_count(1 if visible else 0)
        return self

    @step
    def should_have_selected_custom_node_type(self, label: Optional[str]):
        """Verify the type selector shows the given type, or its placeholder when label is None."""
        expect(self.custom_node_type_selector).to_contain_text(
            label if label else CUSTOM_NODE_TYPE_PLACEHOLDER
        )
        return self

    @step
    def should_show_required_config_field(self):
        """Verify the state-processor config form (with its required Output Template) rendered."""
        expect(self.output_template_textarea).to_be_visible()
        return self

    @step
    def should_show_required_field_error(self):
        """Verify the 'Field is required' message appears under the missing required config field."""
        expect(self.required_field_errors).to_have_count(1)
        return self

    @step
    def should_show_constant_value_as_json(self, value: Any):
        """Verify 'Constant Value' is the multi-line JSON box holding ``value`` pretty-printed
        with a 2-space indent (``JSON.stringify(value, null, 2)``), not '[object Object]'."""
        field = self.constant_value_field
        expect(field.and_(self.page.locator("textarea"))).to_be_visible()
        expect(field).to_have_value(json.dumps(value, indent=2))
        expect(field).not_to_have_value(re.compile(re.escape("[object Object]")))
        return self

    @step
    def should_show_constant_value_as_text_input(self, text: str):
        """Verify 'Constant Value' is the single-line text input (not the JSON box) showing
        ``text``."""
        field = self.constant_value_field
        expect(field.and_(self.page.locator('input[type="text"]'))).to_be_visible()
        expect(self.config_panel.locator("textarea").and_(field)).to_have_count(0)
        expect(field).to_have_value(text)
        return self

    @step
    def should_show_constant_value_error(self, message: str):
        """Verify the validation ``message`` is shown in the panel under 'Constant Value'."""
        expect(self.config_panel.get_by_text(message, exact=True)).to_be_visible()
        return self

    @step
    def should_have_no_constant_value_error(self, message: str):
        """Verify the validation ``message`` is not shown in the panel."""
        expect(self.config_panel.get_by_text(message, exact=True)).to_have_count(0)
        return self

    @step
    def should_remain_open(self):
        """Verify the node configuration panel is still open (the save did not close it)."""
        expect(self.config_panel).to_be_visible()
        return self

    # ------ MCP servers of the node ------

    @property
    def mcp_servers_section_header(self) -> Locator:
        """'MCP Servers' accordion header of an assistant node panel."""
        return self.node_section_header("MCP Servers")

    @step
    def open_configure_mcp_servers(self):
        """Open the 'Configure MCP Servers' popup of the node's MCP section."""
        self.config_panel.get_by_role("button", name="Configure MCP Servers").click()
        return self

    @step
    def close_configure_mcp_servers(self, card_text: str):
        """Close the 'Configure MCP Servers' popup with Escape and wait until its content
        (``card_text``, a text shown inside it) and any modal mask are gone, so the
        editor takes clicks again."""
        self.page.keyboard.press("Escape")
        expect(self.page.get_by_text(card_text, exact=True)).to_have_count(0)
        expect(self.page.locator(".p-dialog-mask")).to_have_count(0)
        return self

    @step
    def should_have_mcp_section_expanded(self):
        """The 'MCP Servers' accordion is expanded (as Go to Issue leaves it)."""
        expect(self.mcp_servers_section_header).to_have_attribute(
            "aria-expanded", "true"
        )
        return self

    @step
    def should_show_page_text(self, text: str):
        """``text`` is shown on the page, e.g. inside a popup opened from the panel."""
        expect(self.page.get_by_text(text, exact=True).first).to_be_visible()
        return self

    @property
    def select_mcp_server_dialog(self) -> Locator:
        """'Select MCP Server' popup of a Tool node; Go to Issue on an ``mcp_server.*``
        issue opens it by itself (ToolSelector)."""
        return self.page.get_by_role("dialog").filter(has_text="Select MCP Server")

    @step
    def should_mark_server_in_select_mcp_server_dialog(
        self, server_name: str, notice: str
    ):
        """The 'Select MCP Server' popup is open, shows the unavailable-servers ``notice``
        and the card of ``server_name``."""
        dialog = self.select_mcp_server_dialog
        expect(dialog).to_be_visible()
        expect(dialog.get_by_text(notice, exact=True)).to_be_visible()
        expect(dialog.get_by_text(server_name, exact=True).first).to_be_visible()
        return self

    @step
    def cancel_select_mcp_server_dialog(self):
        """Close the 'Select MCP Server' popup with Cancel and wait until it and its modal
        mask are gone, so the editor takes clicks again."""
        dialog = self.select_mcp_server_dialog
        dialog.get_by_role("button", name="Cancel", exact=True).click()
        expect(dialog).to_be_hidden()
        expect(self.page.locator(".p-dialog-mask")).to_have_count(0)
        return self

    @step
    def should_have_field_error(self, message: str):
        """An inline error under a panel field contains ``message``: an ``alert`` on the
        state panel, or the Tool node form's error paragraph."""
        expect(
            self.field_errors.or_(self.tool_field_errors).filter(has_text=message).first
        ).to_be_visible()
        return self

    @step
    def should_mark_unavailable_mcp_server(
        self,
        node_type: str,
        message: str,
        server_name: str,
        section_notice: str,
        card_text: str,
    ):
        """After Go to Issue on an unavailable MCP server, the node points at it.

        A tool node shows ``message`` under its MCP server field and opens the 'Select MCP
        Server' popup with ``section_notice`` and the server card; an assistant node
        expands its MCP Servers section with ``section_notice``, and its 'Configure MCP
        Servers' popup shows the card marked with ``card_text``. The popup is closed
        again so the editor takes clicks.
        """
        if node_type == "tool":
            self.should_have_field_error(message)
            self.should_mark_server_in_select_mcp_server_dialog(
                server_name, section_notice
            )
            return self.cancel_select_mcp_server_dialog()
        self.should_have_mcp_section_expanded()
        self.should_show_panel_text(section_notice)
        self.open_configure_mcp_servers()
        self.should_show_page_text(card_text)
        return self.close_configure_mcp_servers(card_text)
