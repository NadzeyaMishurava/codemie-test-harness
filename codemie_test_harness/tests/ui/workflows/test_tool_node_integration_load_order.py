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

"""A Tool node shows and keeps its saved integration when the integrations list loads late.

The editor builds a Tool node's toolkit from the stored ``integration_alias`` once, when
the toolkits arrive. These tests hold the integrations-list request until after that, the
order a busy stand produces when its integrations list is large.
"""

import pytest
from hamcrest import assert_that, equal_to, has_entries

from codemie_test_harness.tests.ui.pageobject.workflows.edit_workflow_page import (
    EditWorkflowPage,
)
from codemie_test_harness.tests.ui.pageobject.workflows.tool_node_config_panel import (
    ToolNodeConfigPanel,
)
from codemie_test_harness.tests.ui.test_data.workflow_tool_integration_test_data import (
    EDITED_BRANCH_NAME,
    GIT_TOOL,
    GIT_TOOL_STATE_ID,
    GIT_TOOLKIT,
    INTEGRATION_LOADS_LATE_BUG,
    build_git_tool_workflow_yaml,
    stored_tool,
)


def _open_tool_node_before_integrations_load(page, workflow_id) -> ToolNodeConfigPanel:
    """Open the Git Tool node with the integrations list held until the form is built."""
    edit_page = EditWorkflowPage(page)
    edit_page.hold_integrations_requests()
    edit_page.navigate_to(workflow_id, wait_for_network_idle=False)
    edit_page.canvas_node_for_state(GIT_TOOL_STATE_ID).click()

    tool_panel = ToolNodeConfigPanel(page)
    tool_panel.should_be_visible()
    tool_panel.should_have_tool_bound(GIT_TOOL)

    edit_page.release_held_integrations_requests()
    return tool_panel


@pytest.mark.gitlab
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.xfail(strict=True, reason=INTEGRATION_LOADS_LATE_BUG)
def test_tool_node_shows_saved_integration_when_integrations_load_late(
    page, workflow_factory, gitlab_integration
):
    """The toolkit shows the saved integration, not Automatic Credentials Lookup."""
    workflow = workflow_factory(build_git_tool_workflow_yaml(gitlab_integration.alias))

    tool_panel = _open_tool_node_before_integrations_load(page, workflow.id)
    tool_panel.open_available_tools_panel(GIT_TOOLKIT)

    tool_panel.should_have_integration_selected(gitlab_integration.alias)


@pytest.mark.gitlab
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.xfail(strict=True, reason=INTEGRATION_LOADS_LATE_BUG)
def test_tool_node_keeps_saved_integration_when_edited_after_integrations_load_late(
    page, workflow_factory, gitlab_integration, workflow_utils
):
    """Editing a tool argument and saving keeps the node's saved integration."""
    workflow = workflow_factory(build_git_tool_workflow_yaml(gitlab_integration.alias))

    tool_panel = _open_tool_node_before_integrations_load(page, workflow.id)
    tool_panel.fill_tool_argument("Branch Name", EDITED_BRANCH_NAME)
    tool_panel.save()
    EditWorkflowPage(page).save_workflow()

    saved = stored_tool(workflow_utils.get_workflow(workflow.id).yaml_config)
    assert_that(saved["tool_args"]["branch_name"], equal_to(EDITED_BRANCH_NAME))
    assert_that(saved, has_entries(integration_alias=gitlab_integration.alias))
