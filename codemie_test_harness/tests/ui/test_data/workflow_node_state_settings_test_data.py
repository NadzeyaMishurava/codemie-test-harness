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

"""Test data for the workflow node-panel State Settings visibility tests.

Covers which State Settings fields (Task, the other switches) and Contracts fields
(Input contract, Output contract, Save validation) the visual editor shows for each node
type, and that stored values survive editing another setting and saving.

The Transform constant-mapping data covers the "Constant Value" field: a saved list or
object shows as 2-space-indented JSON in a multi-line box and keeps its type through a
save, a scalar shows in the single-line input and an edit there is stored as text
(frontend StructuredValueField.tsx, MappingRow.tsx, structuredValue.ts).

The Output contract shows on Assistant, Tool, Sub-workflow and Custom panels; Transform
keeps its own output control and shows only Input contract and Save validation
(frontend ToolTab.tsx, SubWorkflowTab.tsx, CustomTab.tsx, AssistantTab.tsx
``contractFields="full"``; TransformTab.tsx ``contractFields="input"``).
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

import yaml

from codemie_test_harness.tests.enums.tools import AgentWorkspaceTool
from codemie_test_harness.tests.utils.yaml_utils import (
    AssistantModel,
    CustomNodeModel,
    StateModel,
    ToolModel,
    WorkflowYamlModel,
    prepare_yaml_content,
)

# State under test in every generated workflow.
NODE_STATE_ID = "node_under_test"
# State ID typed into the panel by the hidden-value preservation tests.
RENAMED_NODE_STATE_ID = "node_under_test_renamed"

_ACTOR_ID = "node_under_test_actor"
# The visual editor recognises a Transform node by this literal custom-node id.
_TRANSFORM_ACTOR_ID = "transform_node"
_ASSISTANT_ID = "node_assistant"
_TOOL_ID = "node_tool"

# Values stored in YAML; the panel hides the Task on Tool and Sub-workflow nodes.
SEEDED_TASK = "Seeded task kept for hidden-value check"
SEEDED_OUTPUT_SCHEMA = '{"type": "object"}'

# Required config of the state-processor custom node (its Output Template field).
STATE_PROCESSOR_OUTPUT_TEMPLATE = "Seeded output template"
# Label of that required field as rendered in the Custom node configuration form.
STATE_PROCESSOR_REQUIRED_FIELD_LABEL = "Output Template"

# Retry Policy "Attempts" of the node panels: an empty node input shows the workflow-level
# retry_policy.max_attempts as its placeholder, or the server default when the workflow
# sets none (frontend CommonStateFields.tsx placeholder, DEFAULT_RETRY_MAX_ATTEMPTS = 10).
WORKFLOW_RETRY_MAX_ATTEMPTS = 3
NODE_RETRY_MAX_ATTEMPTS = 5
# Workflow Max Attempts typed into Workflow Config > Advanced > Retry Policy.
UPDATED_WORKFLOW_RETRY_MAX_ATTEMPTS = 7
DEFAULT_RETRY_MAX_ATTEMPTS = 10

# Saved Retry Policy of the "clear a value with Backspace" tests. Every key holds a saved
# value; the test clears Max Attempts / Attempts and expects the other three to stay.
# The node's Attempts differs from the workflow's, so the placeholder after the clear
# (the workflow Max Attempts) cannot be mistaken for the cleared node value.
SEEDED_WORKFLOW_RETRY_POLICY = {
    "initial_interval": 2,
    "backoff_factor": 3,
    "max_interval": 30,
    "max_attempts": 7,
}
SEEDED_NODE_RETRY_POLICY = {
    "initial_interval": 4,
    "backoff_factor": 2,
    "max_interval": 40,
    "max_attempts": 5,
}
RETRY_POLICY_MAX_ATTEMPTS_KEY = "max_attempts"

# Output field of the Transform constant mapping seeded through
# ``build_node_workflow_yaml(transform_constant_value=...)``; its row toggle is labelled
# "Toggle <field>" (MappingRow.tsx).
TRANSFORM_CONSTANT_FIELD = "items"
# A list of objects: the field shows it as JSON (StructuredValueField.tsx JSON mode).
SEEDED_CONSTANT_LIST = [{"x": "first"}, {"x": "second"}]
# A number: the field keeps the single-line input (StructuredValueField.tsx scalar mode).
SEEDED_CONSTANT_SCALAR = 5
# Unterminated JSON typed into the Constant Value box.
BROKEN_CONSTANT_JSON = '[{"x": "first"'
# Validation message for unparseable JSON (structuredValue.ts).
INVALID_JSON_MESSAGE = "Invalid JSON format"


class NodeKind(str, Enum):
    TOOL = "tool"
    SUB_WORKFLOW = "sub-workflow"
    CUSTOM = "custom"
    ASSISTANT = "assistant"
    TRANSFORM = "transform"


class CustomNodeType(str, Enum):
    """Values of ``custom_node_id`` for the custom node types selectable in the editor."""

    GENERATE_DOCUMENTS_TREE = "generate_documents_tree"
    STATE_PROCESSOR = "state_processor_node"
    RESULT_FINALIZER = "result_finalizer_node"
    SUPERVISOR = "supervisor_node"
    SUMMARIZE_CONVERSATION = "summarize_conversation_node"


# Option labels of the "Custom node type" selector.
CUSTOM_NODE_TYPE_LABELS = {
    CustomNodeType.GENERATE_DOCUMENTS_TREE: "Generate Document Tree",
    CustomNodeType.STATE_PROCESSOR: "State Processor",
    CustomNodeType.RESULT_FINALIZER: "Result Finalizer",
    CustomNodeType.SUPERVISOR: "Supervisor",
    CustomNodeType.SUMMARIZE_CONVERSATION: "Summarize Conversation",
}


@dataclass(frozen=True)
class NonCustomNodeVisibilityCase:
    """Expected State Settings of a Tool, Sub-workflow, Assistant or Transform panel."""

    case_id: str
    node_kind: NodeKind
    # Title of the node-specific accordion; proves the panel of the right node type opened.
    section_title: str
    task_visible: bool
    output_schema_visible: bool
    # Interrupt Before, Finish Iteration, Resolve Dynamic Values in Prompt, Result as Human Message.
    other_settings_visible: bool


@dataclass(frozen=True)
class CustomNodeVisibilityCase:
    """Expected State Settings of the Custom panel for one custom node type."""

    case_id: str
    custom_node_type: CustomNodeType
    task_visible: bool

    @property
    def type_label(self) -> str:
        return CUSTOM_NODE_TYPE_LABELS[self.custom_node_type]


@dataclass(frozen=True)
class HiddenValueCase:
    """Node whose stored Task/Output contract must survive an unrelated edit and save."""

    case_id: str
    node_kind: NodeKind
    custom_node_type: Optional[CustomNodeType]
    # The Custom state-processor panel shows Task; Tool and Sub-workflow hide it.
    task_visible: bool


@dataclass(frozen=True)
class ConstantValueEditCase:
    """Text typed into the Transform 'Constant Value' field and the value stored after save."""

    case_id: str
    typed_text: str
    expected_stored: Any


# Valid JSON typed into the JSON box is stored as the parsed list or object
# (StructuredValueField.tsx onCommit, structuredValue.ts parseStructuredJson).
CONSTANT_JSON_EDIT_CASES = [
    ConstantValueEditCase("empty-list", "[]", []),
    ConstantValueEditCase("empty-object", "{}", {}),
    ConstantValueEditCase("object-with-list", '{"x": ["a", "b"]}', {"x": ["a", "b"]}),
]

# Text typed into the single-line input is never parsed: it is stored as a string
# (StructuredValueField.tsx commits e.target.value).
CONSTANT_SCALAR_EDIT_CASES = [
    ConstantValueEditCase("number-text", "42", "42"),
    ConstantValueEditCase("list-text", "[1, 2]", "[1, 2]"),
]


NON_CUSTOM_NODE_VISIBILITY_CASES = [
    NonCustomNodeVisibilityCase(
        "tool", NodeKind.TOOL, "Tool Configuration", False, True, True
    ),
    NonCustomNodeVisibilityCase(
        "sub-workflow",
        NodeKind.SUB_WORKFLOW,
        "Sub-Workflow Configuration",
        False,
        True,
        True,
    ),
    NonCustomNodeVisibilityCase(
        "assistant", NodeKind.ASSISTANT, "Assistant Configuration", True, True, True
    ),
    NonCustomNodeVisibilityCase(
        "transform",
        NodeKind.TRANSFORM,
        "Transform Configuration",
        False,
        False,
        False,
    ),
]

CUSTOM_NODE_VISIBILITY_CASES = [
    CustomNodeVisibilityCase("state_processor", CustomNodeType.STATE_PROCESSOR, True),
    CustomNodeVisibilityCase(
        "generate_documents_tree", CustomNodeType.GENERATE_DOCUMENTS_TREE, False
    ),
    CustomNodeVisibilityCase(
        "result_finalizer", CustomNodeType.RESULT_FINALIZER, False
    ),
    CustomNodeVisibilityCase("supervisor", CustomNodeType.SUPERVISOR, False),
    CustomNodeVisibilityCase(
        "summarize_conversation", CustomNodeType.SUMMARIZE_CONVERSATION, False
    ),
]


@dataclass(frozen=True)
class ContractControlsCase:
    """Node whose panel must show Input contract and Save validation (flag on)."""

    case_id: str
    node_kind: NodeKind
    custom_node_type: Optional[CustomNodeType] = None


CONTRACT_CONTROLS_CASES = [
    ContractControlsCase(case.case_id, case.node_kind)
    for case in NON_CUSTOM_NODE_VISIBILITY_CASES
] + [
    ContractControlsCase(
        f"custom-{case.case_id}", NodeKind.CUSTOM, case.custom_node_type
    )
    for case in CUSTOM_NODE_VISIBILITY_CASES
]


@dataclass(frozen=True)
class RetryPolicyAttemptsCase:
    """Node Attempts input for one node kind and one workflow/node retry_policy seed."""

    case_id: str
    node_kind: NodeKind
    custom_node_type: Optional[CustomNodeType]
    # Seeded workflow-level retry_policy.max_attempts; None leaves the workflow without it.
    workflow_max_attempts: Optional[int]
    # Seeded state retry_policy.max_attempts; None leaves the node without it.
    node_max_attempts: Optional[int]
    # Attempts input value shown ("" when the node sets none) and its placeholder.
    expected_value: str
    expected_placeholder: str
    # state retry_policy.max_attempts stored after node Save + workflow Save.
    expected_stored_node_max_attempts: Optional[int]


_RETRY_NODE_KINDS = [
    ("assistant", NodeKind.ASSISTANT, None),
    ("custom", NodeKind.CUSTOM, CustomNodeType.STATE_PROCESSOR),
    ("tool", NodeKind.TOOL, None),
    ("sub-workflow", NodeKind.SUB_WORKFLOW, None),
]

_RETRY_VARIANTS = [
    # Empty node input inherits the workflow value as its placeholder; nothing is saved.
    (
        "with-workflow",
        WORKFLOW_RETRY_MAX_ATTEMPTS,
        None,
        "",
        str(WORKFLOW_RETRY_MAX_ATTEMPTS),
        None,
    ),
    # No workflow value: the placeholder falls back to the server default.
    ("no-workflow", None, None, "", str(DEFAULT_RETRY_MAX_ATTEMPTS), None),
    # An explicit node value is shown and kept; the placeholder still shows the workflow value.
    (
        "explicit-node",
        WORKFLOW_RETRY_MAX_ATTEMPTS,
        NODE_RETRY_MAX_ATTEMPTS,
        str(NODE_RETRY_MAX_ATTEMPTS),
        str(WORKFLOW_RETRY_MAX_ATTEMPTS),
        NODE_RETRY_MAX_ATTEMPTS,
    ),
]

RETRY_POLICY_ATTEMPTS_CASES = [
    RetryPolicyAttemptsCase(
        f"{kind_id}-{variant_id}",
        node_kind,
        custom_node_type,
        workflow_max_attempts,
        node_max_attempts,
        expected_value,
        expected_placeholder,
        expected_stored,
    )
    for kind_id, node_kind, custom_node_type in _RETRY_NODE_KINDS
    for (
        variant_id,
        workflow_max_attempts,
        node_max_attempts,
        expected_value,
        expected_placeholder,
        expected_stored,
    ) in _RETRY_VARIANTS
]

HIDDEN_VALUE_CASES = [
    HiddenValueCase("tool", NodeKind.TOOL, None, False),
    HiddenValueCase("sub-workflow", NodeKind.SUB_WORKFLOW, None, False),
    HiddenValueCase(
        "custom-state-processor", NodeKind.CUSTOM, CustomNodeType.STATE_PROCESSOR, True
    ),
]


def build_node_workflow_yaml(
    model: str,
    node_kind: NodeKind,
    custom_node_type: Optional[CustomNodeType] = None,
    sub_workflow_id: Optional[str] = None,
    with_hidden_values: bool = False,
    with_required_config: bool = True,
    workflow_max_attempts: Optional[int] = None,
    node_max_attempts: Optional[int] = None,
    transform_constant_value: Any = None,
    workflow_retry_policy: Optional[dict] = None,
    node_retry_policy: Optional[dict] = None,
) -> str:
    """Build workflow YAML holding one node of ``node_kind`` in the state ``NODE_STATE_ID``.

    Args:
        model: LLM model name for the Assistant node.
        node_kind: Which kind of node the state is.
        custom_node_type: Required for ``NodeKind.CUSTOM``.
        sub_workflow_id: Required for ``NodeKind.SUB_WORKFLOW``; the workflow to call.
        with_hidden_values: Seed ``SEEDED_TASK`` / ``SEEDED_OUTPUT_SCHEMA`` on the state
            (the panel hides the Task of Tool and Sub-workflow nodes).
        with_required_config: For the state-processor custom node, seed its required
            Output Template config; ``False`` leaves the node unconfigured.
        workflow_max_attempts: Set the workflow-level ``retry_policy.max_attempts``.
        node_max_attempts: Set ``retry_policy.max_attempts`` on the state.
        transform_constant_value: For ``NodeKind.TRANSFORM``, replace the default
            ``static_value`` mapping with a constant mapping of ``TRANSFORM_CONSTANT_FIELD``
            holding this value as is (a list, an object or a scalar).
        workflow_retry_policy: Set the whole workflow-level ``retry_policy`` (replaces
            ``workflow_max_attempts``).
        node_retry_policy: Set the whole ``retry_policy`` of the state (replaces
            ``node_max_attempts``).
    """
    state = StateModel(id=NODE_STATE_ID)
    if with_hidden_values:
        state.task = SEEDED_TASK
        state.output_schema = SEEDED_OUTPUT_SCHEMA
    if node_max_attempts is not None:
        state.retry_policy = {"max_attempts": node_max_attempts}
    if node_retry_policy is not None:
        state.retry_policy = dict(node_retry_policy)

    workflow = WorkflowYamlModel(enable_summarization_node=False, states=[state])
    if workflow_max_attempts is not None:
        workflow.retry_policy = {"max_attempts": workflow_max_attempts}
    if workflow_retry_policy is not None:
        workflow.retry_policy = dict(workflow_retry_policy)

    if node_kind == NodeKind.TOOL:
        state.tool_id = _TOOL_ID
        workflow.tools = [
            ToolModel(
                id=_TOOL_ID,
                tool=AgentWorkspaceTool.READ_WORKSPACE_FILE.value,
                tool_args={"file_path": "node-settings.txt"},
            )
        ]
    elif node_kind == NodeKind.SUB_WORKFLOW:
        state.workflow_id = sub_workflow_id
    elif node_kind == NodeKind.ASSISTANT:
        state.assistant_id = _ASSISTANT_ID
        workflow.assistants = [
            AssistantModel(
                id=_ASSISTANT_ID,
                model=model,
                system_prompt="You are helpful assistant",
            )
        ]
    elif node_kind == NodeKind.TRANSFORM:
        state.custom_node_id = _TRANSFORM_ACTOR_ID
        workflow.custom_nodes = [
            CustomNodeModel(
                id=_TRANSFORM_ACTOR_ID,
                custom_node_id=_TRANSFORM_ACTOR_ID,
                config={
                    "input_source": "context_store",
                    "input_key": "input",
                    "mappings": [_transform_constant_mapping(transform_constant_value)],
                },
            )
        ]
    else:
        state.custom_node_id = _ACTOR_ID
        config = None
        if custom_node_type == CustomNodeType.STATE_PROCESSOR and with_required_config:
            config = {"output_template": STATE_PROCESSOR_OUTPUT_TEMPLATE}
        workflow.custom_nodes = [
            CustomNodeModel(
                id=_ACTOR_ID, custom_node_id=custom_node_type.value, config=config
            )
        ]

    return prepare_yaml_content(workflow.model_dump(exclude_none=True))


def _transform_constant_mapping(value: Any) -> dict:
    """The single constant mapping of the Transform node: ``static_value: "static"`` by
    default, or ``TRANSFORM_CONSTANT_FIELD`` holding ``value``."""
    if value is None:
        return {"output_field": "static_value", "type": "constant", "value": "static"}
    return {
        "output_field": TRANSFORM_CONSTANT_FIELD,
        "type": "constant",
        "value": value,
    }


def find_transform_constant_mapping(yaml_config: str) -> Optional[dict]:
    """The ``TRANSFORM_CONSTANT_FIELD`` mapping of the Transform node in a stored
    workflow YAML, or None when the node or the mapping is missing."""
    custom_nodes = yaml.safe_load(yaml_config).get("custom_nodes") or []
    node = next((n for n in custom_nodes if n.get("id") == _TRANSFORM_ACTOR_ID), None)
    mappings = ((node or {}).get("config") or {}).get("mappings") or []
    return next(
        (m for m in mappings if m.get("output_field") == TRANSFORM_CONSTANT_FIELD), None
    )


def build_simple_assistant_workflow_yaml(model: str) -> str:
    """Minimal one-assistant workflow, used as the target of a Sub-workflow node."""
    workflow = WorkflowYamlModel(
        assistants=[
            AssistantModel(
                id=_ASSISTANT_ID, model=model, system_prompt="You are helpful assistant"
            )
        ],
        states=[StateModel(id=_ASSISTANT_ID, assistant_id=_ASSISTANT_ID)],
    )
    return prepare_yaml_content(workflow.model_dump(exclude_none=True))
