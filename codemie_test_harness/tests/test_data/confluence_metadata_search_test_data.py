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

"""Test data for finding Confluence pages by title, label and section header in a KB search.

The search_kb tool output starts with one Coverage line per returned source
(codemie search_kb.py, ``COVERAGE_KEY`` and ``_coverage_line``):
``**Coverage:** <source>: <count> of <total> parts included``. A Confluence page's
``source`` is its web URL (``ConfluenceUtils.page_web_url``).

Title, label and header tokens are random words that no page body contains. The query adds
extra words that only the filler page body carries, so the target page reaches the top 10
results (search_kb.py, ``top_k=10``) only through a match on its title, label or header.
"""

import re
from dataclasses import dataclass, field

from codemie_test_harness.tests.utils.base_utils import get_random_name

TOP_K = 10
LONG_PAGE_MIN_TOTAL_PARTS = 20
FILLER_MIN_PARTS = 3 * TOP_K

# The KB search routes only sources of at most this many parts to the LLM
# (search_and_rerank/kb.py, MAX_CHUNKS_FOR_SINGLE_DOCUMENT).
ROUTING_MAX_PARTS = 20

# A Confluence page is split by its h2 sections, then joined in windows of 3 sections that
# overlap by 1 (confluence_datasource_processor.py, join_markdown_chunks_by_window), so a page
# of N short sections is indexed as about N / 2 parts.
LONG_PAGE_SECTIONS = 70
# About 1.5 * FILLER_MIN_PARTS parts: a margin in case the window join changes.
FILLER_PAGE_SECTIONS = 3 * FILLER_MIN_PARTS

QUERY_EXTRA_WORDS = "quarterly plan document"
COVERAGE_KEY = "**Coverage:** "

KB_SEARCH_SYSTEM_PROMPT = (
    "For every user message, call the search_kb tool exactly once and pass the user's "
    "message verbatim as the query: do not rephrase, shorten, extend or translate it. "
    "Then list the sources the tool returned."
)


def random_token() -> str:
    """A random lowercase word, used as a title, label or header token."""
    return get_random_name()[-12:]


def kb_query(token: str) -> str:
    """A query made of the target token plus extra words."""
    return f"find {token} {QUERY_EXTRA_WORDS}"


def coverage_entry(page_url: str) -> str:
    """Start of the Coverage line search_kb writes for a returned source."""
    return f"{COVERAGE_KEY}{page_url}: "


def coverage_total_pattern(page_url: str) -> re.Pattern:
    """Matches the Coverage line of a source with a verified total; group 2 is the total."""
    return re.compile(
        rf"{re.escape(COVERAGE_KEY + page_url)}: (\d+) of (\d+) parts included"
    )


def coverage_lines(output: str) -> list[str]:
    """The Coverage lines of a search_kb output, one per returned source."""
    return [line for line in output.splitlines() if COVERAGE_KEY in line]


def page_ids_cql(space_key: str, page_ids: list[str]) -> str:
    """CQL selecting exactly these pages."""
    return f'space = "{space_key}" AND id in ({", ".join(page_ids)})'


@dataclass
class SearchPageSpec:
    title: str
    body: str
    title_token: str
    label_tokens: list[str] = field(default_factory=list)
    header_token: str = ""


def short_page_spec() -> SearchPageSpec:
    """A short page with a title token, two labels and one h2 header with its own token."""
    title_token = random_token()
    header_token = random_token()
    body = (
        "<p>Reference notes for the team.</p>"
        f"<h2>{header_token} overview</h2>"
        "<p>These notes describe the team routine.</p>"
    )
    return SearchPageSpec(
        title=f"{get_random_name()} {title_token}",
        body=body,
        title_token=title_token,
        label_tokens=[random_token(), random_token()],
        header_token=header_token,
    )


def sections_for_parts(parts: int) -> int:
    """The number of h2 sections a page needs to be indexed as exactly ``parts`` parts.

    With no text before the first header, N sections give N header chunks. Windows of 3
    with overlap 1 step by 2 (join_markdown_chunks_by_window, window_size=3,
    window_overlap=1): for an even N there are (N - 2) / 2 full windows plus one leftover
    window over the last 3 sections, N / 2 parts in all. Each window is far below the
    2000-token chunk_size of the text splitter that runs after it, so it stays one part.
    """
    return 2 * parts


def long_page_spec(sections: int = LONG_PAGE_SECTIONS) -> SearchPageSpec:
    """A page of ``sections`` short h2 sections (about sections / 2 parts), with a title and a label."""
    title_token = random_token()
    body = "".join(
        f"<h2>Topic {number}</h2><p>Reference notes number {number} for the archive.</p>"
        for number in range(1, sections + 1)
    )
    return SearchPageSpec(
        title=f"{get_random_name()} {title_token}",
        body=body,
        title_token=title_token,
        label_tokens=[random_token()],
    )


def filler_page_spec() -> SearchPageSpec:
    """A page of at least FILLER_MIN_PARTS parts that fills the top_k results by body match.

    Only the body paragraphs carry the query's extra words. The h2 headers are neutral: the
    Confluence search also matches the query against each chunk's header metadata, so a header
    holding the extra words would outrank a target that matches on one token only.
    """
    sections = "".join(
        f"<h2>Period {number}</h2>"
        f"<p>This quarterly plan document lists the goals for period {number}. "
        "Find the quarterly plan document details here.</p>"
        for number in range(1, FILLER_PAGE_SECTIONS + 1)
    )
    return SearchPageSpec(
        title=f"{get_random_name()} filler",
        body=sections,
        title_token="",
    )
