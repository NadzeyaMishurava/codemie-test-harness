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

"""API tests for the name sort of the MCP catalog list (``GET /v1/mcp-configs``).

``sort_by=name`` orders the whole filtered list by name, case-insensitively, in
``sort_order``, ties by id, and pages are slices of that order. Without sort params the
list is in code-point name order. Any other ``sort_by`` or ``sort_order`` is a 422.

Pattern: catalog entries with a unique letters-only prefix are created through the API
(``catalog_mcp_config`` deletes them); the list is searched by that prefix so only the
seeded entries are read on a shared stand.
"""

import pytest
from hamcrest import assert_that, equal_to
from requests import HTTPError

from codemie_test_harness.tests.test_data.mcp_config_name_sort_test_data import (
    API_PAGE_SIZE,
    API_SUFFIXES,
    INVALID_SORT_PARAMS,
    INVALID_SORT_STATUS,
    names_by_name_sort,
    names_in_code_point_order,
    seed_names,
    sort_prefix,
)


@pytest.fixture
def name_sort_seed(catalog_mcp_config):
    """``(prefix, configs)``: public, active catalog entries named ``<prefix><suffix>``."""
    prefix = sort_prefix()
    configs = [
        catalog_mcp_config(name=name) for name in seed_names(prefix, API_SUFFIXES)
    ]
    return prefix, configs


def _names(page) -> list[str]:
    return [config.name for config in page.configs]


@pytest.mark.parametrize("sort_order", ["asc", "desc"], ids=["asc", "desc"])
@pytest.mark.prod_regression
@pytest.mark.mcp
@pytest.mark.api
def test_list_sorted_by_name_pages_through_case_insensitive_order(
    client, name_sort_seed, sort_order
):
    # @case mcp-servers-sorting-name_TC_002
    # Grounding: lower(name) then id asc (mcp_config_repository.py:33,89-90); page N is
    # the Nth slice of that order (mcp_config_repository.py:92). The id tie-break matches
    # the string order of config.id: id is a str primary key (models/base.py:40) set to
    # str(uuid4()), a lower-case canonical UUID (models/base.py:534).
    prefix, configs = name_sort_seed
    expected = names_by_name_sort(configs, sort_order)
    page_count = -(-len(configs) // API_PAGE_SIZE)

    pages = [
        client.mcp_configs.list_page(
            search=prefix,
            page=page,
            per_page=API_PAGE_SIZE,
            sort_by="name",
            sort_order=sort_order,
        )
        for page in range(page_count)
    ]

    assert_that(
        [_names(page) for page in pages],
        equal_to(
            [
                expected[start : start + API_PAGE_SIZE]
                for start in range(0, len(expected), API_PAGE_SIZE)
            ]
        ),
        f"pages of the list sorted by name {sort_order}",
    )
    assert_that(
        [page.total for page in pages],
        equal_to([len(configs)] * page_count),
        "every page reports the total of the whole filtered list",
    )


@pytest.mark.mcp
@pytest.mark.api
def test_list_without_sort_params_is_in_code_point_name_order(client, name_sort_seed):
    # @case mcp-servers-sorting-name_TC_003
    # Grounding: no sort_by -> name COLLATE "C", then id (mcp_config_repository.py:86).
    prefix, configs = name_sort_seed

    page = client.mcp_configs.list_page(search=prefix, per_page=100)

    assert_that(
        _names(page),
        equal_to(names_in_code_point_order(configs)),
        "list without sort params is in case-sensitive code-point name order",
    )
    assert_that(page.total, equal_to(len(configs)))


@pytest.mark.parametrize(
    "sort_params", list(INVALID_SORT_PARAMS.values()), ids=list(INVALID_SORT_PARAMS)
)
@pytest.mark.mcp
@pytest.mark.api
def test_list_rejects_unknown_sort_key_or_order_with_422(client, sort_params):
    # @case mcp-servers-sorting-name_TC_004
    # Grounding: sort_by is MCPConfigSortBy (name only), sort_order is asc|desc
    # (routers/mcp_config.py:163).
    with pytest.raises(HTTPError) as exc_info:
        client.mcp_configs.list_page(**sort_params)

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(INVALID_SORT_STATUS), response.text)
