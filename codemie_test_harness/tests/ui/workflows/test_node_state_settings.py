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

"""State Settings and Contracts of the workflow node configuration panels.

The Task field is shown only for node types whose backend behaviour uses it; the
Contracts block (expanded by default) holds Input contract, Output contract and the
node Save validation select:

- Tool and Sub-workflow: no Task; Input contract, Output contract, Save validation.
- Custom: Task only for the state-processor type, and not before a type is chosen;
  Input contract, Output contract, Save validation for every type.
- Assistant: Task; Input contract, Output contract, Save validation.
- Transform: no Task, none of the four State Settings switches, and of the Contracts
  only Input contract and Save validation (its output control lives in the Transform
  form).

Values stored in a field the panel hides must survive editing another setting.

The Retry Policy Attempts input of the Assistant, Custom, Tool and Sub-workflow panels shows
the workflow-level Max Attempts (or 10) as its placeholder while empty, shows an explicit
node value, and saving the node writes no inherited value into the node.

Clearing a saved Retry Policy value with Backspace (the workflow Max Attempts, a node's
Attempts) leaves the input empty with its placeholder, also after the save and a reload;
the stored workflow keeps the other Retry Policy keys and drops only the cleared one.

The Transform "Constant Value" field shows a saved list or object as 2-space-indented
JSON and keeps its type through a save; invalid JSON blocks the node save; a scalar keeps
the single-line input and an edit there is stored as text.

Only the Input contract and Save validation depend on ``features:workflowContracts``;
the test that checks them is gated on it, the rest run on every stand.
"""

import pytest
import yaml
from hamcrest import (
    assert_that,
    equal_to,
    has_entries,
    has_key,
    instance_of,
    not_,
    not_none,
)

from codemie_test_harness.tests.ui.pageobject.workflows.edit_workflow_page import (
    EditWorkflowPage,
)
from codemie_test_harness.tests.ui.test_data.workflow_contracts_test_data import (
    WORKFLOW_CONTRACTS_COMPONENT_ID,
)
from codemie_test_harness.tests.ui.test_data.workflow_node_state_settings_test_data import (
    BROKEN_CONSTANT_JSON,
    CONSTANT_JSON_EDIT_CASES,
    CONSTANT_SCALAR_EDIT_CASES,
    CONTRACT_CONTROLS_CASES,
    CUSTOM_NODE_TYPE_LABELS,
    CUSTOM_NODE_VISIBILITY_CASES,
    HIDDEN_VALUE_CASES,
    INVALID_JSON_MESSAGE,
    NODE_STATE_ID,
    NON_CUSTOM_NODE_VISIBILITY_CASES,
    RENAMED_NODE_STATE_ID,
    RETRY_POLICY_ATTEMPTS_CASES,
    RETRY_POLICY_MAX_ATTEMPTS_KEY,
    SEEDED_CONSTANT_LIST,
    SEEDED_CONSTANT_SCALAR,
    SEEDED_NODE_RETRY_POLICY,
    SEEDED_OUTPUT_SCHEMA,
    SEEDED_TASK,
    SEEDED_WORKFLOW_RETRY_POLICY,
    TRANSFORM_CONSTANT_FIELD,
    UPDATED_WORKFLOW_RETRY_MAX_ATTEMPTS,
    WORKFLOW_RETRY_MAX_ATTEMPTS,
    DEFAULT_RETRY_MAX_ATTEMPTS,
    CustomNodeType,
    NodeKind,
    find_transform_constant_mapping,
)


def _open_transform_constant_value(page, workflow):
    """Open the workflow editor, the Transform node panel and its constant mapping row."""
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)
    panel = edit_page.open_node_config_panel(NODE_STATE_ID)
    panel.should_be_visible()
    panel.should_show_node_section("Transform Configuration")
    panel.expand_mapping_row(TRANSFORM_CONSTANT_FIELD)
    return edit_page, panel


def _stored_constant_mapping(workflow_utils, workflow_id):
    """The Transform constant mapping read back from the stored workflow YAML."""
    saved = workflow_utils.get_workflow(workflow_id)
    assert_that(saved.yaml_config, not_none(), "yaml_config missing")
    mapping = find_transform_constant_mapping(saved.yaml_config)
    assert_that(
        mapping,
        not_none(),
        f"Transform mapping '{TRANSFORM_CONSTANT_FIELD}' not found in the workflow YAML",
    )
    return mapping


def _without_max_attempts(retry_policy):
    """The seeded Retry Policy keys that stay after Max Attempts is cleared."""
    return {k: v for k, v in retry_policy.items() if k != RETRY_POLICY_MAX_ATTEMPTS_KEY}


def _assert_max_attempts_dropped_and_others_kept(retry_policy, seeded, where):
    """The stored ``retry_policy`` is a mapping without ``max_attempts`` (neither null, an
    empty string nor the placeholder) that still holds the other seeded keys."""
    assert_that(
        retry_policy,
        instance_of(dict),
        f"{where} retry_policy must stay a mapping, not null or absent",
    )
    assert_that(
        retry_policy,
        not_(has_key(RETRY_POLICY_MAX_ATTEMPTS_KEY)),
        f"{where} retry_policy.max_attempts must be absent after the clear",
    )
    assert_that(
        retry_policy,
        has_entries(_without_max_attempts(seeded)),
        f"{where} retry_policy must keep the other seeded keys",
    )


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.parametrize(
    "case",
    NON_CUSTOM_NODE_VISIBILITY_CASES,
    ids=[case.case_id for case in NON_CUSTOM_NODE_VISIBILITY_CASES],
)
def test_non_custom_node_panel_shows_task_output_contract_and_switches_by_node_type(
    page, create_node_workflow, case
):
    # @case workflow-editor-task-output-schema_TC_001
    """Tool and Sub-workflow hide Task and show the Output contract, Assistant shows both,
    Transform hides Task, the Output contract and the four State Settings switches."""
    workflow = create_node_workflow(case.node_kind)
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    panel = edit_page.open_node_config_panel(NODE_STATE_ID)

    panel.should_be_visible()
    panel.should_show_node_section(case.section_title)
    panel.should_have_task_visibility(case.task_visible)
    panel.should_have_output_schema_visibility(case.output_schema_visible)
    panel.should_have_other_state_settings_visibility(case.other_settings_visible)


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.parametrize(
    "case",
    CUSTOM_NODE_VISIBILITY_CASES,
    ids=[case.case_id for case in CUSTOM_NODE_VISIBILITY_CASES],
)
def test_custom_node_panel_shows_output_contract_and_task_only_for_state_processor(
    page, create_node_workflow, case
):
    # @case workflow-editor-task-output-schema_TC_001
    """Custom panel: the Output contract and the four switches for every type, Task only
    for state-processor."""
    workflow = create_node_workflow(NodeKind.CUSTOM, case.custom_node_type)
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    panel = edit_page.open_node_config_panel(NODE_STATE_ID)

    panel.should_be_visible()
    panel.should_have_selected_custom_node_type(case.type_label)
    panel.should_have_task_visibility(case.task_visible)
    panel.should_have_output_schema_visibility(True)
    panel.should_have_other_state_settings_visibility(True)


@pytest.mark.requires_capability(WORKFLOW_CONTRACTS_COMPONENT_ID)
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.parametrize(
    "case",
    CONTRACT_CONTROLS_CASES,
    ids=[case.case_id for case in CONTRACT_CONTROLS_CASES],
)
def test_node_panel_shows_input_contract_and_save_validation(
    page, create_node_workflow, case
):
    # @case save-time-contract-editor-controls_TC_001
    """With workflow contracts on, every node panel (Tool, Sub-workflow, Assistant,
    Transform and each Custom type) shows the expanded Contracts block with Input contract
    and Save validation."""
    workflow = create_node_workflow(case.node_kind, case.custom_node_type)
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    panel = edit_page.open_node_config_panel(NODE_STATE_ID)

    panel.should_be_visible()
    panel.should_have_contracts_accordion_expanded()
    panel.should_have_input_contract_visibility(True)
    panel.should_have_save_validation_visibility(True)


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_custom_node_task_field_follows_type_selection_before_save(page, test_workflow):
    # @case workflow-editor-task-output-schema_TC_001
    """A new Custom node hides Task until a type that uses it is chosen; Task then
    appears and disappears as the type changes, with nothing saved. The Output contract
    shows throughout."""
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(test_workflow.id)

    edit_page.add_custom_node()
    panel = edit_page.get_node_config_panel()

    panel.should_be_visible()
    panel.should_have_selected_custom_node_type(None)
    panel.should_have_task_visibility(False)
    panel.should_have_output_schema_visibility(True)

    panel.select_custom_node_type(
        CUSTOM_NODE_TYPE_LABELS[CustomNodeType.STATE_PROCESSOR]
    )
    panel.should_have_selected_custom_node_type(
        CUSTOM_NODE_TYPE_LABELS[CustomNodeType.STATE_PROCESSOR]
    )
    panel.should_have_task_visibility(True)
    panel.should_have_output_schema_visibility(True)

    panel.select_custom_node_type(
        CUSTOM_NODE_TYPE_LABELS[CustomNodeType.GENERATE_DOCUMENTS_TREE]
    )
    panel.should_have_selected_custom_node_type(
        CUSTOM_NODE_TYPE_LABELS[CustomNodeType.GENERATE_DOCUMENTS_TREE]
    )
    panel.should_have_task_visibility(False)
    panel.should_have_output_schema_visibility(True)


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.parametrize(
    "case", HIDDEN_VALUE_CASES, ids=[case.case_id for case in HIDDEN_VALUE_CASES]
)
def test_stored_task_and_output_contract_survive_editing_another_setting(
    page, create_node_workflow, workflow_utils, case
):
    # @case workflow-editor-task-output-schema_TC_006
    """Editing only the State ID and saving keeps the stored Task and Output contract,
    including a Task the panel does not display; the Output contract shows its value."""
    workflow = create_node_workflow(
        case.node_kind, case.custom_node_type, with_hidden_values=True
    )
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    panel = edit_page.open_node_config_panel(NODE_STATE_ID)
    panel.should_be_visible()
    panel.should_have_task_visibility(case.task_visible)
    panel.should_have_output_schema_value(SEEDED_OUTPUT_SCHEMA)

    panel.fill_state_id(RENAMED_NODE_STATE_ID)
    panel.click_save()
    edit_page.click_save()
    edit_page.wait_for_save_redirect()

    saved = workflow_utils.get_workflow(workflow.id)
    assert_that(saved.yaml_config, not_none(), "yaml_config missing after save")
    states = yaml.safe_load(saved.yaml_config).get("states", [])
    state = next((s for s in states if s.get("id") == RENAMED_NODE_STATE_ID), None)
    assert_that(
        state,
        not_none(),
        f"State '{RENAMED_NODE_STATE_ID}' not found in the workflow YAML after save",
    )
    assert_that(
        state.get("task"),
        equal_to(SEEDED_TASK),
        "stored task must be unchanged after saving an unrelated edit",
    )
    assert_that(
        state.get("output_schema"),
        equal_to(SEEDED_OUTPUT_SCHEMA),
        "stored output_schema must be unchanged after saving an unrelated edit",
    )


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_custom_node_save_blocked_when_required_config_is_missing(
    page, create_node_workflow
):
    # @case workflow-editor-task-output-schema_TC_011
    """Saving a state-processor Custom node without its required Output Template config
    is rejected: the panel stays open and flags the missing field."""
    workflow = create_node_workflow(
        NodeKind.CUSTOM, CustomNodeType.STATE_PROCESSOR, with_required_config=False
    )
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    panel = edit_page.open_node_config_panel(NODE_STATE_ID)
    panel.should_be_visible()
    # The required-field rule is only known once the type's config schema has loaded.
    panel.should_show_required_config_field()

    panel.click_save()

    panel.should_show_required_field_error()
    panel.should_remain_open()


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.parametrize(
    "case",
    RETRY_POLICY_ATTEMPTS_CASES,
    ids=[case.case_id for case in RETRY_POLICY_ATTEMPTS_CASES],
)
def test_node_retry_attempts_placeholder_inherits_workflow_max_attempts(
    page, create_node_workflow, workflow_utils, case
):
    # @case workflow-editor-node-level-retry-policy_TC_001
    """An empty node Attempts input shows the workflow Max Attempts (10 without one) as its
    placeholder, an explicit node value is shown as the value, and saving the node and the
    workflow stores no inherited max_attempts on the node."""
    workflow = create_node_workflow(
        case.node_kind,
        case.custom_node_type,
        workflow_max_attempts=case.workflow_max_attempts,
        node_max_attempts=case.node_max_attempts,
    )
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    panel = edit_page.open_node_config_panel(NODE_STATE_ID)
    panel.should_be_visible()
    panel.expand_retry_policy()
    panel.should_have_retry_attempts(case.expected_value, case.expected_placeholder)

    panel.click_save()
    edit_page.click_save()
    edit_page.wait_for_save_redirect()

    saved = workflow_utils.get_workflow(workflow.id)
    assert_that(saved.yaml_config, not_none(), "yaml_config missing after save")
    states = yaml.safe_load(saved.yaml_config).get("states", [])
    state = next((s for s in states if s.get("id") == NODE_STATE_ID), None)
    assert_that(
        state,
        not_none(),
        f"State '{NODE_STATE_ID}' not found in the workflow YAML after save",
    )
    assert_that(
        (state.get("retry_policy") or {}).get("max_attempts"),
        equal_to(case.expected_stored_node_max_attempts),
        "stored node retry_policy.max_attempts after saving the node and the workflow",
    )


@pytest.mark.workflow
@pytest.mark.ui
def test_node_retry_attempts_placeholder_follows_applied_workflow_max_attempts(
    page, create_node_workflow, workflow_utils
):
    # @case workflow-editor-node-level-retry-policy_TC_002
    """The node Attempts placeholder ignores unsaved Workflow Config input, follows the
    workflow Max Attempts once the Workflow Config panel is saved, and saving the node
    and the workflow stores the new workflow value but none on the node."""
    workflow = create_node_workflow(
        NodeKind.ASSISTANT, workflow_max_attempts=WORKFLOW_RETRY_MAX_ATTEMPTS
    )
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    panel = edit_page.open_node_config_panel(NODE_STATE_ID)
    panel.should_be_visible()
    panel.expand_retry_policy()
    panel.should_have_retry_attempts("", str(WORKFLOW_RETRY_MAX_ATTEMPTS))

    config_panel = edit_page.open_workflow_config_panel()
    config_panel.open_retry_policy_settings()
    config_panel.should_have_retry_max_attempts(WORKFLOW_RETRY_MAX_ATTEMPTS)
    config_panel.fill_retry_max_attempts(UPDATED_WORKFLOW_RETRY_MAX_ATTEMPTS)
    config_panel.should_have_retry_max_attempts(UPDATED_WORKFLOW_RETRY_MAX_ATTEMPTS)

    panel = edit_page.open_node_config_panel_discarding_unsaved_changes(NODE_STATE_ID)
    panel.should_be_visible()
    panel.expand_retry_policy()
    panel.should_have_retry_attempts("", str(WORKFLOW_RETRY_MAX_ATTEMPTS))

    config_panel = edit_page.open_workflow_config_panel()
    config_panel.open_retry_policy_settings()
    config_panel.fill_retry_max_attempts(UPDATED_WORKFLOW_RETRY_MAX_ATTEMPTS)
    config_panel.save_configuration()

    panel = edit_page.open_node_config_panel(NODE_STATE_ID)
    panel.should_be_visible()
    panel.expand_retry_policy()
    panel.should_have_retry_attempts("", str(UPDATED_WORKFLOW_RETRY_MAX_ATTEMPTS))

    panel.click_save()
    edit_page.click_save()
    edit_page.wait_for_save_redirect()

    saved = workflow_utils.get_workflow(workflow.id)
    assert_that(saved.yaml_config, not_none(), "yaml_config missing after save")
    stored = yaml.safe_load(saved.yaml_config)
    assert_that(
        (stored.get("retry_policy") or {}).get("max_attempts"),
        equal_to(UPDATED_WORKFLOW_RETRY_MAX_ATTEMPTS),
        "stored workflow retry_policy.max_attempts after the Workflow Config save",
    )
    state = next(
        (s for s in stored.get("states", []) if s.get("id") == NODE_STATE_ID), None
    )
    assert_that(
        state,
        not_none(),
        f"State '{NODE_STATE_ID}' not found in the workflow YAML after save",
    )
    assert_that(
        (state.get("retry_policy") or {}).get("max_attempts"),
        equal_to(None),
        "node retry_policy.max_attempts must stay unset after saving the node",
    )


@pytest.mark.workflow
@pytest.mark.ui
def test_workflow_retry_max_attempts_cleared_with_backspace_stays_cleared_after_save_and_refresh(
    page, create_node_workflow, workflow_utils
):
    # @case workflow-editor-retry-policy-clear_TC_001
    """Backspace on the saved workflow Max Attempts empties the input (placeholder 10); after
    the Workflow Config save, the editor save and a reload it is still empty, the other
    Retry Policy values are kept and the stored workflow has no max_attempts key."""
    workflow = create_node_workflow(
        NodeKind.ASSISTANT, workflow_retry_policy=SEEDED_WORKFLOW_RETRY_POLICY
    )
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    config_panel = edit_page.open_workflow_config_panel()
    config_panel.open_retry_policy_settings()
    config_panel.should_have_retry_max_attempts(
        SEEDED_WORKFLOW_RETRY_POLICY["max_attempts"]
    )
    config_panel.should_have_retry_interval_settings(
        SEEDED_WORKFLOW_RETRY_POLICY["initial_interval"],
        SEEDED_WORKFLOW_RETRY_POLICY["max_interval"],
        SEEDED_WORKFLOW_RETRY_POLICY["backoff_factor"],
    )

    config_panel.clear_retry_max_attempts_with_backspace()
    config_panel.should_have_retry_max_attempts_empty(DEFAULT_RETRY_MAX_ATTEMPTS)
    config_panel.should_have_retry_interval_settings(
        SEEDED_WORKFLOW_RETRY_POLICY["initial_interval"],
        SEEDED_WORKFLOW_RETRY_POLICY["max_interval"],
        SEEDED_WORKFLOW_RETRY_POLICY["backoff_factor"],
    )

    config_panel.save_configuration()
    edit_page.click_save()
    edit_page.wait_for_save_redirect()

    edit_page.navigate_to(workflow.id)
    config_panel = edit_page.open_workflow_config_panel()
    config_panel.open_retry_policy_settings()
    config_panel.should_have_retry_max_attempts_empty(DEFAULT_RETRY_MAX_ATTEMPTS)
    config_panel.should_have_retry_interval_settings(
        SEEDED_WORKFLOW_RETRY_POLICY["initial_interval"],
        SEEDED_WORKFLOW_RETRY_POLICY["max_interval"],
        SEEDED_WORKFLOW_RETRY_POLICY["backoff_factor"],
    )

    saved = workflow_utils.get_workflow(workflow.id)
    assert_that(saved.yaml_config, not_none(), "yaml_config missing after save")
    _assert_max_attempts_dropped_and_others_kept(
        yaml.safe_load(saved.yaml_config).get("retry_policy"),
        SEEDED_WORKFLOW_RETRY_POLICY,
        "workflow",
    )


@pytest.mark.workflow
@pytest.mark.ui
def test_node_retry_attempts_cleared_with_backspace_stays_cleared_after_save_and_refresh(
    page, create_node_workflow, workflow_utils
):
    # @case workflow-editor-retry-policy-clear_TC_001
    """Backspace on a node's saved Attempts empties the input (placeholder: the workflow Max
    Attempts); after the node save, the editor save and a reload it is still empty, the
    node's other Retry Policy values are kept and its stored retry_policy has no
    max_attempts key."""
    workflow = create_node_workflow(
        NodeKind.ASSISTANT,
        workflow_retry_policy=SEEDED_WORKFLOW_RETRY_POLICY,
        node_retry_policy=SEEDED_NODE_RETRY_POLICY,
    )
    inherited_placeholder = str(SEEDED_WORKFLOW_RETRY_POLICY["max_attempts"])
    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)

    panel = edit_page.open_node_config_panel(NODE_STATE_ID)
    panel.should_be_visible()
    panel.expand_retry_policy()
    panel.should_have_retry_attempts(
        str(SEEDED_NODE_RETRY_POLICY["max_attempts"]), inherited_placeholder
    )
    panel.should_have_retry_interval_settings(
        SEEDED_NODE_RETRY_POLICY["initial_interval"],
        SEEDED_NODE_RETRY_POLICY["backoff_factor"],
        SEEDED_NODE_RETRY_POLICY["max_interval"],
    )

    panel.clear_retry_attempts_with_backspace()
    panel.should_have_retry_attempts("", inherited_placeholder)
    panel.should_have_retry_interval_settings(
        SEEDED_NODE_RETRY_POLICY["initial_interval"],
        SEEDED_NODE_RETRY_POLICY["backoff_factor"],
        SEEDED_NODE_RETRY_POLICY["max_interval"],
    )

    panel.click_save()
    edit_page.click_save()
    edit_page.wait_for_save_redirect()

    edit_page.navigate_to(workflow.id)
    panel = edit_page.open_node_config_panel(NODE_STATE_ID)
    panel.should_be_visible()
    panel.expand_retry_policy()
    panel.should_have_retry_attempts("", inherited_placeholder)
    panel.should_have_retry_interval_settings(
        SEEDED_NODE_RETRY_POLICY["initial_interval"],
        SEEDED_NODE_RETRY_POLICY["backoff_factor"],
        SEEDED_NODE_RETRY_POLICY["max_interval"],
    )

    saved = workflow_utils.get_workflow(workflow.id)
    assert_that(saved.yaml_config, not_none(), "yaml_config missing after save")
    states = yaml.safe_load(saved.yaml_config).get("states", [])
    state = next((s for s in states if s.get("id") == NODE_STATE_ID), None)
    assert_that(
        state,
        not_none(),
        f"State '{NODE_STATE_ID}' not found in the workflow YAML after save",
    )
    _assert_max_attempts_dropped_and_others_kept(
        state.get("retry_policy"), SEEDED_NODE_RETRY_POLICY, "node"
    )


@pytest.mark.workflow
@pytest.mark.ui
def test_transform_constant_list_of_objects_shows_as_json_and_survives_save_without_edits(
    page, create_node_workflow, workflow_utils
):
    # @case transform-node-constant-value-displays_TC_001
    """A Transform constant holding a list of objects shows in 'Constant Value' as
    2-space-indented JSON (not '[object Object]'); saving the node and the workflow
    without edits keeps the stored value a list of two objects."""
    workflow = create_node_workflow(
        NodeKind.TRANSFORM, transform_constant_value=SEEDED_CONSTANT_LIST
    )
    edit_page, panel = _open_transform_constant_value(page, workflow)

    panel.should_show_constant_value_as_json(SEEDED_CONSTANT_LIST)

    panel.save_node()
    edit_page.save_workflow()

    mapping = _stored_constant_mapping(workflow_utils, workflow.id)
    assert_that(
        mapping.get("value"),
        instance_of(list),
        "stored constant must stay a list, not text",
    )
    assert_that(
        mapping.get("value"),
        equal_to(SEEDED_CONSTANT_LIST),
        "stored constant must be unchanged after a save without edits",
    )


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.parametrize(
    "case",
    CONSTANT_JSON_EDIT_CASES,
    ids=[case.case_id for case in CONSTANT_JSON_EDIT_CASES],
)
def test_transform_constant_edited_with_valid_json_is_stored_as_list_or_object(
    page, create_node_workflow, workflow_utils, case
):
    # @case transform-node-constant-value-displays_TC_002
    """Valid JSON ([], {} or a non-empty object) typed into 'Constant Value' is accepted
    and stored as the parsed list or object, not as text."""
    workflow = create_node_workflow(
        NodeKind.TRANSFORM, transform_constant_value=SEEDED_CONSTANT_LIST
    )
    edit_page, panel = _open_transform_constant_value(page, workflow)

    panel.fill_constant_value(case.typed_text)
    panel.should_have_no_constant_value_error(INVALID_JSON_MESSAGE)

    panel.save_node()
    edit_page.save_workflow()

    mapping = _stored_constant_mapping(workflow_utils, workflow.id)
    assert_that(
        mapping.get("value"),
        instance_of(type(case.expected_stored)),
        f"stored constant must be a {type(case.expected_stored).__name__}, not text",
    )
    assert_that(
        mapping.get("value"),
        equal_to(case.expected_stored),
        "stored constant must equal the typed JSON",
    )


@pytest.mark.workflow
@pytest.mark.ui
def test_transform_constant_invalid_json_shows_error_and_blocks_node_save(
    page, create_node_workflow, workflow_utils
):
    # @case transform-node-constant-value-displays_TC_003
    """Unparseable JSON in 'Constant Value' shows 'Invalid JSON format', the node Save
    keeps the panel open, and the stored value stays the seeded list."""
    workflow = create_node_workflow(
        NodeKind.TRANSFORM, transform_constant_value=SEEDED_CONSTANT_LIST
    )
    _, panel = _open_transform_constant_value(page, workflow)

    panel.fill_constant_value(BROKEN_CONSTANT_JSON)

    panel.click_node_save()

    panel.should_show_constant_value_error(INVALID_JSON_MESSAGE)
    panel.should_remain_open()

    mapping = _stored_constant_mapping(workflow_utils, workflow.id)
    assert_that(
        mapping.get("value"),
        equal_to(SEEDED_CONSTANT_LIST),
        "stored constant must keep the seeded list when the node save is blocked",
    )


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.parametrize(
    "case",
    CONSTANT_SCALAR_EDIT_CASES,
    ids=[case.case_id for case in CONSTANT_SCALAR_EDIT_CASES],
)
def test_transform_scalar_constant_stays_single_line_input_and_edit_is_stored_as_text(
    page, create_node_workflow, workflow_utils, case
):
    # @case transform-node-constant-value-displays_TC_004
    """A numeric Transform constant shows in the single-line 'Constant Value' input; text
    typed there (also JSON-looking text) is stored as a string, not a number or a list."""
    workflow = create_node_workflow(
        NodeKind.TRANSFORM, transform_constant_value=SEEDED_CONSTANT_SCALAR
    )
    edit_page, panel = _open_transform_constant_value(page, workflow)

    panel.should_show_constant_value_as_text_input(str(SEEDED_CONSTANT_SCALAR))

    panel.fill_constant_value(case.typed_text)
    panel.should_have_no_constant_value_error(INVALID_JSON_MESSAGE)

    panel.save_node()
    edit_page.save_workflow()

    mapping = _stored_constant_mapping(workflow_utils, workflow.id)
    assert_that(
        mapping.get("value"),
        instance_of(str),
        "text typed in the single-line input must be stored as a string",
    )
    assert_that(
        mapping.get("value"),
        equal_to(case.expected_stored),
        "stored constant must equal the typed text",
    )
