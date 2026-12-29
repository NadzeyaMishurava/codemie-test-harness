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

"""Picks the user-lifecycle helper for the current stand and creates disposable users with it.

new_user and new_logged_in_user are context managers: the user exists inside the `with`
block and is deleted on leaving it, also when the block raises. A fixture yields inside the
block; a factory fixture enters one per created user on a contextlib.ExitStack.
"""

import secrets
from contextlib import contextmanager
from functools import cache
from typing import Iterator, NamedTuple, Optional

import requests
from codemie_sdk import CodeMieClient
from hamcrest import assert_that, equal_to

from codemie_test_harness.tests.enums.environment import Environment
from codemie_test_harness.tests.test_data.budget_test_data import AUTOTESTS_BUDGET_IDS
from codemie_test_harness.tests.utils.admin_budget_utils import AdminBudgetUtils
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.utils.keycloak_utils import KeycloakUtils
from codemie_test_harness.tests.utils.local_user_utils import LocalUserUtils
from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)

UserLifecycleUtils = LocalUserUtils | KeycloakUtils


def get_user_lifecycle_utils(client: CodeMieClient) -> UserLifecycleUtils:
    """Helper that creates and deletes test users, chosen by CODEMIE_API_DOMAIN.

    Local IdP (localhost, OSS standalone): LocalUserUtils, through the admin API of `client`,
    which must be a platform admin. Every other stand: KeycloakUtils, through the auth server.
    """
    if EnvironmentResolver.uses_local_auth():
        return LocalUserUtils(client)
    return KeycloakUtils()


def user_email(label: str) -> str:
    """Unique e-mail of a test user: autotest_<label>_<random hex>@email.com."""
    return f"autotest_{label}_{secrets.token_hex(4)}@email.com"


class LoggedInUser(NamedTuple):
    email: str
    password: str
    user_id: str
    client: CodeMieClient


@cache
def _budget_admin_client() -> CodeMieClient:
    return get_client()


def assign_test_budgets(user_id: str) -> None:
    """Assign the user the shared autotests-* budgets (platform, cli, premium_models).

    Preview only (not OSS preview, production or any other stand): there the default budgets
    are too small (0.1 USD) for tests that call an LLM. Goes through the admin of the
    environment settings, since the user itself cannot assign budgets. The budgets are
    stand-level seeds: a missing one fails here with a message that names it.
    """
    if EnvironmentResolver.get_environment() != Environment.PREVIEW:
        return
    try:
        AdminBudgetUtils(_budget_admin_client()).assign_user_budgets(
            user_id, AUTOTESTS_BUDGET_IDS
        )
    except requests.HTTPError as error:
        body = error.response.text if error.response is not None else ""
        raise RuntimeError(
            f"Could not assign budgets {sorted(AUTOTESTS_BUDGET_IDS.values())} to user "
            f"{user_id}; they must exist on the stand: {body}"
        ) from error


@contextmanager
def new_user(
    user_lifecycle: UserLifecycleUtils,
    email: str,
    *,
    admin: bool,
    project_name: Optional[str] = None,
    strict: bool = False,
    external: bool = False,
    personal_project_name: Optional[str] = None,
) -> Iterator[str]:
    """Create the user `email`, yield its password, delete the user on leaving the block.

    `admin` True: a platform admin (create_test_user; `project_name`, default the e-mail,
    is the project the auth server attaches on Keycloak). False: developer role only, no
    platform role (create_platform_user). Nothing logs in here; on Keycloak the backend user
    appears on the first login. A failed deletion is logged, or raised when `strict`.
    `external` True: an external account (create_external_user), which is never an admin.
    `personal_project_name` (plain user only): the spelling of the user's personal project,
    default the e-mail; see KeycloakUtils.create_platform_user.
    """
    if external:
        password = user_lifecycle.create_external_user(email=email)
    elif admin:
        password = user_lifecycle.create_test_user(
            email=email, project_name=project_name or email
        )
    else:
        password = user_lifecycle.create_platform_user(
            email=email, personal_project_name=personal_project_name
        )
    try:
        yield password
    finally:
        try:
            user_lifecycle.delete_user(email)
        except Exception as e:
            if strict:
                raise
            logger.warning(f"Failed to delete user {email}: {e}")


def delete_user_records(
    user_lifecycle: UserLifecycleUtils,
    email: str,
    admin_users,
    user_id: Optional[str],
    *,
    strict: bool = False,
    identity: bool = True,
    kind: str = "user",
) -> None:
    """Delete the backend record of a signed-in user by id, then (when `identity`) the user itself.

    On an auth-server stand `delete_user` removes the identity only, so the record the first
    sign-in created is deleted by id through the admin client (`admin_users`, the UserUtils
    of a platform admin) first. Local auth needs no extra step: its `delete_user` removes the
    backend record. No `user_id` (the sign-in never succeeded) leaves the identity cleanup
    alone. Both steps run even when the first fails; `strict` raises the first failure
    afterwards, otherwise each is logged.
    """
    first_error = None
    steps = []
    if user_id is not None and not isinstance(user_lifecycle, LocalUserUtils):
        steps.append(
            lambda: LocalUserUtils(admin_users.client).delete_user_by_id(user_id)
        )
    if identity:
        steps.append(lambda: user_lifecycle.delete_user(email))
    for step in steps:
        try:
            step()
        except Exception as e:
            first_error = first_error or e
            logger.warning(f"Failed to delete {kind} {email}: {e}")
    if strict and first_error:
        raise first_error


@contextmanager
def new_logged_in_user(
    user_lifecycle: UserLifecycleUtils,
    email: str,
    *,
    admin: bool,
    project_name: Optional[str] = None,
    strict: bool = False,
    admin_users=None,
    test_budgets: bool = True,
    personal_project_name: Optional[str] = None,
) -> Iterator[LoggedInUser]:
    """new_user, logged in: yield a LoggedInUser. The user is deleted even when the login fails.

    `test_budgets` assigns the autotests-* budgets (see assign_test_budgets) right after the
    login. Pass False where the test is about the default or its own budgets.

    The sign-in creates a backend record that `delete_user` does not remove on an auth-server
    stand. Pass `admin_users` (the UserUtils of a platform admin) to delete that record by id
    too; it goes before the identity, and only when the sign-in produced a user id. Without
    it the cleanup is the identity delete alone.
    """
    with new_user(
        user_lifecycle,
        email,
        admin=admin,
        project_name=project_name,
        strict=strict,
        personal_project_name=personal_project_name,
    ) as password:
        user_id = None
        try:
            user_client = get_client(username=email, password=password)
            user_id = user_client.users.about_me().user_id
            if test_budgets:
                assign_test_budgets(user_id)
            yield LoggedInUser(email, password, user_id, user_client)
        finally:
            # Inside new_user's block, so new_user's own identity delete still runs after it.
            if admin_users is not None:
                delete_user_records(
                    user_lifecycle,
                    email,
                    admin_users,
                    user_id,
                    strict=strict,
                    identity=False,
                )


@contextmanager
def new_service_account(
    user_lifecycle: UserLifecycleUtils,
    email: str,
    admin_users,
    *,
    strict: bool = False,
    personal_project: bool = False,
    test_budgets: bool = True,
) -> Iterator[LoggedInUser]:
    """Create a service account, sign it in once, yield a LoggedInUser, delete it on leaving.

    The account has the `service_account` user type from its first sign-in. By default it has no
    personal project, so it belongs to no project until a test assigns one; with
    `personal_project` its own project (named by its e-mail) comes with the first sign-in.
    The first sign-in creates its backend record; `admin_users` (the UserUtils of a platform
    admin) then confirms the stored type, so a test never runs against an account of another
    kind. The account is deleted even when the sign-in or the check fails.

    On an auth-server stand `delete_user` removes the identity only, so the backend record the
    first sign-in created is deleted by id through the admin client first, as the
    orphaned-creator budget fixture does. The id is known only once the sign-in succeeded; a
    partly provisioned account gets the identity cleanup alone. Local auth needs no extra step:
    its `delete_user` removes the backend record. Both steps run even when the first fails;
    `strict` raises the first failure afterwards, otherwise each is logged.
    """
    user_id = None
    try:
        # Inside the try: a failure after the account is created must still reach delete_user.
        password = user_lifecycle.create_platform_user_of_type(
            email, "service_account", personal_project=personal_project
        )
        user_client = get_client(username=email, password=password)
        user_id = user_client.users.about_me().user_id
        assert_that(
            admin_users.get_admin_user(user_id).user_type,
            equal_to("service_account"),
            f"{email} must be stored as a service account",
        )
        if test_budgets:
            assign_test_budgets(user_id)
        yield LoggedInUser(email, password, user_id, user_client)
    finally:
        delete_user_records(
            user_lifecycle,
            email,
            admin_users,
            user_id,
            strict=strict,
            kind="service account",
        )
