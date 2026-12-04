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

"""API tests for the assistant save-time MCP link predicate (catalog + duplicate checks).

A link is an mcp_servers entry that is enabled, carries ``mcp_config_id`` and does not
use its own configuration. Only links are run through the catalog-availability and
duplicate checks on save; a disabled or custom-config entry is never checked, even
when its ``mcp_config_id`` points at a catalog entry that no longer exists. Such an entry
still saves, but is stored by the delete rule: a disabled entry of a missing config is not
stored, a custom copy is stored without the id. An assistant save refused for an
unavailable link tells the user where to remove the server.
"""

import pytest
from hamcrest import assert_that, equal_to, has_length
from requests import HTTPError

from codemie_sdk.models.assistant import AssistantUpdateRequest
from codemie_test_harness.tests.test_data.mcp_link_test_data import (
    DUPLICATE_CATALOG_MESSAGE,
    link_server,
)
from codemie_test_harness.tests.test_data.mcp_linked_usage_test_data import (
    assistant_catalog_unavailable_message,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.mcp_linked_assets_utils import (
    entry_shape,
    unavailable_catalog_config,
)


@pytest.fixture
def dead_catalog_config_id(client, catalog_mcp_config):
    """A catalog config id that existed, then was deleted: resolves to no catalog entry."""
    config = catalog_mcp_config()
    client.mcp_configs.delete(config.id)
    return config.id


def _update_mcp_servers(assistant_utils, assistant, mcp_servers):
    """Re-save ``assistant`` with a new mcp_servers list, keeping every other field unchanged."""
    return assistant_utils.update_assistant(
        assistant.id,
        AssistantUpdateRequest(
            name=assistant.name,
            description=assistant.description or "",
            system_prompt=assistant.system_prompt,
            project=assistant.project,
            llm_model_type=assistant.llm_model_type,
            mcp_servers=mcp_servers,
        ),
    )


def _save_with_servers(assistant_factory, assistant_utils, mcp_servers, write_path):
    """Save ``mcp_servers`` on a new assistant (create) or on an existing one (update, as a
    stale editor would); returns the full stored assistant."""
    if write_path == "create":
        created = assistant_factory.create(mcp_servers=mcp_servers)
        return assistant_utils.get_assistant_by_id(created.id)
    created = assistant_factory.create()
    _update_mcp_servers(
        assistant_utils, assistant_utils.get_assistant_by_id(created.id), mcp_servers
    )
    return assistant_utils.get_assistant_by_id(created.id)


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("write_path", ["create", "update"])
@pytest.mark.parametrize(
    "enabled, use_custom_config, expected_stored",
    [
        pytest.param(False, False, lambda name: [], id="disabled_dead_id_saves"),
        pytest.param(
            True,
            True,
            lambda name: [(name, True, True, None)],
            id="custom_config_dead_id_saves",
        ),
    ],
)
def test_disabled_or_custom_config_dead_catalog_id_saves(
    assistant_factory,
    assistant_utils,
    dead_catalog_config_id,
    enabled,
    use_custom_config,
    expected_stored,
    write_path,
):
    # @case mcp-link-predicate-save-validation_TC_001
    # @case mcp-servers-as-rows-catalog_TC_008
    server_name = get_random_name()
    server = link_server(
        name=server_name,
        mcp_config_id=dead_catalog_config_id,
        enabled=enabled,
        use_custom_config=use_custom_config,
    )

    # The save itself must succeed (never a 500): the entry is not a link.
    full = _save_with_servers(assistant_factory, assistant_utils, [server], write_path)

    # A disabled entry of a missing config is not stored; a custom copy is stored
    # without the dead id.
    expected = expected_stored(server_name)
    assert_that(full.mcp_servers, has_length(len(expected)))
    assert_that(
        entry_shape(full.mcp_servers),
        equal_to(expected),
        "stored entries after the delete rule",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_re_enabling_dead_catalog_id_entry_fails(
    assistant_factory, assistant_utils, dead_catalog_config_id
):
    # @case mcp-link-predicate-save-validation_TC_001
    server_name = get_random_name()
    disabled_server = link_server(
        name=server_name, mcp_config_id=dead_catalog_config_id, enabled=False
    )
    created = assistant_factory.create(mcp_servers=[disabled_server])
    # _update_mcp_servers needs system_prompt/project/llm_model_type, which only the
    # full Assistant detail carries (see test_disabled_or_custom_config_dead_catalog_id_saves).
    full_created = assistant_utils.get_assistant_by_id(created.id)
    re_enabled_server = link_server(
        name=server_name, mcp_config_id=dead_catalog_config_id, enabled=True
    )

    with pytest.raises(HTTPError) as exc_info:
        _update_mcp_servers(assistant_utils, full_created, [re_enabled_server])

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    assert_that(
        response.json()["error"]["message"],
        equal_to(assistant_catalog_unavailable_message(server_name)),
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.parametrize("catalog_state", ["missing", "inactive", "not_public"])
def test_assistant_save_refused_for_unavailable_catalog_link_names_where_to_look(
    client, assistant_utils, catalog_mcp_config, catalog_state
):
    # @case mcp-servers-as-rows-catalog_TC_013
    config = unavailable_catalog_config(client, catalog_mcp_config, catalog_state)
    server_name = get_random_name()

    with pytest.raises(HTTPError) as exc_info:
        assistant_utils.create_assistant(
            mcp_servers=[link_server(name=server_name, mcp_config_id=config.id)]
        )

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    assert_that(
        response.json()["error"]["message"],
        equal_to(assistant_catalog_unavailable_message(server_name)),
        "one message, with the location hint, for every reason",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_duplicate_catalog_id_links_refused(assistant_utils, catalog_mcp_config):
    # @case mcp-link-predicate-save-validation_TC_001
    config = catalog_mcp_config()
    first = link_server(mcp_config_id=config.id)
    second = link_server(mcp_config_id=config.id)

    with pytest.raises(HTTPError) as exc_info:
        assistant_utils.create_assistant(mcp_servers=[first, second])

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    assert_that(
        response.json()["error"]["message"], equal_to(DUPLICATE_CATALOG_MESSAGE)
    )
