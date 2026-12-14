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

from typing import Optional, List

import yaml
from pydantic import BaseModel, Field, ConfigDict

from codemie_sdk.models.assistant import MCPServerDetails


def prepare_yaml_content(model_dump: str) -> str:
    yaml.add_representer(str, str_presenter)
    return yaml.dump(
        model_dump,
        sort_keys=False,
        allow_unicode=True,
    )


def str_presenter(dumper, data):
    style = None
    if "\n" in data:
        style = "|"
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


# ------------------- MODELS -------------------


class CustomNodeModel(BaseModel):
    id: str
    custom_node_id: str
    name: Optional[str] = None
    model: Optional[str] = None
    config: Optional[dict] = None


class ToolModel(BaseModel):
    id: Optional[str] = None
    tool: Optional[str] = None
    name: Optional[str] = None
    integration_alias: Optional[str] = None
    tool_args: Optional[dict] = None
    # Context-store key whose value is the namespace the tool's {{...}} arguments resolve from.
    input_key: Optional[str] = None
    datasource_ids: Optional[List[str]] = None
    # Tools a script step may call (the workspace script tool only): a list of {name, integration_alias?}.
    tool_access: Optional[List["ToolModel"]] = None
    # A workflow tool's own MCP server (as opposed to an assistant's): {name, config: {command/url/args/env/...}}.
    mcp_server: Optional[dict] = None
    # A code_executor tool state only: hand the run's user input to the script as the USER_INPUT env var.
    pass_user_input: Optional[bool] = None


class AssistantModel(BaseModel):
    id: str
    model: str
    assistant_id: Optional[str] = None
    system_prompt: Optional[str] = None
    datasource_ids: Optional[List[str]] = None
    skill_ids: Optional[List[str]] = None
    tools: Optional[List[ToolModel]] = None
    mcp_servers: Optional[List[MCPServerDetails]] = None
    disabled_context_tools: Optional[List[str]] = None


class StateModel(BaseModel):
    id: str
    assistant_id: Optional[str] = None
    custom_node_id: Optional[str] = None
    tool_id: Optional[str] = None
    # Arguments of the tool step; they override the arguments of the tool entry.
    tool_args: Optional[dict] = None
    workflow_id: Optional[str] = None
    task: Optional[str] = None
    next: Optional[dict] = {"state_id": "end"}
    output_schema: Optional[str] = None
    resolve_dynamic_values_in_prompt: Optional[bool] = True
    # Per-state retry policy: {initial_interval, backoff_factor, max_interval, max_attempts}.
    retry_policy: Optional[dict] = None
    # Runtime contract keys: the input contract as JSON-schema text and the check mode ("strict" or "warn").
    input_schema: Optional[str] = None
    runtime_validation: Optional[str] = None
    # Save-time contract check mode of this state ("strict" or "warn"); unset inherits the workflow's.
    save_validation: Optional[str] = None
    interrupt_before: Optional[bool] = None


class WorkflowYamlModel(BaseModel):
    max_concurrency: Optional[int] = None
    # Workflow-level runtime contract check mode ("strict" or "warn").
    runtime_validation: Optional[str] = None
    # Workflow-level save-time contract check mode ("strict" or "warn").
    save_validation: Optional[str] = None
    # When true, a save is rejected for every reachable state with no input contract.
    require_input_contracts: Optional[bool] = None
    enable_summarization_node: Optional[bool] = None
    # When true, steps can read the reserved `codemie_execution` object (identity and usage).
    expose_codemie_execution: Optional[bool] = None
    # Workflow-level retry policy: {initial_interval, backoff_factor, max_interval, max_attempts};
    # a state's own retry_policy overrides it.
    retry_policy: Optional[dict] = None
    custom_nodes: List[CustomNodeModel] = Field(default_factory=list)
    tools: List[ToolModel] = Field(default_factory=list)
    assistants: List[AssistantModel] = Field(default_factory=list)
    states: List[StateModel] = Field(default_factory=list)

    model_config = ConfigDict(extra="ignore")
