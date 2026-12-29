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

"""Test data for the name sort of the MCP catalog list (``GET /v1/mcp-configs``).

With ``sort_by=name`` the backend orders by ``lower(name)`` in ``sort_order``, ties by id
ascending; without ``sort_by`` it orders by the name in code-point order (``COLLATE "C"``),
then id. The database collation ignores spaces and punctuation when it compares names, so
every seeded name is letters only: a unique lower-case prefix (for the search that isolates
the seeded entries on a shared stand) and a mixed-case suffix. For such names Python's
``str.lower`` order is the collation's order and plain ``str`` order is code-point order.
"""

import random
import string

# Rows per page of the catalog list before the user changes the page size.
UI_PAGE_SIZE = 20

# Suffixes alternate upper and lower case, so the case-insensitive order (A, b, C, d, ...)
# differs from the code-point order (A, C, E, ..., b, d, ...). No two differ only by case.
UI_SUFFIXES = [
    letter.upper() if index % 2 == 0 else letter
    for index, letter in enumerate(string.ascii_lowercase[: UI_PAGE_SIZE + 1])
]

# Five distinct names in mixed case, and one pair that differs only by case: the pair ties
# under lower(name) and so falls back to id order, in both directions.
API_SUFFIXES = ["Alpha", "bravo", "Charlie", "delta", "Echo", "Golf", "golf"]
API_PAGE_SIZE = 3

INVALID_SORT_PARAMS = {
    "unknown_sort_order": {"sort_by": "name", "sort_order": "sideways"},
    "unknown_sort_by": {"sort_by": "description", "sort_order": "asc"},
}
INVALID_SORT_STATUS = 422


def sort_prefix() -> str:
    """A letters-only name prefix no other catalog entry carries."""
    token = "".join(random.choice(string.ascii_lowercase) for _ in range(12))
    return f"autotestmcpsort{token}"


def seed_names(prefix: str, suffixes: list[str]) -> list[str]:
    return [f"{prefix}{suffix}" for suffix in suffixes]


def names_by_name_sort(configs, sort_order: str) -> list[str]:
    """Names in ``sort_by=name`` order: lower(name) in ``sort_order``, ties by id ascending.

    The second sort is stable, also with ``reverse=True``, so a case-only tie keeps the
    id order of the first sort.
    """
    by_id = sorted(configs, key=lambda config: config.id)
    ordered = sorted(
        by_id, key=lambda config: config.name.lower(), reverse=sort_order == "desc"
    )
    return [config.name for config in ordered]


def names_in_code_point_order(configs) -> list[str]:
    """Names in the order the list has without sort params: code-point name, then id."""
    return [
        config.name
        for config in sorted(configs, key=lambda config: (config.name, config.id))
    ]
