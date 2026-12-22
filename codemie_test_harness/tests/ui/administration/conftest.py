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

"""UI fixtures for the administration package.

`login` is overridden so a test can choose the acting platform role through the
`acting_credentials` fixture (indirect parametrization); without it the behaviour is
identical to tests/ui/conftest.py (the default AUTH_USERNAME user).

Users and projects with a default project come from the shared fixtures of tests/conftest.py
(`default_project_member`, `maintainer_user`).
"""

import os
import secrets
from contextlib import ExitStack
from dataclasses import dataclass

import pytest

from codemie_test_harness.tests.test_data.admin_users_order_test_data import (
    PROJECT_MEMBERS,
    SIMILAR_NAMES,
)
from codemie_test_harness.tests.test_data.budget_test_data import (
    DEFAULT_CLI_BUDGET_ID,
    DEFAULT_PREMIUM_BUDGET_ID,
    project_key_alias,
)
from codemie_test_harness.tests.ui.pageobject.administration.assign_budgets_dialog import (
    AssignBudgetsDialog,
    AssignBudgetsDialogListChecks,
    AssignUserBudgetsDialog,
    UserBudgetsEditor,
)
from codemie_test_harness.tests.ui.pageobject.administration.models_management_page import (
    ModelsManagementPage,
)
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.test_data.project_budget_platform_test_data import (
    starting_budget_categories,
)
from codemie_test_harness.tests.utils.admin_project_budget_group_utils import (
    AdminProjectBudgetGroupUtils,
)
from codemie_test_harness.tests.utils.assign_budgets_scene import AssignBudgetsScene
from codemie_test_harness.tests.utils.assistant_utils import AssistantUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.masked_user import MaskedUser
from codemie_test_harness.tests.utils.cli_analytics_api_utils import (
    assert_principal_is,
    assert_roles_are_real,
    assert_stored_roles,
    wait_until_accessible,
)
from codemie_test_harness.tests.utils.cli_classification_utils import (
    wait_until_profile,
)
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    new_logged_in_user,
    new_service_account,
    user_email,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.logger_util import setup_logger
from codemie_test_harness.tests.utils.project_visibility_utils import ProjectFlagUtils
from codemie_test_harness.tests.utils.user_utils import UserUtils

logger = setup_logger(__name__)


@dataclass(frozen=True)
class BulkAssignMembers:
    """Two users listed together under `listed_in`, their default; only `member` is in `target`."""

    member_email: str
    member_id: str
    second_email: str
    second_id: str
    listed_in: str
    target: str


@pytest.fixture
def bulk_assign_members(second_platform_user, default_project_member, user_utils):
    """default_project_member and second_platform_user, both members of the member's project_b
    with it as their default (so a project filter on it lists both); the target project_a has
    only the member.

    second_platform_user is set up first, so the projects (and its membership) are deleted
    before the user is.
    """
    member = default_project_member
    second = second_platform_user
    user_utils.assign_user_to_project(second.user_id, member.project_b)
    user_utils.set_default_project(member.user_id, member.project_b)
    user_utils.set_default_project(second.user_id, member.project_b)
    return BulkAssignMembers(
        member_email=member.email,
        member_id=member.user_id,
        second_email=second.email,
        second_id=second.user_id,
        listed_in=member.project_b,
        target=member.project_a,
    )


@pytest.fixture
def extra_project(request, admin_utils, project_utils):
    """A project the member is not part of yet (for the Add project dialog)."""
    name = get_random_name()
    admin_utils.create_project(name)
    request.addfinalizer(
        lambda: project_utils.delete_project_with_all_members_quietly(name)
    )
    return name


def _project_member_credentials(request, is_project_admin):
    """(email, password) of a plain platform user assigned to `ownership_project`.

    The user is unassigned and deleted before the project is torn down.
    """
    keycloak_utils = request.getfixturevalue("keycloak_utils")
    project_utils = request.getfixturevalue("project_utils")
    user_utils = request.getfixturevalue("user_utils")
    project = request.getfixturevalue("ownership_project")

    # acting_credentials returns rather than yields, so the user's cleanup goes to a finalizer.
    cleanup = ExitStack()
    request.addfinalizer(cleanup.close)
    user = cleanup.enter_context(
        new_logged_in_user(
            keycloak_utils, user_email("member"), admin=False, admin_users=user_utils
        )
    )
    project_utils.assign_user_to_project(
        project.name, user.user_id, is_project_admin=is_project_admin
    )

    @cleanup.callback
    def _unassign():
        try:
            project_utils.remove_user_from_project(project.name, user.user_id)
        except Exception as e:
            logger.warning(f"Failed to unassign {user.email} from {project.name}: {e}")

    return user.email, user.password


def _unassign_quietly(project_utils, project_name, user):
    try:
        project_utils.remove_user_from_project(project_name, user.user_id)
    except Exception as e:
        logger.warning(f"Failed to unassign {user.email} from {project_name}: {e}")


@pytest.fixture
def project_service_account(
    keycloak_utils, user_utils, project_utils, ownership_project
):
    """A fresh service account that is a plain member of `ownership_project`.

    Unassigned and deleted before the project is torn down.
    """
    with new_service_account(keycloak_utils, user_email("svc"), user_utils) as account:
        project_utils.assign_user_to_project(
            ownership_project.name, account.user_id, is_project_admin=False
        )
        yield account
        _unassign_quietly(project_utils, ownership_project.name, account)


@pytest.fixture
def project_regular_member(
    keycloak_utils, user_utils, project_utils, ownership_project
):
    """A fresh regular user that is a plain member of `ownership_project`.

    Unassigned and deleted before the project is torn down.
    """
    with new_logged_in_user(
        keycloak_utils, user_email("regular"), admin=False, admin_users=user_utils
    ) as member:
        project_utils.assign_user_to_project(
            ownership_project.name, member.user_id, is_project_admin=False
        )
        yield member
        _unassign_quietly(project_utils, ownership_project.name, member)


@pytest.fixture
def project_with_ordered_members(ordered_users, project, project_utils):
    """(project name, OrderedUsers): a project the users of PROJECT_MEMBERS are assigned to.

    `ordered_users` is requested first, so the project is deleted before its users are.
    """
    users = ordered_users(PROJECT_MEMBERS)
    created = project()
    for user in users.users:
        project_utils.assign_user_to_project(
            created.name, user.id, is_project_admin=False
        )
        project_utils.wait_for_project_member(created.name, user.id)
    return created.name, users


@pytest.fixture
def project_with_similar_named_members(ordered_users, project, project_utils):
    """(project name, OrderedUsers): a project the users of SIMILAR_NAMES (display names
    `Similar`, `Similar 2`, `Similar12`) are assigned to as plain members.

    `ordered_users` is requested first, so the project is deleted before its users are.
    """
    users = ordered_users(SIMILAR_NAMES)
    created = project()
    for user in users.users:
        project_utils.assign_user_to_project(
            created.name, user.id, is_project_admin=False
        )
        project_utils.wait_for_project_member(created.name, user.id)
    return created.name, users


@pytest.fixture
def acting_credentials(request):
    """(username, password) the browser logs in with. Override via indirect parametrization.

    Roles: admin (default), admin_user (a fresh platform admin that is not a maintainer),
    maintainer, auditor, plain_user (the configured AUTH_USERNAME_DEFAULT account),
    platform_user (a fresh user with no platform role), plus two project-scoped roles that
    create a fresh user in `ownership_project`: project_admin_member, plain_member.
    """
    role = getattr(request, "param", "admin")
    if role == "admin_user":
        admin = request.getfixturevalue("admin_user")
        return admin.email, admin.password, admin.user_id
    if role == "platform_user":
        user = request.getfixturevalue("platform_user")
        return user.email, user.password, user.user_id
    if role == "cli_auditor":
        request.getfixturevalue("verified_auditor_client")  # asserts the role is real
        auditor = request.getfixturevalue("auditor_user")
        return auditor.email, auditor.password, auditor.user_id
    if role == "cli_mixed_access_admin":
        return request.getfixturevalue("mixed_access_admin").credentials
    if role.startswith("cli_"):
        return request.getfixturevalue("cli_ui_world").credentials[role]
    if role == "project_admin_member":
        return _project_member_credentials(request, is_project_admin=True)
    if role == "plain_member":
        return _project_member_credentials(request, is_project_admin=False)
    if role == "maintainer":
        maintainer = request.getfixturevalue("maintainer_user")
        return maintainer.email, maintainer.password
    if role == "auditor":
        # Existing user-management tests retain their configured auditor. CLI Analytics
        # uses cli_auditor above, with a separately provisioned and verified account.
        return (
            CredentialsManager.get_parameter("AUDITOR_USERNAME"),
            CredentialsManager.get_parameter("AUDITOR_PASSWORD"),
        )
    if role == "plain_user":
        return (
            CredentialsManager.get_parameter("AUTH_USERNAME_DEFAULT"),
            CredentialsManager.get_parameter("AUTH_PASSWORD_DEFAULT"),
        )
    return (
        CredentialsManager.get_parameter("AUTH_USERNAME"),
        CredentialsManager.get_parameter("AUTH_PASSWORD"),
    )


@pytest.fixture(autouse=True)
def login(page, acting_credentials):
    """Override tests/ui/conftest.py login — authenticate as the requested role."""
    username, password, *known_user_id = acting_credentials
    # a role whose user id is known from fixture set-up (3-tuple) logs in once, in the browser
    user_id = (
        known_user_id[0]
        if known_user_id
        else get_client(username=username, password=password).users.about_me().user_id
    )
    LoginPage(page).login_suppressing_popups(
        username,
        password,
        user_id,
        os.getenv("FRONTEND_URL", ""),
    )


@dataclass
class CliAnalyticsUiWorld:
    """Projects and role users the CLI Analytics UI tests of one module share."""

    target: str  # administered by project_admin, member belongs to it
    other: str  # administered by other_project_admin only
    personal: str  # personal project of the unrelated user
    credentials: dict  # role -> (email, password, user_id)
    own_project: dict  # role -> a project that role sees in the list


@pytest.fixture(scope="module")
def cli_ui_world(keycloak_utils, user_utils, admin_utils, project_utils, client):
    """Projects `target` and `other` and one account per role, created once per module (and per
    xdist worker) so the browser logs in once per test. Real roles are asserted before any
    grant: an unrelated user must get 404 (ENV=local makes everyone a global admin), the
    maintainer holds the maintainer flag only."""
    names = [get_random_name() for _ in range(2)]
    with ExitStack() as cleanup:
        accounts = {
            role: cleanup.enter_context(
                new_logged_in_user(keycloak_utils, user_email(label), admin=False)
            )
            for role, label in (
                ("cli_maintainer", "uimaint"),
                ("cli_project_admin", "uipa"),
                ("cli_other_project_admin", "uipa2"),
                ("cli_member", "uimember"),
                ("cli_unrelated_user", "uiunrelated"),
            )
        }
        # Registered after the users, so it runs first: projects, then users.
        for name in names:
            cleanup.callback(
                project_utils.delete_project_with_all_members_quietly, name
            )
        for name in names:
            admin_utils.create_project(name)
        assert_roles_are_real(accounts["cli_unrelated_user"].client, names[0])
        maintainer = accounts["cli_maintainer"]
        user_utils.update_admin_user(maintainer.user_id, is_maintainer=True)
        UserUtils(maintainer.client).wait_until_user_management_effective()
        assert_principal_is(maintainer.client, maintainer.email)
        # the backend stores is_admin=true for every maintainer ("maintainer implies admin")
        assert_stored_roles(
            user_utils, maintainer.user_id, is_maintainer=True, is_admin=True
        )
        for role in ("cli_project_admin", "cli_other_project_admin", "cli_member"):
            assert_stored_roles(
                user_utils, accounts[role].user_id, is_maintainer=False, is_admin=False
            )
        user_utils.assign_user_to_project(
            accounts["cli_project_admin"].user_id, names[0], is_project_admin=True
        )
        user_utils.assign_user_to_project(
            accounts["cli_other_project_admin"].user_id, names[1], is_project_admin=True
        )
        user_utils.assign_user_to_project(accounts["cli_member"].user_id, names[0])
        wait_until_accessible(accounts["cli_project_admin"].client, names[:1])
        wait_until_accessible(accounts["cli_other_project_admin"].client, names[1:])
        wait_until_accessible(accounts["cli_member"].client, names[:1])
        credentials = {
            role: (a.email, a.password, a.user_id) for role, a in accounts.items()
        }
        credentials["cli_global_admin"] = (
            CredentialsManager.get_parameter("AUTH_USERNAME"),
            CredentialsManager.get_parameter("AUTH_PASSWORD"),
            client.users.about_me().user_id,
        )
        personal = accounts["cli_unrelated_user"].email
        yield CliAnalyticsUiWorld(
            target=names[0],
            other=names[1],
            personal=personal,
            credentials=credentials,
            own_project={
                "cli_global_admin": names[0],
                "cli_maintainer": names[0],
                "cli_project_admin": names[0],
                "cli_other_project_admin": names[1],
                "cli_member": names[0],
                "cli_unrelated_user": personal,
            },
        )


@dataclass(frozen=True)
class MixedAccessAdmin:
    """A fresh user without a platform role who administers one project and is only a plain
    member of another one."""

    credentials: tuple  # (email, password, user_id)
    administered: str
    member_only: str


@pytest.fixture
def mixed_access_admin(keycloak_utils, user_utils, admin_utils, project_utils):
    """A fresh project admin of `administered` who is a plain member of `member_only`, both
    projects fresh too, so the module-scoped `cli_ui_world` keeps its roles. The projects are
    deleted before the user."""
    names = [get_random_name() for _ in range(2)]
    with ExitStack() as cleanup:
        user = cleanup.enter_context(
            new_logged_in_user(keycloak_utils, user_email("uimixed"), admin=False)
        )
        # Registered after the user, so it runs first: projects, then the user.
        for name in names:
            cleanup.callback(
                project_utils.delete_project_with_all_members_quietly, name
            )
        for name in names:
            admin_utils.create_project(name)
        user_utils.assign_user_to_project(user.user_id, names[0], is_project_admin=True)
        user_utils.assign_user_to_project(user.user_id, names[1])
        wait_until_accessible(user.client, names)
        # The admin grant decides whether the list shows the column and the status of the row.
        wait_until_profile(
            user.client,
            lambda profile: names[0] in profile["applications_admin"],
            f"the project admin grant on {names[0]}",
        )
        yield MixedAccessAdmin(
            credentials=(user.email, user.password, user.user_id),
            administered=names[0],
            member_only=names[1],
        )


@pytest.fixture
def own_project(request, cli_ui_world):
    """A project the acting role sees in the list (positive control for absence checks)."""
    return cli_ui_world.own_project[request.node.callspec.params["acting_credentials"]]


@pytest.fixture
def project_flag_api(client):
    """Raw project reads and flag writes as the harness admin."""
    return ProjectFlagUtils(client)


@pytest.fixture
def budget_group_utils(client):
    """AdminProjectBudgetGroupUtils for reading back what the budget popup saved."""
    return AdminProjectBudgetGroupUtils(client)


@pytest.fixture
def project_with_distributed_budget(
    project_utils, admin_project_budget_utils, lite_llm_budget_utils
):
    """Project with a 1000 budget group split Platform 300 / CLI 600 / Premium Models 100.

    Yields:
        tuple: (project_name, group_id).

    Teardown deletes the LiteLLM keys of all 3 categories (the popup can move budget
    to any of them), the budget group and the project.
    """
    project = project_utils.create_project(
        name=get_random_name(),
        description="autotest platform minimum budget project",
    )
    group_id = None
    try:
        group = admin_project_budget_utils.create_budget_group(
            project_name=project.name,
            name=f"autotest-pm-{secrets.token_hex(4)}",
            categories=starting_budget_categories().categories,
        )
        group_id = group["group_id"]
    except Exception:
        project_utils.delete_project_cascade_quietly(project.name)
        raise

    yield project.name, group_id

    for category in ("platform", "cli", "premium_models"):
        try:
            lite_llm_budget_utils.delete_key_by_alias(
                project_key_alias(project.name, category)
            )
        except Exception as e:
            logger.warning(
                f"Failed to delete LiteLLM key for project {project.name} "
                f"category {category}: {e}"
            )
    try:
        admin_project_budget_utils.delete_budget_group(group_id)
    except Exception:
        pass
    project_utils.delete_project_cascade_quietly(project.name)


@pytest.fixture(scope="function")
def disposable_project(project_utils):
    """Create a plain disposable project (no budget group) — the API caller
    becomes its admin, which is all that's required for the Overview tab's
    Budgets/Integrations tabs and summary cards to render (confirmed via live
    inspection: no budget needed). Keeping this separate from a budgeted project
    avoids the hidden LiteLLM integration that budget group creation auto-adds,
    which would otherwise inflate integration counts.
    """
    created = []

    def _make():
        proj = project_utils.create_project(
            name=get_random_name(),
            description="autotest overview summary project (no budget)",
        )
        created.append(proj.name)
        return proj

    yield _make

    for project_name in created:
        project_utils.delete_project_cascade_quietly(project_name)


@pytest.fixture
def budget_and_expected_display(request, admin_budget_utils):
    """Indirect-parametrized: ``(budget dict, expected 'Created By' text)`` for one
    missing-creator state (budget-created-by-column_TC_003).

    ``request.param`` is ``"system"`` or ``"unresolved"``. ``orphaned_creator_budget``
    (tests/conftest.py) is requested lazily, only for the ``"unresolved"`` state.
    """
    if request.param == "system":
        return admin_budget_utils.find_preconfigured_budget(), "System"
    budget_id = request.getfixturevalue("orphaned_creator_budget")
    return admin_budget_utils.get_budget(budget_id), "—"


@pytest.fixture
def spending_user(keycloak_utils, user_utils, lite_llm_budget_utils):
    """A fresh platform admin that creates projects and spends in them, never the user the
    browser is signed in as; yields a LoggedInUser (``client``, ``email``).

    Built like ``personal_budget_user`` of tests/ui/budgets/conftest.py. After the user is
    deleted, the LiteLLM customers its spending created are removed, best effort.
    """
    with new_logged_in_user(
        keycloak_utils, user_email("budget"), admin=True, admin_users=user_utils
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


@pytest.fixture
def spending_assistant(spending_user, default_llm):
    """Factory ``(project_name) -> (assistant, assistant_utils)`` of ``spending_user``.

    Chatting with the assistant is charged to the user's budget in that project. A project
    delete removes its assistants, so a failed assistant delete only logs.
    """
    assistant_utils = AssistantUtils(spending_user.client)
    created = []

    def _create(project_name: str):
        assistant = assistant_utils.create_assistant(
            llm_model_type=default_llm.base_name, project_name=project_name
        )
        created.append(assistant)
        return assistant, assistant_utils

    yield _create

    for assistant in created:
        try:
            assistant_utils.delete_assistant(assistant)
        except Exception as e:
            logger.warning(f"Failed to delete assistant {assistant.id}: {e}")


@pytest.fixture
def discard_staged_model_changes(page):
    """Discard the status edits a Model management test staged but never applied."""
    yield
    ModelsManagementPage(page).discard_staged_changes()


@pytest.fixture
def assign_budgets_scene(
    keycloak_utils, user_utils, maintainer_client, lite_llm_budget_utils
):
    """Disposable users and budgets for the Assign Budgets dialog (`AssignBudgetsScene`).

    The users' budgets are cleared and the users removed first, then the budgets are deleted.
    """
    scene = AssignBudgetsScene(
        keycloak_utils, user_utils, maintainer_client, lite_llm_budget_utils
    )
    yield scene
    scene.cleanup()


@pytest.fixture
def assign_budgets_dialog(page):
    """The bulk 'Assign Budgets' dialog page object; its budgets-request interception is
    removed after the test, held requests are sent on."""
    dialog = AssignBudgetsDialog(page)
    yield dialog
    dialog.stop_intercepting()


@pytest.fixture
def assign_user_budgets_dialog(page):
    """The single-user 'Assign budgets' dialog page object (Users management row action);
    its budgets-request interception, when set, is removed after the test."""
    dialog = AssignUserBudgetsDialog(page)
    yield dialog
    dialog.stop_intercepting()


@pytest.fixture
def user_budgets_editor(page):
    """The 'Budget assignments' section of the User Details dialog; its budgets-request
    interception, when set, is removed after the test."""
    editor = UserBudgetsEditor(page)
    yield editor
    editor.stop_intercepting()


@pytest.fixture
def assign_budgets_dialog_list_checks(page):
    """The bulk dialog with list checks and interception cleanup."""
    dialog = AssignBudgetsDialogListChecks(page)
    yield dialog
    dialog.stop_intercepting()


@pytest.fixture
def plain_ui_user(platform_user):
    """The fresh no-role user a `acting_credentials` = "platform_user" test is signed in as,
    with a representation that hides the credentials (a failing test prints its arguments)."""
    return MaskedUser(platform_user)
