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

"""UI E2E tests for the Workflow Version History popup.

Covers:
    TC_006 — Version History button accessible from the visual editor YAML panel.
    A node's runtime_validation change counts as a change in the graph comparison.
"""

import pytest
from hamcrest import assert_that, equal_to
from playwright.sync_api import expect

from codemie_test_harness.tests.ui.pageobject.workflows.edit_workflow_page import (
    EditWorkflowPage,
)
from codemie_test_harness.tests.ui.pageobject.workflows.workflow_version_history_popup import (
    WorkflowVersionHistoryPopup,
)
from codemie_test_harness.tests.ui.test_data.workflow_execution_findings_test_data import (
    MODIFIED_DIFF_TAG,
    RUNTIME_CHECKS_COMPONENT_ID,
    RUNTIME_MODE_STATE_ID,
    STRICT_MODE,
    build_runtime_mode_yaml,
    stored_runtime_validation,
)


# ---------------------------------------------------------------------------
# TC_006
# ---------------------------------------------------------------------------


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_version_history_button_accessible_from_visual_editor(page, test_workflow):
    """Version History button is present and opens the popup from the visual editor YAML panel.


    Preconditions (from cases.json):
        - user authenticated with edit access
        - workflow has at least one version
        - workflow editing page open in visual (YAML) editor view

    Evidence: src/pages/workflows/editor/configPanels/YamlPanel.tsx:139
        WorkflowYamlHeaderActions wired with aria-label 'Version History (visual editor)'
        so users in the visual editor can also access version history.
    """
    edit_page = EditWorkflowPage(page)

    # Navigate to the edit workflow page (= visual editor by default).
    edit_page.navigate_to(test_workflow.id)
    edit_page.should_be_on_edit_workflow_page()

    # Open the visual editor's YAML panel via the toolbar YAML button.
    # YamlPanel.tsx renders WorkflowYamlHeaderActions with
    # aria-label='Version History (visual editor)' (YamlPanel.tsx:139).
    config_panel = edit_page.open_yaml_panel()

    # Step 1: Assert the 'Version History (visual editor)' button is present and visible.
    expect(config_panel.version_history_visual_editor_button).to_be_visible()

    # Step 2: Click the button — WorkflowVersionHistoryPopup should open.
    config_panel.version_history_visual_editor_button.click()

    popup = WorkflowVersionHistoryPopup(page)
    popup.should_be_visible()


@pytest.mark.requires_capability(RUNTIME_CHECKS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.ui
def test_runtime_validation_change_shows_as_modified_node_in_version_comparison(
    page, workflow_factory, workflow_utils
):
    # @case runtime-contract-findings-execution-view_TC_014
    """Changing only a node's runtime_validation (warn to strict) in the editor and saving
    makes that node, and only that node, MODIFIED in the version comparison
    (runtime_validation is a semantic state field, diffWorkflowGraphSnapshot.ts)."""
    workflow = workflow_factory(build_runtime_mode_yaml())
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    panel = edit_page.open_node_config_panel(RUNTIME_MODE_STATE_ID)
    panel.select_runtime_validation(STRICT_MODE)
    panel.click_save()
    edit_page.save_workflow()

    assert_that(
        stored_runtime_validation(
            workflow_utils.get_workflow(workflow.id).yaml_config, RUNTIME_MODE_STATE_ID
        ),
        equal_to(STRICT_MODE),
        f"the UI save must store runtime_validation '{STRICT_MODE}' "
        f"on '{RUNTIME_MODE_STATE_ID}'",
    )

    edit_page.navigate_to(workflow.id)
    popup = edit_page.open_visual_version_history()
    popup.should_show_node_diff_tag(RUNTIME_MODE_STATE_ID, MODIFIED_DIFF_TAG)
