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

"""API tests for the per-type linked counts of a catalogue MCP config, the delete guard
built on them, and the usage sort of the MCP list.

An assistant, skill or workflow uses a config when one of its entries is enabled and
carries the config's id; custom copies count, disabled entries do not, and an asset counts
once however many of its nodes use the config. The counts are filled for admins and
maintainers only (null for everyone else) and include assets the viewer cannot see.
"""

import pytest
from codemie_sdk.models.assistant import (
    AssistantUpdateRequest,
    SubAssistantPublishSettings,
)
from codemie_sdk.models.mcp_config import MCPConfigUpdateRequest
from codemie_sdk.models.skill import SkillVisibility
from hamcrest import assert_that, equal_to, has_item, has_length, is_not
from requests import HTTPError

from codemie_test_harness.tests.test_data.marketplace_approval_gate_test_data import (
    build_marketplace_submission,
)
from codemie_test_harness.tests.test_data.mcp_link_test_data import link_server
from codemie_test_harness.tests.test_data.mcp_linked_usage_test_data import (
    ENTRY_CUSTOM_COPY,
    ENTRY_DISABLED,
    ENTRY_LINK,
    NULL_COUNTS,
    counts_of,
    delete_in_use_message,
    entry_of,
    linked_counts,
    unique_prefix,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.mcp_linked_assets_utils import (
    create_usage_sort_catalog,
    entry_shape,
    mcp_workflow_yaml,
)


def _listed(client, config, **kwargs):
    """``config`` as the MCP list returns it to ``client`` (searched by its unique name)."""
    page = client.mcp_configs.list_page(search=config.name, per_page=100, **kwargs)
    return next(row for row in page.configs if row.id == config.id)


def _sent_keys(config) -> set[str]:
    """Keys the API response actually carried for ``config`` (not model defaults)."""
    return set(config.model_fields_set)


def _names(page) -> list[str]:
    return [row.name for row in page.configs]


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_linked_counts_per_type_are_filled_for_admins_and_maintainers_only(
    platform_user,
    admin_client,
    maintainer_client,
    client,
    mcp_linked_assets,
    catalog_mcp_config,
):
    # @case mcp-servers-as-rows-catalog_TC_001
    config = catalog_mcp_config()
    assistant_entries = [
        entry_of(ENTRY_LINK, config.id),
        entry_of(ENTRY_DISABLED, config.id),
    ]
    assistant = mcp_linked_assets.assistant(assistant_entries)
    # A private skill of another user: counted, though the admin cannot see it.
    skill_entries = [entry_of(ENTRY_CUSTOM_COPY, config.id)]
    skill = mcp_linked_assets.skill(
        skill_entries,
        client=platform_user.client,
        project=platform_user.email,
        visibility=SkillVisibility.PRIVATE,
    )
    # One workflow using the config in two nodes counts once.
    mcp_linked_assets.workflow(
        mcp_workflow_yaml(
            mcp_linked_assets.llm_model,
            [[entry_of(ENTRY_LINK, config.id)], [entry_of(ENTRY_LINK, config.id)]],
        )
    )
    expected = linked_counts(assistants=1, skills=1, workflows=1)

    listed_for_admin = _listed(admin_client, config)
    read_for_admin = admin_client.mcp_configs.get(config.id)
    assert_that(counts_of(listed_for_admin), equal_to(expected))
    assert_that(counts_of(read_for_admin), equal_to(expected))
    # The SDK model still declares usage_count with a default; fields_set holds only the
    # keys the response carried, so this checks the wire.
    assert_that(_sent_keys(listed_for_admin), is_not(has_item("usage_count")))
    assert_that(_sent_keys(read_for_admin), is_not(has_item("usage_count")))
    assert_that(counts_of(_listed(maintainer_client, config)), equal_to(expected))
    assert_that(
        counts_of(maintainer_client.mcp_configs.get(config.id)), equal_to(expected)
    )
    assert_that(counts_of(_listed(platform_user.client, config)), equal_to(NULL_COUNTS))
    assert_that(
        counts_of(platform_user.client.mcp_configs.get(config.id)),
        equal_to(NULL_COUNTS),
    )

    updated = client.mcp_configs.update(
        config.id, MCPConfigUpdateRequest(description="Description changed by the test")
    )
    assert_that(counts_of(updated), equal_to(expected))

    assert_that(
        entry_shape(client.assistants.get(assistant.id).mcp_servers),
        equal_to(entry_shape(assistant_entries)),
        "the assistant keeps the submitted entries in the submitted order",
    )
    assert_that(
        entry_shape(platform_user.client.skills.get(skill.id).mcp_servers),
        equal_to(entry_shape(skill_entries)),
    )


@pytest.mark.parametrize(
    "asset_type, entry_kind, expected_counts",
    [
        pytest.param("assistant", ENTRY_LINK, (1, 0, 0), id="assistant_link"),
        pytest.param(
            "assistant", ENTRY_CUSTOM_COPY, (1, 0, 0), id="assistant_custom_copy"
        ),
        pytest.param("skill", ENTRY_LINK, (0, 1, 0), id="skill_link"),
        pytest.param("skill", ENTRY_CUSTOM_COPY, (0, 1, 0), id="skill_custom_copy"),
        pytest.param("workflow", ENTRY_LINK, (0, 0, 1), id="workflow_link"),
        pytest.param(
            "workflow", ENTRY_CUSTOM_COPY, (0, 0, 1), id="workflow_custom_copy"
        ),
    ],
)
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_deleting_config_used_by_enabled_entry_is_refused_with_counts(
    client,
    mcp_linked_assets,
    catalog_mcp_config,
    asset_type,
    entry_kind,
    expected_counts,
):
    # @case mcp-servers-as-rows-catalog_TC_002
    config = catalog_mcp_config()
    asset = mcp_linked_assets.create(asset_type, [entry_of(entry_kind, config.id)])
    entries_before = mcp_linked_assets.stored_entries(asset_type, asset.id)

    with pytest.raises(HTTPError) as exc_info:
        client.mcp_configs.delete(config.id)

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(409), response.text)
    error = response.json()["error"]
    assert_that(error["message"], equal_to(delete_in_use_message(*expected_counts)))
    assert_that(error["details"], equal_to(linked_counts(*expected_counts)))

    assert_that(client.mcp_configs.get(config.id).id, equal_to(config.id))
    assert_that(
        mcp_linked_assets.stored_entries(asset_type, asset.id),
        equal_to(entries_before),
        "a refused delete must leave the asset's entry untouched",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_deleting_config_with_only_disabled_entries_cleans_them_up(
    client, assistant_utils, mcp_linked_assets, catalog_mcp_config
):
    # @case mcp-servers-as-rows-catalog_TC_003
    config = catalog_mcp_config()
    custom_copy = entry_of(ENTRY_CUSTOM_COPY, config.id, enabled=False)
    assistant = mcp_linked_assets.assistant(
        [entry_of(ENTRY_DISABLED, config.id), custom_copy]
    )
    skill = mcp_linked_assets.skill([entry_of(ENTRY_DISABLED, config.id)])
    workflow = mcp_linked_assets.workflow(
        mcp_workflow_yaml(
            mcp_linked_assets.llm_model, [[entry_of(ENTRY_DISABLED, config.id)]]
        )
    )
    versions_before = len(assistant_utils.list_assistant_versions(assistant.id))
    yaml_before = client.workflows.get(workflow.id).yaml_config

    deleted = client.mcp_configs.delete(config.id)

    assert_that(deleted, equal_to({"status": "deleted", "id": config.id}))
    with pytest.raises(HTTPError) as exc_info:
        client.mcp_configs.get(config.id)
    assert_that(exc_info.value.response.status_code, equal_to(404))
    assert_that(
        entry_shape(client.assistants.get(assistant.id).mcp_servers),
        equal_to([(custom_copy.name, False, True, None)]),
        "the disabled link is removed; the disabled custom copy stays without the id",
    )
    assert_that(client.skills.get(skill.id).mcp_servers, has_length(0))
    assert_that(
        client.workflows.get(workflow.id).yaml_config,
        equal_to(yaml_before),
        "deleting the config must not rewrite the workflow YAML",
    )
    assert_that(
        assistant_utils.list_assistant_versions(assistant.id),
        has_length(versions_before),
        "the cleanup must not create an assistant version",
    )


@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_sort_by_usage_orders_mcp_list_by_summed_counts_for_managers_only(
    client, platform_user, mcp_linked_assets, catalog_mcp_config
):
    # @case mcp-servers-as-rows-catalog_TC_004
    prefix = unique_prefix()
    catalog = create_usage_sort_catalog(catalog_mcp_config, mcp_linked_assets, prefix)
    once, twice, thrice = catalog.once, catalog.twice, catalog.thrice
    by_name, ascending, descending = (
        catalog.by_name,
        catalog.ascending,
        catalog.descending,
    )
    expected_counts = {
        once.name: linked_counts(workflows=1),
        twice.name: linked_counts(skills=2),
        thrice.name: linked_counts(assistants=1, skills=1, workflows=1),
        catalog.unused.name: linked_counts(),
        catalog.also_unused.name: linked_counts(),
    }

    desc_page = client.mcp_configs.list_page(
        search=prefix, per_page=100, sort_by_usage="desc"
    )
    assert_that(_names(desc_page), equal_to(descending))
    assert_that(desc_page.total, equal_to(5))
    assert_that(
        {row.name: counts_of(row) for row in desc_page.configs},
        equal_to(expected_counts),
    )
    asc_page = client.mcp_configs.list_page(
        search=prefix, per_page=100, sort_by_usage="asc"
    )
    assert_that(_names(asc_page), equal_to(ascending))
    # `list` returns the rows alone; it must pass the sort on as `list_page` does.
    for direction, expected_names in (("desc", descending), ("asc", ascending)):
        rows = client.mcp_configs.list(
            search=prefix, per_page=100, sort_by_usage=direction
        )
        assert_that(
            [row.name for row in rows], equal_to(expected_names), f"list {direction}"
        )
    assert_that(
        _names(client.mcp_configs.list_page(search=prefix, per_page=100)),
        equal_to(by_name),
    )

    user_page = platform_user.client.mcp_configs.list_page(
        search=prefix, per_page=100, sort_by_usage="desc"
    )
    assert_that(_names(user_page), equal_to(by_name))
    assert_that(
        [counts_of(row) for row in user_page.configs], equal_to([NULL_COUNTS] * 5)
    )

    pages = [
        client.mcp_configs.list_page(
            search=prefix, page=page, per_page=1, sort_by_usage="desc"
        )
        for page in range(5)
    ]
    assert_that([name for page in pages for name in _names(page)], equal_to(descending))
    assert_that([page.total for page in pages], equal_to([5, 5, 5, 5, 5]))

    with pytest.raises(HTTPError) as exc_info:
        client.mcp_configs.list_page(search=prefix, sort_by_usage="bogus")
    assert_that(exc_info.value.response.status_code, equal_to(422))


def _assistant_write(assistant_utils, assets, entries):
    """Assistant update path: created without MCP, then saved with ``entries``."""
    created = assets.assistant([])
    assistant_utils.update_assistant(
        created.id,
        AssistantUpdateRequest(
            name=created.name,
            description=created.description or "",
            system_prompt=created.system_prompt,
            project=created.project,
            llm_model_type=created.llm_model_type,
            mcp_servers=entries,
        ),
    )
    return created.id


def _skill_write(skill_utils, assets, entries):
    """Skill update path: created without MCP, then saved with ``entries``."""
    created = assets.skill([])
    skill_utils.update_skill(created.id, mcp_servers=entries)
    return created.id


_WRITE_PATHS = {
    "assistant_create": lambda a_utils, s_utils, assets, e: assets.assistant(e).id,
    "assistant_update": lambda a_utils, s_utils, assets, e: _assistant_write(
        a_utils, assets, e
    ),
    "skill_create": lambda a_utils, s_utils, assets, e: assets.skill(e).id,
    "skill_update": lambda a_utils, s_utils, assets, e: _skill_write(
        s_utils, assets, e
    ),
}


@pytest.mark.parametrize(
    "write_path, asset_type, expected_counts",
    [
        pytest.param("assistant_create", "assistant", (1, 0, 0), id="assistant_create"),
        pytest.param("assistant_update", "assistant", (1, 0, 0), id="assistant_update"),
        pytest.param("skill_create", "skill", (0, 1, 0), id="skill_create"),
        pytest.param("skill_update", "skill", (0, 1, 0), id="skill_update"),
    ],
)
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_write_path_stores_submitted_mcp_entries_and_counts_follow_them(
    client,
    assistant_utils,
    skill_utils,
    mcp_linked_assets,
    catalog_mcp_config,
    write_path,
    asset_type,
    expected_counts,
):
    # @case mcp-servers-as-rows-catalog_TC_005
    config = catalog_mcp_config()
    disabled_custom_copy = entry_of(ENTRY_CUSTOM_COPY, config.id, enabled=False)
    entry_without_id = link_server(name=get_random_name(), mcp_config_id="")
    entries = [entry_of(ENTRY_LINK, config.id), disabled_custom_copy, entry_without_id]

    asset_id = _WRITE_PATHS[write_path](
        assistant_utils, skill_utils, mcp_linked_assets, entries
    )

    expected_shape = entry_shape(entries)
    expected_shape[2] = (entry_without_id.name, True, False, None)
    assert_that(
        mcp_linked_assets.stored_entries(asset_type, asset_id),
        equal_to(expected_shape),
        "same entries in the same order; an empty id comes back as null",
    )
    assert_that(
        counts_of(client.mcp_configs.get(config.id)),
        equal_to(linked_counts(*expected_counts)),
    )

    # Deleting the asset is the step under test: its count drops back to zero.
    mcp_linked_assets.cleanup()

    assert_that(counts_of(client.mcp_configs.get(config.id)), equal_to(linked_counts()))


@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.mcp
@pytest.mark.api
def test_sub_assistant_publish_stores_submitted_mcp_entries_and_counts_follow_them(
    client,
    catalog_mcp_config,
    assistant_factory,
    assistant_utils,
    marketplace_management_utils,
    marketplace_core_gates,
):
    # @case mcp-servers-as-rows-catalog_TC_005
    """Marketplace publish of a parent writes the sub-assistant's mcp_servers from the
    publish settings (_sub_assistants.py _apply_sub_assistant_settings); the stored entries
    and the config's count follow them like any other write path."""
    config = catalog_mcp_config()
    disabled_custom_copy = entry_of(ENTRY_CUSTOM_COPY, config.id, enabled=False)
    entry_without_id = link_server(name=get_random_name(), mcp_config_id="")
    entries = [entry_of(ENTRY_LINK, config.id), disabled_custom_copy, entry_without_id]
    sub_submission = build_marketplace_submission(marketplace_core_gates)
    sub = assistant_factory.create(
        description=sub_submission.description,
        system_prompt=sub_submission.system_prompt,
        mcp_servers=[],
    )
    parent_submission = build_marketplace_submission(marketplace_core_gates)
    parent = assistant_factory.create(
        description=parent_submission.description,
        system_prompt=parent_submission.system_prompt,
        assistant_ids=[sub.id],
    )

    marketplace_management_utils.publish(
        parent.id,
        parent_submission.categories,
        sub_assistants_settings=[
            SubAssistantPublishSettings(
                assistant_id=sub.id, is_global=False, mcp_servers=entries
            )
        ],
    )

    expected_shape = entry_shape(entries)
    expected_shape[2] = (entry_without_id.name, True, False, None)
    assert_that(
        entry_shape(assistant_utils.get_assistant_by_id(sub.id).mcp_servers),
        equal_to(expected_shape),
        "the sub-assistant stores the publish settings' entries in order; '' becomes null",
    )
    assert_that(
        counts_of(client.mcp_configs.get(config.id)),
        equal_to(linked_counts(1, 0, 0)),
    )
