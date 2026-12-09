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

"""The 'Expose execution metadata' switch of the workflow editor.

Workflow settings, Advanced tab, 'Execution': the switch writes the top-level YAML key
``expose_codemie_execution``. It is off by default, and a workflow saved with the switch
off carries no key. The execution link a running step reads
(``codemie_execution.url``) must open the details page of that run.
"""

import pytest
import yaml
from hamcrest import assert_that, equal_to, has_key, is_not

from codemie_test_harness.tests.test_data.execution_metadata_test_data import (
    identity_workflow,
    parse_report,
)
from codemie_test_harness.tests.ui.pageobject.workflows import WorkflowExecutionsPage
from codemie_test_harness.tests.ui.pageobject.workflows.create_workflow_page import (
    CreateWorkflowPage,
)
from codemie_test_harness.tests.ui.pageobject.workflows.edit_workflow_page import (
    EditWorkflowPage,
)
from codemie_test_harness.tests.utils.yaml_utils import prepare_yaml_content

EXPOSE_KEY = "expose_codemie_execution"


def stored_yaml(workflow_utils, workflow_id: str) -> dict:
    return yaml.safe_load(workflow_utils.get_workflow(workflow_id).yaml_config)


def open_panel_on_execution_settings(page, workflow_id: str):
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow_id)
    panel = edit_page.open_workflow_config_panel()
    panel.open_execution_settings()
    return edit_page, panel


# TC-001 coverage: steps 1-2
# TC-004 coverage: steps 1-2
# TC-008 coverage: steps 1-2
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.parametrize(
    "source",
    ["new_workflow", "yaml_false", "legacy_workflow"],
    ids=["new-TC-001-TC-002", "yaml-false-TC-004", "legacy-TC-008"],
)
def test_expose_execution_metadata_switch_is_off_by_default(
    page, request, workflow_factory, source
):
    """A new workflow, a workflow with the key set to false and a workflow saved before the
    feature (no key) all show the switch off, with the help text that says it is off by default."""
    if source == "new_workflow":
        create_page = CreateWorkflowPage(page)
        create_page.navigate_to()
        panel = create_page.open_workflow_config_panel()
        panel.open_execution_settings()
    else:
        workflow = (
            workflow_factory(
                prepare_yaml_content(
                    identity_workflow(expose=False).model_dump(exclude_none=True)
                )
            )
            if source == "yaml_false"
            else request.getfixturevalue("test_workflow")
        )
        _, panel = open_panel_on_execution_settings(page, workflow.id)

    panel.should_have_expose_execution_metadata(False)
    panel.should_show_expose_execution_metadata_hint()


# TC-003 coverage: steps 1-3
# TC-005 coverage: steps 1-2
# TC-006 coverage: steps 1-3
@pytest.mark.workflow
@pytest.mark.ui
def test_expose_execution_metadata_survives_save_and_reopen(
    page, test_workflow, workflow_utils
):
    edit_page, panel = open_panel_on_execution_settings(page, test_workflow.id)

    panel.set_expose_execution_metadata(True)
    panel.save_configuration()
    edit_page.save_workflow()
    assert_that(
        stored_yaml(workflow_utils, test_workflow.id)[EXPOSE_KEY], equal_to(True)
    )

    edit_page, panel = open_panel_on_execution_settings(page, test_workflow.id)
    panel.should_have_expose_execution_metadata(True)

    panel.set_expose_execution_metadata(False)
    panel.save_configuration()
    edit_page.save_workflow()
    assert_that(
        stored_yaml(workflow_utils, test_workflow.id), is_not(has_key(EXPOSE_KEY))
    )

    _, panel = open_panel_on_execution_settings(page, test_workflow.id)
    panel.should_have_expose_execution_metadata(False)


# TC-007 coverage: steps 1-3
@pytest.mark.workflow
@pytest.mark.ui
def test_cancelling_the_panel_discards_an_unsaved_switch_change(
    page, test_workflow, workflow_utils
):
    edit_page, panel = open_panel_on_execution_settings(page, test_workflow.id)
    panel.set_expose_execution_metadata(True)

    panel.cancel_configuration()

    # Reopen on the same page, without a reload, so only Cancel can have reverted the switch.
    panel = edit_page.open_workflow_config_panel()
    panel.open_execution_settings()
    panel.should_have_expose_execution_metadata(False)
    assert_that(
        stored_yaml(workflow_utils, test_workflow.id), is_not(has_key(EXPOSE_KEY))
    )


# TC-002 coverage: step 2 (the help text under the switch; the UI shows no separate tooltip)
# TC-009 coverage: steps 1-2 (the route names this workflow and run; the prompt on the page is the run's)
@pytest.mark.workflow
@pytest.mark.ui
def test_execution_link_opens_the_details_page_of_that_run(
    page, workflow_factory, workflow_utils
):
    """The link reads like ``<FRONTEND_URL>/workflows/<id>/workflow-executions/<id>``; the
    session of this test must be on the same origin as the stand's ``FRONTEND_URL``."""
    workflow = workflow_factory(
        prepare_yaml_content(
            identity_workflow(expose=True).model_dump(exclude_none=True)
        )
    )
    output = workflow_utils.execute_workflow(workflow.id, "report", "open the link")
    execution = workflow_utils.get_first_execution(workflow)
    report = parse_report(output)
    assert_that(report["execution_id"], equal_to(execution.execution_id))
    assert_that(report["workflow_id"], equal_to(workflow.id))

    details = WorkflowExecutionsPage(page)
    details.open_execution_url(report["url"])

    details.should_be_on_execution(workflow.id, execution.execution_id)
    details.should_be_on_workflow_executions_page()
    details.should_have_prompt_text(execution.prompt)
