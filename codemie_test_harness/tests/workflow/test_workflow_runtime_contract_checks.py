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

"""Runtime contract checks of workflow nodes.

While runtime checks are enabled on the platform (``features:workflowContractRuntimeChecks``),
a node's live input is compared with its declared ``input_schema`` before it runs, and its
output with a schema-form ``output_schema`` after it runs. Every mismatch is stored as a
finding of the execution: ``findings[]``, ``findings_total`` and ``dropped_count`` on the
execution GET (and the counters on the execution list). In ``strict`` mode a finding also
fails the node, once and without a retry.
"""

import pytest
from codemie_sdk.models.workflow import ExecutionStatus
from codemie_sdk.models.workflow_state import WorkflowExecutionStatusEnum
from hamcrest import (
    all_of,
    assert_that,
    contains_inanyorder,
    contains_string,
    empty,
    equal_to,
    has_entries,
    has_entry,
    has_item,
    has_key,
    has_length,
    has_properties,
    has_property,
    is_not,
    only_contains,
    starts_with,
)

from codemie_test_harness.tests.test_data.workflow_runtime_contract_test_data import (
    ACTUAL_MISSING,
    AFTER_CHILD_STATE,
    AFTER_GUARDED_STATE,
    AFTER_PRODUCER_STATE,
    AGENT,
    CALL_CHILD_STATE,
    CHECK_INPUT,
    CHECK_OUTPUT,
    CHILD_INPUT_FIELD,
    CHILD_REQUIRED_FIELD,
    CHILD_STATE,
    CONSUMER_STATE,
    EDITED_MARKER,
    ENTRY_STATE,
    FLAKY_STATE,
    GUARDED_FIELD,
    GUARDED_STATE,
    INELIGIBLE_OUTPUT_CONTRACTS,
    ITEM_FIELD,
    ITEM_STATE,
    LIST_STATE,
    MAX_STORED_FINDINGS,
    MISSING_OUTPUT_FIELD,
    PARENT_OUTPUT_FIELD,
    PAUSED_STATE,
    PRODUCED_STATUS,
    PRODUCER_STATE,
    PROVENANCE_NONE,
    PROVENANCE_PRODUCER,
    PROVENANCE_REMOVER,
    REQUIRED_FIELD,
    RETRY_ATTEMPTS,
    SEED_STATE,
    SHAPE_STATE,
    STATE_STRICT_OVER_WORKFLOW_WARN,
    STRICT,
    SUB_WORKFLOW_INPUT_FAILURE,
    SUB_WORKFLOW_OUTPUT_FAILURE,
    SUMMARIZE_STATE,
    TOOL,
    TOOL_TEXT_OUTPUT,
    TRANSFORM,
    TRANSFORM_MISSING_FIELD,
    TYPED_FIELD,
    WARN,
    WIDE_FIELD_COUNT,
    WIDE_STATE,
    WORKFLOW_STRICT_STATE_UNSET,
    child_with_strict_input_failure_workflow,
    child_workflow,
    entry_input_contract_workflow,
    extra_keys_workflow,
    failing_transform_with_contracts_workflow,
    ineligible_output_workflow,
    input_only_eligible_workflow,
    iteration_workflow,
    json_input,
    parent_workflow,
    paused_workflow,
    provenance_edited_workflow,
    provenance_workflow,
    strict_input_failure_workflow,
    strict_output_failure_workflow,
    summarize_conversation_workflow,
    text_input,
    warn_output_workflow,
    wide_input_contract_workflow,
)
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.utils.yaml_utils import prepare_yaml_content

FAILED = WorkflowExecutionStatusEnum.FAILED
SUCCEEDED = WorkflowExecutionStatusEnum.SUCCEEDED

# The Code Executor tool needs the sandbox runtime, which sandbox environments do not have
CODE_EXECUTOR_MARKS = [
    pytest.mark.code_executor,
    pytest.mark.skipif(
        EnvironmentResolver.is_sandbox(),
        reason="Skipping this tests on sandbox environments",
    ),
]


# @case runtime-contract-checks-retry-and_TC_001
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_entry_node_warn_input_check_records_missing_and_wrong_type_findings(
    workflow_utils, yaml_workflow
):
    workflow = yaml_workflow(entry_input_contract_workflow())

    execution_id = workflow_utils.start_execution(
        workflow.id, json_input(**{TYPED_FIELD: "three"})
    )
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    # Warn mode records the findings and lets the entry node run
    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    entry_rows = workflow_utils.get_state_rows(workflow.id, execution_id, ENTRY_STATE)
    assert_that(entry_rows, has_length(1), "The entry node runs once")
    assert_that(entry_rows[0].status, equal_to(SUCCEEDED))

    assert_that(
        workflow_utils.get_findings(execution, state_id=ENTRY_STATE),
        contains_inanyorder(
            has_properties(
                check=CHECK_INPUT,
                field=REQUIRED_FIELD,
                expected="string",
                actual=ACTUAL_MISSING,
                mode=WARN,
                message=f"Required field '{REQUIRED_FIELD}' is missing",
                execution_state_id=entry_rows[0].id,
            ),
            has_properties(
                check=CHECK_INPUT,
                field=TYPED_FIELD,
                expected="integer",
                actual="string",
                mode=WARN,
                message=f"Field '{TYPED_FIELD}' expected integer, got string",
                execution_state_id=entry_rows[0].id,
            ),
        ),
        "Each input finding is linked to the entry node's execution state",
    )
    assert_that(execution, has_properties(findings_total=2, dropped_count=0))

    listed = workflow_utils.find_execution_in_list(workflow.id, execution_id)
    assert_that(
        listed,
        has_properties(findings_total=2, dropped_count=0),
        "The execution list shows the same counters as GET",
    )


# @case runtime-contract-checks-retry-and_TC_002
@pytest.mark.parametrize(
    "node_kind, mode",
    [
        pytest.param(TOOL, STATE_STRICT_OVER_WORKFLOW_WARN, id="tool, state strict"),
        pytest.param(TOOL, WORKFLOW_STRICT_STATE_UNSET, id="tool, workflow strict"),
        pytest.param(AGENT, STATE_STRICT_OVER_WORKFLOW_WARN, id="agent, state strict"),
        pytest.param(AGENT, WORKFLOW_STRICT_STATE_UNSET, id="agent, workflow strict"),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_strict_input_failure_fails_node_once_before_it_runs(
    workflow_utils, yaml_workflow, default_llm, node_kind, mode
):
    workflow = yaml_workflow(
        strict_input_failure_workflow(node_kind, mode, default_llm.base_name)
    )

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.FAILED))
    guarded_rows = workflow_utils.get_state_rows(
        workflow.id, execution_id, GUARDED_STATE
    )
    assert_that(
        guarded_rows,
        has_length(1),
        "A contract failure is not retried, although the node allows 3 attempts",
    )
    assert_that(guarded_rows[0].status, equal_to(FAILED))
    # The row holds the contract error, not a tool or agent result: the node never ran
    assert_that(
        workflow_utils.get_state_row_output(
            workflow.id, execution_id, guarded_rows[0].id
        ),
        starts_with(
            f"Contract input check failed for state '{GUARDED_STATE}' (1 finding(s))"
        ),
    )

    assert_that(
        workflow_utils.get_findings(execution, state_id=GUARDED_STATE),
        contains_inanyorder(
            has_properties(
                check=CHECK_INPUT,
                field=GUARDED_FIELD,
                actual=ACTUAL_MISSING,
                mode=STRICT,
                execution_state_id=guarded_rows[0].id,
            )
        ),
    )
    assert_that(
        workflow_utils.get_state_rows(workflow.id, execution_id, AFTER_GUARDED_STATE),
        empty(),
        "The run does not continue past the failed node",
    )


# @case runtime-contract-checks-retry-and_TC_003
@pytest.mark.parametrize(
    "state_mode",
    [
        pytest.param(WARN, id="runtime_validation warn"),
        pytest.param(None, id="no contract mode keys (default warn)"),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_warn_output_check_records_finding_and_writes_output_unchanged(
    workflow_utils, yaml_workflow, state_mode
):
    workflow = yaml_workflow(warn_output_workflow(state_mode))

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    producer_rows = workflow_utils.get_state_rows(
        workflow.id, execution_id, PRODUCER_STATE
    )
    assert_that(producer_rows, only_contains(has_property("status", SUCCEEDED)))
    assert_that(producer_rows, has_length(1))

    assert_that(
        workflow_utils.get_findings(
            execution, state_id=PRODUCER_STATE, check=CHECK_OUTPUT
        ),
        contains_inanyorder(
            has_properties(
                field=MISSING_OUTPUT_FIELD,
                expected="integer",
                actual=ACTUAL_MISSING,
                mode=WARN,
                message=f"Required field '{MISSING_OUTPUT_FIELD}' is missing",
                execution_state_id=producer_rows[0].id,
            )
        ),
    )

    next_context = workflow_utils.get_context_store_at_state(
        workflow.id, execution_id, AFTER_PRODUCER_STATE
    )
    assert_that(
        next_context,
        all_of(
            has_entry("status", PRODUCED_STATUS),
            is_not(has_key(MISSING_OUTPUT_FIELD)),
        ),
        "The next state receives the output exactly as the node wrote it",
    )


# @case runtime-contract-checks-retry-and_TC_004
@pytest.mark.parametrize(
    "variant",
    [
        pytest.param(TRANSFORM_MISSING_FIELD, id="transform missing a required field"),
        pytest.param(
            TOOL_TEXT_OUTPUT, id="tool returning text", marks=CODE_EXECUTOR_MARKS
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_strict_output_failure_fails_node_once_without_writing_output(
    workflow_utils, yaml_workflow, variant
):
    workflow = yaml_workflow(strict_output_failure_workflow(variant))

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.FAILED))
    producer_rows = workflow_utils.get_state_rows(
        workflow.id, execution_id, PRODUCER_STATE
    )
    assert_that(
        producer_rows,
        has_length(1),
        "A contract failure is not retried, although the node allows 3 attempts",
    )
    assert_that(
        producer_rows[0].status,
        equal_to(FAILED),
        "The node is never marked SUCCEEDED",
    )
    assert_that(
        workflow_utils.get_state_row_output(
            workflow.id, execution_id, producer_rows[0].id
        ),
        starts_with(f"Contract output check failed for state '{PRODUCER_STATE}'"),
    )

    assert_that(
        workflow_utils.get_findings(
            execution, state_id=PRODUCER_STATE, check=CHECK_OUTPUT
        ),
        contains_inanyorder(
            has_properties(
                field=variant.finding_field,
                expected=variant.finding_expected,
                actual=variant.finding_actual,
                mode=STRICT,
                message=variant.finding_message,
                execution_state_id=producer_rows[0].id,
            )
        ),
    )
    assert_that(
        workflow_utils.get_state_rows(workflow.id, execution_id, AFTER_PRODUCER_STATE),
        empty(),
        "The output is not passed on: the next state never starts",
    )


# @case runtime-contract-checks-retry-and_TC_006
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.requires_capability("features:subWorkflow")
@pytest.mark.api
def test_sub_workflow_node_strict_input_failure_starts_no_child(
    workflow_utils, yaml_workflow
):
    child = yaml_workflow(child_workflow())
    parent = yaml_workflow(parent_workflow(child.id, SUB_WORKFLOW_INPUT_FAILURE))

    execution_id = workflow_utils.start_execution(parent.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(parent.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.FAILED))
    assert_that(
        workflow_utils.get_executions(child),
        empty(),
        "The input check fails before the child workflow starts",
    )
    call_rows = workflow_utils.get_state_rows(parent.id, execution_id, CALL_CHILD_STATE)
    assert_that(call_rows, has_length(1))
    assert_that(call_rows[0].status, equal_to(FAILED))
    assert_that(
        workflow_utils.get_findings(execution, state_id=CALL_CHILD_STATE),
        contains_inanyorder(
            has_properties(
                check=CHECK_INPUT,
                field=CHILD_INPUT_FIELD,
                actual=ACTUAL_MISSING,
                mode=STRICT,
                execution_state_id=call_rows[0].id,
            )
        ),
    )


# @case runtime-contract-checks-retry-and_TC_006
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.requires_capability("features:subWorkflow")
@pytest.mark.api
def test_sub_workflow_node_strict_output_failure_follows_one_child_run(
    workflow_utils, yaml_workflow
):
    child = yaml_workflow(child_workflow())
    parent = yaml_workflow(parent_workflow(child.id, SUB_WORKFLOW_OUTPUT_FAILURE))

    execution_id = workflow_utils.start_execution(parent.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(parent.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.FAILED))
    assert_that(
        workflow_utils.get_executions(child),
        has_length(1),
        "The child runs exactly once before the output check fails the node",
    )
    call_rows = workflow_utils.get_state_rows(parent.id, execution_id, CALL_CHILD_STATE)
    assert_that(
        call_rows,
        has_length(1),
        "The parent node's retry policy (3 attempts) is not invoked",
    )
    assert_that(call_rows[0].status, equal_to(FAILED))
    assert_that(
        workflow_utils.get_findings(execution, state_id=CALL_CHILD_STATE),
        contains_inanyorder(
            has_properties(
                check=CHECK_OUTPUT,
                field=PARENT_OUTPUT_FIELD,
                actual=ACTUAL_MISSING,
                mode=STRICT,
                execution_state_id=call_rows[0].id,
            )
        ),
    )
    assert_that(
        workflow_utils.get_state_rows(parent.id, execution_id, AFTER_CHILD_STATE),
        empty(),
    )


# @case runtime-contract-checks-retry-and_TC_007
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_execution_error_keeps_retry_policy_and_skips_output_check(
    workflow_utils, yaml_workflow
):
    workflow = yaml_workflow(failing_transform_with_contracts_workflow())

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.FAILED))
    attempts = workflow_utils.get_state_rows(workflow.id, execution_id, FLAKY_STATE)
    assert_that(
        attempts,
        has_length(RETRY_ATTEMPTS),
        "An execution error is still retried by the node's retry policy",
    )
    assert_that(attempts, only_contains(has_property("status", FAILED)))

    assert_that(
        workflow_utils.get_findings(
            execution, state_id=FLAKY_STATE, check=CHECK_OUTPUT
        ),
        empty(),
        "No output is checked on an attempt that failed with an execution error",
    )
    last_attempt = sorted(attempts, key=lambda row: row.started_at)[-1]
    assert_that(
        workflow_utils.get_findings(execution, state_id=FLAKY_STATE, check=CHECK_INPUT),
        contains_inanyorder(
            has_properties(
                field=REQUIRED_FIELD,
                actual=ACTUAL_MISSING,
                mode=WARN,
                execution_state_id=last_attempt.id,
            )
        ),
        "Each attempt finds the same missing field; one row is kept, from the last attempt",
    )


# @case runtime-contract-checks-retry-and_TC_008
@pytest.mark.parametrize(
    "node_kind",
    [
        pytest.param(TOOL, id="tool node with input_key", marks=CODE_EXECUTOR_MARKS),
        pytest.param(AGENT, id="agent node, dynamic values resolved"),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_first_iteration_node_input_check_reads_item_fields(
    workflow_utils, yaml_workflow, default_llm, node_kind
):
    workflow = yaml_workflow(iteration_workflow(node_kind, default_llm.base_name))

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    assert_that(
        workflow_utils.get_state_rows(workflow.id, execution_id, ITEM_STATE),
        all_of(has_length(2), only_contains(has_property("status", SUCCEEDED))),
        "The node runs once per item",
    )
    assert_that(
        workflow_utils.get_findings(execution, state_id=ITEM_STATE, check=CHECK_INPUT),
        empty(),
        f"The item field '{ITEM_FIELD}' satisfies the node's input contract",
    )


# @case runtime-contract-checks-retry-and_TC_008
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_first_iteration_transform_input_check_does_not_read_item_fields(
    workflow_utils, yaml_workflow, default_llm
):
    workflow = yaml_workflow(iteration_workflow(TRANSFORM, default_llm.base_name))

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    list_rows = workflow_utils.get_state_rows(workflow.id, execution_id, LIST_STATE)
    assert_that(list_rows, has_length(1))
    # A transform reads the context store only, so the item field is missing for each item.
    # iteration_key: "<previous execution state id>|<outer item number>|<item number>"
    assert_that(
        workflow_utils.get_findings(execution, state_id=ITEM_STATE, check=CHECK_INPUT),
        contains_inanyorder(
            has_properties(
                field=ITEM_FIELD,
                actual=ACTUAL_MISSING,
                mode=WARN,
                iteration_key=f"{list_rows[0].id}|0|1",
            ),
            has_properties(
                field=ITEM_FIELD,
                actual=ACTUAL_MISSING,
                mode=WARN,
                iteration_key=f"{list_rows[0].id}|0|2",
            ),
        ),
        "One finding per item, keyed by the item",
    )


# @case runtime-contract-checks-retry-and_TC_009
@pytest.mark.parametrize(
    "output_schema",
    [
        pytest.param(schema, id=f"output contract {name}")
        for name, schema in INELIGIBLE_OUTPUT_CONTRACTS.items()
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_ineligible_contracts_are_not_checked_in_strict_mode(
    workflow_utils, yaml_workflow, output_schema
):
    workflow = yaml_workflow(ineligible_output_workflow(output_schema))

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(
        execution.status,
        equal_to(ExecutionStatus.SUCCEEDED),
        "Strict mode fails nothing when the node has no checkable contract",
    )
    assert_that(execution.findings, equal_to([]))
    assert_that(execution, has_properties(findings_total=0, dropped_count=0))
    assert_that(
        workflow_utils.get_state_rows(workflow.id, execution_id, SHAPE_STATE),
        only_contains(has_property("status", SUCCEEDED)),
    )


# @case runtime-contract-checks-retry-and_TC_009
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_summarize_conversation_node_output_is_not_checked(
    workflow_utils, yaml_workflow, default_llm
):
    workflow = yaml_workflow(summarize_conversation_workflow(default_llm.base_name))

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    assert_that(
        workflow_utils.get_findings(execution, state_id=SUMMARIZE_STATE),
        empty(),
        "A summarize-conversation node's output is never checked",
    )
    assert_that(execution.findings, equal_to([]))


# @case runtime-contract-checks-retry-and_TC_009
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_input_check_runs_when_only_input_contract_is_eligible(
    workflow_utils, yaml_workflow
):
    workflow = yaml_workflow(input_only_eligible_workflow())

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    assert_that(
        workflow_utils.get_findings(execution, state_id=SHAPE_STATE),
        contains_inanyorder(
            has_properties(
                check=CHECK_INPUT, field=REQUIRED_FIELD, actual=ACTUAL_MISSING
            )
        ),
        "The input is checked and the example-form output is not",
    )


# @case runtime-contract-checks-retry-and_TC_009
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_extra_context_keys_and_output_fields_are_never_findings(
    workflow_utils, yaml_workflow
):
    workflow = yaml_workflow(extra_keys_workflow())

    execution_id = workflow_utils.start_execution(
        workflow.id,
        json_input(**{REQUIRED_FIELD: "C-9", "extra_note": "not in any contract"}),
    )
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(
        execution.status,
        equal_to(ExecutionStatus.SUCCEEDED),
        "Strict contracts pass when only undeclared keys are extra",
    )
    assert_that(execution.findings, equal_to([]))
    assert_that(execution, has_properties(findings_total=0))


# @case runtime-contract-checks-retry-and_TC_012
@pytest.mark.parametrize(
    "variant, expected_provenance",
    [
        pytest.param(
            PROVENANCE_PRODUCER,
            has_entries(available=True, producers=has_item(SEED_STATE)),
            id="expected producer",
        ),
        pytest.param(
            PROVENANCE_REMOVER,
            has_entries(available=True, removed_by=SEED_STATE),
            id="remover",
        ),
        pytest.param(
            PROVENANCE_NONE,
            has_entry("available", False),
            id="no producer",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_missing_input_finding_provenance_survives_workflow_edit(
    workflow_utils, yaml_workflow, variant, expected_provenance
):
    workflow = yaml_workflow(provenance_workflow(variant))

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    findings = workflow_utils.get_findings(
        execution, state_id=CONSUMER_STATE, check=CHECK_INPUT
    )
    assert_that(
        findings,
        contains_inanyorder(
            has_properties(
                field=REQUIRED_FIELD,
                actual=ACTUAL_MISSING,
                provenance=expected_provenance,
            )
        ),
    )

    workflow_utils.update_workflow(
        workflow,
        yaml_config=prepare_yaml_content(
            provenance_edited_workflow().model_dump(exclude_none=True)
        ),
    )
    reread = workflow_utils.get_workflow_execution(workflow.id, execution_id)

    assert_that(
        workflow_utils.get_findings(reread, state_id=CONSUMER_STATE, check=CHECK_INPUT),
        contains_inanyorder(
            has_property("provenance", equal_to(findings[0].provenance))
        ),
        "Editing and saving the workflow does not change a recorded finding",
    )


# @case runtime-contract-checks-retry-and_TC_013
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_resumed_run_computes_provenance_from_edited_configuration(
    workflow_utils, yaml_workflow
):
    workflow = yaml_workflow(paused_workflow(edited=False))
    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    paused = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)
    assert_that(paused.status, equal_to(ExecutionStatus.INTERRUPTED))

    workflow_utils.update_workflow(
        workflow,
        yaml_config=prepare_yaml_content(
            paused_workflow(edited=True).model_dump(exclude_none=True)
        ),
    )
    workflow_utils.client.workflows.executions(workflow.id).resume(execution_id)
    execution = workflow_utils.wait_for_execution_to_stop(
        workflow.id,
        execution_id,
        stop_statuses=workflow_utils.FINISHED_EXECUTION_STATUSES,
    )

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    paused_rows = workflow_utils.get_state_rows(workflow.id, execution_id, PAUSED_STATE)
    assert_that(paused_rows, has_length(1))
    assert_that(
        workflow_utils.get_state_row_output(
            workflow.id, execution_id, paused_rows[0].id
        ),
        contains_string(EDITED_MARKER),
        "The resumed run executes the edited configuration",
    )
    # The edited configuration names 'seed' as the producer; the original one had none
    assert_that(
        workflow_utils.get_findings(
            execution, state_id=PAUSED_STATE, check=CHECK_INPUT
        ),
        contains_inanyorder(
            has_properties(
                field=REQUIRED_FIELD,
                actual=ACTUAL_MISSING,
                provenance=has_entries(available=True, producers=has_item(SEED_STATE)),
            )
        ),
    )


# @case runtime-contract-checks-retry-and_TC_015
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.requires_capability("features:subWorkflow")
@pytest.mark.api
def test_child_contract_failure_is_not_retried_by_parent(workflow_utils, yaml_workflow):
    child = yaml_workflow(child_with_strict_input_failure_workflow())
    parent = yaml_workflow(parent_workflow(child.id))

    execution_id = workflow_utils.start_execution(parent.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(parent.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.FAILED))
    child_runs = workflow_utils.get_executions(child)
    assert_that(
        child_runs,
        has_length(1),
        "The parent does not run the child again, although its node allows 3 attempts",
    )
    child_run = workflow_utils.get_workflow_execution(
        child.id, child_runs[0].execution_id
    )
    assert_that(child_run.status, equal_to(ExecutionStatus.FAILED))
    assert_that(
        workflow_utils.get_findings(child_run, state_id=CHILD_STATE),
        contains_inanyorder(
            has_properties(check=CHECK_INPUT, field=CHILD_REQUIRED_FIELD, mode=STRICT)
        ),
    )

    call_rows = workflow_utils.get_state_rows(parent.id, execution_id, CALL_CHILD_STATE)
    assert_that(call_rows, has_length(1))
    assert_that(call_rows[0].status, equal_to(FAILED))
    assert_that(
        workflow_utils.get_state_row_output(parent.id, execution_id, call_rows[0].id),
        contains_string("Sub-workflow failed a runtime contract check"),
    )


# @case runtime-contract-checks-retry-and_TC_016
@pytest.mark.workflow
@pytest.mark.requires_capability("features:workflowContractRuntimeChecks")
@pytest.mark.api
def test_findings_beyond_cap_are_counted_as_dropped(workflow_utils, yaml_workflow):
    workflow = yaml_workflow(wide_input_contract_workflow())

    execution_id = workflow_utils.start_execution(workflow.id, text_input())
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    assert_that(
        workflow_utils.get_findings(execution, state_id=WIDE_STATE),
        has_length(MAX_STORED_FINDINGS),
        "At most 100 findings are stored and returned per execution",
    )
    assert_that(
        execution,
        has_properties(
            findings_total=WIDE_FIELD_COUNT,
            dropped_count=WIDE_FIELD_COUNT - MAX_STORED_FINDINGS,
        ),
    )

    listed = workflow_utils.find_execution_in_list(workflow.id, execution_id)
    assert_that(
        listed,
        has_properties(
            findings_total=WIDE_FIELD_COUNT,
            dropped_count=WIDE_FIELD_COUNT - MAX_STORED_FINDINGS,
        ),
    )
