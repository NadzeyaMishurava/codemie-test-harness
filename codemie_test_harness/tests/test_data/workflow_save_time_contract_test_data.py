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

"""Workflow configurations for the save-time contract linker tests.

While contract linking is enabled on the platform (``features:workflowContracts``), every
save and dry-run of a workflow follows each field a state needs through the graph to the
states that write it. A need comes from a declared ``input_schema`` (a "declared"
requirement) or is derived from the configuration: a ``{{ placeholder }}`` in an agent
task, a transform ``extract`` mapping, a tool binding, or a condition, switch or iteration
key checked against the state's own output contract.

Each finding comes back with an outcome:

- in the default ``warn`` mode a declared ERROR rejects the save; a derived ERROR only
  warns (``meta.label`` says why), a WARNING warns and an UNVERIFIED never blocks;
- in ``strict`` mode every finding rejects the save.

Only findings that are not OK are returned, so "no finding" is how a satisfied requirement
shows. Messages are the backend's fixed templates (``contracts/policy.py``); each builder
below mirrors one scenario of the backend's own linker tests, with agent states standing
in for its generic states.
"""

import json
from typing import Optional

from codemie_test_harness.tests.enums.tools import AgentWorkspaceTool
from codemie_test_harness.tests.test_data.workspace_script_test_data import JIRA_TOOL
from codemie_test_harness.tests.test_data.workflow_runtime_contract_test_data import (
    plain_assistant,
    transform_node,
    transform_state,
)
from codemie_test_harness.tests.utils.workspace_script_utils import (
    tool_state,
    unique_script_name,
)
from codemie_test_harness.tests.utils.yaml_utils import (
    CustomNodeModel,
    StateModel,
    ToolModel,
    WorkflowYamlModel,
    prepare_yaml_content,
)

WARN = "warn"
STRICT = "strict"
KEEP_CURRENT = "keep_current"
ASSISTANT_ID = "contract_assistant"

# Values of the response fields (contract_issues.py, policy.py, input_contract.py).
CONTRACT_VALIDATION = "contract_validation"
CONTRACT_ERROR_MESSAGE = "Workflow contracts are not satisfied"
VALID_CONFIGURATION_MESSAGE = "Workflow configuration is valid"
LABEL_CERTAIN_FAILURE = "certain runtime failure"
LABEL_NOT_GUARANTEED = "not guaranteed by the contracts"
# A prompt placeholder or a tool-binding template whose field is missing renders as an empty string.
LABEL_RENDERS_EMPTY = "renders empty"
STRICT_SOURCE_WORKFLOW = "workflow"
STRICT_SOURCE_STATE = "state"
WARNINGS_CAP = 100
INITIAL_INPUT = "initial_input"
OWNER_INTEGRATION_KIND = "tool_access_owner_integration"

# Removal mechanisms named on a finding (abstract_context.Mechanism).
RESET_KEYS = "reset_keys_in_context_store"
FULL_RESET = "clear_context_store"
OUTPUT_WRITING_OFF = "store_in_context_off"
ITERATION_FILTER = "include_in_iterator_context"

DOC = "doc"
SEED = "seed"
EXAMPLE_DOC_CONTRACT = '{"doc": "the document text"}'
# Not JSON: the linker recovers the key ``doc`` from it.
RECOVERED_KEY_CONTRACT = '{"doc": "the document text", '
# Not JSON and no key to recover.
NO_KEY_CONTRACT = "A short plain-text reply"


def schema(types: dict, required: Optional[list] = None) -> str:
    """JSON-schema text of an object over ``{name: JSON type}``; every field is required unless ``required`` says otherwise."""
    return json.dumps(
        {
            "type": "object",
            "properties": {name: {"type": kind} for name, kind in types.items()},
            "required": list(types) if required is None else list(required),
        }
    )


DOC_SCHEMA = schema({DOC: "string"})
SEED_SCHEMA = schema({SEED: "string"})
EMPTY_SCHEMA = schema({})


# --- messages (fixed templates of contracts/policy.py; the clauses after them are asserted separately) ------


def not_guaranteed(name: str, state: str) -> str:
    return f"'{name}' needed by state '{state}' is not guaranteed by the contracts: no source on the path produces it."


def removed(name: str, state: str) -> str:
    return f"'{name}' needed by state '{state}' is removed before it runs."


def never_written(name: str, state: str) -> str:
    return f"'{name}' needed by state '{state}' is never written to the context."


def unknown_source(name: str, state: str) -> str:
    return f"'{name}' needed by state '{state}' cannot be verified: a source on the path has no output contract."


def type_unverified(name: str, state: str) -> str:
    return f"The type of '{name}' needed by state '{state}' cannot be verified."


def not_on_every_alternative(name: str, state: str) -> str:
    return (
        f"'{name}' needed by state '{state}' is not produced on every alternative path."
    )


def possibly_removed(name: str, state: str) -> str:
    return f"'{name}' needed by state '{state}' may be removed on the way to it."


def parallel_writers(name: str, state: str) -> str:
    return (
        f"'{name}' is written by several parallel branches before state '{state}', so its final value "
        "depends on the order."
    )


def removal_races_write(name: str, state: str) -> str:
    return (
        f"'{name}' is removed in one parallel branch and written in another before state '{state}', so the "
        "outcome depends on the order."
    )


def type_mismatch(name: str, state: str, types: str) -> str:
    return f"'{name}' needed by state '{state}' as {types} has a different type at its source."


def optional_source(name: str, state: str) -> str:
    return f"'{name}' needed by state '{state}' is optional or nullable at its source."


def iteration_item_may_supply(name: str, state: str) -> str:
    return (
        f"'{name}' needed by state '{state}' is excluded from the iteration context, but the iteration item may "
        "supply it, so it cannot be verified."
    )


def produced_only_in_cycle(name: str, state: str) -> str:
    return (
        f"'{name}' needed by state '{state}' is produced only inside the cycle that contains it, so it cannot be "
        "verified."
    )


def not_in_output_contract(name: str, state: str) -> str:
    return f"'{name}' used in the transition of state '{state}' is not in its output contract."


def no_usable_output_contract(state: str, name: str) -> str:
    return f"State '{state}' has no usable output contract, so '{name}' in its transition cannot be verified."


def iter_key_not_array(name: str, state: str) -> str:
    return f"The iteration key '{name}' of state '{state}' is declared as a type other than array in its output contract."


def mandatory_parameter_not_bound(name: str, state: str) -> str:
    return f"Mandatory tool parameter '{name}' is not bound in state '{state}'."


def context_value_wins(name: str, state: str) -> str:
    return (
        f"Parameter '{name}' is bound in state '{state}', but the shared context also holds a field with that "
        "name, and the context value wins at runtime."
    )


def names_no_fields(state: str) -> str:
    return f"The output contract of state '{state}' names no fields, so later states cannot rely on it."


def convert_to_schema(state: str) -> str:
    return (
        f"The output contract of state '{state}' is an example or has only recovered keys. Convert it to a JSON "
        "schema so that types can be verified."
    )


def mapping_type_conflict(state: str, name: str) -> str:
    return f"The output contract of state '{state}' disagrees with its own mappings on the type of '{name}'."


def strict_producer_not_schema(state: str) -> str:
    return (
        f"State '{state}' feeds other states, but its output contract is not a JSON schema, which strict save "
        "validation requires."
    )


def strict_consumer_producer_not_schema(state: str, producer: str) -> str:
    return (
        f"State '{state}' reads from state '{producer}', whose output contract is not a JSON schema, which strict "
        "save validation requires."
    )


def coverage_uncovered(state: str) -> str:
    return f"State '{state}' declares no input contract and none can be derived, and require_input_contracts is on."


def removal_clause(node: str, mechanism: str) -> str:
    return f"Removed by '{node}' through {mechanism}."


def owner_integration_message(step_id: str, tool_name: str, alias: str) -> str:
    return (
        f"Step '{step_id}': tool '{tool_name}' runs under the workflow author's integration ({alias}) for anyone "
        "who runs this workflow."
    )


# --- building blocks ------------------------------------------------------------------------------------------


def to(state_id: str = "end", **flags) -> dict:
    """A ``next`` block: the target state plus transition flags (``clear_context_store``, ``output_key``, ...)."""
    return {"state_id": state_id, **flags}


def agent(state_id: str, next_state: Optional[dict] = None, **fields) -> StateModel:
    """An agent state of the one test assistant; ``fields`` are contract keys, ``task`` and so on."""
    return StateModel(
        id=state_id, assistant_id=ASSISTANT_ID, next=next_state or to(), **fields
    )


def contract_workflow(
    llm_model: str,
    states: list,
    custom_nodes: Optional[list] = None,
    tools: Optional[list] = None,
    **settings,
) -> WorkflowYamlModel:
    """``settings`` are workflow-level keys: ``save_validation``, ``require_input_contracts``, ``runtime_validation``."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        assistants=[plain_assistant(ASSISTANT_ID, llm_model)],
        custom_nodes=custom_nodes or [],
        tools=tools or [],
        states=states,
        **settings,
    )


def to_yaml(workflow: WorkflowYamlModel, **extra_keys) -> str:
    """The YAML text of ``workflow``; ``extra_keys`` are written at the top level as they are (e.g. a legacy key)."""
    return prepare_yaml_content(
        {**workflow.model_dump(exclude_none=True), **extra_keys}
    )


def extract_node(state_id: str, source_path: str, output_field: str = "summary"):
    """A transform reading ``source_path`` from the context: a derived requirement on its root key."""
    return transform_node(
        f"{state_id}_node",
        [{"output_field": output_field, "type": "extract", "source_path": source_path}],
    )


# --- TC-001: no contracts, and every requirement satisfied ----------------------------------------------------

DRAFT_STATE = "draft"
REVIEW_STATE = "review"


def no_contracts_yaml(llm_model: str) -> str:
    """``review`` reads ``{{ doc }}``; ``draft`` has no contract: one UNVERIFIED, ``draft`` uncovered."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(DRAFT_STATE, to(REVIEW_STATE)),
                agent(REVIEW_STATE, task="Review {{ doc }}"),
            ],
        )
    )


def satisfied_yaml(llm_model: str) -> str:
    """``draft`` declares an empty input and produces ``doc``; ``review`` declares ``doc``: no finding, full coverage."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    DRAFT_STATE,
                    to(REVIEW_STATE),
                    input_schema=EMPTY_SCHEMA,
                    output_schema=DOC_SCHEMA,
                ),
                agent(REVIEW_STATE, input_schema=DOC_SCHEMA),
            ],
        )
    )


# --- TC-002 / TC-003: declared and derived requirements that fail --------------------------------------------

WRITER_STATE = "writer"
RESETTER_STATE = "resetter"
READER_STATE = "reader"
SEEDER_STATE = "seeder"
MAPPER_STATE = "mapper"
RELAY_STATE = "relay"


def not_produced_yaml(llm_model: str) -> str:
    """``writer`` keeps only its own ``seed`` (every source known); ``reader`` declares ``doc``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    WRITER_STATE,
                    to(READER_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=SEED_SCHEMA,
                ),
                agent(READER_STATE, input_schema=DOC_SCHEMA),
            ],
        )
    )


def _removed_chain(reader: StateModel, writer_output: str = DOC_SCHEMA) -> list:
    return [
        agent(WRITER_STATE, to(RESETTER_STATE), output_schema=writer_output),
        agent(RESETTER_STATE, to(READER_STATE, reset_keys_in_context_store=[DOC])),
        reader,
    ]


def declared_removed_yaml(llm_model: str) -> str:
    """``writer`` produces ``doc``, ``resetter`` removes it, ``reader`` declares it."""
    return to_yaml(
        contract_workflow(
            llm_model, _removed_chain(agent(READER_STATE, input_schema=DOC_SCHEMA))
        )
    )


def never_written_yaml(llm_model: str) -> str:
    """``writer`` declares ``doc`` but its transition turns output writing off; ``reader`` declares ``doc``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    SEEDER_STATE,
                    to(WRITER_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=SEED_SCHEMA,
                ),
                agent(
                    WRITER_STATE,
                    to(READER_STATE, store_in_context=False),
                    output_schema=DOC_SCHEMA,
                ),
                agent(READER_STATE, input_schema=DOC_SCHEMA),
            ],
        )
    )


def derived_removed_yaml(llm_model: str) -> str:
    """The removal read through a placeholder: a derived ERROR, which saves as a WARNING."""
    return to_yaml(
        contract_workflow(
            llm_model, _removed_chain(agent(READER_STATE, task="Use {{ doc }}"))
        )
    )


def derived_not_produced_yaml(llm_model: str) -> str:
    """A transform extracts ``doc`` that no source produces (every source known): derived ERROR, saves as a WARNING."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    WRITER_STATE,
                    to(MAPPER_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=SEED_SCHEMA,
                ),
                transform_state(MAPPER_STATE),
            ],
            custom_nodes=[extract_node(MAPPER_STATE, DOC)],
        )
    )


def declared_and_derived_yaml(llm_model: str) -> str:
    """``reader`` declares ``seed`` (available) and reads the removed ``doc`` in its task: the derived finding stays."""
    return to_yaml(
        contract_workflow(
            llm_model,
            _removed_chain(
                agent(READER_STATE, input_schema=SEED_SCHEMA, task="Use {{ doc }}"),
                writer_output=schema({DOC: "string", SEED: "string"}),
            ),
        )
    )


# --- TC-004: unknown sources ----------------------------------------------------------------------------------

INTAKE_STATE = "intake"
CALLER_STATE = "call_child"


def undeclared_initial_input_yaml(llm_model: str) -> str:
    """The entry declares no input, so the initial input is an unknown source for ``reader``'s ``doc``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(INTAKE_STATE, to(READER_STATE), output_schema=EMPTY_SCHEMA),
                agent(READER_STATE, input_schema=DOC_SCHEMA),
            ],
        )
    )


def pass_through_yaml(llm_model: str) -> str:
    """``writer`` produces ``doc``, ``relay`` has no contract, ``reader`` declares ``doc``: presence OK, type UNVERIFIED."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(WRITER_STATE, to(RELAY_STATE), output_schema=DOC_SCHEMA),
                agent(RELAY_STATE, to(READER_STATE)),
                agent(READER_STATE, input_schema=DOC_SCHEMA),
            ],
        )
    )


def sub_workflow_producer_yaml(
    llm_model: str, child_id: str, output_schema: Optional[str]
) -> str:
    """A sub-workflow state is the only source of ``reader``'s ``doc``, with or without an output contract on it."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                StateModel(
                    id=CALLER_STATE,
                    workflow_id=child_id,
                    next=to(READER_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=output_schema,
                ),
                agent(READER_STATE, input_schema=DOC_SCHEMA),
            ],
        )
    )


# --- TC-005: alternatives and parallel branches ---------------------------------------------------------------

ROUTER_STATE = "router"
LEFT_STATE = "left"
RIGHT_STATE = "right"
JOIN_STATE = "join"
FAN_OUT_STATE = "fan_out"


def _converging(left_output: str, right_output: str) -> list:
    return [
        agent(
            LEFT_STATE,
            to(JOIN_STATE, clear_context_store=KEEP_CURRENT),
            output_schema=left_output,
        ),
        agent(
            RIGHT_STATE,
            to(JOIN_STATE, clear_context_store=KEEP_CURRENT),
            output_schema=right_output,
        ),
        agent(JOIN_STATE, input_schema=DOC_SCHEMA),
    ]


def condition_alternatives_yaml(llm_model: str, right_output: str) -> str:
    """A condition picks ``left`` (writes ``doc``) or ``right`` (writes ``right_output``); ``join`` declares ``doc``."""
    router = agent(
        ROUTER_STATE,
        {
            "condition": {
                "expression": "True",
                "then": LEFT_STATE,
                "otherwise": RIGHT_STATE,
            }
        },
    )
    return to_yaml(
        contract_workflow(llm_model, [router, *_converging(DOC_SCHEMA, right_output)])
    )


def switch_alternatives_yaml(llm_model: str) -> str:
    """A switch whose case goes to ``left`` (writes ``doc``) and whose default ``right`` does not."""
    router = agent(
        ROUTER_STATE,
        {
            "switch": {
                "cases": [{"condition": "True", "state_id": LEFT_STATE}],
                "default": RIGHT_STATE,
            }
        },
    )
    return to_yaml(
        contract_workflow(llm_model, [router, *_converging(DOC_SCHEMA, SEED_SCHEMA)])
    )


def parallel_writers_yaml(llm_model: str) -> str:
    """``left`` and ``right`` run in parallel and both write ``doc`` before ``join``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    FAN_OUT_STATE,
                    {
                        "state_ids": [LEFT_STATE, RIGHT_STATE],
                        "clear_context_store": KEEP_CURRENT,
                    },
                ),
                agent(LEFT_STATE, to(JOIN_STATE), output_schema=DOC_SCHEMA),
                agent(RIGHT_STATE, to(JOIN_STATE), output_schema=DOC_SCHEMA),
                agent(JOIN_STATE),
            ],
        )
    )


def parallel_removal_yaml(llm_model: str, right_output: Optional[str]) -> str:
    """``fan_out`` writes ``doc``; parallel ``left`` removes it and ``right`` writes ``right_output``; ``join`` declares ``doc``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    FAN_OUT_STATE,
                    {
                        "state_ids": [LEFT_STATE, RIGHT_STATE],
                        "clear_context_store": KEEP_CURRENT,
                    },
                    output_schema=DOC_SCHEMA,
                ),
                agent(LEFT_STATE, to(JOIN_STATE, reset_keys_in_context_store=[DOC])),
                agent(RIGHT_STATE, to(JOIN_STATE), output_schema=right_output),
                agent(JOIN_STATE, input_schema=DOC_SCHEMA),
            ],
        )
    )


# --- TC-006: types and optionality ----------------------------------------------------------------------------

DOC_ARRAY_SCHEMA = schema({DOC: "array"})
DOC_OPTIONAL_SCHEMA = schema({DOC: "string"}, required=[])
DOC_NULLABLE_SCHEMA = json.dumps(
    {
        "type": "object",
        "properties": {DOC: {"type": ["string", "null"]}},
        "required": [DOC],
    }
)
# The same contracts with and without nested properties, enum, format and bounds.
PLAIN_OBJECT_PRODUCER = schema({DOC: "object"})
PLAIN_OBJECT_CONSUMER = schema({DOC: "object"})
KEYWORD_RICH_PRODUCER = json.dumps(
    {
        "type": "object",
        "properties": {
            DOC: {
                "type": "object",
                "properties": {
                    "inner": {"type": "string", "enum": ["a", "b"], "format": "uuid"}
                },
                "required": ["inner"],
            }
        },
        "required": [DOC],
    }
)
KEYWORD_RICH_CONSUMER = json.dumps(
    {
        "type": "object",
        "properties": {
            DOC: {
                "type": "object",
                "properties": {"inner": {"type": "string", "maxLength": 10}},
            }
        },
        "required": [DOC],
    }
)


def typed_pair_yaml(llm_model: str, producer_output: str, consumer_input: str) -> str:
    """``writer`` produces ``producer_output``; ``reader`` declares ``consumer_input``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(WRITER_STATE, to(READER_STATE), output_schema=producer_output),
                agent(READER_STATE, input_schema=consumer_input),
            ],
        )
    )


# --- TC-007: iteration context --------------------------------------------------------------------------------

SOURCE_STATE = "source"
BRANCH_STATE = "branch"
INNER_STATE = "inner"
AFTER_STATE = "after"
EXTRA = "extra"
ITEM_FIELD = "title"


def _iteration(seed_output: str, branch: StateModel, *tail: StateModel) -> list:
    """``seed`` writes ``seed_output``; ``source`` iterates ``items`` into ``branch`` with only ``doc`` in the context."""
    return [
        agent(
            SEEDER_STATE,
            to(SOURCE_STATE, clear_context_store=KEEP_CURRENT),
            output_schema=seed_output,
        ),
        agent(
            SOURCE_STATE,
            to(BRANCH_STATE, iter_key="items", include_in_iterator_context=[DOC]),
            output_schema=schema({"items": "array"}),
        ),
        branch,
        *tail,
        agent(AFTER_STATE),
    ]


DOC_AND_EXTRA_SCHEMA = schema({DOC: "string", EXTRA: "string"})


def filtered_field_transform_first_yaml(llm_model: str) -> str:
    """A transform first node extracts ``extra``, which the iteration filter keeps out: a removal."""
    return to_yaml(
        contract_workflow(
            llm_model,
            _iteration(
                DOC_AND_EXTRA_SCHEMA, transform_state(BRANCH_STATE, to(AFTER_STATE))
            ),
            custom_nodes=[extract_node(BRANCH_STATE, EXTRA)],
        )
    )


def filtered_field_agent_first_yaml(llm_model: str) -> str:
    """An agent first node declares ``doc`` (kept) and ``extra`` (filtered out, but the item may supply it)."""
    return to_yaml(
        contract_workflow(
            llm_model,
            _iteration(
                DOC_AND_EXTRA_SCHEMA,
                agent(BRANCH_STATE, to(AFTER_STATE), input_schema=DOC_AND_EXTRA_SCHEMA),
            ),
        )
    )


def item_field_first_node_yaml(llm_model: str) -> str:
    """The first node declares ``title``, a field only the iteration item can bring."""
    return to_yaml(
        contract_workflow(
            llm_model,
            _iteration(
                DOC_SCHEMA,
                agent(
                    BRANCH_STATE,
                    to(AFTER_STATE),
                    input_schema=schema({ITEM_FIELD: "string"}),
                ),
            ),
        )
    )


def nested_iteration_yaml(llm_model: str) -> str:
    """``branch`` iterates again into ``inner`` with a filter that keeps nothing; ``inner`` declares ``doc``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            _iteration(
                DOC_SCHEMA,
                agent(
                    BRANCH_STATE,
                    to(
                        INNER_STATE,
                        iter_key="rows",
                        include_in_iterator_context=["none"],
                    ),
                    output_schema=schema({"rows": "array"}),
                ),
                agent(INNER_STATE, to(AFTER_STATE), input_schema=DOC_SCHEMA),
            ),
        )
    )


ITEM_READER_STATE = "item_reader"
# The iteration item is an unknown source of every node of the branch.
ITERATION_ITEM_SOURCE = "iteration_item"
# ``content`` is the parameter of the TC-012 tool; spelled here because the tool constants come later.
DOC_AND_CONTENT_SCHEMA = schema({DOC: "string", "content": "string"})


def tool_first_node_yaml(llm_model: str) -> str:
    """A tool first node binds ``content`` from the context; the iteration filter keeps only ``doc``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            _iteration(
                DOC_AND_CONTENT_SCHEMA,
                StateModel(id=BRANCH_STATE, tool_id=TOOL_STATE, next=to(AFTER_STATE)),
            ),
            tools=[
                ToolModel(
                    id=TOOL_STATE,
                    tool=AgentWorkspaceTool.WRITE_WORKSPACE_FILE.value,
                    tool_args={FILE_PATH: "notes.txt", CONTENT: None},
                )
            ],
        )
    )


def item_field_transform_yaml(llm_model: str) -> str:
    """A transform that is the second node of the iteration extracts the item field ``title``."""
    states = _iteration(
        DOC_SCHEMA,
        agent(BRANCH_STATE, to(ITEM_READER_STATE), output_schema=DOC_SCHEMA),
        transform_state(ITEM_READER_STATE, to(AFTER_STATE)),
    )
    return to_yaml(
        contract_workflow(
            llm_model,
            states,
            custom_nodes=[extract_node(ITEM_READER_STATE, ITEM_FIELD)],
        )
    )


UNPRODUCED = "missing_field"


def unproduced_field_transform_first_yaml(llm_model: str) -> str:
    """A transform first node declares ``missing_field``, which no state writes; a transform never sees the item."""
    return to_yaml(
        contract_workflow(
            llm_model,
            _iteration(
                DOC_SCHEMA,
                transform_state(
                    BRANCH_STATE,
                    to(AFTER_STATE),
                    input_schema=schema({UNPRODUCED: "string"}),
                ),
            ),
            custom_nodes=[extract_node(BRANCH_STATE, DOC)],
        )
    )


# --- TC-008: how a transition writes the output ---------------------------------------------------------------

RESULT_KEY = "result"


def write_off_with_output_key_yaml(llm_model: str, result_type: str = "string") -> str:
    """Output writing off plus ``output_key``: only ``result`` reaches ``reader``, which also declares ``doc``.

    ``reader`` declares ``result`` as ``result_type``; the output key carries the agent's text, a string.
    """
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    SEEDER_STATE,
                    to(WRITER_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=SEED_SCHEMA,
                ),
                agent(
                    WRITER_STATE,
                    to(READER_STATE, store_in_context=False, output_key=RESULT_KEY),
                    output_schema=DOC_SCHEMA,
                ),
                agent(
                    READER_STATE,
                    input_schema=schema({RESULT_KEY: result_type, DOC: "string"}),
                ),
            ],
        )
    )


def accumulating_output_key_yaml(llm_model: str) -> str:
    """An accumulating transition makes ``result`` a list; ``reader`` declares it as a string."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(SEEDER_STATE, to(WRITER_STATE, clear_context_store=KEEP_CURRENT)),
                agent(
                    WRITER_STATE,
                    to(READER_STATE, output_key=RESULT_KEY, append_to_context=True),
                ),
                agent(READER_STATE, input_schema=schema({RESULT_KEY: "string"})),
            ],
        )
    )


FIRST_ITEM_KEY = "name"
SECOND_ITEM_KEY = "owner"
ABSENT_ITEM_KEY = "priority"
# A list example whose two dictionary items name different keys.
TWO_ITEM_LIST_CONTRACT = json.dumps([{FIRST_ITEM_KEY: "a"}, {SECOND_ITEM_KEY: "b"}])


def list_output_yaml(llm_model: str, item_key: str) -> str:
    """``writer``'s output contract is a list of two dictionaries; ``reader`` declares ``item_key``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    WRITER_STATE,
                    to(READER_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=TWO_ITEM_LIST_CONTRACT,
                ),
                agent(READER_STATE, input_schema=schema({item_key: "string"})),
            ],
        )
    )


def full_reset_with_output_key_yaml(llm_model: str) -> str:
    """A full reset plus ``output_key``: ``result`` survives, ``seed`` is gone; ``reader`` declares both."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    SEEDER_STATE,
                    to(WRITER_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=SEED_SCHEMA,
                ),
                agent(
                    WRITER_STATE,
                    to(READER_STATE, clear_context_store=True, output_key=RESULT_KEY),
                ),
                agent(
                    READER_STATE,
                    input_schema=schema({RESULT_KEY: "string", SEED: "string"}),
                ),
            ],
        )
    )


# --- TC-009: cycles and unreachable states --------------------------------------------------------------------

HEAD_STATE = "head"
TAIL_STATE = "tail"
EXIT_STATE = "exit"
ORPHAN_STATE = "orphan"
MADE_IN_TAIL = "made_in_tail"


def cycle_yaml(llm_model: str) -> str:
    """``head`` declares ``seed`` (from before the cycle) and ``made_in_tail`` (only written later in the cycle)."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    SEEDER_STATE,
                    to(HEAD_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=SEED_SCHEMA,
                ),
                agent(
                    HEAD_STATE,
                    to(TAIL_STATE),
                    input_schema=schema({SEED: "string", MADE_IN_TAIL: "string"}),
                ),
                agent(
                    TAIL_STATE,
                    {
                        "condition": {
                            "expression": "True",
                            "then": HEAD_STATE,
                            "otherwise": EXIT_STATE,
                        }
                    },
                    output_schema=schema({MADE_IN_TAIL: "string"}),
                ),
                agent(EXIT_STATE),
            ],
        )
    )


def unreachable_producer_yaml(llm_model: str) -> str:
    """``orphan`` writes ``doc`` and has an unusable output contract, but nothing leads to it."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    WRITER_STATE,
                    to(READER_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=SEED_SCHEMA,
                ),
                agent(READER_STATE, input_schema=DOC_SCHEMA),
                agent(ORPHAN_STATE, output_schema=NO_KEY_CONTRACT),
            ],
        )
    )


# --- TC-010: transition identifiers ---------------------------------------------------------------------------

CHECKER_STATE = "checker"
DONE_STATE = "done"
LISTER_STATE = "lister"
WORKER_STATE = "worker"
STATUS = "status"
STATUS_CONDITION = "status == 'ok'"
STATUS_SCHEMA = schema({STATUS: "string"})
OTHER_SCHEMA = schema({"other": "string"})
CONDITION_PATH = "next.condition.expression"
SWITCH_CASE_PATH = "next.switch.cases.0.condition"
ITER_KEY_PATH = "next.iter_key"
# A list of strings, as built-in templates write it, and an array-root schema.
LIST_EXAMPLE_CONTRACT = '["List of found features"]'
ARRAY_ROOT_CONTRACT = json.dumps(
    {
        "type": "array",
        "items": {"type": "object", "properties": {ITEM_FIELD: {"type": "string"}}},
    }
)


def condition_check_yaml(llm_model: str, output_schema: Optional[str]) -> str:
    """``checker`` routes on ``status == 'ok'`` with ``output_schema`` as its own output contract."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    CHECKER_STATE,
                    {
                        "condition": {
                            "expression": STATUS_CONDITION,
                            "then": DONE_STATE,
                            "otherwise": DONE_STATE,
                        }
                    },
                    output_schema=output_schema,
                ),
                agent(DONE_STATE),
            ],
        )
    )


def switch_check_yaml(llm_model: str) -> str:
    """``checker`` switches on ``status`` but its output contract lists only ``other``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    CHECKER_STATE,
                    {
                        "switch": {
                            "cases": [
                                {"condition": STATUS_CONDITION, "state_id": DONE_STATE}
                            ],
                            "default": DONE_STATE,
                        }
                    },
                    output_schema=OTHER_SCHEMA,
                ),
                agent(DONE_STATE),
            ],
        )
    )


def iteration_key_yaml(llm_model: str, output_schema: str, iter_key: str) -> str:
    """``lister`` iterates ``iter_key`` of its own output into ``worker``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    LISTER_STATE,
                    to(WORKER_STATE, iter_key=iter_key),
                    output_schema=output_schema,
                ),
                agent(WORKER_STATE),
            ],
        )
    )


# --- TC-011: transform nodes as sources -----------------------------------------------------------------------

FALLBACK = "fallback"


def transform_source_yaml(
    llm_model: str,
    on_error: str = "fail",
    default_output: Optional[dict] = None,
    consumer_input: str = DOC_SCHEMA,
    state_output: Optional[str] = None,
) -> str:
    """``mapper`` maps a constant ``doc`` with the ``on_error`` strategy; ``reader`` declares ``consumer_input``."""
    config = {
        "input_source": "context_store",
        "on_error": on_error,
        "mappings": [{"output_field": DOC, "type": "constant", "value": "draft"}],
    }
    if default_output is not None:
        config["default_output"] = default_output
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                transform_state(
                    MAPPER_STATE, to(READER_STATE), output_schema=state_output
                ),
                agent(READER_STATE, input_schema=consumer_input),
            ],
            custom_nodes=[
                CustomNodeModel(
                    id=f"{MAPPER_STATE}_node",
                    custom_node_id="transform_node",
                    config=config,
                )
            ],
        )
    )


# --- TC-012: tool bindings ------------------------------------------------------------------------------------

TOOL_STATE = "save_notes"
FILE_PATH = "file_path"
CONTENT = "content"
CLEANER_STATE = "cleaner"


def _tool_workflow(llm_model: str, before: list, tool_args: dict) -> str:
    """``write_workspace_file`` (mandatory ``file_path`` and ``content``) bound by ``tool_args`` after ``before``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [*before, StateModel(id=TOOL_STATE, tool_id=TOOL_STATE, next=to())],
            tools=[
                ToolModel(
                    id=TOOL_STATE,
                    tool=AgentWorkspaceTool.WRITE_WORKSPACE_FILE.value,
                    tool_args=tool_args,
                )
            ],
        )
    )


def unproduced_binding_yaml(llm_model: str) -> str:
    """``content`` is bound to the context (no value) and no source produces it."""
    return _tool_workflow(
        llm_model,
        [
            agent(
                WRITER_STATE,
                to(TOOL_STATE, clear_context_store=KEEP_CURRENT),
                output_schema=SEED_SCHEMA,
            )
        ],
        {FILE_PATH: "notes.txt", CONTENT: None},
    )


def missing_mandatory_binding_yaml(llm_model: str) -> str:
    """Non-empty bindings that leave the mandatory ``content`` out."""
    return _tool_workflow(
        llm_model,
        [agent(WRITER_STATE, to(TOOL_STATE), output_schema=SEED_SCHEMA)],
        {FILE_PATH: "notes.txt"},
    )


def shadowed_literal_binding_yaml(llm_model: str) -> str:
    """``file_path`` has a literal value and an earlier state also writes ``file_path`` to the context."""
    return _tool_workflow(
        llm_model,
        [
            agent(
                WRITER_STATE,
                to(TOOL_STATE),
                output_schema=schema({FILE_PATH: "string"}),
            )
        ],
        {FILE_PATH: "notes.txt", CONTENT: "Meeting notes"},
    )


def name_matched_removal_yaml(llm_model: str) -> str:
    """No bindings: both parameters are read from the context by name; ``content`` is removed before the tool.

    ``cleaner`` declares an output contract without ``file_path``: a known writer that leaves it as ``writer``
    set it. Without a contract it would be an unknown writer, which makes ``file_path`` unverified.
    """
    return _tool_workflow(
        llm_model,
        [
            agent(
                WRITER_STATE,
                to(CLEANER_STATE, clear_context_store=KEEP_CURRENT),
                output_schema=schema({FILE_PATH: "string", CONTENT: "string"}),
            ),
            agent(
                CLEANER_STATE,
                to(TOOL_STATE, reset_keys_in_context_store=[CONTENT]),
                output_schema=STATUS_SCHEMA,
            ),
        ],
        {},
    )


# --- TC-014: output contract forms ----------------------------------------------------------------------------


def producer_form_yaml(
    llm_model: str,
    producer_output: str,
    workflow_mode: Optional[str] = None,
    consumer_mode: Optional[str] = None,
) -> str:
    """``writer`` has the ``producer_output`` contract; ``reader`` declares ``doc``."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(WRITER_STATE, to(READER_STATE), output_schema=producer_output),
                agent(
                    READER_STATE, input_schema=DOC_SCHEMA, save_validation=consumer_mode
                ),
            ],
            save_validation=workflow_mode,
        )
    )


# --- TC-015: save_validation modes ----------------------------------------------------------------------------


def one_warning_yaml(
    llm_model: str,
    workflow_mode: Optional[str] = None,
    reader_mode: Optional[str] = None,
    writer_mode: Optional[str] = None,
    runtime_mode: Optional[str] = None,
    legacy_validation: Optional[str] = None,
) -> str:
    """One WARNING on ``reader`` (its task reads the removed ``doc``) under the given modes.

    ``legacy_validation`` writes the old top-level ``validation`` key, which the backend no longer reads.
    """
    states = [
        agent(
            WRITER_STATE,
            to(RESETTER_STATE),
            output_schema=DOC_SCHEMA,
            save_validation=writer_mode,
        ),
        agent(RESETTER_STATE, to(READER_STATE, reset_keys_in_context_store=[DOC])),
        agent(READER_STATE, task="Use {{ doc }}", save_validation=reader_mode),
    ]
    workflow = contract_workflow(
        llm_model,
        states,
        save_validation=workflow_mode,
        runtime_validation=runtime_mode,
    )
    extra = {"validation": legacy_validation} if legacy_validation else {}
    return to_yaml(workflow, **extra)


def declared_error_in_strict_yaml(llm_model: str) -> str:
    """Workflow strict, and ``reader`` declares the removed ``doc``: an ERROR that rejects in warn mode too."""
    return to_yaml(
        contract_workflow(
            llm_model,
            _removed_chain(agent(READER_STATE, input_schema=DOC_SCHEMA)),
            save_validation=STRICT,
        )
    )


# --- TC-016: require_input_contracts --------------------------------------------------------------------------

FIRST_STATE = "first"
SECOND_STATE = "second"


def uncovered_states_yaml(llm_model: str, require: bool, mode: str) -> str:
    """Two agent states with no input contract and no placeholder: neither is covered."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [agent(FIRST_STATE, to(SECOND_STATE)), agent(SECOND_STATE)],
            require_input_contracts=require,
            save_validation=mode,
        )
    )


# --- TC-018 / TC-019 / TC-020: the response ---------------------------------------------------------------------

DECLARING_STATES = ("c2", "c3", "c4")
WARNING_STATE = "c1"
DOC_WRITER_STATE = "a"
DOC_RELAY_STATE = "middle"
DOC_READER_STATE = "b"
REMOVED_KEY = "x"
MISSING_PLACEHOLDER_COUNT = 110
UNPRODUCED_FIELD_COUNT = 105


def all_errors_at_once_yaml(llm_model: str) -> str:
    """Three states declare the removed ``x`` (3 ERRORs), ``c1`` reads it in its task (WARNING), and ``doc`` reaches
    ``b`` through ``middle``, which has no contract (UNVERIFIED).

    Every consumer of ``x`` has an output contract without ``x``, so ``x`` stays removed down the chain.
    """
    chain = [
        agent(
            WRITER_STATE,
            to(RESETTER_STATE),
            output_schema=schema({REMOVED_KEY: "string"}),
        ),
        agent(
            RESETTER_STATE,
            to(WARNING_STATE, reset_keys_in_context_store=[REMOVED_KEY]),
        ),
        agent(
            WARNING_STATE,
            to(DECLARING_STATES[0]),
            task="Use {{ x }}",
            output_schema=schema({"y1": "string"}),
        ),
    ]
    targets = [*DECLARING_STATES[1:], DOC_WRITER_STATE]
    for index, (state_id, target) in enumerate(zip(DECLARING_STATES, targets), start=2):
        chain.append(
            agent(
                state_id,
                to(target),
                input_schema=schema({REMOVED_KEY: "string"}),
                output_schema=schema({f"y{index}": "string"}),
            )
        )
    chain += [
        agent(DOC_WRITER_STATE, to(DOC_RELAY_STATE), output_schema=DOC_SCHEMA),
        agent(DOC_RELAY_STATE, to(DOC_READER_STATE)),
        agent(DOC_READER_STATE, input_schema=DOC_SCHEMA),
    ]
    return to_yaml(contract_workflow(llm_model, chain))


def _missing_placeholders_task() -> str:
    return "Use " + " ".join(
        f"{{{{ missing_{index} }}}}" for index in range(MISSING_PLACEHOLDER_COUNT)
    )


def many_notices_yaml(llm_model: str) -> str:
    """``reader`` reads 110 keys nobody produces behind a state with no contract: 110 UNVERIFIED notices, saves."""
    return to_yaml(
        contract_workflow(
            llm_model,
            _removed_chain(agent(READER_STATE, task=_missing_placeholders_task())),
        )
    )


def many_errors_and_notices_yaml(llm_model: str) -> str:
    """Every source known: ``reader`` declares 105 fields nobody produces (105 ERRORs, rejected) and reads 110 more
    in its task (110 derived findings, reported as warnings)."""
    fields = {f"need_{index}": "string" for index in range(UNPRODUCED_FIELD_COUNT)}
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(
                    WRITER_STATE,
                    to(READER_STATE, clear_context_store=KEEP_CURRENT),
                    output_schema=schema({REMOVED_KEY: "string"}),
                ),
                agent(
                    READER_STATE,
                    input_schema=schema(fields),
                    task=_missing_placeholders_task(),
                ),
            ],
        )
    )


def parity_yaml(llm_model: str) -> str:
    """A WARNING on ``reader`` (removed ``doc`` in its task) and an UNVERIFIED on ``b`` (``doc`` through ``middle``)."""
    return to_yaml(
        contract_workflow(
            llm_model,
            [
                agent(WRITER_STATE, to(RESETTER_STATE), output_schema=DOC_SCHEMA),
                agent(
                    RESETTER_STATE, to(READER_STATE, reset_keys_in_context_store=[DOC])
                ),
                agent(
                    READER_STATE,
                    to(DOC_WRITER_STATE),
                    task="Use {{ doc }}",
                    output_schema=schema({"note": "string"}),
                ),
                agent(DOC_WRITER_STATE, to(DOC_RELAY_STATE), output_schema=DOC_SCHEMA),
                agent(DOC_RELAY_STATE, to(DOC_READER_STATE)),
                agent(DOC_READER_STATE, input_schema=DOC_SCHEMA),
            ],
        )
    )


# /v1/config component that turns save-time contract linking on.
WORKFLOW_CONTRACTS = "features:workflowContracts"


# --- TC-020: autonomous template ------------------------------------------------------------------------------

AUTONOMOUS_DISABLED_STATUS = 410
AUTONOMOUS_TEMPLATE = "Autonomous Onboarding Workflow Example"


# --- TC-031: owner-integration warning ------------------------------------------------------------------------

SCRIPT_STEP = "run_script"


def owner_integration_script_yaml(integration_alias: str) -> str:
    """A non-global workflow whose script step may call Jira through the author's own integration."""
    run_tool, run_state = tool_state(
        SCRIPT_STEP,
        AgentWorkspaceTool.EXECUTE_WORKSPACE_SCRIPT.value,
        {"script_path": unique_script_name("owner")},
        tool_access=[ToolModel(name=JIRA_TOOL, integration_alias=integration_alias)],
    )
    return to_yaml(
        WorkflowYamlModel(
            enable_summarization_node=False, tools=[run_tool], states=[run_state]
        )
    )
