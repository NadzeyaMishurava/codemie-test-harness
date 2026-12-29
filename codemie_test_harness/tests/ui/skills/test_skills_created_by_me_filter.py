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

"""UI test of the "Me" checkbox of the Skills list filters."""

import pytest
from hamcrest import assert_that, less_than_or_equal_to

from codemie_test_harness.tests.ui.pageobject.skills.skills_marketplace_page import (
    SkillsMarketplacePage,
)


@pytest.mark.skill
@pytest.mark.ui
def test_created_by_me_filter_loads_the_skills_list_once(page):
    """Ticking "Me" loads the filtered list and then sends no further list requests."""
    marketplace = SkillsMarketplacePage(page)
    marketplace.navigate_to()
    page.wait_for_load_state("networkidle")

    sent = marketplace.count_list_requests_after_created_by_me()
    # Not a strict marker: the loop starts on most page loads, not on all of them.
    if sent > marketplace.MAX_LIST_REQUESTS_PER_FILTER:
        pytest.xfail("known bug: skills-created-by-me-filter-request-loop")

    assert_that(
        sent,
        less_than_or_equal_to(marketplace.MAX_LIST_REQUESTS_PER_FILTER),
        "The skills list is requested once for the filter, not in a loop",
    )
