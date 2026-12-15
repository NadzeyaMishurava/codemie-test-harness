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

from dataclasses import dataclass

import pytest
from codemie_test_harness.tests.ui.pageobject.workflows.workflows_page import (
    WorkflowsPage,
)
from codemie_test_harness.tests.ui.test_data.workflows_test_data import (
    COMPACT_USES_CAPTION,
    COMPACT_USES_COUNT,
    COMPACT_USES_EXACT_LABEL,
    WORKFLOW_USES_LABEL_SCENARIOS,
    WorkflowUsesLabelScenario,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests import TEST_USER


@pytest.mark.smoke
@pytest.mark.sanity
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflows_page_basic_functionality(page):
    """Test basic workflows page functionality."""
    workflow_page = WorkflowsPage(page)
    workflow_page.navigate_to()
    workflow_page.sidebar.navigate_to_all_workflows()
    workflow_page.should_be_on_workflows_page()
    workflow_page.should_see_workflow_cards()


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflow_card_interactions(page):
    """Test individual workflow card interactions."""
    workflow_page = WorkflowsPage(page)
    workflow_page.navigate_to()
    workflow_page.sidebar.navigate_to_all_workflows()
    workflow_card = workflow_page.get_workflow_card_by_index(0)

    workflow_card.should_be_visible()
    workflow_card.should_have_avatar()
    workflow_card.should_have_run_button()
    workflow_card.should_have_menu_button()


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflow_search_functionality(page):
    """Test workflow search functionality."""
    workflow_page = WorkflowsPage(page)
    workflow_page.navigate_to()
    workflow_page.sidebar.navigate_to_all_workflows()
    workflow_page.search_workflows("123")
    workflow_page.should_see_workflow_cards()
    workflow_page.should_not_see_new_release_popup()


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflow_card_by_name(page, workflow_with_virtual_assistant):
    """Test getting and interacting with a specific workflow card."""
    workflow = workflow_with_virtual_assistant(get_random_name())

    workflow_page = WorkflowsPage(page)
    workflow_page.navigate_to()
    workflow_page.sidebar.navigate_to_all_workflows()
    workflow_page.should_see_workflow_card(workflow.name)
    workflow_page.should_see_workflow_author(workflow.name, TEST_USER)
    workflow_page.should_see_shared_workflow(workflow.name)


@pytest.mark.sanity
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflow_pagination(page, ensure_enough_workflows):
    """Test workflow pagination functionality."""
    workflow_page = WorkflowsPage(page)
    workflow_page.navigate_to()
    workflow_page.sidebar.navigate_to_all_workflows()
    workflow_page.should_see_pagination()
    workflow_page.should_be_on_page(1)
    workflow_page.change_items_per_page(24)
    workflow_page.should_see_workflow_cards(minimum_count=12)


@pytest.mark.sanity
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflow_filtering(page):
    """Test workflow filtering functionality."""
    workflow_page = WorkflowsPage(page)
    workflow_page.navigate_to()
    workflow_page.sidebar.navigate_to_all_workflows()
    workflow_page.sidebar.select_with_project_filter()
    workflow_page.should_see_workflow_cards()
    workflow_page.clear_all_filters()


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflow_navigation(page):
    """Test navigation between different workflow sections."""
    workflow_page = WorkflowsPage(page)
    workflow_page.navigate_to()
    workflow_page.sidebar.navigate_to_my_workflows()
    workflow_page.sidebar.navigate_to_all_workflows()
    workflow_page.sidebar.navigate_to_templates()


@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflow_card_fluent_interface(page):
    """Test the fluent interface of WorkflowCard component."""
    workflow_page = WorkflowsPage(page)
    workflow_page.navigate_to()
    workflow_page.sidebar.navigate_to_all_workflows()

    workflow_card = workflow_page.get_workflow_card_by_index(0)
    workflow_card.should_be_visible()
    workflow_card.should_have_avatar()
    workflow_card.should_have_run_button()
    workflow_card.should_have_menu_button()
    workflow_card.hover()
    workflow_card.should_be_visible()


@dataclass(frozen=True)
class PublishedWorkflow:
    """A workflow published to the marketplace, with the id of its one state."""

    id: str
    name: str
    state_name: str


@dataclass(frozen=True)
class UsedPublishedWorkflow:
    """A published workflow plus the uses label its seeded runs produce on its card."""

    name: str
    caption: str
    exact_label: str


@pytest.fixture
def published_workflow(workflow_with_virtual_assistant, publish_workflow_as_global):
    """A workflow with a virtual assistant, published to the marketplace and not yet run.

    ``workflow_with_virtual_assistant`` deletes it and ``publish_workflow_as_global``
    unpublishes it after the test.
    """
    state_name = get_random_name()
    workflow = workflow_with_virtual_assistant(state_name)
    publish_workflow_as_global(workflow.id)
    return PublishedWorkflow(id=workflow.id, name=workflow.name, state_name=state_name)


@pytest.fixture
def used_published_workflow(request, published_workflow, workflow_utils):
    """``published_workflow`` run ``request.param.executions`` times by the test account.

    ``request.param`` is a ``WorkflowUsesLabelScenario``. Waits until the backend has
    recomputed ``unique_users_count`` (a background task after each run of a global
    workflow) to the scenario's count, so the card can only show the seeded value.
    """
    scenario: WorkflowUsesLabelScenario = request.param
    for _ in range(scenario.executions):
        workflow_utils.execute_workflow(
            published_workflow.id, published_workflow.state_name, user_input="Say hello"
        )
    workflow_utils.wait_for_unique_users_count(
        published_workflow.id, scenario.unique_users
    )
    return UsedPublishedWorkflow(
        name=published_workflow.name,
        caption=scenario.caption,
        exact_label=scenario.exact_label,
    )


# @case use-one-shared-uses-label_TC_002
@pytest.mark.parametrize(
    "used_published_workflow", WORKFLOW_USES_LABEL_SCENARIOS, indirect=True
)
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_global_workflow_card_shows_compact_uses_caption_with_exact_count(
    page, used_published_workflow
):
    """The global workflow card shows '0 uses' / '1 use' with the diagram icon, never
    'N total uses' as its caption; the exact count is in the aria-label and the tooltip."""
    workflow = used_published_workflow
    workflow_page = WorkflowsPage(page)
    workflow_page.navigate_to_marketplace()
    workflow_page.search_marketplace_until_listed(workflow.name)
    workflow_page.should_show_uses_label(
        workflow.name, workflow.caption, workflow.exact_label
    )


# @case use-one-shared-uses-label_TC_003
@pytest.mark.workflow
@pytest.mark.ui
def test_global_workflow_card_shows_compact_caption_for_thousands_of_uses(
    page, published_workflow
):
    """A count of 1200 shows as '1.2K uses', with '1,200 total uses' in the aria-label
    and the tooltip. The count is served through a rewritten Marketplace list response:
    no workflow on a stand reaches 1,000 unique users."""
    workflow_page = WorkflowsPage(page)
    workflow_page.serve_marketplace_unique_users_count(
        published_workflow.id, COMPACT_USES_COUNT
    )
    workflow_page.navigate_to_marketplace()
    workflow_page.search_marketplace_until_listed(published_workflow.name)
    workflow_page.should_show_uses_label(
        published_workflow.name, COMPACT_USES_CAPTION, COMPACT_USES_EXACT_LABEL
    )
