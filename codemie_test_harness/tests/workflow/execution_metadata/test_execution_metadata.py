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

"""A step reads the reserved ``codemie_execution`` object of its own run.

The object exists only while the workflow sets ``expose_codemie_execution: true``.
These tests run the real stack end to end: save, validate, execute, read the step output.
"""

import json
import logging

import pytest
from requests.exceptions import HTTPError
from codemie_sdk.models.workflow_state import WorkflowExecutionStatusEnum
from hamcrest import assert_that, contains_string, ends_with, equal_to

from codemie_test_harness.tests.test_data.execution_metadata_test_data import (
    identity_workflow,
    parse_report,
    tool_chain_workflow,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.yaml_utils import prepare_yaml_content


logger = logging.getLogger(__name__)


# TC-011 coverage: steps 1-2
@pytest.mark.sanity
@pytest.mark.workflow
@pytest.mark.api
def test_step_reads_own_execution_identity_link_and_status(
    workflow_utils, yaml_workflow
):
    workflow = yaml_workflow(identity_workflow(expose=True))

    output = workflow_utils.execute_workflow(workflow.id, "report", "read the identity")

    execution = workflow_utils.get_first_execution(workflow)
    report = parse_report(output)
    assert_that(report["execution_id"], equal_to(execution.execution_id))
    assert_that(report["workflow_id"], equal_to(workflow.id))
    # The host comes from the stand's FRONTEND_URL; the route is what the UI serves.
    assert_that(
        report["url"],
        ends_with(
            f"/workflows/{workflow.id}/workflow-executions/{execution.execution_id}"
        ),
    )
    assert_that(report["status"], equal_to("In Progress"))


# TC-012 coverage: steps 1-2 (key omitted, key false); step 3 is the next test
@pytest.mark.workflow
@pytest.mark.api
@pytest.mark.parametrize(
    "expose",
    [None, False],
    ids=["key_omitted", "key_false"],
)
def test_step_cannot_read_execution_metadata_unless_enabled(
    workflow_utils, yaml_workflow, expose
):
    workflow = yaml_workflow(identity_workflow(expose=expose))
    execution_id = workflow_utils.start_run(workflow.id)

    try:
        # The failed step is retried, so the run stays in progress: the step is the signal.
        error = workflow_utils.wait_for_state_status(
            workflow.id, execution_id, "report", WorkflowExecutionStatusEnum.FAILED
        )
    finally:
        try:
            workflow_utils.abort_execution(workflow.id, execution_id)
        except Exception as e:  # never hide the failure of the wait above
            logger.warning(f"Could not abort execution {execution_id}: {e}")

    assert_that(error, contains_string("'codemie_execution' is undefined"))


# TC-012 coverage: step 3
@pytest.mark.workflow
@pytest.mark.api
def test_non_boolean_expose_value_is_rejected_at_save(workflow_utils):
    yaml_config = prepare_yaml_content(
        {
            **identity_workflow(expose=None).model_dump(exclude_none=True),
            "expose_codemie_execution": "sometimes",
        }
    )

    with pytest.raises(HTTPError) as error:
        workflow_utils.send_create_workflow_request(
            yaml_config, workflow_name=get_random_name()
        )

    assert_that(error.value.response.status_code, equal_to(400))
    assert_that(error.value.response.text, contains_string("boolean"))
    assert_that(error.value.response.text, contains_string("expose_codemie_execution"))


# TC-016 coverage: steps 1-2
@pytest.mark.workflow
@pytest.mark.api
def test_tool_arguments_resolve_metadata_and_counters_exclude_the_reading_step(
    workflow_utils, yaml_workflow
):
    workflow = yaml_workflow(tool_chain_workflow(get_random_name()))

    workflow_utils.execute_workflow(workflow.id, "delete_third", "run the tool chain")

    execution = workflow_utils.get_first_execution(workflow)
    outputs = workflow_utils.get_state_outputs(workflow.id, execution.execution_id)
    second = json.loads(outputs["read_second"])["content"]
    third = json.loads(outputs["read_third"])["content"]
    # Each step sees the calls before it, not its own: one write, then two writes.
    assert_that(second, contains_string(f"run={execution.execution_id}"))
    assert_that(second, contains_string("tool_calls_seen=1"))
    assert_that(third, contains_string("tool_calls_seen=2"))
    for state_name in ("delete_first", "delete_second", "delete_third"):
        assert_that(outputs[state_name], contains_string('"deleted": true'))
    # The record counts every direct tool step: three writes, two reads, three deletes.
    record = workflow_utils.get_execution_usage_record(
        workflow.id, execution.execution_id
    )
    assert_that(record["tool_calls"], equal_to(8))
