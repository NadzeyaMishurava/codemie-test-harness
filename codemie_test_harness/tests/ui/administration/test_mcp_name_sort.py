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

"""UI test for the Name header sort of Settings > Administration > MCPs.

The page opens sorted by name ascending; Name header clicks cycle desc, unsorted (the
backend's code-point name order) and ascending again, each through the backend, so the
order holds across all pages.

Pattern: one page more of catalog entries than a page holds is created through the API
with a unique letters-only prefix (``catalog_mcp_config`` deletes them); the list is
searched by that prefix, so the seeded entries span two pages, and read in the browser.
"""

import pytest

from codemie_test_harness.tests.test_data.mcp_config_name_sort_test_data import (
    UI_SUFFIXES,
    names_by_name_sort,
    names_in_code_point_order,
    seed_names,
    sort_prefix,
)
from codemie_test_harness.tests.ui.pageobject.administration.mcp_management_page import (
    McpManagementPage,
)


@pytest.fixture
def name_sort_seed(catalog_mcp_config):
    """``(prefix, configs)``: 21 public, active catalog entries named ``<prefix><suffix>``."""
    prefix = sort_prefix()
    configs = [
        catalog_mcp_config(name=name) for name in seed_names(prefix, UI_SUFFIXES)
    ]
    return prefix, configs


@pytest.fixture
def mcp_page(page):
    return McpManagementPage(page)


@pytest.mark.prod_regression
@pytest.mark.mcp
@pytest.mark.ui
def test_name_header_cycles_list_sort_asc_desc_unsorted_asc_across_pages(
    name_sort_seed, mcp_page
):
    # @case mcp-servers-sorting-name_TC_001
    # Grounding: MCP_DEFAULT_SORT name asc (mcp.ts:38); cycle asc -> desc -> none -> asc
    # (useTableFilters.ts:69-80); sort_by=name orders by lower(name), no sort params by
    # code-point name (mcp_config_repository.py:86-90); recon: th button "Name".
    prefix, configs = name_sort_seed
    ascending = names_by_name_sort(configs, "asc")
    descending = names_by_name_sort(configs, "desc")
    unsorted = names_in_code_point_order(configs)

    mcp_page.open_keeping_list_request()
    mcp_page.should_have_requested_name_sort("asc")
    mcp_page.search(prefix)
    mcp_page.should_see_result_pages(2)
    mcp_page.should_list_servers_in_order(prefix, ascending)

    mcp_page.sort_by_name()
    mcp_page.should_have_requested_name_sort("desc")
    mcp_page.should_list_servers_in_order(prefix, descending)

    mcp_page.sort_by_name()
    mcp_page.should_have_requested_name_sort(None)
    mcp_page.should_list_servers_in_order(prefix, unsorted)

    mcp_page.sort_by_name()
    mcp_page.should_have_requested_name_sort("asc")
    mcp_page.should_list_servers_in_order(prefix, ascending)
