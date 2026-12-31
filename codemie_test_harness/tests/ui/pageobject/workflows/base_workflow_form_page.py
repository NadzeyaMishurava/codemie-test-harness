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

import re
import time
from collections import Counter

from hamcrest import assert_that, has_length
from playwright.sync_api import Locator, Page, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.pageobject.components import Menu, WorkflowSidebar
from codemie_test_harness.tests.ui.pageobject.components.unsaved_changes_dialog import (
    UnsavedPanelChangesDialog,
)
from codemie_test_harness.tests.ui.pageobject.workflows.node_state_settings_panel import (
    NodeStateSettingsPanel,
)
from codemie_test_harness.tests.ui.pageobject.workflows.workflow_config_panel import (
    WorkflowConfigPanel,
)
from codemie_test_harness.tests.ui.pageobject.workflows.workflow_issues_panel import (
    WorkflowIssuesPanel,
)
from codemie_test_harness.tests.ui.pageobject.workflows.workflow_version_history_popup import (
    WorkflowVersionHistoryPopup,
)
from codemie_test_harness.tests.ui.pageobject.workflows.workflow_findings_common import (
    expect_no_findings_badge,
    workflow_canvas,
)

# Node outline of a node flagged by issues (frontend editor/nodes/common.ts NODE_OUTLINE_CLASS).
NODE_OUTLINE_CLASS = {
    "error": "outline-failed-secondary",
    "warning": "outline-aborted-secondary",
}

# Quiet window with no new update request before counting them, and the cap on waiting for it.
UPDATE_REQUESTS_SETTLE_MS = 2_000
UPDATE_REQUESTS_SETTLE_TIMEOUT_MS = 10_000

# A busy installation needs more than the default 5 s to load a workflow into the editor.
_CANVAS_LOAD_TIMEOUT_MS = 30000


class BaseWorkflowFormPage(BasePage):
    """Base class for workflow form pages with common elements and methods for Visual Editor."""

    def __init__(self, page: Page):
        super().__init__(page)
        self.sidebar = WorkflowSidebar(page)
        self._menu = Menu(page)
        self._config_panel = WorkflowConfigPanel(page)
        self.issues_panel = WorkflowIssuesPanel(page)
        self._update_requests: list[str] = []
        self._update_request_listener = None

    # ==============================================
    # PROPERTIES - UI ELEMENTS
    # ==============================================

    # ------ Header Elements ------

    @property
    def cancel_button(self) -> Locator:
        """Cancel button in the header."""
        # Use nth(0) to explicitly get the first Cancel button (header)
        # when node config panel is open, there are multiple Cancel buttons
        return self.page.get_by_role("button", name="Cancel").nth(0)

    @property
    def save_button(self) -> Locator:
        """Save button in the header."""
        return self.page.get_by_role("button", name="Save", exact=True).first

    @property
    def save_and_run_button(self) -> Locator:
        """Save and Run button in the header."""
        return self.page.get_by_role("button", name="Save and Run")

    @property
    def done_button(self) -> Locator:
        """'Done' header button, shown instead of Cancel after a save with warnings."""
        return self.page.get_by_role("button", name="Done", exact=True)

    @property
    def saved_button(self) -> Locator:
        """Disabled 'Saved' header button, shown instead of Save after a save with warnings."""
        return self.page.get_by_role("button", name="Saved", exact=True)

    @property
    def run_anyway_button(self) -> Locator:
        """'Run anyway' header button, shown instead of Save and Run after a save with warnings."""
        return self.page.get_by_role("button", name="Run anyway")

    @property
    def run_popup(self) -> Locator:
        """'New Workflow Execution' dialog that starts a run."""
        return self.page.get_by_role("dialog", name="New Workflow Execution")

    # ------ Toolbar Elements ------

    @property
    def check_button(self) -> Locator:
        """'Check' toolbar button: validates the current draft without saving it."""
        return self.page.get_by_role("button", name="Check", exact=True)

    @property
    def load_example_button(self) -> Locator:
        """Load Example button in toolbar."""
        return self.page.get_by_role("button", name="Load Example")

    @property
    def beautify_button(self) -> Locator:
        """Beautify layout button in toolbar."""
        return self.page.get_by_role("button", name="Beautify layout")

    @property
    def yaml_button(self) -> Locator:
        """YAML button in toolbar."""
        return self.page.get_by_role("button", name="YAML")

    @property
    def workflow_config_button(self) -> Locator:
        """Workflow Config button in toolbar."""
        return self.page.get_by_role("button", name="Workflow Config")

    # ------ Visual Editor Sidebar (Nodes Palette) ------

    @property
    def nodes_sidebar(self) -> Locator:
        """Left sidebar with draggable nodes."""
        return self.page.get_by_role("complementary").filter(
            has=self.page.get_by_role("heading", name="Nodes")
        )

    @property
    def collapse_sidebar_button(self) -> Locator:
        """Collapse sidebar button."""
        return self.page.get_by_role("button", name="Collapse sidebar")

    @property
    def conditional_node_button(self) -> Locator:
        """Conditional node button in palette."""
        return self.page.get_by_role("button", name="Conditional")

    @property
    def switch_node_button(self) -> Locator:
        """Switch node button in palette."""
        return self.page.get_by_role("button", name="Switch")

    @property
    def iterator_node_button(self) -> Locator:
        """Iterator node button in palette."""
        return self.page.get_by_role("button", name="Iterator")

    @property
    def assistant_node_button(self) -> Locator:
        """Assistant node button in palette."""
        return self.page.get_by_role("button", name="Assistant", exact=True)

    @property
    def tool_node_button(self) -> Locator:
        """Tool node button in palette."""
        return self.page.get_by_role("button", name="Tool").first

    @property
    def custom_node_button(self) -> Locator:
        """Custom node button in palette."""
        return self.page.get_by_role("button", name="Custom")

    @property
    def transform_node_button(self) -> Locator:
        """Transform node button in palette."""
        return self.page.get_by_role("button", name="Transform")

    @property
    def note_node_button(self) -> Locator:
        """Note node button in palette."""
        return self.page.get_by_role("button", name="Note")

    # ------ Visual Editor Canvas ------

    @property
    def canvas(self) -> Locator:
        """Main visual editor canvas."""
        return workflow_canvas(self.page)

    @property
    def start_node(self) -> Locator:
        """Start node on canvas."""
        return self.canvas.get_by_text("Start")

    @property
    def end_node(self) -> Locator:
        """End node on canvas."""
        return self.canvas.get_by_text("End")

    @property
    def canvas_zoom_in_button(self) -> Locator:
        """Zoom in button on canvas."""
        return self.page.get_by_role("button", name="Zoom in")

    @property
    def canvas_zoom_out_button(self) -> Locator:
        """Zoom out button on canvas."""
        return self.page.get_by_role("button", name="Zoom out")

    @property
    def canvas_fit_view_button(self) -> Locator:
        """Fit view button on canvas."""
        return self.page.get_by_role("button", name="Fit view")

    @property
    def canvas_lock_button(self) -> Locator:
        """Lock button on canvas."""
        return self.page.get_by_role("button", name="Lock")

    @property
    def canvas_download_button(self) -> Locator:
        """Download button on canvas."""
        return self.page.get_by_role("button", name="Download")

    @property
    def canvas_nodes(self) -> Locator:
        """All node elements rendered on the visual editor canvas.

        The Visual Editor is built on ReactFlow. Confirmed via live
        playwright-cli DOM inspection
        (Edit Workflow page): each node renders with class
        ``react-flow__node react-flow__node-<type>`` and
        ``data-testid="rf__node-<state_id>"`` (e.g. ``rf__node-start``,
        ``rf__node-end``, ``rf__node-<assistant_state_id>``).
        """
        return self.canvas.locator(".react-flow__node")

    @property
    def canvas_edges(self) -> Locator:
        """All edges (transitions) rendered on the visual editor canvas.

        The ReactFlow edge wrapper carries the ``react-flow__edge`` class; there is
        one per transition (confirmed on the Edit Workflow page of a 59-node graph).
        """
        return self.canvas.locator(".react-flow__edge")

    def canvas_node_for_state(self, state_id: str) -> Locator:
        """Canvas node of the state or generated node ``state_id``.

        ReactFlow renders it with ``data-testid="rf__node-<state_id>"``.
        """
        return self.canvas.locator(
            f'.react-flow__node[data-testid="rf__node-{state_id}"]'
        )

    @property
    def non_default_canvas_nodes(self) -> Locator:
        """Canvas nodes excluding the default "Start"/"End" nodes.

        Uses the confirmed ``data-testid="rf__node-start"``/``rf__node-end``
        attributes (stable regardless of node display text) rather than
        text-based filtering. Useful for asserting that content (e.g.
        AI-generated states) was actually added to the canvas, without
        depending on non-deterministic generated node names/content.
        """
        return self.canvas.locator(
            '.react-flow__node:not([data-testid="rf__node-start"])'
            ':not([data-testid="rf__node-end"])'
        )

    # ==============================================
    # METHODS - ACTIONS & INTERACTIONS
    # ==============================================

    # ------ Header Actions ------
    @step
    def click_back(self):
        """Click the back button."""
        self.back_button.click()

    @step
    def click_cancel(self):
        """Click the cancel button."""
        self.cancel_button.click()

    @step
    def click_save(self):
        """Click the save button."""
        self.save_button.click()

    @step
    def wait_for_save_redirect(self):
        """Wait for the page to stabilize after saving the workflow."""
        self.page.wait_for_load_state("networkidle", timeout=30000)

    @step
    def click_save_and_run(self):
        """Click the save and run button."""
        self.save_and_run_button.click()

    @step
    def click_done(self):
        """Click 'Done' in the header (saved-with-warnings state)."""
        self.done_button.click()

    @step
    def click_run_anyway(self):
        """Click 'Run anyway' in the header (saved-with-warnings state)."""
        self.run_anyway_button.click()

    @step
    def start_counting_update_requests(self, workflow_id: str):
        """Record every update request (PUT v1/workflows/<id>) the page sends from now on."""
        self.stop_counting_update_requests()
        self._update_requests = []
        suffix = f"/v1/workflows/{workflow_id}"

        def _record(request):
            if request.method == "PUT" and request.url.split("?")[0].endswith(suffix):
                self._update_requests.append(request.url)

        self.page.on("request", _record)
        self._update_request_listener = _record
        return self

    def stop_counting_update_requests(self):
        """Remove the listener added by ``start_counting_update_requests``, if any."""
        if self._update_request_listener is not None:
            self.page.remove_listener("request", self._update_request_listener)
            self._update_request_listener = None
        return self

    # ------ Toolbar Actions ------
    @step
    def click_check(self):
        """Click the 'Check' toolbar button."""
        self.check_button.click()

    @step
    def open_workflow_config_panel(self) -> WorkflowConfigPanel:
        """
        Open the workflow config panel if not already open.

        Returns:
            WorkflowConfigPanel: The config panel component instance
        """
        if not self._config_panel.is_visible():
            self.workflow_config_button.click()
            expect(self._config_panel.config_panel).to_be_visible()

        return self._config_panel

    @step
    def open_yaml_panel(self) -> WorkflowConfigPanel:
        """
        Open Workflow config panel with YAML tab.

        Returns:
            WorkflowConfigPanel: The config panel component instance
        """
        self.yaml_button.click()
        expect(self._config_panel.yaml_tab).to_be_visible()
        return self._config_panel

    @step
    def open_visual_version_history(self) -> WorkflowVersionHistoryPopup:
        """Open the graph version comparison from the editor's
        'Version History (visual editor)' button."""
        self._config_panel.version_history_visual_editor_button.click()
        popup = WorkflowVersionHistoryPopup(self.page)
        popup.should_be_visible()
        return popup

    @property
    def workflow_config_panel(self) -> WorkflowConfigPanel:
        """The workflow configuration panel, whichever tab it shows."""
        return self._config_panel

    @step
    def replace_yaml_config(self, yaml_config: str):
        """Replace the whole YAML in the YAML panel and commit it with the panel's Save.

        The workflow itself is not saved; use the header Save, Save and Run or Check next.
        """
        yaml_panel = self.open_yaml_panel()
        yaml_panel.fill_yaml_config(yaml_config)
        yaml_panel.click_save()
        return self

    @step
    def click_beautify(self):
        """Click beautify layout button."""
        self.beautify_button.click()

    # ------ Node Palette Actions ------
    @step
    def add_assistant_node(self):
        """Add assistant node to canvas by clicking it in palette."""
        self.assistant_node_button.click()
        # Wait for the node to be added and state to update
        self.canvas.get_by_text("Assistant_1").wait_for(state="visible", timeout=5000)

    @step
    def wait_for_workflow_nodes(self):
        """Wait until the nodes of the opened workflow are drawn on the canvas."""
        expect(self.non_default_canvas_nodes.first).to_be_visible(
            timeout=_CANVAS_LOAD_TIMEOUT_MS
        )
        return self

    @step
    def open_node(self, state_id: str):
        """Open the config panel of the node ``state_id``, once it is on the canvas."""
        node = self.canvas_node_for_state(state_id)
        expect(node).to_be_visible(timeout=_CANVAS_LOAD_TIMEOUT_MS)
        node.click()
        return self

    @step
    def add_tool_node(self):
        """Add tool node to canvas by clicking it in palette."""
        self.tool_node_button.click()

    @step
    def add_custom_node(self):
        """Add custom node to canvas by clicking it in palette (no custom node type is chosen yet)."""
        self.custom_node_button.click()

    @step
    def add_conditional_node(self):
        """Add conditional node to canvas by clicking it in palette."""
        self.conditional_node_button.click()

    @step
    def add_iterator_node(self):
        """Add iterator node to canvas by clicking it in palette."""
        self.iterator_node_button.click()

    @step
    def add_node_from_sidebar(self, label: str):
        """Add a node by clicking its button (exact label) in the nodes palette."""
        self.page.get_by_role("button", name=label, exact=True).click()

    @step
    def click_first_generated_node(self):
        """Click the first non-default (non Start/End) node on the canvas.

        Opens that node's configuration panel, mirroring the behavior of
        clicking a manually-added node (see ``add_assistant_node``).
        """
        self.non_default_canvas_nodes.first.click()
        return self

    @step
    def open_assistant_node_config_panel(self):
        """Click the first assistant node on the canvas and wait for its config panel.

        Returns:
            AssistantNodeConfigPanel: The config panel component instance.
        """
        from codemie_test_harness.tests.ui.pageobject.workflows.assistant_node_config_panel import (
            AssistantNodeConfigPanel,
        )

        self.non_default_canvas_nodes.first.click()
        panel = AssistantNodeConfigPanel(self.page)
        expect(panel.config_panel).to_be_visible()
        return panel

    def get_node_config_panel(self) -> NodeStateSettingsPanel:
        """Return the node configuration panel that opens when a node is added or clicked."""
        return NodeStateSettingsPanel(self.page)

    @step
    def open_node_config_panel(self, state_id: str) -> NodeStateSettingsPanel:
        """Click the canvas node of the given state ID and return its configuration panel.

        The node is located by its React Flow ``data-testid="rf__node-<state_id>"``.
        """
        self.canvas.get_by_test_id(f"rf__node-{state_id}").click()
        panel = NodeStateSettingsPanel(self.page)
        expect(panel.config_panel).to_be_visible()
        return panel

    @step
    def open_node_config_panel_discarding_unsaved_changes(
        self, state_id: str
    ) -> NodeStateSettingsPanel:
        """Click the canvas node of ``state_id`` while the open panel holds unsaved input:
        verify the 'Unsaved Changes' prompt, choose Discard and return the node panel."""
        self.canvas.get_by_test_id(f"rf__node-{state_id}").click()
        UnsavedPanelChangesDialog(self.page).should_be_visible().click_discard()
        panel = NodeStateSettingsPanel(self.page)
        expect(panel.config_panel).to_be_visible()
        return panel

    @step
    def drag_node_by_offset(self, node: Locator, dx: float, dy: float):
        """Drag a canvas node by the given pixel offset using mouse actions.

        Args:
            node: Locator for the node to drag (e.g. ``non_default_canvas_nodes.first``).
            dx: Horizontal offset in pixels.
            dy: Vertical offset in pixels.

        Returns:
            The node's bounding box before the drag, for position-change assertions.
        """
        box = node.bounding_box()
        assert box is not None, "Node should be visible before dragging"
        start_x = box["x"] + box["width"] / 2
        start_y = box["y"] + box["height"] / 2

        self.page.mouse.move(start_x, start_y)
        self.page.mouse.down()
        self.page.mouse.move(start_x + dx, start_y + dy, steps=10)
        self.page.mouse.up()
        return box

    # ==============================================
    # METHODS - VERIFICATION & ASSERTIONS (continued)
    # ==============================================
    @step
    def should_have_node_moved(
        self, node: Locator, original_box: dict, min_delta: float = 20
    ):
        """Verify a node's bounding box moved by at least ``min_delta`` px from ``original_box``."""
        moved_box = node.bounding_box()
        assert moved_box is not None, (
            "Node should still be present on the canvas after drag"
        )
        assert (
            abs(moved_box["x"] - original_box["x"]) > min_delta
            or abs(moved_box["y"] - original_box["y"]) > min_delta
        ), (
            f"Expected node position to change after drag. "
            f"Before: {original_box}, After: {moved_box}"
        )
        return self

    # ==============================================
    # METHODS - VERIFICATION & ASSERTIONS
    # ==============================================

    # ------ Save Outcome Verifications ------
    @step
    def should_have_editing_header(self):
        """Header shows Cancel, Save and Save and Run, and none of the saved-with-warnings buttons."""
        expect(self.cancel_button).to_be_visible()
        expect(self.save_button).to_be_visible()
        expect(self.save_and_run_button).to_be_visible()
        expect(self.done_button).to_have_count(0)
        expect(self.run_anyway_button).to_have_count(0)
        return self

    @step
    def should_have_saved_with_warnings_header(self):
        """Header shows Done, a disabled Saved and Run anyway instead of the save buttons."""
        expect(self.done_button).to_be_visible()
        expect(self.saved_button).to_be_disabled()
        expect(self.run_anyway_button).to_be_visible()
        expect(self.page.get_by_role("button", name="Save", exact=True)).to_have_count(
            0
        )
        expect(self.save_and_run_button).to_have_count(0)
        return self

    @step
    def should_show_run_popup(self):
        """The 'New Workflow Execution' dialog is open."""
        expect(self.run_popup).to_be_visible()
        return self

    @step
    def should_not_show_run_popup(self):
        """No 'New Workflow Execution' dialog is open."""
        expect(self.run_popup).to_have_count(0)
        return self

    @step
    def should_have_node_outline(self, state_id: str, outline: str):
        """The canvas node of ``state_id`` has the 'error' (red) or 'warning' (amber) outline."""
        node = self.canvas_node_for_state(state_id).locator(".workflow-base-node")
        expect(node).to_have_class(re.compile(NODE_OUTLINE_CLASS[outline]))
        return self

    @step
    def should_have_no_issue_outline(self, state_id: str):
        """The canvas node of ``state_id`` has neither the red nor the amber issue outline."""
        node = self.canvas_node_for_state(state_id).locator(".workflow-base-node")
        expect(node).to_be_visible()
        expect(node).not_to_have_class(
            re.compile("|".join(NODE_OUTLINE_CLASS.values()))
        )
        return self

    @step
    def should_have_no_node_findings_badge(self):
        """The editor canvas renders its nodes without a runtime findings badge or summary
        (badges exist only in execution mode, useWorkflowEditorExecution.ts)."""
        expect(self.non_default_canvas_nodes.first).to_be_visible()
        expect_no_findings_badge(self.page)
        return self

    @step
    def should_have_sent_update_requests(self, count: int):
        """Exactly ``count`` update requests were sent since ``start_counting_update_requests``.

        Waits until no new update request has arrived for ``UPDATE_REQUESTS_SETTLE_MS``, so
        a duplicate update sent asynchronously right after the UI settles is still counted.
        """
        deadline_ms = UPDATE_REQUESTS_SETTLE_TIMEOUT_MS
        seen = len(self._update_requests)
        while deadline_ms > 0:
            self.page.wait_for_timeout(UPDATE_REQUESTS_SETTLE_MS)
            deadline_ms -= UPDATE_REQUESTS_SETTLE_MS
            if len(self._update_requests) == seen:
                break
            seen = len(self._update_requests)
        assert_that(
            self._update_requests,
            has_length(count),
            "update requests (PUT v1/workflows/<id>) sent by the editor",
        )
        return self

    @step
    def should_be_on_edit_page_of_new_workflow(self):
        """The route was replaced with the edit page of a workflow (``/workflows/<id>/edit``)."""
        expect(self.page).to_have_url(re.compile(r"/workflows/[^/?]+/edit(\?|$)"))
        expect(self.page).not_to_have_url(re.compile(r"/workflows/new"))
        return self

    @step
    def should_have_left_editor(self):
        """The page is neither the new-workflow page nor an edit page any more."""
        expect(self.page).not_to_have_url(re.compile(r"/workflows/(new|[^/]+/edit)"))
        return self

    # ------ Canvas Verifications ------
    @step
    def should_have_canvas_visible(self):
        """Verify that the visual editor canvas is visible."""
        expect(self.canvas).to_be_visible()
        expect(self.start_node).to_be_visible()
        expect(self.end_node).to_be_visible()

    @step
    def should_have_canvas_node_count(self, expected: int, timeout: int = 30000):
        """Verify the canvas holds exactly ``expected`` nodes (start, end, branch and iterator nodes included)."""
        expect(self.canvas_nodes).to_have_count(expected, timeout=timeout)
        return self

    @step
    def should_have_canvas_edge_count(self, expected: int, timeout: int = 30000):
        """Verify the canvas holds exactly ``expected`` edges."""
        expect(self.canvas_edges).to_have_count(expected, timeout=timeout)
        return self

    @step
    def should_have_canvas_node_for_each_state(
        self, state_ids: list[str], timeout: int = 30000
    ):
        """Verify the canvas holds exactly one node for every id in ``state_ids``.

        A node is "off screen" in a large graph but still in the DOM, so the check
        is on presence and count, not on visibility. All ids are read in one query and
        share one ``timeout``; a failure lists every missing or repeated id.
        """
        deadline = time.monotonic() + timeout / 1000
        while True:
            rendered = Counter(
                self.canvas_nodes.evaluate_all(
                    "nodes => nodes.map(node => node.dataset.testid)"
                )
            )
            wrong = {
                state_id: rendered[f"rf__node-{state_id}"]
                for state_id in state_ids
                if rendered[f"rf__node-{state_id}"] != 1
            }
            if not wrong:
                return self
            if time.monotonic() >= deadline:
                raise AssertionError(
                    f"expected exactly one canvas node per state, but {len(wrong)} of "
                    f"{len(state_ids)} states differ (state id: nodes found): {wrong}"
                )
            self.page.wait_for_timeout(250)

    @step
    def should_have_node_on_canvas(self, node_type: str):
        """Verify that a node of the specified type exists on canvas."""
        node = self.canvas.get_by_text(node_type)
        expect(node).to_be_visible()

    @step
    def should_have_assistant_node_visible(self, node_name: str):
        """Verify that an assistant node with the specified name is visible on canvas."""
        assistant_node = self.canvas.get_by_text(node_name)
        expect(assistant_node).to_be_visible()

    @step
    def should_have_generated_nodes(self):
        """Verify at least one non-default (AI-generated) node is on the canvas.

        Does not assert on exact node count/content, since generation is
        LLM-driven and non-deterministic — only that generation populated the
        canvas beyond the default Start/End nodes.
        """
        expect(self.non_default_canvas_nodes.first).to_be_visible(timeout=10000)
        return self

    # NOTE: Old visualization section methods removed as the UI has changed to Visual Editor

    # ------ General Form Verifications ------
    @step
    def should_have_all_form_sections_visible(self):
        """Verify that all main visual editor sections are visible."""
        expect(self.canvas).to_be_visible()
        expect(self.nodes_sidebar).to_be_visible()
        return self

    # ------ Header Button Verifications ------
    @step
    def should_have_save_button_enabled(self):
        """Verify that the save button is enabled."""
        expect(self.save_button).to_be_enabled()
        return self

    @step
    def should_have_save_button_disabled(self):
        """Verify that the save button is disabled."""
        expect(self.save_button).to_be_disabled()
        return self
