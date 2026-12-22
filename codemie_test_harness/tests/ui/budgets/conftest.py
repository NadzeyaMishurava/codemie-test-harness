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

"""UI fixtures for the project budget group distribution tests.

Overrides the `login` autouse fixture from tests/ui/conftest.py so that each
test in this package authenticates as a dynamically created project-admin user.

Fixture hierarchy:
    admin_project_utils  — session-scoped ProjectUtils (admin)
    keycloak_utils       — session-scoped user-management helper
    lite_llm_budget_utils — session-scoped LiteLLM budget helper
    project_admin_setup  — creates project + budget group + project-admin user
    login (autouse)      — overrides ui/conftest.py; logs in as the PA user
"""

import logging
import secrets
from dataclasses import dataclass

import pytest
from hamcrest import assert_that, close_to, equal_to, has_item, is_, is_not, not_none

from codemie_test_harness.tests.test_data.budget_member_override_test_data import (
    MEMBER_OVERRIDE_MAX,
    MEMBER_OVERRIDE_SOFT,
)
from codemie_test_harness.tests.test_data.budget_usage_project_rows_test_data import (
    SCALED_PROJECT_LIMIT,
    SCALED_PROJECT_SOFT_LIMIT,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.test_data.budget_test_data import (
    DEFAULT_CLI_BUDGET_ID,
    DEFAULT_PLATFORM_BUDGET_ID,
    DEFAULT_PREMIUM_BUDGET_ID,
    project_key_alias,
)
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.test_data.budget_member_override_ui_test_data import (
    ALLOCATION_PROJECT_LIMITS,
)
from codemie_test_harness.tests.ui.test_data.personal_spending_test_data import (
    SPENT_CATEGORY,
    TWO_CATEGORY_DISTRIBUTION,
)
from codemie_test_harness.tests.utils.admin_project_budget_group_utils import (
    AdminProjectBudgetGroupUtils,
)
from codemie_test_harness.tests.utils.admin_project_budget_utils import (
    AdminProjectBudgetUtils,
)
from codemie_test_harness.tests.utils.assistant_utils import AssistantUtils
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    new_logged_in_user,
    user_email,
)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Fixtures not available via tests/conftest.py in the ui/ subtree
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def admin_project_utils(client):
    """Session-scoped ProjectUtils using the admin client."""
    return ProjectUtils(client)


@pytest.fixture(scope="function")
def project_admin_setup(
    admin_project_utils,
    keycloak_utils,
    lite_llm_budget_utils,
):
    """Create an isolated project owned by its test project administrator."""
    uid = secrets.token_hex(4)
    project_name = f"autotest-pa-ui-{uid}"
    email = f"autotest_pa_ui_{uid}@email.com"
    group_utils = AdminProjectBudgetGroupUtils(get_client())
    group_id = None

    with new_logged_in_user(keycloak_utils, email, admin=False) as user:
        try:
            ProjectUtils(user.client).create_project(
                name=project_name,
                description="Autotest PA UI budget group project",
            )
            group_id = group_utils.create_budget_group(
                project_name=project_name,
                total_amount=100.0,
                budget_duration="30d",
                categories={"platform": 100.0},
            )["group_id"]
            yield project_name, group_id, email, user.password
        finally:
            for customer_id in (
                email,
                f"{email}_{DEFAULT_CLI_BUDGET_ID}",
                f"{email}_{DEFAULT_PREMIUM_BUDGET_ID}",
            ):
                try:
                    lite_llm_budget_utils.delete_customer(customer_id)
                except Exception:
                    pass
            for category in ("platform", "cli", "premium_models"):
                try:
                    lite_llm_budget_utils.delete_key_by_alias(
                        project_key_alias(project_name, category)
                    )
                except Exception as e:
                    logger.warning(f"LiteLLM key cleanup failed: {e}")
            try:
                if group_id is not None:
                    group_utils.delete_budget_group(group_id)
            finally:
                admin_project_utils.delete_project_cascade_quietly(project_name)


@pytest.fixture(scope="function")
def project_admin_setup_client(project_admin_setup):
    """SDK client authenticated as the project-admin user from project_admin_setup."""
    _, _, email, password = project_admin_setup
    return get_client(username=email, password=password)


@pytest.fixture(scope="function")
def member_override_ui_setup(project_admin_setup, admin_project_utils, platform_user):
    """Project from project_admin_setup with member tracking on and a developer-only member.

    Yields:
        tuple: (email, password, user_id) of the non-admin project member.
    """
    project_name = project_admin_setup[0]
    email, password = platform_user.email, platform_user.password
    user_id = get_client(username=email, password=password).users.about_me().user_id
    admin_project_utils.enable_member_budget_tracking(project_name)
    admin_project_utils.assign_user_to_project(
        project_name, user_id, is_project_admin=False
    )
    yield email, password, user_id
    try:
        admin_project_utils.remove_user_from_project(project_name, user_id)
    except Exception:
        pass


@pytest.fixture(scope="function")
def member_with_personal_budgets(member_override_ui_setup, admin_budget_utils):
    """``member_override_ui_setup`` whose member also holds a personal budget in every category.

    Yields:
        tuple: (email, password, user_id) of the non-admin project member.
    """
    _, _, user_id = member_override_ui_setup
    personal_budgets = {
        "platform": DEFAULT_PLATFORM_BUDGET_ID,
        "cli": DEFAULT_CLI_BUDGET_ID,
        "premium_models": DEFAULT_PREMIUM_BUDGET_ID,
    }
    for category, budget_id in personal_budgets.items():
        admin_budget_utils.assign_user_budget(user_id, category, budget_id)
    yield member_override_ui_setup
    for category in personal_budgets:
        try:
            admin_budget_utils.unassign_user_budget(user_id, category)
        except Exception:
            pass


@pytest.fixture(scope="function")
def unassigned_member_with_personal_budgets(
    project_admin_setup,
    admin_project_utils,
    admin_budget_utils,
    platform_user,
):
    """A developer user outside the project, with enforcement on and a personal budget in every category.

    The project admin's Members page has to add this user itself.

    Yields:
        tuple: (email, password, user_id) of the not yet assigned user.
    """
    project_name = project_admin_setup[0]
    email, password = platform_user.email, platform_user.password
    user_id = get_client(username=email, password=password).users.about_me().user_id
    admin_project_utils.enable_member_budget_tracking(project_name)
    personal_budgets = {
        "platform": DEFAULT_PLATFORM_BUDGET_ID,
        "cli": DEFAULT_CLI_BUDGET_ID,
        "premium_models": DEFAULT_PREMIUM_BUDGET_ID,
    }
    for category, budget_id in personal_budgets.items():
        admin_budget_utils.assign_user_budget(user_id, category, budget_id)
    yield email, password, user_id
    try:
        admin_project_utils.remove_user_from_project(project_name, user_id)
    except Exception:
        pass
    for category in personal_budgets:
        try:
            admin_budget_utils.unassign_user_budget(user_id, category)
        except Exception:
            pass


@pytest.fixture(scope="function")
def member_override_ui_ready(
    project_admin_setup, project_admin_setup_client, member_override_ui_setup
):
    """``member_override_ui_setup`` once the project admin is consistently permitted to override.

    Absorbs the propagation lag of the new project admin's membership across
    backend instances before the UI flow depends on it.
    """
    _, group_id, _, _ = project_admin_setup
    _, _, member_id = member_override_ui_setup
    group = AdminProjectBudgetGroupUtils(project_admin_setup_client).get_group(group_id)
    budget_id = AdminProjectBudgetUtils.budget_ids_by_category(group)["platform"]
    permitted = AdminProjectBudgetUtils(
        project_admin_setup_client
    ).wait_until_member_override_permitted(
        budget_id, member_id, MEMBER_OVERRIDE_MAX, MEMBER_OVERRIDE_SOFT
    )
    assert_that(
        permitted,
        is_(True),
        "Project admin was not permitted to override a member allocation",
    )
    return member_override_ui_setup


@pytest.fixture(scope="function")
def two_category_budget(project_admin_setup, client):
    """The budget group of ``project_admin_setup`` spread over the platform and cli categories.

    The personal spending panel draws a table only for two or more rows, and a category without
    a project budget has no row, so the single-category group of ``project_admin_setup`` would
    render the doughnut. The group is changed here, not in ``project_admin_setup``, so the other
    tests of this folder keep their platform-only group; the group is deleted with the project.

    Returns:
        tuple: (project_name, group_id).
    """
    project_name, group_id, _, _ = project_admin_setup
    AdminProjectBudgetGroupUtils(client).update_group(
        group_id, TWO_CATEGORY_DISTRIBUTION
    )
    return project_name, group_id


@pytest.fixture(scope="function")
def scaled_spent_category_budget(
    two_category_budget, admin_project_budget_utils, lite_llm_budget_utils
):
    """``two_category_budget`` with the spent category's hard limit scaled down.

    Real chat spend is a few cents, which the table rounds to 0.0% of a 50 dollar budget but
    shows as a visible percentage of a one dollar budget. Waits for the category's LiteLLM key,
    which receives the spend.

    Returns:
        tuple: (project_name, group_id).
    """
    project_name, group_id = two_category_budget
    admin_project_budget_utils.update_budget_group_category(
        group_id,
        SPENT_CATEGORY,
        max_budget=SCALED_PROJECT_LIMIT,
        soft_budget=SCALED_PROJECT_SOFT_LIMIT,
    )
    key = lite_llm_budget_utils.wait_for_key_alias(
        project_key_alias(project_name, SPENT_CATEGORY)
    )
    assert_that(
        key,
        not_none(),
        f"The LiteLLM key of the {SPENT_CATEGORY} category was not created",
    )
    return project_name, group_id


@pytest.fixture(scope="function")
def spent_member_cleanup(
    project_admin_setup,
    member_override_ui_setup,
    scaled_spent_category_budget,
    client,
    lite_llm_budget_utils,
):
    """Removes, after the test, the LiteLLM objects that spending as the member leaves behind.

    The project keys are deleted by ``project_admin_setup``; the member's spend customers and the
    child budget objects of the budget group are not. Best effort: never fails the test.
    """
    project_name, group_id, _, _ = project_admin_setup
    _, _, member_id = member_override_ui_setup
    yield
    try:
        categories = AdminProjectBudgetGroupUtils(client).get_group(group_id)[
            "categories"
        ]
    except Exception as e:
        logger.warning(f"Failed to read budget group {group_id}: {e}")
        categories = []
    for category in categories:
        budget_id = category.get("budget_id")
        try:
            lite_llm_budget_utils.delete_project_budget_objects(budget_id, member_id)
        except Exception as e:
            logger.warning(
                f"Failed to delete LiteLLM budget objects of {budget_id}: {e}"
            )
    try:
        lite_llm_budget_utils.delete_override_customers_for_project(
            project_name, member_id
        )
    except Exception as e:
        logger.warning(
            f"Failed to delete spend customers of {member_id} in project {project_name}: {e}"
        )


@pytest.fixture(scope="function")
def platform_budget_id(project_admin_setup, project_admin_setup_client):
    """ID of the 'platform' budget of the project's budget group."""
    _, group_id, _, _ = project_admin_setup
    group = AdminProjectBudgetGroupUtils(project_admin_setup_client).get_group(group_id)
    return AdminProjectBudgetUtils.budget_ids_by_category(group)["platform"]


@pytest.fixture(scope="function")
def personal_budget_user(keycloak_utils, user_utils, lite_llm_budget_utils):
    """A fresh platform admin with no project, built like ``admin_user`` of tests/conftest.py.

    Logged in through the SDK (``user.client``); a new user is created for every test.

    Its only budgets are the personal defaults (platform, cli, premium_models). After the user is
    deleted, the LiteLLM customers that spending on them created are removed, in the order of
    ``_budget_user`` of tests/budgets/conftest.py. Best effort: never fails the test.
    """
    with new_logged_in_user(
        keycloak_utils, user_email("admin"), admin=True, test_budgets=False
    ) as user:
        user_utils.update_admin_user(user.user_id, is_admin=True)
        email = user.email
        yield user
    for customer_id in (
        email,
        f"{email}_{DEFAULT_CLI_BUDGET_ID}",
        f"{email}_{DEFAULT_PREMIUM_BUDGET_ID}",
    ):
        try:
            lite_llm_budget_utils.delete_customer(customer_id)
        except Exception as e:
            logger.warning(f"Failed to delete LiteLLM customer {customer_id}: {e}")


@pytest.fixture(scope="function")
def personal_budget_assistant(personal_budget_user, default_llm):
    """An assistant of ``personal_budget_user`` in its personal project (the e-mail).

    Created with that user's client, as ``user_assistant`` of tests/budgets/conftest.py does, so
    chatting with it is charged to the user's personal platform budget. Deleted after the test,
    best effort.
    """
    assistant_utils = AssistantUtils(personal_budget_user.client)
    assistant = assistant_utils.create_assistant(
        llm_model_type=default_llm.base_name,
        project_name=personal_budget_user.email,
    )
    yield assistant
    try:
        assistant_utils.delete_assistant(assistant)
    except Exception as e:
        logger.warning(f"Failed to delete assistant {assistant.id}: {e}")


@pytest.fixture(autouse=True)
def login(page, project_admin_setup):
    """Override tests/ui/conftest.py login — authenticate as the project-admin user.

    Depends on ``project_admin_setup`` so the project and user are created before the
    browser session is initialised.
    """
    _, _, email, password = project_admin_setup
    login_page = LoginPage(page)
    user = get_client(username=email, password=password).users.about_me()
    frontend_url = CredentialsManager.get_parameter("FRONTEND_URL", "")
    login_page.login_suppressing_popups(email, password, user.user_id, frontend_url)


@pytest.fixture(scope="function")
def two_member_override_ui_ready(
    project_admin_setup,
    admin_project_utils,
    member_override_ui_ready,
    second_platform_user,
):
    """``member_override_ui_ready`` plus a second plain member of the same project.

    Yields:
        tuple: ((email, password, user_id) of the first member, same for the second member).
    """
    project_name = project_admin_setup[0]
    email, password = second_platform_user.email, second_platform_user.password
    user_id = get_client(username=email, password=password).users.about_me().user_id
    admin_project_utils.assign_user_to_project(
        project_name, user_id, is_project_admin=False
    )
    yield member_override_ui_ready, (email, password, user_id)
    try:
        admin_project_utils.remove_user_from_project(project_name, user_id)
    except Exception:
        pass


# How long the enforcement flag may take to show on every backend instance (the default
# of ``AdminProjectBudgetUtils.wait_until_member_override_permitted``).
ENFORCEMENT_PROPAGATION_TIMEOUT = 90.0


@dataclass
class AllocationDataset:
    """Project of the allocation tests: the project admin and two plain members share every
    category budget, set to ``ALLOCATION_PROJECT_LIMITS``, and nobody holds an override."""

    budget_ids: dict
    budget_utils: AdminProjectBudgetUtils
    admin_id: str
    first_email: str
    first_id: str
    second_email: str
    second_id: str


@pytest.fixture(scope="function")
def project_admin_id(project_admin_setup_client):
    """User id of the project admin of ``project_admin_setup``, who is also a project member."""
    return project_admin_setup_client.users.about_me().user_id


@pytest.fixture(scope="function")
def set_budget_group_limits(project_admin_setup, project_admin_setup_client):
    """Factory ``(limits, member_ids) -> {category: budget_id}``: gives the budget group
    explicit hard and soft limits and checks them, and who shares each budget, through the API.

    ``limits`` maps a category to ``(hard, soft)``; the group total becomes the sum of the
    hard limits. ``update_group`` adds the categories the group lacks (as the other tests of
    this folder do); one PUT then sends the body that
    ``AdminProjectBudgetUtils.update_budget_group_category`` builds: ``total_amount`` and, per
    category, ``pct`` and an absolute ``soft_budget``, every category resent so none falls back
    to a default soft percentage. ``member_ids`` are the exact members, the project admin
    included, that must hold an allocation in every category, none of them fixed.
    """
    _, group_id, _, _ = project_admin_setup
    group_utils = AdminProjectBudgetGroupUtils(project_admin_setup_client)
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)

    def _set(limits: dict, member_ids: list) -> dict:
        total = sum(hard for hard, _ in limits.values())
        percentages = {
            category: round(hard / total * 100, 6)
            for category, (hard, _) in limits.items()
        }
        AdminProjectBudgetGroupUtils(get_client()).update_raw(
            group_id,
            {
                "total_amount": total,
                "categories": {
                    category: {"pct": percentages[category], "soft_budget": soft}
                    for category, (_, soft) in limits.items()
                },
            },
        )
        budget_ids = AdminProjectBudgetUtils.budget_ids_by_category(
            group_utils.get_group(group_id)
        )
        for category, (hard, soft) in limits.items():
            budget = budget_utils.get_budget(budget_ids[category])
            assert_that(
                budget["max_budget"],
                close_to(hard, 0.001),
                f"Precondition: the {category} hard limit",
            )
            assert_that(
                budget["soft_budget"],
                close_to(soft, 0.001),
                f"Precondition: the {category} soft limit",
            )
            allocations = budget["member_allocations"]
            assert_that(
                sorted(allocation["user_id"] for allocation in allocations),
                equal_to(sorted(member_ids)),
                f"Precondition: the members sharing the {category} budget",
            )
            assert_that(
                [allocation["allocation_mode"] for allocation in allocations],
                is_not(has_item("fixed")),
                f"Precondition: no {category} allocation may be fixed",
            )
        return budget_ids

    return _set


@pytest.fixture(scope="function")
def set_enforcement(
    project_admin_setup, admin_project_utils, project_admin_setup_client
):
    """Factory ``(enabled, budget_id, user_id)``: switches 'Enforce member spend limits' of the
    project and waits until the API shows the new state.

    ``member_override_ui_setup`` leaves it on, so switch it after the overrides are seeded and
    before the page is opened. The backend instances may see the flag at different times, so
    the factory polls (3 consecutive reads) the displayed hard limit of ``user_id``, a member
    without an override in the ``budget_id`` budget, which at least two members share: with
    enforcement on it is below the project hard limit, with it off it equals it.
    """
    project_name = project_admin_setup[0]
    budget_utils = AdminProjectBudgetUtils(project_admin_setup_client)

    def _shows_state(budget_id, user_id, enabled):
        for _ in range(3):
            budget = budget_utils.get_budget(budget_id)
            allocations = {a["user_id"]: a for a in budget["member_allocations"]}
            at_project_limit = (
                abs(allocations[user_id]["allocated_max_budget"] - budget["max_budget"])
                < 0.005
            )
            if at_project_limit == enabled:
                return False
        return True

    def _set(enabled: bool, budget_id: str, user_id: str) -> None:
        admin_project_utils.set_enforce_member_spend_limits(project_name, enabled)
        shown = poll_until(
            lambda: _shows_state(budget_id, user_id, enabled),
            bool,
            timeout=ENFORCEMENT_PROPAGATION_TIMEOUT,
            interval=2.0,
        )
        assert_that(
            shown,
            is_(True),
            f"The API did not show 'Enforce member spend limits' = {enabled}",
        )

    return _set


@pytest.fixture(scope="function")
def allocation_dataset(
    project_admin_id,
    project_admin_setup_client,
    two_member_override_ui_ready,
    set_budget_group_limits,
):
    """The project admin and two members sharing Platform, CLI and Premium Models budgets with
    explicit limits (``ALLOCATION_PROJECT_LIMITS``) and no override; enforcement is on."""
    (first_email, _, first_id), (second_email, _, second_id) = (
        two_member_override_ui_ready
    )
    budget_ids = set_budget_group_limits(
        ALLOCATION_PROJECT_LIMITS, [project_admin_id, first_id, second_id]
    )
    return AllocationDataset(
        budget_ids=budget_ids,
        budget_utils=AdminProjectBudgetUtils(project_admin_setup_client),
        admin_id=project_admin_id,
        first_email=first_email,
        first_id=first_id,
        second_email=second_email,
        second_id=second_id,
    )
