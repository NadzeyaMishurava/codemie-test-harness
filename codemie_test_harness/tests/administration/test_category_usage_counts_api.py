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

"""Category API: how many assistants, workflows and hosted apps use a category, and the delete
guard that reads the same counts.

Every category response (list, single, create and update) carries a project and a marketplace
count per kind and their total. A category any item uses cannot be deleted.

Pattern: the categories and the items that use them are created through the API and removed by
the ``category_usage`` fixture, items first.
"""

import pytest
from hamcrest import assert_that, empty, equal_to, has_item, is_not, not_none
from requests import HTTPError

from codemie_test_harness.tests.test_data.category_usage_test_data import (
    CATEGORY_IN_USE_MESSAGE,
    CONFLICT_STATUS,
    DUPLICATE_CATEGORY_CASES,
    EVERY_KIND_ONCE,
    HOSTED_APPLICATIONS_IN_USE_TEXT,
    NO_USAGE,
    TOTAL_FIELD,
    USAGE_COUNT_FIELDS,
    usage_counts,
    workflows_in_use_details,
)
from codemie_test_harness.tests.utils.base_utils import (
    assert_error_details,
    get_random_name,
)
from codemie_test_harness.tests.utils.category_usage_utils import counts_of

HOSTED_CAPABILITY = "features:hostedApplications"


def stored_category_ids(category_usage, seed: str, item) -> list[str]:
    """The category ids the item stores, re-read from the server, in stored order."""
    if seed == "project_assistant":
        stored = category_usage.assistant_utils.get_assistant_by_id(item.id).categories
    else:
        raise ValueError(f"no re-read for seed {seed!r}")
    return [entry if isinstance(entry, str) else entry.id for entry in stored or []]


@pytest.mark.requires_capability(HOSTED_CAPABILITY)
@pytest.mark.api
def test_category_used_by_every_kind_reports_per_kind_and_total_counts(
    category_usage, categories_utils
):
    # @case one-category-usage-count-across_TC_001
    created = category_usage.category()
    # The SDK defaults every count to 0, so first prove the server sent all seven.
    assert_that(
        sorted({*USAGE_COUNT_FIELDS, TOTAL_FIELD} - created.model_fields_set),
        empty(),
        "the create response carries the six usage counts and the total",
    )
    assert_that(counts_of(created), equal_to(NO_USAGE), "a new category counts nothing")

    category_usage.seed(created.id, {field: 1 for field in USAGE_COUNT_FIELDS})
    listed = categories_utils.find_in_list(created.id)
    single = categories_utils.get_category(created.id)
    updated = categories_utils.update_category(
        created.id, description=get_random_name()
    )

    assert_that(listed, not_none(), "the category is in the category list")
    assert_that(
        counts_of(listed),
        equal_to(EVERY_KIND_ONCE),
        "the list counts one project and one marketplace item of each kind, total 6",
    )
    assert_that(
        counts_of(single),
        equal_to(EVERY_KIND_ONCE),
        "the single category gives the same counts as the list",
    )
    assert_that(
        counts_of(updated),
        equal_to(EVERY_KIND_ONCE),
        "the update response gives the current counts",
    )


@pytest.mark.requires_capability(HOSTED_CAPABILITY)
@pytest.mark.api
def test_category_used_only_by_a_hosted_app_cannot_be_deleted_until_the_app_is_deleted(
    category_usage, categories_utils
):
    # @case one-category-usage-count-across_TC_002
    category = category_usage.category()
    app = category_usage.project_hosted_app([category.id])
    in_use = usage_counts(project_hosted_app_count=1)

    assert_that(
        counts_of(categories_utils.find_in_list(category.id)),
        equal_to(in_use),
        "the list counts the hosted app as a project hosted app, total 1",
    )
    assert_that(
        counts_of(categories_utils.get_category(category.id)),
        equal_to(in_use),
        "the single category gives the same counts",
    )
    with pytest.raises(HTTPError) as refused:
        categories_utils.delete_category(category.id)
    assert_error_details(
        refused.value.response, CONFLICT_STATUS, CATEGORY_IN_USE_MESSAGE, "message"
    )
    assert_error_details(
        refused.value.response, CONFLICT_STATUS, HOSTED_APPLICATIONS_IN_USE_TEXT
    )

    category_usage.hosted_owner.apps.delete_app(app.id)

    assert_that(
        counts_of(categories_utils.find_in_list(category.id)),
        equal_to(NO_USAGE),
        "a deleted hosted app is no longer counted in the list",
    )
    assert_that(
        counts_of(categories_utils.get_category(category.id)),
        equal_to(NO_USAGE),
        "nor in the single category",
    )
    categories_utils.delete_category(category.id)
    assert_that(
        [item.id for item in categories_utils.get_categories()],
        is_not(has_item(category.id)),
        "the unused category is deleted",
    )


@pytest.mark.api
def test_category_used_only_by_a_workflow_counts_it_and_refuses_the_delete(
    category_usage, categories_utils
):
    # @case one-category-usage-count-across_TC_003
    category = category_usage.category()
    workflow = category_usage.project_workflow([category.id])
    in_use = usage_counts(project_workflow_count=1)

    assert_that(
        counts_of(categories_utils.find_in_list(category.id)),
        equal_to(in_use),
        "the list counts the workflow as a project workflow, total 1",
    )
    assert_that(
        counts_of(categories_utils.get_category(category.id)),
        equal_to(in_use),
        "the single category gives the same counts",
    )
    with pytest.raises(HTTPError) as refused:
        categories_utils.delete_category(category.id)
    assert_error_details(
        refused.value.response, CONFLICT_STATUS, CATEGORY_IN_USE_MESSAGE, "message"
    )
    assert_error_details(
        refused.value.response,
        CONFLICT_STATUS,
        workflows_in_use_details([workflow.name]),
    )


@pytest.mark.parametrize(
    "case", DUPLICATE_CATEGORY_CASES, ids=[case.id for case in DUPLICATE_CATEGORY_CASES]
)
@pytest.mark.api
def test_item_listing_the_same_category_twice_counts_once(
    category_usage, categories_utils, case
):
    # @case one-category-usage-count-across_TC_004
    category = category_usage.category()

    item = getattr(category_usage, case.seed)([category.id, category.id])

    assert_that(
        stored_category_ids(category_usage, case.seed, item),
        equal_to([category.id, category.id]),
        "the item stores the category twice",
    )
    assert_that(
        counts_of(categories_utils.get_category(category.id)),
        equal_to(usage_counts(**{case.field: 1})),
        "the item is counted once, total 1",
    )


@pytest.mark.xfail(
    strict=True,
    reason="known bug: assistant duplicate category ids are stored; dedup result discarded",
)
@pytest.mark.api
def test_assistant_saved_with_the_same_category_twice_stores_it_once(category_usage):
    # @case one-category-usage-count-across_TC_017
    category = category_usage.category()

    assistant = category_usage.project_assistant([category.id, category.id])

    assert_that(
        stored_category_ids(category_usage, "project_assistant", assistant),
        equal_to([category.id]),
        "the assistant stores the category once",
    )
