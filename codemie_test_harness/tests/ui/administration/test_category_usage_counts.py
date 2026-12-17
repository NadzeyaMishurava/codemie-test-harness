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

"""UI tests for the Usage column of Settings > Categories management.

Each category row shows six counters (project and marketplace assistants, workflows and hosted
apps); a counter opens the list it counts, filtered by the category. A used category cannot be
deleted; an unused one shows '-' and can be. When the counts are unknown, Delete is unavailable.

Pattern: categories and the items that use them are created through the API (and removed by
the ``category_usage`` fixture, items first); the page is driven and asserted in the browser.
The usage-unavailable tests serve the page a failed or rewritten list through ``page.route``
and change nothing on the platform.
"""

import pytest
from hamcrest import assert_that, is_not, empty

from codemie_test_harness.tests.ui.pageobject.administration.categories_management_page import (
    CategoriesManagementPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.category_filtered_list_page import (
    CategoryFilteredListPage,
)
from codemie_test_harness.tests.ui.test_data.category_usage_test_data import (
    ALL_WORKFLOWS_FILTER_KEY,
    ALL_WORKFLOWS_PATH,
    ASSISTANTS_FILTER_KEY,
    ASSISTANTS_MARKETPLACE_PATH,
    ASSISTANTS_PROJECT_PATH,
    COUNTER_TOOLTIPS,
    DELETE_IN_USE_TOOLTIP,
    DELETE_USAGE_UNAVAILABLE_TOOLTIP,
    EDIT_IN_USE_WARNING,
    HOSTED_APP_ONLY_USAGE,
    HOSTED_MARKETPLACE_PATH,
    HOSTED_PROJECT_ONLY_CHIP,
    HOSTED_PROJECT_PATH,
    LIST_FAILED_ALERT,
    MARKETPLACE_WORKFLOWS_FILTER_KEY,
    MARKETPLACE_WORKFLOWS_PATH,
    MISSING_COUNT_KEY,
    NO_ASSISTANTS_FOUND_TEXT,
    NO_MATCH_SEARCH_TERM,
    SEEDED_COUNTERS,
    SEEDED_USAGE,
    WORKFLOW_ONLY_USAGE,
    delete_dialog_message,
)

HOSTED_CAPABILITY = "features:hostedApplications"


@pytest.fixture
def used_category(category_usage):
    """A category every kind uses, in the numbers of ``SEEDED_USAGE``; removed after the test."""
    category = category_usage.category()
    category_usage.seed(category.id, SEEDED_USAGE)
    return category


@pytest.fixture
def ui_user_id(client):
    """User id of the account the browser signs in as; the saved list filters are keyed by it."""
    return client.users.about_me().user_id


@pytest.fixture
def listed_category(categories_utils):
    """The first category of the list; the test only reads it."""
    categories = categories_utils.list_categories(page=0, per_page=1).items
    assert_that(categories, is_not(empty()), "the platform has a category")
    return categories[0]


@pytest.mark.requires_capability(HOSTED_CAPABILITY)
@pytest.mark.ui
def test_usage_column_shows_six_labelled_counters_with_the_seeded_counts(
    used_category, page
):
    # @case one-category-usage-count-across_TC_006
    categories_page = CategoriesManagementPage(page).navigate_to()
    categories_page.should_show_usage_column()

    categories_page.go_to_page_with_category(used_category.id)

    categories_page.should_show_usage_counters(
        used_category.name, list(SEEDED_COUNTERS.values())
    )


@pytest.mark.parametrize(
    "usage",
    [
        pytest.param(WORKFLOW_ONLY_USAGE, id=WORKFLOW_ONLY_USAGE.id),
        pytest.param(
            HOSTED_APP_ONLY_USAGE,
            id=HOSTED_APP_ONLY_USAGE.id,
            marks=pytest.mark.requires_capability(HOSTED_CAPABILITY),
        ),
    ],
)
@pytest.mark.ui
def test_category_used_by_one_kind_shows_as_used_and_cannot_be_deleted(
    category_usage, page, usage
):
    # @case one-category-usage-count-across_TC_007
    category = category_usage.category()
    category_usage.seed(category.id, {usage.count_field: 1})
    categories_page = CategoriesManagementPage(page).navigate_to()
    categories_page.go_to_page_with_category(category.id)

    categories_page.should_show_usage_counter(category.name, usage.tooltip, 1)
    categories_page.open_row_actions_menu(category.name)
    categories_page.should_have_delete_disabled_with_tooltip(DELETE_IN_USE_TOOLTIP)
    categories_page.close_row_actions_menu()

    categories_page.open_edit_dialog(category.name)
    categories_page.should_show_dialog_text(EDIT_IN_USE_WARNING)
    categories_page.cancel_dialog()


@pytest.mark.requires_capability(HOSTED_CAPABILITY)
@pytest.mark.ui
def test_usage_counters_open_the_matching_list_filtered_by_the_category(
    used_category, ui_user_id, page
):
    # @case one-category-usage-count-across_TC_008
    name = used_category.name
    project_workflows = SEEDED_COUNTERS["project_workflow_count"]
    marketplace_workflows = SEEDED_COUNTERS["marketplace_workflow_count"]
    project_hosted_apps = SEEDED_COUNTERS["project_hosted_app_count"]
    marketplace_hosted_apps = SEEDED_COUNTERS["marketplace_hosted_app_count"]
    project_assistants = SEEDED_COUNTERS["project_assistant_count"]
    marketplace_assistants = SEEDED_COUNTERS["marketplace_assistant_count"]
    categories_page = CategoriesManagementPage(page)
    filtered_list = CategoryFilteredListPage(page)

    categories_page.navigate_to().go_to_page_with_category(used_category.id)
    categories_page.click_usage_counter(
        name, project_workflows.tooltip, project_workflows.count
    )
    filtered_list.should_be_on_path(ALL_WORKFLOWS_PATH)
    filtered_list.should_be_filtered_by_category(name)

    # The marketplace workflows list keeps the category filter in localStorage, not the URL.
    categories_page.navigate_to().go_to_page_with_category(used_category.id)
    categories_page.click_usage_counter(
        name, marketplace_workflows.tooltip, marketplace_workflows.count
    )
    filtered_list.should_be_on_path(MARKETPLACE_WORKFLOWS_PATH)
    filtered_list.should_have_saved_category(
        ui_user_id, MARKETPLACE_WORKFLOWS_FILTER_KEY, used_category.id
    )
    filtered_list.should_be_filtered_by_category(name)

    categories_page.navigate_to().go_to_page_with_category(used_category.id)
    categories_page.click_usage_counter(
        name, project_hosted_apps.tooltip, project_hosted_apps.count
    )
    filtered_list.should_be_on_path(HOSTED_PROJECT_PATH)
    filtered_list.should_have_query_param("is_global", "false")
    filtered_list.should_have_query_param("category", used_category.id)
    filtered_list.should_show_filter_chip(HOSTED_PROJECT_ONLY_CHIP)
    filtered_list.open_hosted_project_tab()
    filtered_list.should_not_show_filter_chip(HOSTED_PROJECT_ONLY_CHIP)

    categories_page.navigate_to().go_to_page_with_category(used_category.id)
    categories_page.click_usage_counter(
        name, marketplace_hosted_apps.tooltip, marketplace_hosted_apps.count
    )
    filtered_list.should_be_on_path(HOSTED_MARKETPLACE_PATH)
    filtered_list.should_have_query_param("category", used_category.id)
    filtered_list.should_be_filtered_by_category(name)

    categories_page.navigate_to().go_to_page_with_category(used_category.id)
    categories_page.click_usage_counter(
        name, project_assistants.tooltip, project_assistants.count
    )
    filtered_list.should_be_on_path(ASSISTANTS_PROJECT_PATH)
    filtered_list.should_be_filtered_by_category(name)

    categories_page.navigate_to().go_to_page_with_category(used_category.id)
    categories_page.click_usage_counter(
        name, marketplace_assistants.tooltip, marketplace_assistants.count
    )
    filtered_list.should_be_on_path(ASSISTANTS_MARKETPLACE_PATH)
    filtered_list.should_be_filtered_by_category(name)


@pytest.mark.ui
def test_counter_link_replaces_a_filter_applied_on_the_list_with_the_category_alone(
    category_usage, page
):
    # @case one-category-usage-count-across_TC_016
    category = category_usage.category()
    assistant = category_usage.project_assistant([category.id])
    filtered_list = CategoryFilteredListPage(page)
    categories_page = CategoriesManagementPage(page)

    # Another filter on the Assistants list that no assistant of the category matches.
    filtered_list.open_assistants_project_tab().search(NO_MATCH_SEARCH_TERM)
    filtered_list.should_have_query_param("search", NO_MATCH_SEARCH_TERM)
    filtered_list.should_show_text(NO_ASSISTANTS_FOUND_TEXT)

    # In-app navigation keeps the list's state up to the counter click.
    categories_page.navigate_in_app().go_to_page_with_category(category.id)
    categories_page.click_usage_counter(
        category.name, COUNTER_TOOLTIPS["project_assistant_count"], 1
    )

    filtered_list.should_be_on_path(ASSISTANTS_PROJECT_PATH)
    filtered_list.should_have_query_param("categories", category.id)
    filtered_list.should_not_have_query_param("search")
    filtered_list.should_show_search_value("")
    filtered_list.should_be_filtered_by_category(category.name)
    filtered_list.should_list_item(assistant.name)


@pytest.mark.ui
def test_unused_category_deletes_and_leaves_the_saved_category_filters(
    category_usage, ui_user_id, page
):
    # @case one-category-usage-count-across_TC_009
    category = category_usage.category()
    categories_page = CategoriesManagementPage(page).navigate_to()
    # The category is the saved filter of the Assistants and All Workflows lists.
    categories_page.seed_saved_category_filters(
        ui_user_id, [ASSISTANTS_FILTER_KEY, ALL_WORKFLOWS_FILTER_KEY], category.id
    )
    categories_page.navigate_to().go_to_page_with_category(category.id)

    categories_page.should_show_no_usage(category.id)
    categories_page.open_row_actions_menu(category.name)
    categories_page.should_have_delete_enabled()
    categories_page.close_row_actions_menu()
    categories_page.open_delete_dialog(category.name)
    categories_page.should_show_delete_dialog(delete_dialog_message(category.name))
    categories_page.confirm_delete()
    categories_page.should_not_list_category(category.id)

    # In-app navigation only: the lists must follow the delete without a reload.
    lists = CategoryFilteredListPage(page)
    lists.go_to_assistants_in_app()
    lists.should_have_dropped_saved_category(
        ui_user_id, ASSISTANTS_FILTER_KEY, category.id
    )
    lists.should_not_be_filtered_by_category(category.name)
    lists.go_to_all_workflows_in_app()
    lists.should_have_dropped_saved_category(
        ui_user_id, ALL_WORKFLOWS_FILTER_KEY, category.id
    )
    lists.should_not_be_filtered_by_category(category.name)


@pytest.mark.prod_regression
@pytest.mark.ui
def test_failed_category_list_says_usage_is_unavailable_and_delete_is_disabled(page):
    # @case one-category-usage-count-across_TC_010
    categories_page = CategoriesManagementPage(page).serve_failed_list()

    categories_page.open_without_waiting_for_rows()

    categories_page.should_show_list_failed_alert(LIST_FAILED_ALERT)


@pytest.mark.prod_regression
@pytest.mark.ui
def test_category_with_a_missing_count_shows_usage_unavailable_and_cannot_be_deleted(
    listed_category, page
):
    # @case one-category-usage-count-across_TC_010
    categories_page = CategoriesManagementPage(page).serve_list_without_count(
        MISSING_COUNT_KEY
    )

    categories_page.navigate_to().go_to_page_with_category(listed_category.id)

    categories_page.should_show_usage_unavailable(listed_category.id)
    categories_page.open_row_actions_menu(listed_category.name)
    categories_page.should_have_delete_disabled_with_tooltip(
        DELETE_USAGE_UNAVAILABLE_TOOLTIP
    )
