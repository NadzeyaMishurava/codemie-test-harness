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

"""UI tests for the searchable Resource picker of the user scheduler form.

The Resource field is a single-select dropdown with a 'Search…' filter that queries the chosen
Resource Type's endpoint; it replaced the free-text Resource ID input. Every test picks project
PROJECT first: the form opens on the user's personal project, which holds no resources.
Resources are created through the API; a scheduler saved through the UI is deleted after the test.
"""

import pytest
from codemie_sdk.models.integration import IntegrationType
from hamcrest import assert_that, equal_to, has_item, is_not
from playwright.sync_api import Page

from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.test_data.file_test_data import file_test_data
from codemie_test_harness.tests.test_data.scheduler_list_test_data import (
    DAILY_SCHEDULE,
)
from codemie_test_harness.tests.test_data.scheduler_run_now_test_data import (
    scheduler_prompt,
)
from codemie_test_harness.tests.ui.pageobject.integrations.scheduler_form_page import (
    SchedulerFormPage,
)
from codemie_test_harness.tests.ui.pageobject.integrations.schedulers_page import (
    SchedulersPage,
)
from codemie_test_harness.tests.ui.test_data.scheduler_resource_search_test_data import (
    ASSISTANT_OPTIONS_PAGE_SIZE,
    LONG_SEARCH_QUERY,
    RESOURCE_TYPE_LABELS,
    SCHEDULER_TIMEZONE,
    SCROLL_RESULT_COUNT,
    ResourcePair,
    SeededResource,
    TokenResources,
    saved_resource_id,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.constants import FILES_PATH
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.utils.marketplace_management_utils import (
    personal_project_of,
)
from codemie_test_harness.tests.utils.yaml_utils import AssistantModel, StateModel

SANDBOX_SKIP_REASON = "Scheduler is disabled on sandbox environments"


def _seeded(entity, name: str = None) -> SeededResource:
    return SeededResource(name=name or entity.name, id=entity.id)


@pytest.fixture
def two_assistants(assistant_factory) -> ResourcePair:
    return ResourcePair(
        "assistant",
        _seeded(assistant_factory.create()),
        _seeded(assistant_factory.create()),
    )


@pytest.fixture
def two_workflows(workflow_with_virtual_assistant) -> ResourcePair:
    return ResourcePair(
        "workflow",
        _seeded(workflow_with_virtual_assistant(get_random_name())),
        _seeded(workflow_with_virtual_assistant(get_random_name())),
    )


@pytest.fixture
def two_datasources(file_datasource, jira_datasource) -> ResourcePair:
    """A file datasource, then the Jira datasource a scheduler can run (file is unschedulable)."""
    return ResourcePair(
        "datasource", _seeded(file_datasource), _seeded(jira_datasource)
    )


@pytest.fixture
def token_resources(
    assistant_factory, workflow, datasource_utils, default_llm, default_embedding_llm
) -> TokenResources:
    """One assistant, one workflow and one file datasource whose names share a unique token.

    Each name is the token plus its type, so the exact name matches only that one resource.
    """
    token = get_random_name()
    assistant = assistant_factory.create(assistant_name=f"{token}-assistant")
    helper = AssistantModel(
        id="resource_search_helper",
        model=default_llm.base_name,
        system_prompt="Helper assistant of the resource search test workflow.",
    )
    created_workflow = workflow(
        workflow_name=f"{token}-workflow",
        assistant_model=helper,
        state_model=StateModel(id=helper.id, assistant_id=helper.id),
    )
    datasource = datasource_utils.create_file_datasource(
        name=f"{token}-datasource",
        description="[Autotest] resource search datasource",
        files=[str(FILES_PATH / file_test_data[2][0])],
        embeddings_model=default_embedding_llm.base_name,
    )
    yield TokenResources(
        token=token,
        names={
            "assistant": assistant.name,
            "workflow": created_workflow.name,
            "datasource": datasource.name,
        },
        ids={
            "assistant": assistant.id,
            "workflow": created_workflow.id,
            "datasource": datasource.id,
        },
    )
    datasource_utils.delete_datasource(datasource)


@pytest.fixture
def scroll_assistants(assistant_factory) -> TokenResources:
    """Assistants whose names share a unique token, more than the panel shows at once."""
    token = get_random_name()
    names = [
        assistant_factory.create(assistant_name=f"{token}-{index}").name
        for index in range(SCROLL_RESULT_COUNT)
    ]
    return TokenResources(token=token, names=dict(enumerate(names)))


@pytest.fixture
def assistant_older_than_first_options(assistant_factory) -> SeededResource:
    """An assistant created before, and never updated after, a full page of newer ones.

    Empty-search options are ordered by update date, newest first, so this assistant is not
    among the first page of options the form loads.
    """
    target = assistant_factory.create()
    for _ in range(ASSISTANT_OPTIONS_PAGE_SIZE):
        assistant_factory.create()
    return _seeded(target)


@pytest.fixture
def other_project(client) -> str:
    """The harness account's personal project, a second project the form offers."""
    return personal_project_of(client.users.about_me())


@pytest.fixture
def saved_scheduler_aliases(integration_utils):
    """Aliases of user schedulers a test saves through the UI; deleted after the test."""
    aliases = []
    yield aliases
    for alias in aliases:
        saved = integration_utils.get_integration_by_project_and_alias(
            PROJECT, alias, IntegrationType.USER
        )
        if saved:
            integration_utils.delete_integration_if_exists(saved)


def _open_new_user_scheduler(page: Page) -> SchedulerFormPage:
    SchedulersPage(page).navigate_to().open_scheduler_form("User").should_show_form(
        "User"
    )
    return SchedulerFormPage(page)


# @case add-resource-search-to-scheduler_TC_001
@pytest.mark.parametrize(
    "resource_pair_fixture",
    [
        pytest.param(
            "two_assistants", id="assistant", marks=pytest.mark.prod_regression
        ),
        pytest.param("two_workflows", id="workflow", marks=pytest.mark.prod_regression),
        pytest.param(
            "two_datasources",
            id="datasource",
            marks=[
                pytest.mark.requires_setting("jira"),
                pytest.mark.requires_capability("retrieval"),
            ],
        ),
    ],
)
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui
def test_scheduler_resource_is_searched_by_name_and_saved_by_id(
    page: Page,
    request,
    resource_pair_fixture,
    integration_utils,
    saved_scheduler_aliases,
):
    """Search and select a resource by name; a second choice replaces the first; save stores its id."""
    resources = request.getfixturevalue(resource_pair_fixture)
    alias = get_random_name()
    saved_scheduler_aliases.append(alias)

    form = _open_new_user_scheduler(page)
    form.should_have_resource_picker_without_id_input()
    form.should_have_resource_dropdown_disabled()

    form.select_project(PROJECT)
    form.select_resource_type(resources.type_label)
    form.should_have_resource_dropdown_enabled()

    form.search_and_select_resource(resources.first.name)
    form.should_show_selected_resource(resources.first.name)
    form.search_and_select_resource(resources.second.name)
    form.should_show_selected_resource(resources.second.name)
    form.should_stay_on_new_user_scheduler_form()

    form.fill_alias(alias)
    form.fill_schedule(DAILY_SCHEDULE)
    form.fill_timezone(SCHEDULER_TIMEZONE)
    form.save()
    form.should_show_scheduler_created()

    saved = integration_utils.get_integration_by_project_and_alias(
        PROJECT, alias, IntegrationType.USER
    )
    assert_that(
        saved_resource_id(saved),
        equal_to(resources.second.id),
        "The saved scheduler does not run the resource selected last",
    )


# @case add-resource-search-to-scheduler_TC_002
@pytest.mark.parametrize(
    "resource_type",
    [
        pytest.param("assistant", id="assistant"),
        pytest.param("workflow", id="workflow"),
        pytest.param(
            "datasource",
            id="datasource",
            marks=pytest.mark.requires_capability("retrieval"),
        ),
    ],
)
@pytest.mark.prod_regression
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui
def test_scheduler_resource_search_lists_only_selected_type_on_every_keystroke(
    page: Page, resource_type, token_resources
):
    """The type's options load before typing, every typed prefix re-queries, and only that type matches.

    The exact name is filtered by the server: the seeded resource is the newest, so it is among
    the first options even when the server ignores the filter, and the panel filters those locally.
    """
    form = _open_new_user_scheduler(page)
    form.select_project(PROJECT)

    form.should_request_resource_options_on_type_select(
        RESOURCE_TYPE_LABELS[resource_type], resource_type, PROJECT
    )
    form.open_resource_panel()
    form.should_list_resource_options()

    form.should_request_resource_options_for_search(
        resource_type, PROJECT, token_resources.token[:2]
    )
    form.search_resource(token_resources.token)
    form.should_list_only_resources([token_resources.name_of(resource_type)])
    form.should_not_list_resources(token_resources.names_other_than(resource_type))

    form.should_filter_resource_options_on_server(
        resource_type,
        PROJECT,
        token_resources.name_of(resource_type),
        token_resources.id_of(resource_type),
    )


# @case add-resource-search-to-scheduler_TC_003
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui
def test_scheduler_resource_search_keeps_long_query(page: Page):
    """A 500-character search is kept in full and sent in full."""
    form = _open_new_user_scheduler(page)
    form.select_project(PROJECT)
    form.select_resource_type(RESOURCE_TYPE_LABELS["assistant"])

    form.should_request_resource_options_for_search(
        "assistant", PROJECT, LONG_SEARCH_QUERY
    )
    form.should_have_resource_search_value(LONG_SEARCH_QUERY)
    form.should_list_no_resource_options()


# @case add-resource-search-to-scheduler_TC_004
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui
def test_scheduler_resource_results_scroll_without_pagination(
    page: Page, scroll_assistants
):
    """Every match is reachable by scrolling one list; there is no paginator."""
    form = _open_new_user_scheduler(page)
    form.select_project(PROJECT)
    form.select_resource_type(RESOURCE_TYPE_LABELS["assistant"])

    form.search_resource(scroll_assistants.token)
    form.should_reach_every_resource_by_scrolling(
        list(scroll_assistants.names.values())
    )


# @case add-resource-search-to-scheduler_TC_006
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui
def test_scheduler_resource_cleared_on_resource_type_change(page: Page, two_assistants):
    """Switching the Resource Type clears the selected resource."""
    selected = two_assistants.first
    form = _open_new_user_scheduler(page)
    form.select_project(PROJECT)
    form.select_resource_type(RESOURCE_TYPE_LABELS["assistant"])
    form.search_and_select_resource(selected.name)
    form.should_show_selected_resource(selected.name)

    form.select_resource_type(RESOURCE_TYPE_LABELS["workflow"])

    form.should_have_no_selected_resource(selected.name)


# @case add-resource-search-to-scheduler_TC_006
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui
def test_scheduler_resource_cleared_on_project_change(
    page: Page, two_assistants, other_project
):
    """Switching the project clears the selected resource."""
    selected = two_assistants.first
    form = _open_new_user_scheduler(page)
    form.select_project(PROJECT)
    form.select_resource_type(RESOURCE_TYPE_LABELS["assistant"])
    form.search_and_select_resource(selected.name)
    form.should_show_selected_resource(selected.name)

    form.select_project(other_project)

    form.should_have_no_selected_resource(selected.name)


# @case add-resource-search-to-scheduler_TC_007
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui
def test_scheduler_edit_page_shows_stored_resource_outside_first_options(
    page: Page,
    assistant_utils,
    assistant_older_than_first_options,
    personal_scheduler,
):
    """The edit page names a stored assistant that is not among the first options page."""
    target = assistant_older_than_first_options
    scheduler = personal_scheduler("assistant", target.id, scheduler_prompt())
    first_options = assistant_utils.get_assistants(
        filters={"project": PROJECT}, per_page=ASSISTANT_OPTIONS_PAGE_SIZE
    )
    assert_that(
        [option.id for option in first_options],
        is_not(has_item(target.id)),
        "Precondition: the stored assistant is among the first empty-search options",
    )

    form = SchedulerFormPage(page)
    form.navigate_to_edit_user_scheduler(scheduler.project_name, scheduler.alias)

    form.should_show_selected_resource(target.name)
