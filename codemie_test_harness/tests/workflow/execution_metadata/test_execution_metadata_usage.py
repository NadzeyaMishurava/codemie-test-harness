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

"""Usage of a run: the roll-up of a sub-workflow, the record seen by existing consumers, and its cost.

The assertions use structure and sums, never prices: the price of a call reaches the platform
later and differs between stands.
"""

from time import sleep

import pytest
from codemie_sdk.models.workflow_state import WorkflowExecutionStatusEnum
from hamcrest import (
    assert_that,
    greater_than,
    contains_string,
    equal_to,
    has_key,
    is_,
    is_not,
)

from codemie_test_harness.tests.test_data.execution_metadata_test_data import (
    agent_workflow,
    parent_with_child_workflow,
    parse_report,
)

# The report step waits for missing prices before it reads the usage, so it can start minutes late.
SUB_WORKFLOW_REPORT_TIMEOUT = 420

# Fields of the usage record that consumers of the execution API read today.
USAGE_RECORD_FIELDS = (
    "input_tokens",
    "output_tokens",
    "money_spent",
    "money_spent_pending",
    "money_spent_unavailable",
    "models",
    "breakdown_partial",
)


# TC-018 coverage: step 1
@pytest.mark.workflow
@pytest.mark.api
@pytest.mark.requires_capability("subWorkflowNode")
@pytest.mark.timeout(1200)
@pytest.mark.parametrize(
    "nested",
    [False, True],
    ids=["direct_child", "nested_child"],
)
def test_parent_usage_rolls_up_the_finished_sub_workflow(
    workflow_utils, yaml_workflow, default_llm, nested
):
    """Finished descendants contribute exactly once to the parent usage."""
    model = default_llm.base_name
    leaf = yaml_workflow(agent_workflow(model))

    child = (
        yaml_workflow(parent_with_child_workflow(model, leaf.id)) if nested else leaf
    )
    parent = yaml_workflow(parent_with_child_workflow(model, child.id))

    execution_id = workflow_utils.start_run(parent.id, user_input="run the parent")
    output = workflow_utils.wait_for_state_status(
        parent.id,
        execution_id,
        "report",
        WorkflowExecutionStatusEnum.SUCCEEDED,
        timeout=SUB_WORKFLOW_REPORT_TIMEOUT * (2 if nested else 1),
    )

    report = parse_report(output)
    assert_that(report["children_complete"], equal_to("True"))

    for field in ("llm_calls", "input_tokens", "output_tokens"):
        child_values = [
            int(value) for value in report[f"child_{field}"].split(",") if value
        ]
        assert_that(len(child_values), equal_to(1))
        assert_that(child_values[0], greater_than(0))
        assert_that(
            int(report[f"total_{field}"]),
            equal_to(int(report[f"own_{field}"]) + sum(child_values)),
        )

    if nested:
        child_calls = int(report["child_llm_calls"].rstrip(","))
        assert_that(child_calls, greater_than(1))

        child_execution = workflow_utils.get_first_execution(child)
        child_output = workflow_utils.wait_for_state_status(
            child.id,
            child_execution.execution_id,
            "report",
            WorkflowExecutionStatusEnum.SUCCEEDED,
            timeout=SUB_WORKFLOW_REPORT_TIMEOUT,
        )
        child_report = parse_report(child_output)

        assert_that(child_report["children_complete"], equal_to("True"))

        for field in ("llm_calls", "input_tokens", "output_tokens"):
            leaf_values = [
                int(value)
                for value in child_report[f"child_{field}"].split(",")
                if value
            ]
            assert_that(len(leaf_values), equal_to(1))
            assert_that(leaf_values[0], greater_than(0))
            assert_that(
                int(child_report[f"total_{field}"]),
                equal_to(int(child_report[f"own_{field}"]) + sum(leaf_values)),
            )


# TC-026 coverage: steps 1-3
@pytest.mark.workflow
@pytest.mark.api
def test_workflow_without_the_key_runs_and_keeps_its_usage_record(
    workflow_utils, yaml_workflow, default_llm
):
    workflow = yaml_workflow(agent_workflow(default_llm.base_name))

    workflow_utils.execute_workflow(workflow.id, "ask", "say it")

    execution = workflow_utils.get_first_execution(workflow)
    record = workflow_utils.get_execution_usage_record(
        workflow.id, execution.execution_id
    )
    for field in USAGE_RECORD_FIELDS:
        assert_that(record, has_key(field))
    assert_that(record["input_tokens"], greater_than(0))
    # The execution list item keeps its usage too.
    assert_that(execution.tokens_usage.input_tokens, greater_than(0))
    stored = workflow_utils.get_workflow(workflow.id).yaml_config
    assert_that(stored, is_not(contains_string("expose_codemie_execution")))


# TC-022 coverage: step 3
@pytest.mark.workflow
@pytest.mark.api
@pytest.mark.timeout(600)
def test_settled_cost_leaves_no_pending_model_line(
    workflow_utils, yaml_workflow, default_llm
):
    """Verify final cost consistency and stability across repeated detail reads.

    On a stand that prices calls late, the total settles after the run; the model lines must
    follow it, or ``breakdown_partial`` must say the breakdown is partial.
    """
    workflow = yaml_workflow(agent_workflow(default_llm.base_name))
    workflow_utils.execute_workflow(workflow.id, "ask", "say it")
    execution = workflow_utils.get_first_execution(workflow)

    record = workflow_utils.wait_until_cost_not_pending(
        workflow.id, execution.execution_id, timeout=420
    )

    if record["money_spent_pending"]:
        pytest.fail(
            "precondition not met: the total cost was still pending at the end of the wait"
        )

    if record["money_spent_unavailable"]:
        pytest.skip("Cost is unavailable; final cost consistency cannot be verified")

    models = record["models"]
    assert_that(len(models), greater_than(0))

    pending_lines = [model for model in models if model["money_spent_pending"]]
    assert_that(
        pending_lines == [] or record["breakdown_partial"] is True,
        is_(True),
        f"model lines still pending after the total settled: {pending_lines}",
    )

    if not record["breakdown_partial"]:
        assert record["money_spent"] == pytest.approx(
            sum(model["money_spent"] for model in models),
            rel=1e-6,
            abs=1e-9,
        )

    stable_fields = USAGE_RECORD_FIELDS + (
        "llm_calls",
        "tool_calls",
        "total_tokens",
        "cached_tokens",
        "cache_creation_tokens",
    )

    for _ in range(2):
        sleep(10)
        reopened = workflow_utils.get_execution_usage_record(
            workflow.id, execution.execution_id
        )
        for field in stable_fields:
            assert_that(
                reopened[field],
                equal_to(record[field]),
                f"{field} changed after cost settlement",
            )
