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

"""API tests for workflow save-time MCP link validation.

``MCPAccessControlService.validate_workflow_mcp`` collects every mcp_servers entry
across a workflow's nodes, filters to "links" (enabled, carries ``mcp_config_id``,
not ``use_custom_config``) and checks the catalog over every link but duplicates
only *within* one node -- the same catalog entry used by two different nodes saves.
Deleting a catalog config, separately, must never rewrite a workflow's stored YAML.
With ``error_format=json`` every unavailable link is reported as its own
``resource_validation`` issue, located by state, line and path.
"""

import yaml
import pytest
from hamcrest import assert_that, contains_inanyorder, equal_to, instance_of
from requests import HTTPError

from codemie_sdk.models.workflow import WorkflowCreateRequest, WorkflowMode
from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.test_data.mcp_link_test_data import (
    DUPLICATE_CATALOG_MESSAGE,
    UNREACHABLE_SERVER_URL,
    link_server,
)
from codemie_test_harness.tests.test_data.mcp_linked_usage_test_data import (
    catalog_unavailable_labels_message,
    line_of,
    unavailable_mcp_validation_yaml,
    unavailable_workflow_mcp_message,
    unreachable_workflow_mcp_message,
)
from codemie_test_harness.tests.test_data.workflow_validation_messages import (
    ERR_MSG_RESOURCE_NOT_FOUND,
    ERROR_TYPE_RESOURCE_VALIDATION,
    INVALID_ASSISTANT_ID,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.mcp_linked_assets_utils import (
    mcp_workflow_yaml,
    tool_mcp_server,
    unavailable_catalog_config,
)
from codemie_test_harness.tests.utils.yaml_utils import (
    AssistantModel,
    StateModel,
    WorkflowYamlModel,
    prepare_yaml_content,
)


@pytest.fixture
def dead_catalog_config_id(client, catalog_mcp_config):
    """A catalog config id that existed, then was deleted: resolves to no catalog entry."""
    config = catalog_mcp_config()
    client.mcp_configs.delete(config.id)
    return config.id


def _workflow_yaml(assistants, states) -> str:
    workflow_yaml = WorkflowYamlModel(assistants=assistants, states=states)
    return prepare_yaml_content(workflow_yaml.model_dump(exclude_none=True))


@pytest.fixture
def workflow_factory(workflow_utils):
    """Factory: a workflow built from explicit assistants/states, cleaned up on teardown."""
    created = []

    def _create(assistants, states):
        workflow = workflow_utils.create_workflow(
            workflow_type=WorkflowMode.SEQUENTIAL,
            workflow_yaml=_workflow_yaml(assistants, states),
            shared=True,
        )
        created.append(workflow)
        return workflow

    yield _create

    for workflow in created:
        try:
            workflow_utils.delete_workflow(workflow)
        except Exception:
            pass


@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize(
    "enabled, use_custom_config",
    [
        pytest.param(False, False, id="disabled_dead_id_saves"),
        pytest.param(True, True, id="custom_config_dead_id_saves"),
    ],
)
def test_disabled_or_custom_config_dead_catalog_id_node_saves(
    workflow_factory,
    workflow_utils,
    default_llm,
    dead_catalog_config_id,
    enabled,
    use_custom_config,
):
    # @case mcp-link-predicate-save-validation_TC_003
    server = link_server(
        mcp_config_id=dead_catalog_config_id,
        enabled=enabled,
        use_custom_config=use_custom_config,
    )
    assistant_model = AssistantModel(
        id="mcp_link_node",
        model=default_llm.base_name,
        system_prompt="Node carrying a dead-id MCP server entry",
        mcp_servers=[server],
    )
    state_model = StateModel(id="mcp_link_node", assistant_id="mcp_link_node")

    created = workflow_factory([assistant_model], [state_model])

    stored = yaml.safe_load(workflow_utils.get_workflow(created.id).yaml_config)
    stored_server = stored["assistants"][0]["mcp_servers"][0]
    assert_that(stored_server["mcp_config_id"], equal_to(dead_catalog_config_id))
    assert_that(stored_server["enabled"], equal_to(enabled))
    assert_that(stored_server["use_custom_config"], equal_to(use_custom_config))


@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
def test_same_catalog_id_across_two_nodes_saves(
    catalog_mcp_config, workflow_factory, workflow_utils, default_llm
):
    # @case mcp-link-predicate-save-validation_TC_004
    config = catalog_mcp_config()
    first_assistant = AssistantModel(
        id="node_one",
        model=default_llm.base_name,
        system_prompt="First node linking the shared catalog entry",
        mcp_servers=[link_server(mcp_config_id=config.id)],
    )
    second_assistant = AssistantModel(
        id="node_two",
        model=default_llm.base_name,
        system_prompt="Second node linking the same catalog entry",
        mcp_servers=[link_server(mcp_config_id=config.id)],
    )
    first_state = StateModel(
        id="node_one", assistant_id="node_one", next={"state_id": "node_two"}
    )
    second_state = StateModel(id="node_two", assistant_id="node_two")

    created = workflow_factory(
        [first_assistant, second_assistant], [first_state, second_state]
    )

    stored = yaml.safe_load(workflow_utils.get_workflow(created.id).yaml_config)
    assert_that(
        [
            assistant["mcp_servers"][0]["mcp_config_id"]
            for assistant in stored["assistants"]
        ],
        equal_to([config.id, config.id]),
        "the same catalog entry must be stored as a link on both nodes",
    )


@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
def test_same_catalog_id_twice_in_one_node_refused(
    workflow_utils, default_llm, catalog_mcp_config
):
    # @case mcp-link-predicate-save-validation_TC_004
    config = catalog_mcp_config()
    assistant_model = AssistantModel(
        id="node_one",
        model=default_llm.base_name,
        system_prompt="Node linking the same catalog entry twice",
        mcp_servers=[
            link_server(mcp_config_id=config.id),
            link_server(mcp_config_id=config.id),
        ],
    )
    state_model = StateModel(id="node_one", assistant_id="node_one")

    with pytest.raises(HTTPError) as exc_info:
        workflow_utils.create_workflow(
            workflow_type=WorkflowMode.SEQUENTIAL,
            workflow_yaml=_workflow_yaml([assistant_model], [state_model]),
            shared=True,
        )

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    assert_that(
        response.json()["error"]["message"], equal_to(DUPLICATE_CATALOG_MESSAGE)
    )


@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
def test_deleting_catalog_config_does_not_rewrite_workflow_yaml(
    catalog_mcp_config, workflow_factory, workflow_utils, default_llm, client
):
    # @case mcp-link-predicate-save-validation_TC_007
    config = catalog_mcp_config()
    # A config an enabled entry uses cannot be deleted (409), so the node keeps a
    # disabled entry of it: the delete then succeeds and drops only the stored rows.
    assistant_model = AssistantModel(
        id="node_one",
        model=default_llm.base_name,
        system_prompt="Node with a disabled entry of the catalog entry to delete",
        mcp_servers=[link_server(mcp_config_id=config.id, enabled=False)],
    )
    state_model = StateModel(id="node_one", assistant_id="node_one")
    created = workflow_factory([assistant_model], [state_model])
    baseline_yaml_config = workflow_utils.get_workflow(created.id).yaml_config

    client.mcp_configs.delete(config.id)

    refetched_yaml_config = workflow_utils.get_workflow(created.id).yaml_config
    assert_that(
        refetched_yaml_config,
        equal_to(baseline_yaml_config),
        "deleting the linked catalog entry must not rewrite the workflow's stored YAML",
    )


def _unavailable_link_names() -> dict:
    return {
        key: get_random_name()
        for key in ("link_one", "link_two", "tool_link", "disabled", "custom_copy")
    }


def _send_json(client, endpoint, yaml_config):
    """Send ``yaml_config`` to save (create) or validate with ``error_format=json``."""
    if endpoint == "save":
        return client.workflows.create_workflow(
            WorkflowCreateRequest(
                name=get_random_name(),
                description="Workflow with unavailable MCP links",
                project=PROJECT,
                yaml_config=yaml_config,
            ),
            typed_errors=True,
        )
    return client.workflows.dry_run_workflow(yaml_config, PROJECT)


@pytest.mark.parametrize("endpoint", ["save", "validate"])
@pytest.mark.parametrize("catalog_state", ["missing", "inactive", "not_public"])
@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
def test_json_errors_report_one_issue_per_unavailable_mcp_occurrence(
    client, catalog_mcp_config, default_llm, catalog_state, endpoint
):
    # @case mcp-servers-as-rows-catalog_TC_012
    config = unavailable_catalog_config(client, catalog_mcp_config, catalog_state)
    names = _unavailable_link_names()
    yaml_config = unavailable_mcp_validation_yaml(
        default_llm.base_name, config.id, names, INVALID_ASSISTANT_ID
    )

    with pytest.raises(HTTPError) as exc_info:
        _send_json(client, endpoint, yaml_config)

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    details = response.json()["error"]["details"]
    assert_that(details["error_type"], equal_to(ERROR_TYPE_RESOURCE_VALIDATION))
    mcp_issues = [
        (
            issue["message"],
            issue.get("state_id"),
            issue.get("config_line"),
            issue.get("path"),
            issue["meta"]["mcp_name"],
        )
        for issue in details["errors"]
        if (issue.get("meta") or {}).get("mcp_name")
    ]
    expected_mcp_issues = [
        (
            unavailable_workflow_mcp_message(names[key]),
            state_id,
            line_of(yaml_config, f"name: {names[key]}"),
            path,
            names[key],
        )
        for key, state_id, path in (
            ("link_one", "mcp_node_one", "name"),
            ("link_two", "mcp_node_two", "name"),
            ("tool_link", "mcp_tool_node", "mcp_server.name"),
        )
    ]
    assert_that(
        mcp_issues,
        contains_inanyorder(*expected_mcp_issues),
        "one issue per link, the same text for every reason; "
        "the disabled entry and the custom copy are not reported",
    )
    other_issues = [
        (issue["message"], issue.get("path"), issue.get("state_id"))
        for issue in details["errors"]
        if not (issue.get("meta") or {}).get("mcp_name")
    ]
    assert_that(
        other_issues,
        equal_to([(ERR_MSG_RESOURCE_NOT_FOUND, "assistant_id", "unknown_node")]),
        "the unrelated resource issue shares the list; the tool node gets no probe issue",
    )


@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
def test_text_errors_keep_catalogue_refusal_for_unavailable_mcp_links(
    client, catalog_mcp_config, default_llm
):
    # @case mcp-servers-as-rows-catalog_TC_012
    config = unavailable_catalog_config(client, catalog_mcp_config, "inactive")
    names = _unavailable_link_names()
    yaml_config = unavailable_mcp_validation_yaml(
        default_llm.base_name, config.id, names, INVALID_ASSISTANT_ID
    )

    with pytest.raises(HTTPError) as exc_info:
        client.workflows.create_workflow(
            WorkflowCreateRequest(
                name=get_random_name(),
                description="Workflow with unavailable MCP links",
                project=PROJECT,
                yaml_config=yaml_config,
            )
        )

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    assert_that(
        response.json()["error"]["message"],
        equal_to(
            catalog_unavailable_labels_message(
                [names["link_one"], names["link_two"], names["tool_link"]]
            )
        ),
    )


@pytest.mark.parametrize("endpoint", ["save", "validate"])
@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
def test_json_errors_report_unreachable_tool_node_server_as_resource_issue(
    client, catalog_mcp_config, default_llm, endpoint
):
    """An active, public catalogue server that does not answer the tool probe of a tool
    node is reported as a located ``resource_validation`` issue, not as a plain string."""
    config = catalog_mcp_config(url=UNREACHABLE_SERVER_URL)
    entry = link_server(name=get_random_name(), mcp_config_id=config.id)
    yaml_config = mcp_workflow_yaml(
        default_llm.base_name,
        tool_servers=[tool_mcp_server(entry, skip_tool_probe=False)],
    )

    with pytest.raises(HTTPError) as exc_info:
        _send_json(client, endpoint, yaml_config)

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    details = response.json()["error"]["details"]
    assert_that(
        details, instance_of(dict), "structured details, not the probe's error text"
    )
    assert_that(details["error_type"], equal_to(ERROR_TYPE_RESOURCE_VALIDATION))
    assert_that(
        [
            (
                issue["message"],
                issue.get("state_id"),
                issue.get("config_line"),
                issue.get("path"),
                issue["meta"]["mcp_name"],
            )
            for issue in details["errors"]
        ],
        equal_to(
            [
                (
                    unreachable_workflow_mcp_message(config.name),
                    "mcp_tool_0",
                    line_of(yaml_config, f"name: {entry.name}"),
                    "mcp_server.name",
                    config.name,
                )
            ]
        ),
        "one issue at the tool node's server, named after its catalogue entry",
    )
