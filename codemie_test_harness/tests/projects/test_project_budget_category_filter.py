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

"""API tests for the budget category filter of the project list (GET /v1/projects).

The filter only selects which projects are listed: every listed project keeps all of its own
budget rows, with the same values as in the unfiltered list. The projects and their budget groups
are created through the API with zero spend (no LLM traffic) and removed by the fixture.
"""

import pytest
from hamcrest import assert_that, contains_inanyorder, equal_to

from codemie_test_harness.tests.test_data.project_budget_category_filter_test_data import (
    CATEGORY_FILTERS,
    EXPECTED_LISTED_BY_FILTER,
    EXPECTED_ROWS,
    LISTED_PROJECT_PAIRS,
    PROJECT_BUDGETS,
)
from codemie_test_harness.tests.utils.project_budget_category_filter_utils import (
    ProjectBudgetCategoryFilterUtils,
)
from codemie_test_harness.tests.utils.project_budget_groups import ProjectBudgetGroups

# One worker builds the projects and budget groups once; without it every xdist worker that
# receives one of these tests would create its own copy.
pytestmark = pytest.mark.xdist_group(name="project_budget_category_filter")


@pytest.fixture(scope="module")
def filter_utils(
    client, project_utils, admin_project_budget_utils, lite_llm_budget_utils
):
    """Projects with every budget layout of the filter, created once for the module's tests."""
    groups = ProjectBudgetGroups(admin_project_budget_utils, lite_llm_budget_utils)
    utils = ProjectBudgetCategoryFilterUtils(
        client, project_utils, groups, lite_llm_budget_utils
    )
    try:
        utils.names = {
            label: utils.create_project(label, categories)
            for label, categories in PROJECT_BUDGETS.items()
        }
        yield utils
    finally:
        groups.cleanup()
        utils.cleanup()


def _assert_lists_exactly(filter_utils, listing, labels, reason):
    """The listing holds each project of ``labels`` once and no other project of the test."""
    assert_that(
        [project.name for project in listing.data],
        contains_inanyorder(*[filter_utils.names[label] for label in labels]),
        reason,
    )
    assert_that(
        listing.pagination.total, equal_to(len(labels)), f"pagination total: {reason}"
    )


# @case projects-budget-category-filter_TC_001
@pytest.mark.project
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.api
@pytest.mark.parametrize("budget_category", CATEGORY_FILTERS)
def test_category_filter_lists_only_matching_projects(filter_utils, budget_category):
    # Every project is in the unfiltered list, so one missing below was removed by the filter.
    _assert_lists_exactly(
        filter_utils,
        filter_utils.list_projects(),
        PROJECT_BUDGETS,
        "projects listed without a filter",
    )

    _assert_lists_exactly(
        filter_utils,
        filter_utils.list_projects(budget_category),
        EXPECTED_LISTED_BY_FILTER[budget_category],
        f"projects listed under budget_category={budget_category}",
    )


# @case projects-budget-category-filter_TC_001
# @case projects-budget-category-filter_TC_002
@pytest.mark.project
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.api
@pytest.mark.parametrize("budget_category, label", LISTED_PROJECT_PAIRS)
def test_category_filter_keeps_each_projects_rows_and_hard_limits(
    filter_utils, budget_category, label
):
    name = filter_utils.names[label]

    assert_that(
        filter_utils.listed_budget_rows(name),
        equal_to(EXPECTED_ROWS[label]),
        f"budget rows of {label} without a filter",
    )
    assert_that(
        filter_utils.listed_budget_rows(name, budget_category),
        equal_to(EXPECTED_ROWS[label]),
        f"budget rows of {label} under budget_category={budget_category}",
    )
