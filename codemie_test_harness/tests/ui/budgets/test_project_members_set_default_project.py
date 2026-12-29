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

"""UI tests: 'Set project budget as default' on the project Members tab.

The actor is a project administrator who is not a platform admin (a developer-only user made
administrator of the project). The module overrides the budgets `login` fixture, which signs in
as a platform admin, so the browser session starts as that developer.

Covers:
    TC-009  Row action sets the project as default for one member
    TC-010  Bulk action sets the default for the selected members and clears the selection
    TC-011  The action is absent from the row and bulk menus of a project without a budget
"""

import logging
import secrets
from contextlib import contextmanager

import pytest
from hamcrest import assert_that, equal_to

from codemie_test_harness.tests.test_data.budget_test_data import (
    project_key_alias,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_members_budget_section import (
    ProjectMembersBudgetSection,
)
from codemie_test_harness.tests.ui.pageobject.components.toast import Toast
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.test_data.project_set_default_test_data import (
    ROW_UNASSIGN_ITEM,
    SET_DEFAULT_ITEM,
    default_project_set_toast,
)
from codemie_test_harness.tests.utils.admin_project_budget_group_utils import (
    AdminProjectBudgetGroupUtils,
)
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    new_logged_in_user,
    user_email,
)

logger = logging.getLogger(__name__)

BUDGET_CATEGORIES = ("platform", "cli", "premium_models")


@contextmanager
def _project_with_developer_admin(
    admin_project_utils, keycloak_utils, lite_llm_budget_utils, with_budget
):
    """A project (with a platform budget group when asked) and a developer-only administrator.

    Yields (project_name, email, password, user_id); tears down best-effort.
    """
    project_name = f"autotest-pa-dev-{secrets.token_hex(4)}"
    group_utils = AdminProjectBudgetGroupUtils(get_client())
    group_id = None
    try:
        admin_project_utils.create_project(
            name=project_name, description="Autotest developer project admin"
        )
        if with_budget:
            group_id = group_utils.create_budget_group(
                project_name=project_name,
                total_amount=100.0,
                budget_duration="30d",
                categories={"platform": 100.0},
            )["group_id"]
        with new_logged_in_user(
            keycloak_utils, user_email("pa_dev"), admin=False
        ) as user:
            admin_project_utils.assign_user_to_project(
                project_name, user.user_id, is_project_admin=True
            )
            yield project_name, user.email, user.password, user.user_id
            try:
                admin_project_utils.remove_user_from_project(project_name, user.user_id)
            except Exception:
                pass
    finally:
        for category in BUDGET_CATEGORIES:
            try:
                lite_llm_budget_utils.delete_key_by_alias(
                    project_key_alias(project_name, category)
                )
            except Exception as e:
                logger.warning(f"Failed to delete LiteLLM key {project_name}: {e}")
        if group_id is not None:
            try:
                group_utils.delete_budget_group(group_id)
            except Exception:
                pass
        admin_project_utils.delete_project_cascade_quietly(project_name)


@pytest.fixture
def dev_project_admin_setup(
    request, admin_project_utils, keycloak_utils, lite_llm_budget_utils
):
    """Project plus a developer-only project administrator.

    Has a budget unless the test parametrizes this fixture indirectly with False.
    """
    with _project_with_developer_admin(
        admin_project_utils,
        keycloak_utils,
        lite_llm_budget_utils,
        getattr(request, "param", True),
    ) as setup:
        yield setup


@pytest.fixture
def project_members(
    dev_project_admin_setup, admin_project_utils, platform_user, second_platform_user
):
    """Two plain members of the project, as (email, user_id) pairs."""
    project_name = dev_project_admin_setup[0]
    members = [
        (user.email, user.user_id) for user in (platform_user, second_platform_user)
    ]
    for _, user_id in members:
        admin_project_utils.assign_user_to_project(
            project_name, user_id, is_project_admin=False
        )
    yield members
    for _, user_id in members:
        try:
            admin_project_utils.remove_user_from_project(project_name, user_id)
        except Exception:
            pass


@pytest.fixture(autouse=True)
def login(page, dev_project_admin_setup):
    """Override the budgets login: sign in as the developer-only project administrator."""
    _, email, password, user_id = dev_project_admin_setup
    frontend_url = CredentialsManager.get_parameter("FRONTEND_URL", "")
    LoginPage(page).login_suppressing_popups(email, password, user_id, frontend_url)


# @case project-admin-set-default-project_TC_009
@pytest.mark.budget
@pytest.mark.ui
def test_row_action_sets_project_as_default_for_one_member(
    page, dev_project_admin_setup, project_members, user_utils
):
    project_name = dev_project_admin_setup[0]
    member_email, member_id = project_members[0]
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to_members(project_name)
    members.should_show_allocation_column()
    members.should_list_member(member_email)
    details_page.open_member_actions(member_email).choose_item(SET_DEFAULT_ITEM)

    Toast(page).should_show_success(default_project_set_toast(1))
    assert_that(
        user_utils.get_default_project_names(member_id),
        equal_to([project_name]),
        "The member's default project is the project",
    )


# @case project-admin-set-default-project_TC_010
@pytest.mark.budget
@pytest.mark.ui
def test_bulk_action_sets_default_for_selected_members_and_clears_selection(
    page, dev_project_admin_setup, project_members, user_utils
):
    project_name = dev_project_admin_setup[0]
    (first_email, first_id), (second_email, second_id) = project_members
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to_members(project_name)
    members.should_show_allocation_column()
    members.select_members(first_email, second_email)
    members.set_default_for_selected_members()

    Toast(page).should_show_success(default_project_set_toast(2))
    members.should_have_no_members_selected()
    assert_that(
        [
            user_utils.get_default_project_names(first_id),
            user_utils.get_default_project_names(second_id),
        ],
        equal_to([[project_name], [project_name]]),
        "Both selected members have the project as their default",
    )


# @case project-admin-set-default-project_TC_011
@pytest.mark.budget
@pytest.mark.ui
@pytest.mark.parametrize("dev_project_admin_setup", [False], indirect=True)
def test_action_is_absent_for_project_without_budget(
    page, dev_project_admin_setup, project_members
):
    project_name = dev_project_admin_setup[0]
    member_email, _ = project_members[0]
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersBudgetSection(page)

    details_page.navigate_to_members_without_budget(project_name)
    members.should_list_member(member_email)
    row_menu = details_page.open_member_actions(member_email)
    row_menu.should_list_item(ROW_UNASSIGN_ITEM)
    row_menu.should_not_list_item(SET_DEFAULT_ITEM)
    row_menu.close()
    members.select_members(member_email)
    members.should_not_offer_bulk_set_default()
