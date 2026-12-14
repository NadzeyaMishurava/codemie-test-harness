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

"""UI tests for the Budget Name prefill of the Create Budget form in Projects management.

Covers:
  TC-001  Create Budget from a project's Overview opens the form with Name set to the project name
  TC-002  Create Budget from project A, then from project B, shows each project's own name
  TC-003  The prefilled name is edited and the budget is saved with the edited name
  TC-004  Create Budget from the project's Budgets tab shows the project name (known bug)
  TC-006  Cancelling the form and reopening it from the Overview resets Name to the project name

The browser is signed in as the default platform admin. Every test creates its own projects
through the API (`disposable_project`) and saves no budget except TC-003, which removes the
budget group and its LiteLLM keys in its teardown.
"""

import pytest
from hamcrest import assert_that, equal_to, has_length

from codemie_test_harness.tests.test_data.budget_test_data import project_key_alias
from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_management_page import (
    ProjectManagementPage,
)
from codemie_test_harness.tests.ui.test_data.project_budget_name_prefill_test_data import (
    edited_budget_name,
)
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)

BUDGETS_TAB_PREFILL_BUG = (
    "known bug: Project name is not prepopulated in Create Budget modal "
    "opened from the project Budget tab"
)

# The form splits a new budget over all three categories, each with its own LiteLLM key.
BUDGET_CATEGORIES = ("platform", "cli", "premium_models")


@pytest.fixture
def created_budget_cleanup(budget_group_utils, lite_llm_budget_utils):
    """Register the project of a test that saves a budget through the UI: `register(name)`.

    Teardown (request `disposable_project` before this fixture, so the project is deleted
    after it) waits for the project's LiteLLM keys, deletes the key of each category, then
    deletes the project's budget groups. A failed step is logged and never masks the result.
    """
    projects = []
    yield projects.append

    for project_name in projects:
        try:
            groups = budget_group_utils.list_by_project(project_name)
        except Exception as e:
            logger.warning(f"Failed to list budget groups of {project_name}: {e}")
            continue
        if not groups:
            continue
        # the keys are created after the group; deleting before they exist would leak them
        lite_llm_budget_utils.wait_for_key_alias(project_key_alias(project_name))
        for category in BUDGET_CATEGORIES:
            try:
                lite_llm_budget_utils.delete_key_by_alias(
                    project_key_alias(project_name, category)
                )
            except Exception as e:
                logger.warning(
                    f"Failed to delete LiteLLM key for project {project_name} "
                    f"category {category}: {e}"
                )
        for group in groups:
            try:
                budget_group_utils.delete_budget_group(group["group_id"])
            except Exception as e:
                logger.warning(
                    f"Failed to delete budget group {group.get('group_id')} "
                    f"of project {project_name}: {e}"
                )


@pytest.mark.project
@pytest.mark.ui
def test_create_budget_from_overview_prefills_project_name(page, disposable_project):
    # @case prepopulate-budget-name-when-creating_TC_001
    """
    Create Budget on a project's Overview opens the form with Name set to the project name.
    """
    # Steps:
    # 1. Open the project's Overview; it offers Create Budget
    # 2. Select Create Budget; the Name input shows the project's name
    project = disposable_project()

    # Step 1: open the project's Overview
    details_page = ProjectDetailsPage(page).navigate_to_without_budget(project.name)
    details_page.should_be_on_overview_tab(project.name)
    details_page.should_offer_create_budget()

    # Step 2: select Create Budget
    modal = details_page.open_create_budget_modal()
    modal.should_have_budget_name(project.name)


@pytest.mark.project
@pytest.mark.ui
def test_create_budget_from_two_projects_prefills_each_projects_own_name(
    page, disposable_project
):
    # @case prepopulate-budget-name-when-creating_TC_002
    """
    Opening Create Budget on project A and then, in the same session, on project B shows
    each project's own name; B does not keep A's.
    """
    # Steps:
    # 1. Open project A from the Projects management list
    # 2. Select Create Budget; Name shows A's name; cancel
    # 3. Go back to the list and open project B (the app is not reloaded)
    # 4. Select Create Budget; Name shows B's name, not A's
    project_a = disposable_project()
    project_b = disposable_project()

    # Step 1: open project A from the list
    projects_page = ProjectManagementPage(page).navigate_to()
    projects_page.search_for(project_a.name)
    projects_page.open_project(project_a.name)
    details_page = ProjectDetailsPage(page)
    details_page.should_be_on_overview_tab(project_a.name)

    # Step 2: Create Budget shows A's name
    modal = details_page.open_create_budget_modal()
    modal.should_have_budget_name(project_a.name)
    modal.cancel()

    # Step 3: open project B from the list
    projects_page = details_page.go_back_to_projects_list()
    projects_page.search_for(project_b.name)
    projects_page.open_project(project_b.name)
    details_page.should_be_on_overview_tab(project_b.name)

    # Step 4: Create Budget shows B's name
    modal = details_page.open_create_budget_modal()
    modal.should_have_budget_name(project_b.name)


@pytest.mark.project
@pytest.mark.budget
@pytest.mark.ui
def test_prefilled_budget_name_can_be_edited_and_is_saved(
    page,
    disposable_project,
    created_budget_cleanup,
    budget_group_utils,
):
    # @case prepopulate-budget-name-when-creating_TC_003
    """
    The prefilled Name is editable; the budget is saved under the typed name.
    """
    # Steps:
    # 1. Open the project's Overview and select Create Budget; Name shows the project's name
    # 2. Replace the Name with a new unique name and create the budget
    # 3. Read the project's budget group through the API; its name is the typed name
    project = disposable_project()
    created_budget_cleanup(project.name)
    new_name = edited_budget_name()

    # Step 1: open the form
    details_page = ProjectDetailsPage(page).navigate_to_without_budget(project.name)
    details_page.should_be_on_overview_tab(project.name)
    modal = details_page.open_create_budget_modal()
    modal.should_have_budget_name(project.name)
    modal.should_have_editable_budget_name()

    # Step 2: type the new name and create the budget
    modal.enter_budget_name(new_name)
    modal.should_have_budget_name(new_name)
    modal.create_budget()

    # Step 3: read the saved group back
    groups = poll_until(
        lambda: budget_group_utils.list_by_project(project.name),
        bool,
        timeout=30,
    )
    assert_that(
        groups,
        has_length(1),
        f"project {project.name} should have exactly one budget group after Create Budget",
    )
    saved_group = budget_group_utils.get_group(groups[0]["group_id"])
    assert_that(
        saved_group["name"],
        equal_to(new_name),
        "the budget group should be saved under the name typed into the form",
    )


@pytest.mark.project
@pytest.mark.ui
def test_create_budget_from_budgets_tab_prefills_project_name(page, disposable_project):
    # @case prepopulate-budget-name-when-creating_TC_004
    """
    Create Budget on the project's Budgets tab opens the form with Name set to the project
    name. Known bug: the Budgets tab opens the form without a prefill, so Name is empty;
    only that exact symptom is reported as an expected failure, every other check stays live.
    """
    # Steps:
    # 1. Open the project's Budgets tab
    # 2. Select Create Budget; the Name input shows the project's name
    project = disposable_project()

    # Step 1: open the Budgets tab
    details_page = ProjectDetailsPage(page).navigate_to_without_budget(project.name)
    details_page.open_budgets_tab()
    details_page.should_be_on_budgets_tab(project.name)

    # Step 2: select Create Budget
    modal = details_page.open_create_budget_modal()

    # The known bug is an empty Name; any other value must equal the project name.
    name_value = modal.get_budget_name_once_populated()
    if name_value == "":
        pytest.xfail(BUDGETS_TAB_PREFILL_BUG)
    assert_that(
        name_value,
        equal_to(project.name),
        "Name in the Create Budget form opened from the Budgets tab should be the project name",
    )


@pytest.mark.project
@pytest.mark.ui
def test_reopening_create_budget_after_cancel_resets_name_to_project_name(
    page, disposable_project, budget_group_utils
):
    # @case prepopulate-budget-name-when-creating_TC_006
    """
    A Name edited and cancelled does not survive: the next Create Budget from the Overview
    shows the project's name again, and nothing was saved.
    """
    # Steps:
    # 1. Open the Overview, select Create Budget, replace the Name and cancel; the form closes
    # 2. Select Create Budget again; Name shows the project's name, not the edited value
    # 3. The project still has no budget group
    project = disposable_project()
    edited_name = edited_budget_name()

    # Step 1: edit and cancel
    details_page = ProjectDetailsPage(page).navigate_to_without_budget(project.name)
    details_page.should_be_on_overview_tab(project.name)
    modal = details_page.open_create_budget_modal()
    modal.should_have_budget_name(project.name)
    modal.enter_budget_name(edited_name)
    modal.should_have_budget_name(edited_name)
    modal.cancel()

    # Step 2: reopen
    modal = details_page.open_create_budget_modal()
    modal.should_have_budget_name(project.name)

    # Step 3: nothing saved
    assert_that(
        budget_group_utils.list_by_project(project.name),
        equal_to([]),
        "cancelling the Create Budget form should not create a budget group",
    )
