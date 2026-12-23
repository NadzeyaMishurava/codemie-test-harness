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

"""Workflow configurations for the execution metadata (``codemie_execution``) tests.

A workflow that sets ``expose_codemie_execution: true`` lets its steps read the reserved
``codemie_execution`` object: the identity of the run (``execution_id``, ``workflow_id``,
``url``, ``status``) and a usage snapshot taken before the step starts (``usage``).

Transform nodes render the values because they need no LLM, so their output is exact. Every
template joins ``name=value`` pairs with ``|``; ``parse_report`` turns the node output back
into a dict.
"""

import json
from typing import Optional

from codemie_test_harness.tests.enums.tools import AgentWorkspaceTool
from codemie_test_harness.tests.test_data.workflow_runtime_contract_test_data import (
    transform_node,
)
from codemie_test_harness.tests.utils.yaml_utils import (
    AssistantModel,
    CustomNodeModel,
    StateModel,
    ToolModel,
    WorkflowYamlModel,
)

PAIR_SEPARATOR = "|"
META = "codemie_execution"
USAGE = f"{META}.usage"

IDENTITY_TEMPLATE = PAIR_SEPARATOR.join(
    [
        "execution_id={{ " + META + ".execution_id }}",
        "workflow_id={{ " + META + ".workflow_id }}",
        "url={{ " + META + ".url }}",
        "status={{ " + META + ".status }}",
    ]
)

ROLL_UP_TEMPLATE = PAIR_SEPARATOR.join(
    [
        "total_llm_calls={{ " + USAGE + ".llm_calls }}",
        "own_llm_calls={{ " + USAGE + ".own.llm_calls }}",
        # One "<calls>," per finished direct child; filters such as `length` are not allowed.
        "child_llm_calls={% for child in "
        + USAGE
        + ".children %}{{ child.llm_calls }},{% endfor %}",
        "total_input_tokens={{ " + USAGE + ".input_tokens }}",
        "own_input_tokens={{ " + USAGE + ".own.input_tokens }}",
        "child_input_tokens={% for child in "
        + USAGE
        + ".children %}{{ child.input_tokens }},{% endfor %}",
        "total_output_tokens={{ " + USAGE + ".output_tokens }}",
        "own_output_tokens={{ " + USAGE + ".own.output_tokens }}",
        "child_output_tokens={% for child in "
        + USAGE
        + ".children %}{{ child.output_tokens }},{% endfor %}",
        "children_complete={{ " + USAGE + ".children_complete }}",
    ]
)


def report_node(template: str, node_id: str = "report") -> CustomNodeModel:
    """A transform node that renders ``template`` into the ``report`` output field."""
    return transform_node(
        node_id,
        [{"output_field": "report", "type": "template", "template": template}],
    )


def parse_report(output: str) -> dict:
    """Turn the output of a ``report_node`` back into ``{name: value}``."""
    report = json.loads(output)["report"]
    return dict(pair.split("=", 1) for pair in report.split(PAIR_SEPARATOR))


def identity_workflow(expose: Optional[bool]) -> WorkflowYamlModel:
    """One transform step that reads the identity of its own run.

    ``expose`` is written to the YAML as it is; ``None`` leaves the key out.
    """
    return WorkflowYamlModel(
        expose_codemie_execution=expose,
        custom_nodes=[report_node(IDENTITY_TEMPLATE)],
        states=[StateModel(id="report", custom_node_id="report")],
    )


def agent_workflow(llm_model: str) -> WorkflowYamlModel:
    """One agent step; the workflow does not mention the metadata at all."""
    return WorkflowYamlModel(
        assistants=[
            AssistantModel(
                id="writer", model=llm_model, system_prompt="Answer in one word."
            )
        ],
        states=[StateModel(id="ask", assistant_id="writer", task="Say: ready")],
    )


def parent_with_child_workflow(llm_model: str, child_id: str) -> WorkflowYamlModel:
    """An agent step, then a sub-workflow, then a transform step that reads the roll-up."""
    return WorkflowYamlModel(
        expose_codemie_execution=True,
        assistants=[
            AssistantModel(
                id="writer", model=llm_model, system_prompt="Answer in one word."
            )
        ],
        custom_nodes=[report_node(ROLL_UP_TEMPLATE)],
        states=[
            StateModel(
                id="ask",
                assistant_id="writer",
                task="Say: ready",
                next={"state_id": "child"},
            ),
            StateModel(id="child", workflow_id=child_id, next={"state_id": "report"}),
            StateModel(id="report", custom_node_id="report"),
        ],
    )


def tool_chain_workflow(file_prefix: str) -> WorkflowYamlModel:
    """Direct tool steps: write a file, write two files that record the counters seen, read them, clean up.

    The tool-call counter seen by a step counts the calls before it, never its own:
    ``write_second`` sees 1 (the first write) and ``write_third`` sees 2. Every step uses its
    own file: on the QA stack a later write to a path that an earlier step wrote kept the first content.
    """
    seen = (
        "run={{ "
        + META
        + ".execution_id }} tool_calls_seen={{ "
        + USAGE
        + ".tool_calls }}"
    )
    write = AgentWorkspaceTool.WRITE_WORKSPACE_FILE
    read = AgentWorkspaceTool.READ_WORKSPACE_FILE
    delete = AgentWorkspaceTool.DELETE_WORKSPACE_FILE
    first, second, third = (f"{file_prefix}-{name}.txt" for name in ("a", "b", "c"))
    steps = [
        ("write_first", write, {"file_path": first, "content": "first"}),
        ("write_second", write, {"file_path": second, "content": seen}),
        ("write_third", write, {"file_path": third, "content": seen}),
        ("read_second", read, {"file_path": second}),
        ("read_third", read, {"file_path": third}),
        ("delete_first", delete, {"file_path": first}),
        ("delete_second", delete, {"file_path": second}),
        ("delete_third", delete, {"file_path": third}),
    ]
    return WorkflowYamlModel(
        expose_codemie_execution=True,
        tools=[
            ToolModel(id=tool.value, tool=tool.value) for tool in (write, read, delete)
        ],
        states=[
            StateModel(
                id=state_id,
                tool_id=tool.value,
                tool_args=args,
                next={"state_id": steps[index + 1][0]}
                if index + 1 < len(steps)
                else {"state_id": "end"},
            )
            for index, (state_id, tool, args) in enumerate(steps)
        ],
    )
