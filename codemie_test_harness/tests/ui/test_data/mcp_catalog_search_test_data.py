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

"""UI test data for the search box of the MCPs catalog management page.

Every name carries a random token that only the entries of one test contain, so a
search for that token matches nothing else on a shared stand.
"""

import random
import string
from dataclasses import dataclass

# Rows per page of the catalog list before the admin changes the page size
# (MCP_PAGINATION_OPTIONS default in the UI).
CATALOG_PAGE_SIZE = 20
# One entry more than a page, so a search for them spans two pages.
PAGED_SEARCH_ENTRY_COUNT = CATALOG_PAGE_SIZE + 1

NO_MATCH_MESSAGE = "No MCP servers match this search."
LIST_ERROR_TITLE = "Failed to load MCP servers."


def search_token() -> str:
    """Random lower-case token; letters only, so an upper-case search differs from it."""
    return "".join(random.choice(string.ascii_lowercase) for _ in range(8))


@dataclass(frozen=True)
class SearchPair:
    """Two catalog entry names that share a token and differ in the last word."""

    token: str
    alpha: str
    beta: str


def search_pair() -> SearchPair:
    token = search_token()
    return SearchPair(
        token=token,
        alpha=f"autotest-mcp-search-{token}-Alpha",
        beta=f"autotest-mcp-search-{token}-Beta",
    )


# Search text typed for each variant of the name search: the full name of the Alpha
# entry, and a partial name in lower and in upper case (the match ignores case).
SEARCH_TEXT_BUILDERS = {
    "full_name": lambda pair: pair.alpha,
    "lowercase_partial": lambda pair: f"{pair.token}-alph",
    "uppercase_partial": lambda pair: f"{pair.token}-alph".upper(),
}


def paged_entry_prefix(token: str) -> str:
    """Common start of the paged entries; 'zz-' keeps them together in the name order."""
    return f"zz-autotest-mcp-search-{token}-"


def paged_entry_names(token: str) -> list[str]:
    """Names -01 .. -21 in name order; the last one sits alone on the second page."""
    prefix = paged_entry_prefix(token)
    return [f"{prefix}{index:02d}" for index in range(1, PAGED_SEARCH_ENTRY_COUNT + 1)]


def no_match_search(token: str) -> str:
    """Search text no catalog entry contains."""
    return f"no-match-{token}"
