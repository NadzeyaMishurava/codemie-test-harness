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

"""UI tests for the per-type counts on Settings > MCPs.

Each MCP row and its details panel show Assistants, Skills and Workflows count badges;
a badge opens the matching list filtered by that server. A refused delete names the three
counts, and the Assignments header sorts the list through the backend by their sum.

Pattern: catalogue configs and the assets using them are created through the API (and
deleted by fixtures, assets first); the page is driven and asserted in the browser.
"""

import pytest

from codemie_test_harness.tests.test_data.mcp_linked_usage_test_data import (
    ENTRY_CUSTOM_COPY,
    ENTRY_LINK,
    entry_of,
    unique_prefix,
    unknown_config_id,
)
from codemie_test_harness.tests.ui.pageobject.administration.mcp_filtered_list_page import (
    McpFilteredListPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.mcp_management_page import (
    McpManagementPage,
)
from codemie_test_harness.tests.ui.test_data.mcp_usage_counts_test_data import (
    BADGE_ASSISTANTS,
    BADGE_BY_ASSET_TYPE,
    BADGE_SKILLS,
    BADGE_WORKFLOWS,
    COUNT_VISIBILITY_NOTE,
    REMOVED_USAGE_COUNT_LABEL,
    UNKNOWN_MCP_SERVER_MESSAGE,
    delete_refused_toast,
)
from codemie_test_harness.tests.utils.mcp_linked_assets_utils import (
    create_usage_sort_catalog,
)


def _counts(assistants: int, skills: int, workflows: int) -> dict:
    return {
        BADGE_ASSISTANTS: assistants,
        BADGE_SKILLS: skills,
        BADGE_WORKFLOWS: workflows,
    }


@pytest.fixture
def mcp_page(page):
    pom = McpManagementPage(page)
    pom.navigate_to()
    pom.show_100_items_per_page()
    return pom


@pytest.mark.mcp
@pytest.mark.ui
def test_mcp_list_and_details_show_per_type_count_badges(
    mcp_linked_assets, catalog_mcp_config, mcp_page
):
    # @case mcp-servers-as-rows-catalog_TC_016
    used = catalog_mcp_config()
    unused = catalog_mcp_config()
    mcp_linked_assets.assistant([entry_of(ENTRY_LINK, used.id)])
    mcp_page.reload_catalog()

    mcp_page.go_to_page_with_server(used.name)
    mcp_page.should_see_row_counts(used.name, _counts(1, 0, 0))
    mcp_page.hover_count_badge(used.name, BADGE_ASSISTANTS)
    mcp_page.should_see_count_tooltip(BADGE_ASSISTANTS, COUNT_VISIBILITY_NOTE)

    mcp_page.open_details(used.name)
    mcp_page.should_see_details_counts(_counts(1, 0, 0))
    mcp_page.should_not_see_text_in_details(REMOVED_USAGE_COUNT_LABEL)
    mcp_page.close_details(used.name)

    mcp_page.reload_catalog()
    mcp_page.go_to_page_with_server(unused.name)
    mcp_page.open_details(unused.name)
    mcp_page.should_see_details_counts(_counts(0, 0, 0))


@pytest.mark.parametrize("asset_type", ["assistant", "skill", "workflow"])
@pytest.mark.mcp
@pytest.mark.ui
def test_count_badge_opens_list_filtered_by_the_mcp_server(
    mcp_linked_assets, catalog_mcp_config, mcp_page, page, asset_type
):
    # @case mcp-servers-as-rows-catalog_TC_017
    config = catalog_mcp_config()
    prefix = unique_prefix()
    link_asset = mcp_linked_assets.create(
        asset_type, [entry_of(ENTRY_LINK, config.id)], name=f"{prefix}-x"
    )
    custom_copy_asset = mcp_linked_assets.create(
        asset_type, [entry_of(ENTRY_CUSTOM_COPY, config.id)], name=f"{prefix}-y"
    )
    outside_asset = mcp_linked_assets.create(asset_type, [], name=f"{prefix}-w")
    mcp_page.reload_catalog()
    mcp_page.go_to_page_with_server(config.name)

    mcp_page.click_count_badge(config.name, BADGE_BY_ASSET_TYPE[asset_type])
    filtered_list = McpFilteredListPage(page, asset_type)
    filtered_list.should_be_filtered_by_url(config.id)
    filtered_list.should_show_mcp_filter(config.name)
    filtered_list.should_show_assets([link_asset.name, custom_copy_asset.name])
    filtered_list.should_not_show_assets([outside_asset.name])

    # The search stays inside the MCP filter.
    filtered_list.search(prefix)
    filtered_list.should_show_assets([link_asset.name, custom_copy_asset.name])
    filtered_list.should_not_show_assets([outside_asset.name])
    filtered_list.search(link_asset.name)
    filtered_list.should_show_assets([link_asset.name])
    filtered_list.should_not_show_assets([custom_copy_asset.name, outside_asset.name])

    filtered_list.open_filtered_by(unknown_config_id())
    filtered_list.should_show_unknown_server_message(UNKNOWN_MCP_SERVER_MESSAGE)
    filtered_list.should_not_show_assets([link_asset.name, custom_copy_asset.name])


@pytest.mark.parametrize(
    "asset_type",
    [
        # Strict xfail on the known defect, scoped to this test only: XPASS fails the run
        # once the product is fixed.
        pytest.param(
            "assistant",
            marks=pytest.mark.xfail(
                strict=True,
                reason="Clear all puts the mcp_config_ids filter back in the URL; known product defect",
            ),
        ),
        "skill",
        "workflow",
    ],
)
@pytest.mark.mcp
@pytest.mark.ui
def test_clear_all_drops_the_mcp_filter_from_url_and_saved_filter(
    mcp_linked_assets, catalog_mcp_config, page, asset_type
):
    # @case mcp-servers-as-rows-catalog_TC_017
    config = catalog_mcp_config()
    mcp_linked_assets.create(asset_type, [entry_of(ENTRY_LINK, config.id)])
    filtered_list = McpFilteredListPage(page, asset_type).open_filtered_by(config.id)
    filtered_list.should_show_mcp_filter(config.name)

    filtered_list.clear_all_filters()

    filtered_list.should_not_have_mcp_filter_in_url()
    filtered_list.should_not_show_mcp_filter(config.name)
    filtered_list.reload()
    filtered_list.should_not_have_mcp_filter_in_url()
    filtered_list.should_not_show_mcp_filter(config.name)


@pytest.mark.mcp
@pytest.mark.ui
def test_mcp_filter_is_not_applied_outside_the_all_assistants_tab(
    mcp_linked_assets, catalog_mcp_config, page
):
    # @case mcp-servers-as-rows-catalog_TC_017
    config = catalog_mcp_config()
    mcp_linked_assets.assistant([entry_of(ENTRY_LINK, config.id)])
    filtered_list = McpFilteredListPage(page, "assistant").open_filtered_by(config.id)
    filtered_list.should_show_mcp_filter(config.name)

    filtered_list.switch_to_marketplace_tab()

    filtered_list.should_not_show_mcp_filter(config.name)
    filtered_list.should_not_show_unknown_server_message(UNKNOWN_MCP_SERVER_MESSAGE)


@pytest.mark.mcp
@pytest.mark.ui
def test_deleting_mcp_in_use_shows_per_type_counts_and_keeps_it(
    mcp_linked_assets, catalog_mcp_config, mcp_page
):
    # @case mcp-servers-as-rows-catalog_TC_018
    config = catalog_mcp_config()
    mcp_linked_assets.assistant([entry_of(ENTRY_LINK, config.id)])
    mcp_page.reload_catalog()
    mcp_page.go_to_page_with_server(config.name)

    mcp_page.open_delete_dialog(config.name)
    mcp_page.confirm_delete()
    mcp_page.should_see_error_toast_with_text(delete_refused_toast(1, 0, 0))
    # The confirmation stays open after the refusal; the user closes it.
    mcp_page.should_see_delete_dialog()
    mcp_page.cancel_delete()

    mcp_page.reload_catalog()
    mcp_page.go_to_page_with_server(config.name)
    mcp_page.should_see_server_in_list(config.name)


@pytest.mark.mcp
@pytest.mark.ui
def test_assignments_header_sorts_by_summed_counts_through_backend(
    mcp_linked_assets, catalog_mcp_config, mcp_page
):
    # @case mcp-servers-as-rows-catalog_TC_019
    prefix = unique_prefix()
    catalog = create_usage_sort_catalog(catalog_mcp_config, mcp_linked_assets, prefix)
    mcp_page.reload_catalog()
    mcp_page.should_list_servers_in_order(prefix, catalog.by_name)

    # Every sort click starts the list on its first page again; the order is read across
    # all pages, so it is the backend's order and not a sort of the rows on screen.
    mcp_page.sort_by_assignments()
    mcp_page.should_have_requested_sort("asc")
    mcp_page.should_list_servers_in_order(prefix, catalog.ascending)

    mcp_page.sort_by_assignments()
    mcp_page.should_have_requested_sort("desc")
    mcp_page.should_list_servers_in_order(prefix, catalog.descending)

    mcp_page.sort_by_assignments()
    mcp_page.should_have_requested_sort(None)
    mcp_page.should_list_servers_in_order(prefix, catalog.by_name)

    # The Name header drops an active usage sort and returns to the name order.
    mcp_page.sort_by_assignments()
    mcp_page.should_have_requested_sort("asc")
    mcp_page.sort_by_assignments()
    mcp_page.should_have_requested_sort("desc")
    mcp_page.should_list_servers_in_order(prefix, catalog.descending)
    mcp_page.sort_by_name()
    mcp_page.should_have_requested_sort(None)
    mcp_page.should_list_servers_in_order(prefix, catalog.by_name)
