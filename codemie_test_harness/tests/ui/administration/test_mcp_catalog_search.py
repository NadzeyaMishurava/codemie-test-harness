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

"""UI tests for the search box of Settings > Administration > MCPs.

The search narrows the catalog list through the backend (case-insensitive substring of
the name), keeps its text across a delete, shows an empty state when nothing matches and
an error banner whose Retry repeats the same search.

Pattern: catalog entries are created through the API with names carrying a token unique
to the test (and deleted by the ``catalog_mcp_config`` teardown, which ignores the 404 of
an entry the UI already deleted); the page is driven and asserted in the browser.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.mcp_management_page import (
    McpManagementPage,
)
from codemie_test_harness.tests.ui.test_data.mcp_catalog_search_test_data import (
    CATALOG_PAGE_SIZE,
    SEARCH_TEXT_BUILDERS,
    no_match_search,
    paged_entry_names,
    paged_entry_prefix,
    search_pair,
    search_token,
)


@pytest.fixture
def mcp_page(page):
    pom = McpManagementPage(page)
    pom.navigate_to()
    return pom


@pytest.fixture
def paged_search_entries(catalog_mcp_config):
    """21 public, active catalog entries whose names share a token no other entry has."""
    token = search_token()
    names = [catalog_mcp_config(name=name).name for name in paged_entry_names(token)]
    return token, names


@pytest.fixture
def unfiltered_catalog_total(client):
    """Reads the total of the list the page shows without a search, at call time."""

    def _total() -> int:
        return client.mcp_configs.list_page(
            per_page=1, is_public=True, active_only=True
        ).total

    return _total


@pytest.mark.parametrize(
    "search_kind", list(SEARCH_TEXT_BUILDERS), ids=list(SEARCH_TEXT_BUILDERS)
)
@pytest.mark.prod_regression
@pytest.mark.mcp
@pytest.mark.ui
def test_search_by_full_or_partial_name_in_any_case_lists_only_the_matching_mcp(
    catalog_mcp_config, mcp_page, search_kind
):
    # @case add-search-mcp-catalog-list_TC_001
    pair = search_pair()
    alpha = catalog_mcp_config(name=pair.alpha)
    beta = catalog_mcp_config(name=pair.beta)
    mcp_page.should_see_search_box()

    mcp_page.search(SEARCH_TEXT_BUILDERS[search_kind](pair))

    mcp_page.should_see_server_in_list(alpha.name)
    mcp_page.should_not_see_server_in_list(beta.name)
    mcp_page.should_see_row_count(1)
    mcp_page.should_see_single_result_page()


@pytest.mark.prod_regression
@pytest.mark.mcp
@pytest.mark.ui
def test_deleting_the_only_row_of_the_last_search_page_keeps_search_and_steps_back(
    paged_search_entries, mcp_page
):
    # @case add-search-mcp-catalog-list_TC_002
    token, names = paged_search_entries
    prefix = paged_entry_prefix(token)

    mcp_page.search(token)
    mcp_page.should_see_only_rows_named_with(prefix, CATALOG_PAGE_SIZE)
    mcp_page.should_see_result_pages(2)

    mcp_page.go_to_next_page()
    mcp_page.should_see_only_rows_named_with(prefix, 1)
    mcp_page.should_see_server_in_list(names[-1])

    mcp_page.open_delete_dialog(names[-1])
    mcp_page.confirm_delete()

    mcp_page.should_have_search_text(token)
    mcp_page.should_not_see_server_in_list(names[-1])
    mcp_page.should_see_only_rows_named_with(prefix, CATALOG_PAGE_SIZE)
    mcp_page.should_see_server_in_list(names[0])
    mcp_page.should_see_single_result_page()


@pytest.mark.prod_regression
@pytest.mark.mcp
@pytest.mark.ui
def test_no_match_search_shows_empty_state_and_clear_search_restores_the_list(
    catalog_mcp_config, unfiltered_catalog_total, mcp_page
):
    # @case add-search-mcp-catalog-list_TC_003
    pair = search_pair()
    seeded = catalog_mcp_config(name=pair.alpha)

    mcp_page.search(no_match_search(pair.token))
    mcp_page.should_see_row_count(0)
    mcp_page.should_see_no_match_message()

    mcp_page.clear_search()
    mcp_page.should_have_search_text("")
    mcp_page.should_not_see_no_match_message()
    mcp_page.should_see_row_count(min(CATALOG_PAGE_SIZE, unfiltered_catalog_total()))

    mcp_page.search(seeded.name)
    mcp_page.should_see_server_in_list(seeded.name)


@pytest.mark.mcp
@pytest.mark.ui
def test_failed_list_load_during_search_shows_error_and_retry_repeats_the_search(
    catalog_mcp_config, mcp_page
):
    # @case add-search-mcp-catalog-list_TC_004
    seeded = catalog_mcp_config(name=search_pair().alpha)

    mcp_page.fail_list_requests()
    mcp_page.search_while_list_fails(seeded.name)
    mcp_page.should_see_list_error()

    mcp_page.restore_list_requests()
    mcp_page.retry_list_load()
    mcp_page.should_have_requested_search(seeded.name)
    mcp_page.should_not_see_list_error()
    mcp_page.should_see_server_in_list(seeded.name)
