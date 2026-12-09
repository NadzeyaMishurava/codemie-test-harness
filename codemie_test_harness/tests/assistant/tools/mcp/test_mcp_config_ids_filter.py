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

"""API tests for the ``mcp_config_ids`` filter of the Assistants, Skills and Workflows lists.

The filter keeps assets with an enabled entry that carries one of the ids (custom copies
included, disabled entries never). It narrows the query itself, so search, paging and the
total stay inside it, and it only ever shows what the caller can see. An unknown id matches
nothing; the value is normalised (empty means no filter) and a bad shape is a 400.
"""

import pytest
from hamcrest import assert_that, contains_inanyorder, equal_to, has_length
from requests import HTTPError

from codemie_test_harness.tests.test_data.mcp_linked_usage_test_data import (
    ENTRY_CUSTOM_COPY,
    ENTRY_DISABLED,
    ENTRY_LINK,
    INVALID_MCP_CONFIG_IDS_DETAILS,
    INVALID_MCP_CONFIG_IDS_MESSAGE,
    entry_of,
    too_many_config_ids,
    unique_prefix,
    unknown_config_id,
)
from codemie_test_harness.tests.utils.mcp_linked_assets_utils import (
    mcp_workflow_yaml,
    tool_mcp_server,
)

# The filter key each list searches names with.
_SEARCH_KEY = {"assistant": "search", "skill": "search", "workflow": "name"}


def _list(client, asset_type, filters, page=0, per_page=50):
    """``(names, total)`` of one page of the ``asset_type`` list under ``filters``."""
    if asset_type == "assistant":
        result = client.assistants.list_page(
            filters=filters, page=page, per_page=per_page
        )
        return [a.name for a in result.data], result.pagination.total
    if asset_type == "skill":
        result = client.skills.list(filters=filters, page=page, per_page=per_page)
        return [s.name for s in result.skills], result.total
    result = client.workflows.list_page(filters=filters, page=page, per_page=per_page)
    return [w.name for w in result.data], result.pagination.total


def _filters(asset_type, search, config_ids):
    return {_SEARCH_KEY[asset_type]: search, "mcp_config_ids": config_ids}


@pytest.mark.parametrize("asset_type", ["assistant", "skill", "workflow"])
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_mcp_config_ids_filter_narrows_list_to_assets_using_config(
    client, platform_user, mcp_linked_assets, catalog_mcp_config, asset_type
):
    # @case mcp-servers-as-rows-catalog_TC_006
    config = catalog_mcp_config()
    prefix = unique_prefix()
    link_asset = mcp_linked_assets.create(
        asset_type, [entry_of(ENTRY_LINK, config.id)], name=f"{prefix}-x"
    )
    custom_copy_asset = mcp_linked_assets.create(
        asset_type, [entry_of(ENTRY_CUSTOM_COPY, config.id)], name=f"{prefix}-y"
    )
    mcp_linked_assets.create(
        asset_type, [entry_of(ENTRY_DISABLED, config.id)], name=f"{prefix}-z"
    )
    mcp_linked_assets.create(asset_type, [], name=f"{prefix}-w")
    using = [link_asset.name, custom_copy_asset.name]

    names, total = _list(client, asset_type, _filters(asset_type, prefix, [config.id]))
    assert_that(names, contains_inanyorder(*using))
    assert_that(total, equal_to(2))

    names, total = _list(
        client, asset_type, _filters(asset_type, link_asset.name, [config.id])
    )
    assert_that(names, equal_to([link_asset.name]))
    assert_that(total, equal_to(1))

    first = _list(client, asset_type, _filters(asset_type, prefix, [config.id]), 0, 1)
    second = _list(client, asset_type, _filters(asset_type, prefix, [config.id]), 1, 1)
    assert_that(first[0] + second[0], contains_inanyorder(*using))
    assert_that([first[1], second[1]], equal_to([2, 2]))

    names, total = _list(
        client, asset_type, _filters(asset_type, prefix, [unknown_config_id()])
    )
    assert_that(names, has_length(0))
    assert_that(total, equal_to(0))

    # The other user cannot see the assets above; their own asset using C is listed.
    own_asset = mcp_linked_assets.create(
        asset_type,
        [entry_of(ENTRY_LINK, config.id)],
        name=f"{prefix}-v",
        client=platform_user.client,
        project=platform_user.email,
    )
    names, total = _list(
        platform_user.client, asset_type, _filters(asset_type, prefix, [config.id])
    )
    assert_that(names, equal_to([own_asset.name]))
    assert_that(total, equal_to(1))


@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
def test_workflow_mcp_config_ids_filter_reads_nodes_and_follows_updates(
    client, workflow_utils, mcp_linked_assets, catalog_mcp_config
):
    # @case mcp-servers-as-rows-catalog_TC_006
    config = catalog_mcp_config()
    prefix = unique_prefix()
    llm_model = mcp_linked_assets.llm_model
    assistant_node_workflow = mcp_linked_assets.workflow(
        mcp_workflow_yaml(llm_model, [[entry_of(ENTRY_LINK, config.id)]]),
        name=f"{prefix}-x",
    )
    tool_node_workflow = mcp_linked_assets.workflow(
        mcp_workflow_yaml(
            llm_model, tool_servers=[tool_mcp_server(entry_of(ENTRY_LINK, config.id))]
        ),
        name=f"{prefix}-x2",
    )
    # V reaches C only through a stored assistant it references by assistant_id.
    linked_assistant = mcp_linked_assets.assistant([entry_of(ENTRY_LINK, config.id)])
    mcp_linked_assets.workflow(
        "assistants:\n"
        "- id: linked_node\n"
        f"  assistant_id: {linked_assistant.id}\n"
        "states:\n"
        "- id: linked_node\n"
        "  assistant_id: linked_node\n"
        "  next:\n"
        "    state_id: end\n",
        name=f"{prefix}-v",
    )

    names, _ = _list(client, "workflow", _filters("workflow", prefix, [config.id]))
    assert_that(
        names,
        contains_inanyorder(assistant_node_workflow.name, tool_node_workflow.name),
        "tool-node entries count; a linked assistant_id is never followed",
    )

    workflow_utils.update_workflow(
        assistant_node_workflow, yaml_config=mcp_workflow_yaml(llm_model, [[]])
    )

    names, total = _list(client, "workflow", _filters("workflow", prefix, [config.id]))
    assert_that(names, equal_to([tool_node_workflow.name]))
    assert_that(total, equal_to(1))


@pytest.mark.parametrize(
    "mcp_config_ids, expected",
    [
        pytest.param(lambda c: None, "all", id="none_is_no_filter"),
        pytest.param(lambda c: "", "all", id="empty_string_is_no_filter"),
        pytest.param(lambda c: [], "all", id="empty_list_is_no_filter"),
        pytest.param(lambda c: [" ", ""], "none", id="blank_items_match_nothing"),
        pytest.param(lambda c: c, "using", id="bare_string_is_one_id"),
        pytest.param(
            lambda c: [f" {c} ", c, " "], "using", id="items_stripped_and_deduplicated"
        ),
    ],
)
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_mcp_config_ids_value_is_normalised(
    client, mcp_linked_assets, catalog_mcp_config, mcp_config_ids, expected
):
    # @case mcp-servers-as-rows-catalog_TC_007
    config = catalog_mcp_config()
    prefix = unique_prefix()
    using = mcp_linked_assets.assistant(
        [entry_of(ENTRY_LINK, config.id)], name=f"{prefix}-x"
    )
    other = mcp_linked_assets.assistant([], name=f"{prefix}-w")
    expected_names = {
        "all": [using.name, other.name],
        "none": [],
        "using": [using.name],
    }[expected]

    names, _ = _list(
        client, "assistant", _filters("assistant", prefix, mcp_config_ids(config.id))
    )

    assert_that(names, contains_inanyorder(*expected_names))


@pytest.mark.parametrize("asset_type", ["assistant", "skill", "workflow"])
@pytest.mark.parametrize(
    "mcp_config_ids",
    [
        pytest.param(123, id="number"),
        pytest.param([1, 2], id="list_of_numbers"),
        pytest.param({"id": "x"}, id="object"),
        pytest.param(too_many_config_ids(), id="more_than_400_ids"),
    ],
)
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_bad_mcp_config_ids_value_is_rejected_with_400(
    client, asset_type, mcp_config_ids
):
    # @case mcp-servers-as-rows-catalog_TC_007
    with pytest.raises(HTTPError) as exc_info:
        _list(client, asset_type, {"mcp_config_ids": mcp_config_ids})

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    error = response.json()["error"]
    assert_that(error["message"], equal_to(INVALID_MCP_CONFIG_IDS_MESSAGE))
    assert_that(error["details"], equal_to(INVALID_MCP_CONFIG_IDS_DETAILS))
