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

"""The API surface of save-time contract findings.

A finding is one entry of ``warnings[]`` (``kind: contract_validation``) on a successful
save or dry-run, or of ``details.errors[]`` / ``details.warnings[]`` on a 400 whose
``details.error_type`` is ``contract_validation``. Create, update, the saved-workflow
dry-run and the pre-save dry-run run the same validation.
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
    anything,
    assert_that,
    contains_inanyorder,
    contains_string,
    empty,
    equal_to,
    has_item,
    has_length,
    has_properties,
    instance_of,
    is_not,
    none,
    not_none,
    starts_with,
)

from codemie_test_harness.tests.test_data.workflow_save_time_contract_test_data import (
    WORKFLOW_CONTRACTS,
    CHECKER_STATE,
    CONDITION_PATH,
    CONTENT,
    CONTRACT_ERROR_MESSAGE,
    CONTRACT_VALIDATION,
    DECLARING_STATES,
    DOC,
    DOC_READER_STATE,
    DOC_RELAY_STATE,
    DOC_WRITER_STATE,
    FIRST_STATE,
    MAPPER_STATE,
    NO_KEY_CONTRACT,
    OTHER_SCHEMA,
    OWNER_INTEGRATION_KIND,
    READER_STATE,
    REMOVED_KEY,
    RESETTER_STATE,
    SCRIPT_STEP,
    STATUS,
    TOOL_STATE,
    UNPRODUCED_FIELD_COUNT,
    WARN,
    WARNING_STATE,
    WARNINGS_CAP,
    MISSING_PLACEHOLDER_COUNT,
    WRITER_STATE,
    all_errors_at_once_yaml,
    condition_check_yaml,
    derived_not_produced_yaml,
    many_errors_and_notices_yaml,
    many_notices_yaml,
    owner_integration_message,
    owner_integration_script_yaml,
    parity_yaml,
    pass_through_yaml,
    producer_form_yaml,
    removed,
    satisfied_yaml,
    type_unverified,
    uncovered_states_yaml,
    unproduced_binding_yaml,
)
from codemie_test_harness.tests.test_data.workspace_script_test_data import (
    FEATURE_COMPONENT_ID,
    JIRA_TOOL,
)

TRUNCATED_COUNT = MISSING_PLACEHOLDER_COUNT - WARNINGS_CAP


def dumped(warnings):
    """Every field of every finding, so two responses can be compared whole."""
    return [warning.model_dump() for warning in warnings]


# --- TC-017 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_017
@pytest.mark.parametrize(
    "build_yaml, state_id, path, config_path, config_section, config_line, details",
    [
        pytest.param(
            pass_through_yaml,
            READER_STATE,
            DOC,
            f"input_schema.properties.{DOC}",
            "states",
            instance_of(int),
            contains_string(f"producers: {WRITER_STATE}"),
            id="declared input",
        ),
        pytest.param(
            unproduced_binding_yaml,
            TOOL_STATE,
            CONTENT,
            f"tool_args.{CONTENT}",
            "tools",
            anything(),
            contains_string("sources checked: "),
            id="tool binding",
        ),
        pytest.param(
            derived_not_produced_yaml,
            MAPPER_STATE,
            DOC,
            "config.mappings.0.source_path",
            "custom_nodes",
            anything(),
            contains_string("sources checked: "),
            id="transform mapping",
        ),
        pytest.param(
            lambda model: producer_form_yaml(model, NO_KEY_CONTRACT),
            WRITER_STATE,
            "",
            "output_schema",
            "states",
            instance_of(int),
            anything(),
            id="output contract",
        ),
        pytest.param(
            lambda model: condition_check_yaml(model, OTHER_SCHEMA),
            CHECKER_STATE,
            STATUS,
            CONDITION_PATH,
            "states",
            instance_of(int),
            contains_string(f"producers: {CHECKER_STATE}"),
            id="condition expression",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_contract_finding_locates_its_field_in_the_configuration(
    workflow_utils,
    default_llm,
    build_yaml,
    state_id,
    path,
    config_path,
    config_section,
    config_line,
    details,
):
    result = workflow_utils.dry_run_workflow(build_yaml(default_llm.base_name))

    assert_that(
        result.warnings,
        has_item(
            has_properties(
                kind=CONTRACT_VALIDATION,
                id=not_none(),
                state_id=state_id,
                path=path,
                config_path=config_path,
                config_section=config_section,
                config_line=config_line,
                outcome=not_none(),
                details=details,
            )
        ),
    )


# @case workflow-node-contract-save-validation_TC_017
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_rejected_save_reports_the_contract_validation_error_type(
    workflow_utils, default_llm
):
    with pytest.raises(ContractValidationError) as rejection:
        workflow_utils.dry_run_workflow(
            uncovered_states_yaml(default_llm.base_name, require=True, mode=WARN)
        )

    details = rejection.value.response.json()["error"]["details"]
    assert_that(details["error_type"], equal_to(CONTRACT_VALIDATION))
    assert_that(
        rejection.value.errors,
        has_item(
            has_properties(
                state_id=FIRST_STATE,
                path="",
                config_path="input_schema",
                config_section="states",
                # The state has no input_schema key, so there is no line to point at; findings on keys that
                # exist carry an int config_line (test_contract_finding_locates_its_field_in_the_configuration).
                config_line=none(),
                outcome=OUTCOME_ERROR,
            )
        ),
    )


# --- TC-018 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_018
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_rejected_save_returns_every_contract_error_with_the_notices_and_coverage(
    save_workflow_yaml, default_llm
):
    with pytest.raises(ContractValidationError) as rejection:
        save_workflow_yaml(all_errors_at_once_yaml(default_llm.base_name))

    details = rejection.value.response.json()["error"]["details"]
    assert_that(details["error_type"], equal_to(CONTRACT_VALIDATION))
    assert_that(details["message"], equal_to(CONTRACT_ERROR_MESSAGE))
    assert_that(
        rejection.value.errors,
        contains_inanyorder(
            has_properties(
                state_id=DECLARING_STATES[0], path=REMOVED_KEY, outcome=OUTCOME_ERROR
            ),
            has_properties(
                state_id=DECLARING_STATES[1], path=REMOVED_KEY, outcome=OUTCOME_ERROR
            ),
            has_properties(
                state_id=DECLARING_STATES[2], path=REMOVED_KEY, outcome=OUTCOME_ERROR
            ),
        ),
    )
    assert_that(
        rejection.value.warnings,
        all_of(
            has_item(
                has_properties(
                    state_id=WARNING_STATE,
                    outcome=OUTCOME_WARNING,
                    message=starts_with(removed(REMOVED_KEY, WARNING_STATE)),
                )
            ),
            has_item(
                has_properties(
                    state_id=DOC_READER_STATE,
                    outcome=OUTCOME_UNVERIFIED,
                    message=starts_with(type_unverified(DOC, DOC_READER_STATE)),
                )
            ),
        ),
    )
    assert_that(
        rejection.value.coverage,
        has_properties(analysed=True, total_states=9, validated_states=5),
    )
    assert_that(
        rejection.value.coverage.uncovered_state_ids,
        contains_inanyorder(
            WRITER_STATE, RESETTER_STATE, DOC_WRITER_STATE, DOC_RELAY_STATE
        ),
    )


# --- TC-019 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_019
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_dry_run_with_more_than_100_notices_returns_100_and_the_omitted_count(
    workflow_utils, default_llm
):
    result = workflow_utils.dry_run_workflow(many_notices_yaml(default_llm.base_name))

    assert_that(result.warnings, has_length(WARNINGS_CAP))
    assert_that(result.warnings_truncated, equal_to(TRUNCATED_COUNT))


# @case workflow-node-contract-save-validation_TC_019
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_rejected_save_caps_the_notices_but_never_the_errors(
    save_workflow_yaml, default_llm
):
    with pytest.raises(ContractValidationError) as rejection:
        save_workflow_yaml(many_errors_and_notices_yaml(default_llm.base_name))

    details = rejection.value.response.json()["error"]["details"]
    assert_that(rejection.value.errors, has_length(UNPRODUCED_FIELD_COUNT))
    assert_that(details["warnings"], has_length(WARNINGS_CAP))
    assert_that(details["warnings_truncated"], equal_to(TRUNCATED_COUNT))


# @case workflow-node-contract-save-validation_TC_019
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_rejected_save_in_string_format_carries_the_notices_as_text(
    send_workflow_yaml, default_llm
):
    response = send_workflow_yaml(many_errors_and_notices_yaml(default_llm.base_name))

    assert_that(
        response["error"]["details"],
        all_of(
            contains_string(CONTRACT_ERROR_MESSAGE),
            contains_string(f"{OUTCOME_WARNING}: "),
            contains_string(f"warnings_truncated: {TRUNCATED_COUNT}"),
            contains_string("Contracts checked on 1 of 2 reachable states"),
        ),
    )


# --- TC-020 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_020
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_create_update_and_both_dry_runs_return_identical_findings_and_coverage(
    workflow_utils, save_workflow_yaml, default_llm
):
    yaml_config = parity_yaml(default_llm.base_name)

    pre_save = workflow_utils.dry_run_workflow(yaml_config)
    created = save_workflow_yaml(yaml_config)
    updated = workflow_utils.update_workflow_with_report(created["id"], yaml_config)
    saved_dry_run = workflow_utils.dry_run_saved_workflow(created["id"], yaml_config)

    assert_that(
        pre_save.warnings,
        all_of(
            has_item(has_properties(state_id=READER_STATE, outcome=OUTCOME_WARNING)),
            has_item(
                has_properties(state_id=DOC_READER_STATE, outcome=OUTCOME_UNVERIFIED)
            ),
        ),
    )
    assert_that(dumped(created.warnings), equal_to(dumped(pre_save.warnings)), "create")
    assert_that(dumped(updated.warnings), equal_to(dumped(pre_save.warnings)), "update")
    assert_that(
        dumped(saved_dry_run.warnings),
        equal_to(dumped(pre_save.warnings)),
        "saved-workflow dry-run",
    )
    assert_that(created.coverage, equal_to(pre_save.coverage), "create")
    assert_that(updated.coverage, equal_to(pre_save.coverage), "update")
    assert_that(
        saved_dry_run.coverage, equal_to(pre_save.coverage), "saved-workflow dry-run"
    )


# @case workflow-node-contract-save-validation_TC_001
# @case workflow-node-contract-save-validation_TC_019
# @case workflow-node-contract-save-validation_TC_020
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.api
def test_workflow_with_every_requirement_satisfied_dry_runs_and_saves_clean(
    workflow_utils, save_workflow_yaml, default_llm
):
    yaml_config = satisfied_yaml(default_llm.base_name)

    pre_save = workflow_utils.dry_run_workflow(yaml_config)
    saved = save_workflow_yaml(yaml_config)

    assert_that(pre_save.warnings, empty())
    assert_that(pre_save.warnings_truncated, equal_to(0))
    assert_that(
        pre_save.coverage,
        has_properties(validated_states=2, total_states=2, uncovered_state_ids=empty()),
    )
    assert_that(saved.warnings, empty())
    assert_that(saved.coverage, equal_to(pre_save.coverage))


# --- TC-031 ---------------------------------------------------------------------------------------------------


# @case workflow-node-contract-save-validation_TC_031
@pytest.mark.jira
@pytest.mark.workflow
@pytest.mark.requires_capability(WORKFLOW_CONTRACTS)
@pytest.mark.requires_capability(FEATURE_COMPONENT_ID)
@pytest.mark.api
def test_non_global_script_workflow_gets_the_owner_integration_warning(
    save_workflow_yaml, jira_user_integration
):
    alias = jira_user_integration.alias

    saved = save_workflow_yaml(owner_integration_script_yaml(alias))

    assert_that(
        saved.warnings,
        has_item(
            has_properties(
                kind=OWNER_INTEGRATION_KIND,
                step_id=SCRIPT_STEP,
                tool_name=JIRA_TOOL,
                integration_alias=alias,
                message=equal_to(
                    owner_integration_message(SCRIPT_STEP, JIRA_TOOL, alias)
                ),
            )
        ),
    )
    assert_that(saved.coverage, is_not(none()), "Contract linking must be on")
