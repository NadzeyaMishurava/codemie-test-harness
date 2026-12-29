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

"""UI test of the Assistants list search while the page is still loading its filters."""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.category_filtered_list_page import (
    CategoryFilteredListPage,
)
from codemie_test_harness.tests.ui.test_data.category_usage_test_data import (
    NO_MATCH_SEARCH_TERM,
)


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="known bug: assistants-search-text-lost-while-filters-load",
)
@pytest.mark.assistant
@pytest.mark.ui
def test_assistants_search_text_survives_filter_loading(page):
    """Text typed into Search stays there and is applied when the "Created by" options, which
    the page loads in the background, arrive right after the typing."""
    assistants = CategoryFilteredListPage(page)
    assistants.open_assistants_with_created_by_options_held()

    assistants.type_search_while_created_by_options_arrive(NO_MATCH_SEARCH_TERM)

    assistants.should_have_query_param("search", NO_MATCH_SEARCH_TERM)
    assistants.should_show_search_value(NO_MATCH_SEARCH_TERM)
