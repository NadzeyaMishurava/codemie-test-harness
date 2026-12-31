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

"""UI tests for the unified Schedulers list: User and Project schedulers in one table, the
Scope filter and column, the single Create button and the row actions.

Every test signs in as a fresh user (``ui_login_as``): a project admin of ``project_a``, or a plain
member who administers no project. Schedulers are created through the API by the client that owns
them and deleted after the test; a scheduler saved through the form is deleted by its name.
The row fixtures request ``seed_scheduler`` last, so the rows go before their users and projects.
"""

import pytest
from codemie_sdk.models.integration import IntegrationType
from hamcrest import assert_that, is_, none, not_none
from playwright.sync_api import Page

from codemie_test_harness.tests.test_data.scheduler_list_test_data import (
    DAILY_SCHEDULE,
)
from codemie_test_harness.tests.ui.pageobject.integrations.scheduler_form_page import (
    SchedulerFormPage,
)
from codemie_test_harness.tests.ui.pageobject.integrations.schedulers_page import (
    SchedulersPage,
)
from codemie_test_harness.tests.ui.test_data.scheduler_resource_search_test_data import (
    RESOURCE_TYPE_LABELS,
    SCHEDULER_TIMEZONE,
)
from codemie_test_harness.tests.ui.test_data.schedulers_unified_list_test_data import (
    ROW_ACTIONS_OF_A_MANAGED_ROW,
    SCHEDULER_DELETED_TOAST,
    STATUS_DISABLED,
    STATUS_ENABLED,
)
from codemie_test_harness.tests.ui.test_data.unified_integrations_ui_test_data import (
    SCOPE_ALL,
    SCOPE_PROJECT,
    SCOPE_USER,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.cli_classification_utils import (
    wait_until_profile,
)
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.utils.integration_utils import IntegrationUtils
from codemie_test_harness.tests.utils.scheduler_utils import SchedulerUtils

SANDBOX_SKIP_REASON = "Scheduler is disabled on sandbox environments"


@pytest.fixture
def admin_user_row(administering_client, default_project_member, seed_scheduler):
    """An enabled User scheduler of the project admin, in the project they administer."""
    return seed_scheduler(
        administering_client, IntegrationType.USER, default_project_member.project_a
    )


@pytest.fixture
def admin_personal_project_row(
    administering_client, project_admin_user, seed_scheduler
):
    """An enabled User scheduler of the project admin, in their own personal project."""
    return seed_scheduler(
        administering_client,
        IntegrationType.USER,
        project_admin_user.email,
        shared_assistant=True,
    )


@pytest.fixture
def project_row(client, default_project_member, seed_scheduler):
    """An enabled Project scheduler of the project the admin administers."""
    return seed_scheduler(
        client, IntegrationType.PROJECT, default_project_member.project_a
    )


@pytest.fixture
def disabled_project_row(client, default_project_member, seed_scheduler):
    """A disabled Project scheduler of the project the admin administers."""
    return seed_scheduler(
        client,
        IntegrationType.PROJECT,
        default_project_member.project_a,
        enabled=False,
    )


@pytest.fixture
def project_a_assistant(assistant_factory, default_project_member):
    """The assistant a scheduler saved through the form runs."""
    return assistant_factory.create(project_name=default_project_member.project_a)


@pytest.fixture
def shared_member_project(platform_user, second_platform_user, project, user_utils):
    """A project both plain members belong to, without project admin rights.

    The users are requested before ``project`` so they outlive its teardown, which unassigns
    every member before deleting the project. The grants are waited for on every replica, so
    the members' own settings calls are not rejected.
    """
    shared = project()
    for member in (platform_user, second_platform_user):
        user_utils.assign_user_to_project(
            member.user_id, shared.name, is_project_admin=False
        )
    for member in (platform_user, second_platform_user):
        wait_until_profile(
            member.client,
            lambda profile: shared.name in profile["applications"],
            f"membership of {shared.name}",
        )
    return shared


@pytest.fixture
def member_own_row(platform_user, shared_member_project, seed_scheduler):
    """An enabled User scheduler of the signed-in member."""
    return seed_scheduler(
        platform_user.client, IntegrationType.USER, shared_member_project.name
    )


@pytest.fixture
def other_member_row(second_platform_user, shared_member_project, seed_scheduler):
    """An enabled User scheduler of another member of the same project."""
    return seed_scheduler(
        second_platform_user.client, IntegrationType.USER, shared_member_project.name
    )


@pytest.fixture
def member_project_row(client, shared_member_project, seed_scheduler):
    """An enabled Project scheduler of the project the member belongs to."""
    return seed_scheduler(client, IntegrationType.PROJECT, shared_member_project.name)


# @case unify-user-and-project-schedulers_TC_009
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.prod_regression
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui_login_as("project_admin")
@pytest.mark.ui
def test_project_admin_sees_user_and_project_schedulers_in_one_list_with_scope_filter_on_all(
    page: Page, admin_user_row, project_row
):
    schedulers_page = SchedulersPage(page)

    schedulers_page.navigate_to(first_visit=True)

    schedulers_page.should_have_scope_column()
    schedulers_page.should_offer_scope_filter()
    schedulers_page.should_have_scope_selected(SCOPE_ALL)
    schedulers_page.should_list_schedulers([admin_user_row.alias, project_row.alias])
    schedulers_page.should_show_scope(admin_user_row.alias, SCOPE_USER)
    schedulers_page.should_show_scope(project_row.alias, SCOPE_PROJECT)


# @case unify-user-and-project-schedulers_TC_010
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui_login_as("project_admin")
@pytest.mark.ui
def test_choosing_user_or_project_narrows_the_list_and_the_resource_and_project_filters(
    page: Page,
    default_project_member,
    admin_personal_project_row,
    project_row,
    disabled_project_row,
):
    schedulers_page = SchedulersPage(page)
    schedulers_page.navigate_to(first_visit=True)

    schedulers_page.select_scope(SCOPE_USER)

    schedulers_page.should_list_schedulers([admin_personal_project_row.alias])
    schedulers_page.should_not_list_schedulers(
        [project_row.alias, disabled_project_row.alias]
    )
    schedulers_page.should_offer_resources([admin_personal_project_row.resource_name])
    schedulers_page.should_not_offer_resources(
        [project_row.resource_name, disabled_project_row.resource_name]
    )
    schedulers_page.should_offer_projects([admin_personal_project_row.project])
    schedulers_page.should_not_offer_projects([default_project_member.project_a])

    schedulers_page.select_scope(SCOPE_PROJECT)

    schedulers_page.should_list_schedulers(
        [project_row.alias, disabled_project_row.alias]
    )
    schedulers_page.should_not_list_schedulers([admin_personal_project_row.alias])
    schedulers_page.should_offer_resources(
        [project_row.resource_name, disabled_project_row.resource_name]
    )
    schedulers_page.should_not_offer_resources(
        [admin_personal_project_row.resource_name]
    )
    schedulers_page.should_offer_projects([default_project_member.project_a])
    schedulers_page.should_not_offer_projects([admin_personal_project_row.project])

    schedulers_page.select_status(STATUS_DISABLED)

    schedulers_page.should_have_scope_selected(SCOPE_PROJECT)
    schedulers_page.should_list_schedulers([disabled_project_row.alias])
    schedulers_page.should_not_list_schedulers([project_row.alias])


# @case unify-user-and-project-schedulers_TC_011
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.prod_regression
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui_login_as("platform_user")
@pytest.mark.ui
def test_member_sees_only_own_user_schedulers_without_scope_filter_and_cannot_pick_project(
    page: Page, member_own_row, other_member_row, member_project_row
):
    schedulers_page = SchedulersPage(page)
    form = SchedulerFormPage(page)

    schedulers_page.navigate_to(first_visit=True)

    schedulers_page.should_not_offer_scope_filter()
    schedulers_page.should_list_schedulers([member_own_row.alias])
    schedulers_page.should_show_scope(member_own_row.alias, SCOPE_USER)
    schedulers_page.should_not_list_schedulers(
        [other_member_row.alias, member_project_row.alias]
    )

    schedulers_page.click_create()

    form.wait_until_new_form_open()
    form.should_have_scope_selected(SCOPE_USER)
    form.should_not_allow_project_scope()


# @case unify-user-and-project-schedulers_TC_013
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui_login_as("project_admin")
@pytest.mark.ui
def test_saving_a_project_scheduler_from_the_form_returns_to_the_scope_and_lists_it_as_project(
    page: Page,
    default_project_member,
    project_a_assistant,
    administering_client,
    scoped_integrations,
):
    alias = scoped_integrations.track_alias(
        IntegrationUtils(administering_client), get_random_name()
    )
    schedulers_page = SchedulersPage(page)
    form = SchedulerFormPage(page)
    schedulers_page.navigate_to(first_visit=True)
    schedulers_page.select_scope(SCOPE_PROJECT)
    schedulers_page.click_create()
    form.wait_until_new_form_open()
    form.should_have_scope_selected(SCOPE_PROJECT)

    form.select_scope(SCOPE_USER)
    form.should_have_scope_selected(SCOPE_USER)
    form.select_scope(SCOPE_PROJECT)
    form.should_have_scope_selected(SCOPE_PROJECT)
    form.select_project(default_project_member.project_a)
    form.select_resource_type(RESOURCE_TYPE_LABELS["assistant"])
    form.search_and_select_resource(project_a_assistant.name)
    form.fill_alias(alias)
    form.fill_schedule(DAILY_SCHEDULE)
    form.fill_timezone(SCHEDULER_TIMEZONE)
    form.save()

    form.should_show_scheduler_created()
    schedulers_page.should_be_back_on_the_list()
    schedulers_page.should_have_scope_selected(SCOPE_PROJECT)
    schedulers_page.should_show_scope(alias, SCOPE_PROJECT)


# @case unify-user-and-project-schedulers_TC_014
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui_login_as("project_admin")
@pytest.mark.ui
def test_toggling_a_row_keeps_its_scope_and_actions_and_edit_opens_the_form_of_its_scope(
    page: Page, admin_user_row, project_row
):
    schedulers_page = SchedulersPage(page)
    form = SchedulerFormPage(page)
    schedulers_page.navigate_to(first_visit=True)
    schedulers_page.should_show_status(project_row.alias, STATUS_ENABLED)

    schedulers_page.toggle_row(project_row.alias, "Disable")

    schedulers_page.should_show_status(project_row.alias, STATUS_DISABLED)
    schedulers_page.should_show_scope(project_row.alias, SCOPE_PROJECT)
    schedulers_page.should_offer_row_actions(
        project_row.alias, ROW_ACTIONS_OF_A_MANAGED_ROW
    )

    schedulers_page.edit_row(admin_user_row.alias)

    form.should_show_edit_form(SCOPE_USER)
    form.cancel()
    schedulers_page.should_be_back_on_the_list()

    schedulers_page.select_scope(SCOPE_PROJECT)
    schedulers_page.edit_row(project_row.alias)

    form.should_show_edit_form(SCOPE_PROJECT)
    form.cancel()
    schedulers_page.should_be_back_on_the_list()
    schedulers_page.should_have_scope_selected(SCOPE_PROJECT)


# @case unify-user-and-project-schedulers_TC_015
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui_login_as("project_admin")
@pytest.mark.ui
def test_deleting_a_row_in_the_mixed_list_removes_only_that_row(
    page: Page, admin_user_row, project_row
):
    schedulers_page = SchedulersPage(page)
    schedulers_page.navigate_to(first_visit=True)
    schedulers_page.should_list_schedulers([admin_user_row.alias, project_row.alias])

    schedulers_page.delete_row(project_row.alias)

    schedulers_page.toast.should_show(SCHEDULER_DELETED_TOAST, ("info",))
    schedulers_page.should_not_list_schedulers([project_row.alias])
    schedulers_page.should_list_schedulers([admin_user_row.alias])
    assert_that(
        SchedulerUtils(project_row.owner_client).find_scheduler(project_row.id),
        is_(none()),
        "The deleted Project scheduler must be gone.",
    )
    assert_that(
        SchedulerUtils(admin_user_row.owner_client).find_scheduler(admin_user_row.id),
        is_(not_none()),
        "The User scheduler of the same list must still exist.",
    )


# @case unify-user-and-project-schedulers_TC_016
@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.skipif(EnvironmentResolver.is_sandbox(), reason=SANDBOX_SKIP_REASON)
@pytest.mark.ui_login_as("project_admin")
@pytest.mark.ui
def test_quick_scope_changes_with_out_of_order_responses_leave_the_last_scope_chosen(
    page: Page, admin_user_row, project_row
):
    schedulers_page = SchedulersPage(page)
    schedulers_page.navigate_to(first_visit=True)
    schedulers_page.should_list_schedulers([admin_user_row.alias, project_row.alias])
    schedulers_page.hold_list_requests_for_scope(SCOPE_USER)

    schedulers_page.select_scope(SCOPE_USER)
    schedulers_page.select_scope(SCOPE_PROJECT)

    schedulers_page.should_list_schedulers([project_row.alias])
    schedulers_page.should_not_list_schedulers([admin_user_row.alias])

    schedulers_page.release_held_list_requests()

    schedulers_page.should_have_scope_selected(SCOPE_PROJECT)
    schedulers_page.should_list_schedulers([project_row.alias])
    schedulers_page.should_not_list_schedulers([admin_user_row.alias])
