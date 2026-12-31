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

"""Test data for the Tool node integration shown when the integrations list loads late.

A Tool node bound to a Git tool with a toolkit-level integration, created through the API,
so the editor opens it from the stored YAML (frontend ToolForm.tsx builds the toolkit from
``integration_alias`` when the toolkits arrive).
"""

import yaml

from codemie_test_harness.tests.enums.tools import GitTool, Toolkit
from codemie_test_harness.tests.utils.yaml_utils import (
    StateModel,
    ToolModel,
    WorkflowYamlModel,
    prepare_yaml_content,
)

GIT_TOOL_STATE_ID = "git_tool_node"
GIT_TOOLKIT = Toolkit.GIT.value
GIT_TOOL = GitTool.SET_ACTIVE_BRANCH.value
STORED_BRANCH_NAME = "stored-branch"
EDITED_BRANCH_NAME = "edited-branch"

INTEGRATION_LOADS_LATE_BUG = (
    "known bug: tool-node-integration-shown-as-auto-lookup-when-integrations-load-late"
)


def build_git_tool_workflow_yaml(integration_alias: str) -> str:
    """Workflow YAML with one Tool node running the Git tool with ``integration_alias``."""
    workflow = WorkflowYamlModel(
        enable_summarization_node=False,
        tools=[
            ToolModel(
                id=GIT_TOOL_STATE_ID,
                tool=GIT_TOOL,
                integration_alias=integration_alias,
                tool_args={"branch_name": STORED_BRANCH_NAME},
            )
        ],
        states=[StateModel(id=GIT_TOOL_STATE_ID, tool_id=GIT_TOOL_STATE_ID)],
    )
    return prepare_yaml_content(workflow.model_dump(exclude_none=True))


def stored_tool_running(yaml_config: str, tool_name: str) -> dict:
    """The stored definition of the workflow's tool that runs ``tool_name``; empty if none."""
    tools = yaml.safe_load(yaml_config).get("tools") or []
    return next((tool for tool in tools if tool.get("tool") == tool_name), {})


def stored_tool(yaml_config: str) -> dict:
    """The stored definition of the Git tool node from a workflow's YAML config."""
    tools = yaml.safe_load(yaml_config).get("tools") or []
    return next(tool for tool in tools if tool.get("id") == GIT_TOOL_STATE_ID)
