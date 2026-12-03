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

"""Save-time contract linking: what each workflow graph gets on a dry-run or a save.

While contract linking is enabled on the platform (``features:workflowContracts``), a
dry-run (``POST /v1/workflows/validate``) and a save follow every field a state needs to
the states that write it, and answer with ``warnings[]`` and ``coverage`` or, when a
finding blocks, a 400 whose ``details.error_type`` is ``contract_validation``.
"""

import pytest
from codemie_sdk.exceptions import ContractValidationError
from codemie_sdk.models.workflow_validation import (
    OUTCOME_ERROR,
    OUTCOME_UNVERIFIED,
    OUTCOME_WARNING,
)
from hamcrest import (
    all_of,
    any_of,
    assert_that,
    contains_inanyorder,
    contains_string,
    equal_to,
    has_item,
    has_properties,
    has_property,
    is_not,
    none,
    not_none,
    only_contains,
    starts_with,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.workflow_runtime_contract_test_data import (
    child_workflow,
)
from codemie_test_harness.tests.test_data.workflow_save_time_contract_test_data import (
    WORKFLOW_CONTRACTS,
    ARRAY_ROOT_CONTRACT,
    AUTONOMOUS_DISABLED_STATUS,
    AUTONOMOUS_TEMPLATE,
    BRANCH_STATE,
    CHECKER_STATE,
    CONDITION_PATH,
    CONTENT,
    CONTRACT_ERROR_MESSAGE,
    CONTRACT_VALIDATION,
    DOC,
    DOC_ARRAY_SCHEMA,
    DOC_NULLABLE_SCHEMA,
    DOC_OPTIONAL_SCHEMA,
    DOC_SCHEMA,
    DRAFT_STATE,
    EXAMPLE_DOC_CONTRACT,
    EXTRA,
    FALLBACK,
    FILE_PATH,
    FIRST_STATE,
    FULL_RESET,
    HEAD_STATE,
    INITIAL_INPUT,
    INNER_STATE,
    ITEM_FIELD,
    ITER_KEY_PATH,
    ITERATION_FILTER,
    JOIN_STATE,
    KEYWORD_RICH_CONSUMER,
    KEYWORD_RICH_PRODUCER,
    LABEL_CERTAIN_FAILURE,
    LABEL_NOT_GUARANTEED,
    LABEL_RENDERS_EMPTY,
    LIST_EXAMPLE_CONTRACT,
    LISTER_STATE,
    MADE_IN_TAIL,
    MAPPER_STATE,
    NO_KEY_CONTRACT,
    ORPHAN_STATE,
    OTHER_SCHEMA,
    OUTPUT_WRITING_OFF,
    PLAIN_OBJECT_CONSUMER,
    PLAIN_OBJECT_PRODUCER,
    READER_STATE,
    RECOVERED_KEY_CONTRACT,
    RELAY_STATE,
    RESET_KEYS,
    RESETTER_STATE,
    RESULT_KEY,
    REVIEW_STATE,
    SEED,
    SECOND_STATE,
    SOURCE_STATE,
    STATUS,
    STATUS_SCHEMA,
    STRICT,
    STRICT_SOURCE_STATE,
    STRICT_SOURCE_WORKFLOW,
    SWITCH_CASE_PATH,
    TOOL_STATE,
    VALID_CONFIGURATION_MESSAGE,
    WARN,
    WRITER_STATE,
    accumulating_output_key_yaml,
    condition_alternatives_yaml,
    condition_check_yaml,
    context_value_wins,
    convert_to_schema,
    coverage_uncovered,
    cycle_yaml,
    declared_and_derived_yaml,
    declared_error_in_strict_yaml,
    declared_removed_yaml,
    derived_not_produced_yaml,
    derived_removed_yaml,
    filtered_field_agent_first_yaml,
    filtered_field_transform_first_yaml,
    full_reset_with_output_key_yaml,
    item_field_first_node_yaml,
    iter_key_not_array,
    iteration_item_may_supply,
    iteration_key_yaml,
    mandatory_parameter_not_bound,
    mapping_type_conflict,
    missing_mandatory_binding_yaml,
    name_matched_removal_yaml,
    names_no_fields,
    nested_iteration_yaml,
    never_written,
    never_written_yaml,
    no_contracts_yaml,
    no_usable_output_contract,
    not_guaranteed,
    not_in_output_contract,
    not_on_every_alternative,
    not_produced_yaml,
    one_warning_yaml,
    optional_source,
    parallel_removal_yaml,
    parallel_writers,
    parallel_writers_yaml,
    pass_through_yaml,
    possibly_removed,
    produced_only_in_cycle,
    producer_form_yaml,
    removal_clause,
    removal_races_write,
    removed,
    schema,
    shadowed_literal_binding_yaml,
    strict_consumer_producer_not_schema,
    strict_producer_not_schema,
    sub_workflow_producer_yaml,
    switch_alternatives_yaml,
    switch_check_yaml,
    transform_source_yaml,
    type_mismatch,
    type_unverified,
    typed_pair_yaml,
    uncovered_states_yaml,
    undeclared_initial_input_yaml,
    unknown_source,
    unproduced_binding_yaml,
    unreachable_producer_yaml,
    tool_first_node_yaml,
    item_field_transform_yaml,
    list_output_yaml,
    ITEM_READER_STATE,
    ITERATION_ITEM_SOURCE,
    FIRST_ITEM_KEY,
    SECOND_ITEM_KEY,
    ABSENT_ITEM_KEY,
    write_off_with_output_key_yaml,
    unproduced_field_transform_first_yaml,
    UNPRODUCED,
    SEEDER_STATE,
)


def issue(state_id, outcome, message, cause="", **fields):
    """A finding of ``state_id`` with ``outcome`` whose message is the fixed template ``message``, naming ``cause``."""
    return has_properties(
        state_id=state_id,
        outcome=outcome,
        message=all_of(starts_with(message), contains_string(cause)),
        **fields,
    )


def no_issue_for(state_id, path):
    """No finding about field ``path`` of state ``state_id``: the requirement is satisfied."""
    return is_not(has_item(has_properties(state_id=state_id, path=path)))


def no_issue_of(state_id):
    return is_not(has_item(has_property("state_id", state_id)))


def finding_summary(warnings):
    """What a dry-run says, without the per-configuration line numbers and ids."""
    return [(w.state_id, w.path, w.outcome, w.message) for w in warnings]


# --- TC-001 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_001
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_workflow_without_contracts_saves_with_unverified_notices_and_lists_uncovered_states(
    workflow_utils, save_workflow_yaml, default_llm
):
    yaml_config = no_contracts_yaml(default_llm.base_name)

    dry_run = workflow_utils.dry_run_workflow(yaml_config)
    saved = save_workflow_yaml(yaml_config)

    assert_that(dry_run.message, equal_to(VALID_CONFIGURATION_MESSAGE))
    assert_that(
        dry_run.warnings,
        has_item(
            issue(
                REVIEW_STATE,
                OUTCOME_UNVERIFIED,
                unknown_source(DOC, REVIEW_STATE),
                kind=CONTRACT_VALIDATION,
                path=DOC,
                config_path="task",
            )
        ),
    )
    assert_that(
        dry_run.warnings,
        only_contains(has_property("outcome", OUTCOME_UNVERIFIED)),
        "A workflow without contracts must get no ERROR or WARNING",
    )
    assert_that(
        dry_run.coverage,
        has_properties(
            validated_states=1,
            total_states=2,
            uncovered_state_ids=[DRAFT_STATE],
            analysed=True,
        ),
    )
    assert_that(saved["id"], not_none(), "The save must go through")
    assert_that(saved.coverage.uncovered_state_ids, equal_to([DRAFT_STATE]))


# --- TC-002 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_002
@pytest.mark.parametrize(
    "build_yaml, message, cause",
    [
        pytest.param(
            not_produced_yaml,
            not_guaranteed(DOC, READER_STATE),
            f"'{WRITER_STATE}'",
            id="not produced by any known source",
        ),
        pytest.param(
            declared_removed_yaml,
            removed(DOC, READER_STATE),
            removal_clause(RESETTER_STATE, RESET_KEYS),
            id="removed by a reset",
        ),
        pytest.param(
            never_written_yaml,
            never_written(DOC, READER_STATE),
            OUTPUT_WRITING_OFF,
            id="never written: output writing off",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_declared_requirement_that_cannot_be_met_rejects_the_save_naming_the_cause(
    save_workflow_yaml, default_llm, build_yaml, message, cause
):
    with pytest.raises(ContractValidationError) as rejection:
        save_workflow_yaml(build_yaml(default_llm.base_name))

    details = rejection.value.response.json()["error"]["details"]
    assert_that(details["error_type"], equal_to(CONTRACT_VALIDATION))
    assert_that(details["message"], equal_to(CONTRACT_ERROR_MESSAGE))
    assert_that(
        rejection.value.errors,
        has_item(issue(READER_STATE, OUTCOME_ERROR, message, cause, path=DOC)),
    )


# --- TC-003 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_003
@pytest.mark.parametrize(
    "build_yaml, state_id, message, label",
    [
        pytest.param(
            derived_removed_yaml,
            READER_STATE,
            removed(DOC, READER_STATE),
            LABEL_RENDERS_EMPTY,
            id="placeholder of a removed field",
        ),
        pytest.param(
            derived_not_produced_yaml,
            MAPPER_STATE,
            not_guaranteed(DOC, MAPPER_STATE),
            LABEL_NOT_GUARANTEED,
            id="transform extract of a field nothing produces",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_derived_error_saves_in_warn_mode_as_a_labelled_warning(
    save_workflow_yaml, default_llm, build_yaml, state_id, message, label
):
    saved = save_workflow_yaml(build_yaml(default_llm.base_name))

    assert_that(
        saved.warnings,
        has_item(
            issue(
                state_id,
                OUTCOME_WARNING,
                message,
                path=DOC,
                meta=has_properties(label=label),
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_003
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_declared_input_contract_never_removes_a_derived_requirement(
    save_workflow_yaml, default_llm
):
    saved = save_workflow_yaml(declared_and_derived_yaml(default_llm.base_name))

    assert_that(
        saved.warnings,
        has_item(
            issue(
                READER_STATE,
                OUTCOME_WARNING,
                removed(DOC, READER_STATE),
                config_path="task",
                meta=has_properties(label=LABEL_RENDERS_EMPTY),
            )
        ),
    )


# --- TC-004 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_004
@pytest.mark.parametrize(
    "build_yaml, message, cause, provenance",
    [
        pytest.param(
            undeclared_initial_input_yaml,
            unknown_source(DOC, READER_STATE),
            "",
            INITIAL_INPUT,
            id="undeclared initial input",
        ),
        pytest.param(
            pass_through_yaml,
            type_unverified(DOC, READER_STATE),
            f"It may have been overwritten by '{RELAY_STATE}'.",
            f"producers: {WRITER_STATE}; overwritten by: {RELAY_STATE}",
            id="node without output contract between producer and consumer",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_unknown_source_on_the_path_is_unverified_never_error(
    workflow_utils, default_llm, build_yaml, message, cause, provenance
):
    result = workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(
        result.warnings,
        has_item(
            issue(
                READER_STATE,
                OUTCOME_UNVERIFIED,
                message,
                cause,
                path=DOC,
                details=contains_string(provenance),
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_004
@pytest.mark.parametrize(
    "output_schema, expectation",
    [
        pytest.param(
            None,
            has_item(
                issue(
                    READER_STATE,
                    OUTCOME_UNVERIFIED,
                    unknown_source(DOC, READER_STATE),
                    path=DOC,
                )
            ),
            id="no output contract: unknown source",
        ),
        pytest.param(
            DOC_SCHEMA,
            no_issue_for(READER_STATE, DOC),
            id="output contract declared: known source",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.requires_capability("features:subWorkflow")
@pytest.mark.api
def test_sub_workflow_node_is_a_known_source_only_with_an_output_contract(
    workflow_utils, yaml_workflow, default_llm, output_schema, expectation
):
    child = yaml_workflow(child_workflow())

    result = workflow_utils.dry_run_workflow(
        sub_workflow_producer_yaml(default_llm.base_name, child.id, output_schema)
    )

    assert_that(result.warnings, expectation)


# --- TC-005 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_005
@pytest.mark.parametrize(
    "build_yaml, message, cause",
    [
        pytest.param(
            lambda model: condition_alternatives_yaml(model, schema({SEED: "string"})),
            not_on_every_alternative(DOC, JOIN_STATE),
            "Missing on: 'right'.",
            id="condition: one alternative lacks the field",
        ),
        pytest.param(
            switch_alternatives_yaml,
            not_on_every_alternative(DOC, JOIN_STATE),
            "Missing on: 'right'.",
            id="switch: the default lacks the field",
        ),
        pytest.param(
            parallel_writers_yaml,
            parallel_writers(DOC, JOIN_STATE),
            "",
            id="two parallel branches write the field",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_routing_that_may_lose_or_race_a_field_gives_a_warning(
    workflow_utils, default_llm, build_yaml, message, cause
):
    result = workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(
        result.warnings,
        has_item(issue(JOIN_STATE, OUTCOME_WARNING, message, cause, path=DOC)),
    )


# @case workflow-node-contract-save-validation_TC_005
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_parallel_removal_racing_a_write_warns_about_the_race_and_the_consumer(
    workflow_utils, default_llm
):
    result = workflow_utils.dry_run_workflow(
        parallel_removal_yaml(default_llm.base_name, DOC_SCHEMA)
    )

    assert_that(
        result.warnings,
        all_of(
            has_item(
                issue(
                    JOIN_STATE,
                    OUTCOME_WARNING,
                    removal_races_write(DOC, JOIN_STATE),
                    path=DOC,
                )
            ),
            has_item(
                issue(
                    JOIN_STATE,
                    OUTCOME_WARNING,
                    possibly_removed(DOC, JOIN_STATE),
                    path=DOC,
                )
            ),
        ),
    )


# @case workflow-node-contract-save-validation_TC_005
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_field_written_on_every_alternative_has_no_finding(workflow_utils, default_llm):
    result = workflow_utils.dry_run_workflow(
        condition_alternatives_yaml(default_llm.base_name, DOC_SCHEMA)
    )

    assert_that(result.warnings, no_issue_for(JOIN_STATE, DOC))


# @case workflow-node-contract-save-validation_TC_005
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_field_removed_in_one_parallel_branch_and_written_by_none_is_an_error(
    workflow_utils, default_llm
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            parallel_removal_yaml(default_llm.base_name, None)
        )

    assert_that(
        rejection.value.errors,
        has_item(issue(JOIN_STATE, OUTCOME_ERROR, removed(DOC, JOIN_STATE), path=DOC)),
    )


# --- TC-006 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_006
@pytest.mark.parametrize(
    "producer_output, consumer_input, outcome, message",
    [
        pytest.param(
            DOC_SCHEMA,
            DOC_ARRAY_SCHEMA,
            OUTCOME_WARNING,
            type_mismatch(DOC, READER_STATE, "array"),
            id="type mismatch",
        ),
        pytest.param(
            DOC_OPTIONAL_SCHEMA,
            DOC_SCHEMA,
            OUTCOME_WARNING,
            optional_source(DOC, READER_STATE),
            id="optional at the source",
        ),
        pytest.param(
            DOC_NULLABLE_SCHEMA,
            DOC_SCHEMA,
            OUTCOME_WARNING,
            optional_source(DOC, READER_STATE),
            id="nullable at the source",
        ),
        pytest.param(
            EXAMPLE_DOC_CONTRACT,
            DOC_SCHEMA,
            OUTCOME_UNVERIFIED,
            type_unverified(DOC, READER_STATE),
            id="example-form source",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_type_and_optionality_of_the_source_are_checked(
    workflow_utils, default_llm, producer_output, consumer_input, outcome, message
):
    result = workflow_utils.dry_run_workflow(
        typed_pair_yaml(default_llm.base_name, producer_output, consumer_input)
    )

    assert_that(
        result.warnings,
        has_item(issue(READER_STATE, outcome, message, path=DOC)),
    )


# @case workflow-node-contract-save-validation_TC_006
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_constraint_keywords_change_no_finding(workflow_utils, default_llm):
    plain = workflow_utils.dry_run_workflow(
        typed_pair_yaml(
            default_llm.base_name, PLAIN_OBJECT_PRODUCER, PLAIN_OBJECT_CONSUMER
        )
    )
    keyword_rich = workflow_utils.dry_run_workflow(
        typed_pair_yaml(
            default_llm.base_name, KEYWORD_RICH_PRODUCER, KEYWORD_RICH_CONSUMER
        )
    )

    assert_that(keyword_rich.warnings, no_issue_for(READER_STATE, DOC))
    assert_that(
        finding_summary(keyword_rich.warnings),
        equal_to(finding_summary(plain.warnings)),
    )


# --- TC-007 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_007
@pytest.mark.parametrize(
    "build_yaml, field, outcome, message, cause",
    [
        pytest.param(
            filtered_field_transform_first_yaml,
            EXTRA,
            OUTCOME_WARNING,
            removed(EXTRA, BRANCH_STATE),
            removal_clause(SOURCE_STATE, ITERATION_FILTER),
            id="transform first node: filtered field is removed",
        ),
        pytest.param(
            filtered_field_agent_first_yaml,
            EXTRA,
            OUTCOME_UNVERIFIED,
            iteration_item_may_supply(EXTRA, BRANCH_STATE),
            removal_clause(SOURCE_STATE, ITERATION_FILTER),
            id="agent first node: the item may supply the filtered field",
        ),
        pytest.param(
            item_field_first_node_yaml,
            ITEM_FIELD,
            OUTCOME_UNVERIFIED,
            unknown_source(ITEM_FIELD, BRANCH_STATE),
            "",
            id="first node requires an item field",
        ),
        pytest.param(
            tool_first_node_yaml,
            CONTENT,
            OUTCOME_UNVERIFIED,
            iteration_item_may_supply(CONTENT, BRANCH_STATE),
            removal_clause(SOURCE_STATE, ITERATION_FILTER),
            id="tool first node: the item may supply the filtered binding",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_iteration_filter_limits_what_the_first_level_branch_sees(
    workflow_utils, default_llm, build_yaml, field, outcome, message, cause
):
    result = workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(
        result.warnings,
        has_item(issue(BRANCH_STATE, outcome, message, cause, path=field)),
    )
    assert_that(
        result.warnings,
        is_not(
            has_item(
                has_properties(
                    path=field, message=contains_string(LABEL_NOT_GUARANTEED)
                )
            )
        ),
        "A field of the iteration context is never 'not guaranteed by the contracts'",
    )


# @case workflow-node-contract-save-validation_TC_007
@pytest.mark.parametrize(
    "build_yaml, state_id",
    [
        pytest.param(
            filtered_field_agent_first_yaml,
            BRANCH_STATE,
            id="field kept by the filter, first-level branch",
        ),
        pytest.param(
            nested_iteration_yaml,
            INNER_STATE,
            id="nested branch sees the parent context unfiltered",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_field_in_the_iteration_context_is_available(
    workflow_utils, default_llm, build_yaml, state_id
):
    result = workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(result.warnings, no_issue_for(state_id, DOC))


# @case workflow-node-contract-save-validation_TC_007
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_item_field_read_by_the_second_node_is_unverified_with_the_item_as_its_source(
    workflow_utils, default_llm
):
    result = workflow_utils.dry_run_workflow(
        item_field_transform_yaml(default_llm.base_name)
    )

    assert_that(
        result.warnings,
        has_item(
            issue(
                ITEM_READER_STATE,
                OUTCOME_UNVERIFIED,
                unknown_source(ITEM_FIELD, ITEM_READER_STATE),
                f"'{ITERATION_ITEM_SOURCE}'",
                path=ITEM_FIELD,
                config_path="config.mappings.0.source_path",
                details=contains_string(ITERATION_ITEM_SOURCE),
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_007
@pytest.mark.xfail(
    strict=True,
    # Only the known symptom: the dry-run is accepted (``DID NOT RAISE``) because the finding is
    # UNVERIFIED. Any assertion failure below is a separate regression and is reported as a failure.
    raises=pytest.fail.Exception,
    reason="Known defect: a transform that is the first node of an iteration reports an "
    "unproduced required field as UNVERIFIED instead of ERROR",
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_transform_first_node_never_takes_an_unproduced_field_from_the_iteration_item(
    workflow_utils, default_llm
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            unproduced_field_transform_first_yaml(default_llm.base_name)
        )

    assert_that(
        rejection.value.errors,
        has_item(
            issue(
                BRANCH_STATE,
                OUTCOME_ERROR,
                not_guaranteed(UNPRODUCED, BRANCH_STATE),
                f"'{SEEDER_STATE}'",
                path=UNPRODUCED,
                details=is_not(contains_string(ITERATION_ITEM_SOURCE)),
            )
        ),
    )
    assert_that(
        rejection.value.errors + rejection.value.warnings,
        is_not(
            has_item(
                has_properties(
                    path=UNPRODUCED,
                    message=contains_string(f"'{ITERATION_ITEM_SOURCE}'"),
                )
            )
        ),
        "A transform never sees the iteration item, so the item is never one of its sources",
    )


# --- TC-008 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_008
@pytest.mark.parametrize(
    "build_yaml, lost_field, message, cause",
    [
        pytest.param(
            write_off_with_output_key_yaml,
            DOC,
            never_written(DOC, READER_STATE),
            OUTPUT_WRITING_OFF,
            id="output writing off with an output key",
        ),
        pytest.param(
            full_reset_with_output_key_yaml,
            SEED,
            removed(SEED, READER_STATE),
            removal_clause(WRITER_STATE, FULL_RESET),
            id="full reset with an output key",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_only_the_output_key_survives_the_transition(
    workflow_utils, default_llm, build_yaml, lost_field, message, cause
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(
        rejection.value.errors,
        has_item(issue(READER_STATE, OUTCOME_ERROR, message, cause, path=lost_field)),
    )
    assert_that(rejection.value.errors, no_issue_for(READER_STATE, RESULT_KEY))
    assert_that(rejection.value.warnings, no_issue_for(READER_STATE, RESULT_KEY))


# @case workflow-node-contract-save-validation_TC_008
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_accumulating_transition_makes_the_written_key_a_list(
    workflow_utils, default_llm
):
    result = workflow_utils.dry_run_workflow(
        accumulating_output_key_yaml(default_llm.base_name)
    )

    assert_that(
        result.warnings,
        has_item(
            issue(
                READER_STATE,
                OUTCOME_WARNING,
                type_mismatch(RESULT_KEY, READER_STATE, "string"),
                path=RESULT_KEY,
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_008
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_output_key_under_output_writing_off_is_a_string(workflow_utils, default_llm):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            write_off_with_output_key_yaml(default_llm.base_name, result_type="integer")
        )

    assert_that(
        rejection.value.warnings,
        has_item(
            issue(
                READER_STATE,
                OUTCOME_WARNING,
                type_mismatch(RESULT_KEY, READER_STATE, "integer"),
                f"Produced by '{WRITER_STATE}'.",
                path=RESULT_KEY,
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_008
@pytest.mark.parametrize(
    "item_key",
    [
        pytest.param(FIRST_ITEM_KEY, id="key of the first item"),
        pytest.param(SECOND_ITEM_KEY, id="key of the second item only"),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_list_output_contributes_the_union_of_its_items_keys(
    workflow_utils, default_llm, item_key
):
    result = workflow_utils.dry_run_workflow(
        list_output_yaml(default_llm.base_name, item_key)
    )

    assert_that(
        result.warnings,
        has_item(
            issue(
                READER_STATE,
                OUTCOME_WARNING,
                optional_source(item_key, READER_STATE),
                f"Produced by '{WRITER_STATE}'.",
                path=item_key,
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_008
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_key_of_no_list_item_is_not_produced(workflow_utils, default_llm):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            list_output_yaml(default_llm.base_name, ABSENT_ITEM_KEY)
        )

    assert_that(
        rejection.value.errors,
        has_item(
            issue(
                READER_STATE,
                OUTCOME_ERROR,
                not_guaranteed(ABSENT_ITEM_KEY, READER_STATE),
                f"'{WRITER_STATE}'",
                path=ABSENT_ITEM_KEY,
            )
        ),
    )


# --- TC-009 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_009
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_field_produced_only_inside_the_consumers_cycle_is_unverified(
    workflow_utils, default_llm
):
    result = workflow_utils.dry_run_workflow(cycle_yaml(default_llm.base_name))

    assert_that(
        result.warnings,
        has_item(
            issue(
                HEAD_STATE,
                OUTCOME_UNVERIFIED,
                produced_only_in_cycle(MADE_IN_TAIL, HEAD_STATE),
                path=MADE_IN_TAIL,
            )
        ),
    )
    assert_that(result.warnings, no_issue_for(HEAD_STATE, SEED))


# @case workflow-node-contract-save-validation_TC_009
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_unreachable_state_is_no_source_is_not_linked_and_is_not_counted(
    workflow_utils, default_llm
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            unreachable_producer_yaml(default_llm.base_name)
        )

    assert_that(
        rejection.value.errors,
        has_item(
            issue(
                READER_STATE, OUTCOME_ERROR, not_guaranteed(DOC, READER_STATE), path=DOC
            )
        ),
    )
    assert_that(rejection.value.errors, no_issue_of(ORPHAN_STATE))
    assert_that(rejection.value.warnings, no_issue_of(ORPHAN_STATE))
    assert_that(rejection.value.coverage, has_properties(total_states=2))
    assert_that(
        rejection.value.coverage.uncovered_state_ids,
        is_not(has_item(ORPHAN_STATE)),
    )


# --- TC-010 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_010
@pytest.mark.parametrize(
    "build_yaml, state_id, outcome, message, config_path",
    [
        pytest.param(
            lambda model: condition_check_yaml(model, OTHER_SCHEMA),
            CHECKER_STATE,
            OUTCOME_WARNING,
            not_in_output_contract(STATUS, CHECKER_STATE),
            CONDITION_PATH,
            id="condition key missing from the dictionary contract",
        ),
        pytest.param(
            lambda model: condition_check_yaml(model, None),
            CHECKER_STATE,
            OUTCOME_UNVERIFIED,
            no_usable_output_contract(CHECKER_STATE, STATUS),
            CONDITION_PATH,
            id="condition on a state with no usable output contract",
        ),
        pytest.param(
            switch_check_yaml,
            CHECKER_STATE,
            OUTCOME_WARNING,
            not_in_output_contract(STATUS, CHECKER_STATE),
            SWITCH_CASE_PATH,
            id="switch key missing from the dictionary contract",
        ),
        pytest.param(
            lambda model: iteration_key_yaml(
                model, schema({"items": "string"}), "items"
            ),
            LISTER_STATE,
            OUTCOME_WARNING,
            iter_key_not_array("items", LISTER_STATE),
            ITER_KEY_PATH,
            id="iteration key typed other than array",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_transition_identifier_is_checked_against_the_own_output_contract(
    workflow_utils, default_llm, build_yaml, state_id, outcome, message, config_path
):
    result = workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(
        result.warnings,
        has_item(issue(state_id, outcome, message, config_path=config_path)),
    )


# @case workflow-node-contract-save-validation_TC_010
@pytest.mark.parametrize(
    "build_yaml, state_id, config_path",
    [
        pytest.param(
            lambda model: condition_check_yaml(model, STATUS_SCHEMA),
            CHECKER_STATE,
            CONDITION_PATH,
            id="condition key listed in the dictionary contract",
        ),
        pytest.param(
            lambda model: iteration_key_yaml(model, LIST_EXAMPLE_CONTRACT, "_"),
            LISTER_STATE,
            ITER_KEY_PATH,
            id="JSON-array example with iteration key _",
        ),
        pytest.param(
            lambda model: iteration_key_yaml(model, ARRAY_ROOT_CONTRACT, "_"),
            LISTER_STATE,
            ITER_KEY_PATH,
            id="array-root schema with iteration key _",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_transition_identifier_backed_by_the_output_contract_has_no_finding(
    workflow_utils, default_llm, build_yaml, state_id, config_path
):
    result = workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(
        result.warnings,
        is_not(has_item(has_properties(state_id=state_id, config_path=config_path))),
    )


# --- TC-011 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_011
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_transform_without_output_schema_is_a_known_source_of_its_mappings(
    workflow_utils, default_llm
):
    result = workflow_utils.dry_run_workflow(
        transform_source_yaml(default_llm.base_name)
    )

    assert_that(result.warnings, no_issue_for(READER_STATE, DOC))


# @case workflow-node-contract-save-validation_TC_011
@pytest.mark.parametrize(
    "build_yaml, state_id, field, message",
    [
        pytest.param(
            lambda model: transform_source_yaml(model, on_error="skip"),
            READER_STATE,
            DOC,
            optional_source(DOC, READER_STATE),
            id="dropping strategy makes mapping fields optional",
        ),
        pytest.param(
            lambda model: transform_source_yaml(
                model,
                on_error="default",
                default_output={FALLBACK: "none"},
                consumer_input=schema({FALLBACK: "string"}),
            ),
            READER_STATE,
            FALLBACK,
            optional_source(FALLBACK, READER_STATE),
            id="fallback output keys are optional fields",
        ),
        pytest.param(
            lambda model: transform_source_yaml(
                model, state_output=schema({DOC: "integer"})
            ),
            MAPPER_STATE,
            DOC,
            mapping_type_conflict(MAPPER_STATE, DOC),
            id="state-level type conflicts with the mapping type",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_transform_error_strategy_and_declared_types_give_warnings(
    workflow_utils, default_llm, build_yaml, state_id, field, message
):
    result = workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(
        result.warnings,
        has_item(issue(state_id, OUTCOME_WARNING, message, path=field)),
    )


# --- TC-012 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_012
@pytest.mark.parametrize(
    "build_yaml, field, message, label",
    [
        pytest.param(
            unproduced_binding_yaml,
            CONTENT,
            not_guaranteed(CONTENT, TOOL_STATE),
            LABEL_NOT_GUARANTEED,
            id="binding to a field no source produces",
        ),
        pytest.param(
            missing_mandatory_binding_yaml,
            CONTENT,
            mandatory_parameter_not_bound(CONTENT, TOOL_STATE),
            LABEL_CERTAIN_FAILURE,
            id="bindings omit a mandatory parameter",
        ),
        pytest.param(
            name_matched_removal_yaml,
            CONTENT,
            removed(CONTENT, TOOL_STATE),
            LABEL_CERTAIN_FAILURE,
            id="name-matched parameter removed before the tool",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_tool_binding_that_fails_at_runtime_is_a_labelled_warning(
    workflow_utils, default_llm, build_yaml, field, message, label
):
    result = workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(
        result.warnings,
        has_item(
            issue(
                TOOL_STATE,
                OUTCOME_WARNING,
                message,
                path=field,
                meta=has_properties(label=label),
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_012
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_literal_binding_shadowed_by_a_context_field_is_a_warning(
    workflow_utils, default_llm
):
    result = workflow_utils.dry_run_workflow(
        shadowed_literal_binding_yaml(default_llm.base_name)
    )

    assert_that(
        result.warnings,
        has_item(
            issue(
                TOOL_STATE,
                OUTCOME_WARNING,
                context_value_wins(FILE_PATH, TOOL_STATE),
                config_path=f"tool_args.{FILE_PATH}",
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_012
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_name_matched_parameter_available_in_the_context_has_no_finding(
    workflow_utils, default_llm
):
    result = workflow_utils.dry_run_workflow(
        name_matched_removal_yaml(default_llm.base_name)
    )

    assert_that(result.warnings, no_issue_for(TOOL_STATE, FILE_PATH))


# --- TC-014 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_014
@pytest.mark.parametrize(
    "producer_output, state_id, outcome, message",
    [
        pytest.param(
            EXAMPLE_DOC_CONTRACT,
            READER_STATE,
            OUTCOME_UNVERIFIED,
            type_unverified(DOC, READER_STATE),
            id="example form: names only",
        ),
        pytest.param(
            RECOVERED_KEY_CONTRACT,
            WRITER_STATE,
            OUTCOME_UNVERIFIED,
            convert_to_schema(WRITER_STATE),
            id="invalid with recovered keys: advisory on the producer",
        ),
        pytest.param(
            NO_KEY_CONTRACT,
            WRITER_STATE,
            OUTCOME_WARNING,
            names_no_fields(WRITER_STATE),
            id="invalid with no key: unknown source",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_non_schema_output_contract_never_rejects_in_default_mode(
    workflow_utils, default_llm, producer_output, state_id, outcome, message
):
    result = workflow_utils.dry_run_workflow(
        producer_form_yaml(default_llm.base_name, producer_output)
    )

    assert_that(result.warnings, has_item(issue(state_id, outcome, message)))


# @case workflow-node-contract-save-validation_TC_014
@pytest.mark.parametrize(
    "workflow_mode, consumer_mode, state_id, message, strict_source",
    [
        pytest.param(
            STRICT,
            None,
            WRITER_STATE,
            strict_producer_not_schema(WRITER_STATE),
            STRICT_SOURCE_WORKFLOW,
            id="workflow strict: ERROR on the producer",
        ),
        pytest.param(
            None,
            STRICT,
            READER_STATE,
            strict_consumer_producer_not_schema(READER_STATE, WRITER_STATE),
            STRICT_SOURCE_STATE,
            id="state strict on the consumer: ERROR on the consumer",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_strict_save_validation_requires_schema_form_producers(
    workflow_utils,
    default_llm,
    workflow_mode,
    consumer_mode,
    state_id,
    message,
    strict_source,
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            producer_form_yaml(
                default_llm.base_name,
                EXAMPLE_DOC_CONTRACT,
                workflow_mode=workflow_mode,
                consumer_mode=consumer_mode,
            )
        )

    assert_that(
        rejection.value.errors,
        has_item(
            issue(
                state_id,
                OUTCOME_ERROR,
                message,
                meta=has_properties(strict_source=strict_source),
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_014
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_consumer_strict_override_adds_no_finding_to_the_producer(
    workflow_utils, default_llm
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            producer_form_yaml(
                default_llm.base_name, EXAMPLE_DOC_CONTRACT, consumer_mode=STRICT
            )
        )

    assert_that(rejection.value.errors, no_issue_of(WRITER_STATE))
    assert_that(rejection.value.warnings, no_issue_of(WRITER_STATE))


# --- TC-015 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_015
@pytest.mark.parametrize(
    "modes, strict_source",
    [
        pytest.param(
            {"workflow_mode": STRICT}, STRICT_SOURCE_WORKFLOW, id="workflow strict"
        ),
        pytest.param(
            {"reader_mode": STRICT},
            STRICT_SOURCE_STATE,
            id="state strict on the consumer",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_strict_mode_rejects_a_warning_and_names_its_source(
    workflow_utils, default_llm, modes, strict_source
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            one_warning_yaml(default_llm.base_name, **modes)
        )

    assert_that(
        rejection.value.errors,
        has_item(
            issue(
                READER_STATE,
                OUTCOME_ERROR,
                removed(DOC, READER_STATE),
                meta=has_properties(strict_source=strict_source),
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_015
@pytest.mark.parametrize(
    "modes",
    [
        pytest.param({"writer_mode": STRICT}, id="state strict on the producer only"),
        pytest.param(
            {"workflow_mode": STRICT, "reader_mode": WARN},
            id="state warn under workflow strict",
        ),
        pytest.param(
            {"legacy_validation": STRICT}, id="legacy validation key is ignored"
        ),
        pytest.param(
            {"runtime_mode": STRICT},
            id="runtime_validation does not change the save mode",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_warning_saves_when_the_consumers_own_mode_is_warn(
    workflow_utils, default_llm, modes
):
    result = workflow_utils.dry_run_workflow(
        one_warning_yaml(default_llm.base_name, **modes)
    )

    assert_that(
        result.warnings,
        has_item(issue(READER_STATE, OUTCOME_WARNING, removed(DOC, READER_STATE))),
    )


# @case workflow-node-contract-save-validation_TC_015
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_error_that_blocks_in_warn_mode_carries_no_strict_source(
    workflow_utils, default_llm
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            declared_error_in_strict_yaml(default_llm.base_name)
        )

    assert_that(
        rejection.value.errors,
        has_item(
            issue(
                READER_STATE,
                OUTCOME_ERROR,
                removed(DOC, READER_STATE),
                path=DOC,
                meta=any_of(none(), has_properties(strict_source=none())),
            )
        ),
    )


# --- TC-016 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_016
@pytest.mark.parametrize("mode", [WARN, STRICT])
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_require_input_contracts_rejects_every_uncovered_reachable_state(
    workflow_utils, default_llm, mode
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            uncovered_states_yaml(default_llm.base_name, require=True, mode=mode)
        )

    assert_that(
        rejection.value.errors,
        all_of(
            has_item(
                issue(
                    FIRST_STATE,
                    OUTCOME_ERROR,
                    coverage_uncovered(FIRST_STATE),
                    config_path="input_schema",
                )
            ),
            has_item(
                issue(
                    SECOND_STATE,
                    OUTCOME_ERROR,
                    coverage_uncovered(SECOND_STATE),
                    config_path="input_schema",
                )
            ),
        ),
    )


# @case workflow-node-contract-save-validation_TC_016
@pytest.mark.parametrize("mode", [WARN, STRICT])
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_without_require_input_contracts_uncovered_states_are_only_listed(
    workflow_utils, default_llm, mode
):
    result = workflow_utils.dry_run_workflow(
        uncovered_states_yaml(default_llm.base_name, require=False, mode=mode)
    )

    assert_that(
        result.coverage.uncovered_state_ids,
        contains_inanyorder(FIRST_STATE, SECOND_STATE),
    )


# --- TC-020: autonomous template ------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_020
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_autonomous_template_pre_save_dry_run_is_refused(workflow_utils):
    template = workflow_utils.find_prebuilt_workflow(AUTONOMOUS_TEMPLATE)
    if template is None:
        pytest.skip(f"The stand has no built-in template '{AUTONOMOUS_TEMPLATE}'")

    # /v1/config has no component for autonomous workflows, so the dry-run itself is the probe:
    # a stand that accepts it has autonomous workflows enabled and nothing here applies.
    try:
        workflow_utils.dry_run_workflow(template.yaml_config, template.mode)
    except HTTPError as refusal:
        status = refusal.response.status_code
    else:
        pytest.skip("Autonomous workflows are enabled on this stand")

    assert_that(
        status,
        equal_to(AUTONOMOUS_DISABLED_STATUS),
        "An autonomous workflow is refused while autonomous workflows are disabled",
    )
