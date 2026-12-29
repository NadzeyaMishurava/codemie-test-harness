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

"""A fresh platform admin with two projects of its own, for tests that act as a user.

A test that chats, runs workflows, deletes "all my conversations" or compares per-user
analytics totals changes or reads state that belongs to whoever runs it. As the shared
harness account it collides with every test that runs as that account on another xdist
worker; as an IsolatedUser it sees only its own traffic. isolated_user_session creates the
user and its projects, and removes them on leaving the block, also when the block raises.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

from codemie_sdk import CodeMieClient
from codemie_sdk.models.integration import IntegrationType

from codemie_test_harness.tests.utils.analytics_utils import AnalyticsUtils
from codemie_test_harness.tests.utils.assistant_utils import AssistantUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.conversation_utils import ConversationUtils
from codemie_test_harness.tests.utils.datasource_utils import DataSourceUtils
from codemie_test_harness.tests.utils.integration_utils import IntegrationUtils
from codemie_test_harness.tests.utils.logger_util import setup_logger
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    UserLifecycleUtils,
    new_logged_in_user,
    user_email,
)
from codemie_test_harness.tests.utils.user_utils import UserUtils
from codemie_test_harness.tests.utils.workflow_utils import WorkflowUtils

logger = setup_logger(__name__)

TEARDOWN = "isolated_user teardown"
PROJECT_COUNT = 2
INTEGRATIONS_PER_PAGE = 200


@dataclass(frozen=True)
class IsolatedUser:
    """A fresh platform admin and the helpers bound to its own client.

    project_a is the default project for anything a test creates; project_b is a second
    project of the same user, for "created in another project" cases. The password lets a
    UI test sign in as this user; integration_utils and datasource_utils act as this user,
    for the integrations a tool or datasource of this user resolves.
    """

    client: CodeMieClient
    user_id: str
    email: str
    password: str
    project_a: str
    project_b: str
    assistant_utils: AssistantUtils
    workflow_utils: WorkflowUtils
    conversation_utils: ConversationUtils
    analytics_utils: AnalyticsUtils
    integration_utils: IntegrationUtils
    datasource_utils: DataSourceUtils


def _list_user_integrations(integration_utils: IntegrationUtils) -> list:
    """Every user-scope integration the user can see, read page by page.

    The list includes global integrations of other users, so on a busy stand this user's
    own rows can be past the first page.
    """
    rows: list = []
    page = 0
    while True:
        chunk = integration_utils.list_integrations(
            IntegrationType.USER, page=page, per_page=INTEGRATIONS_PER_PAGE
        )
        rows.extend(chunk)
        if len(chunk) < INTEGRATIONS_PER_PAGE:
            return rows
        page += 1


def _remove_integrations(
    user_client: CodeMieClient, user_id: str, projects: list[str]
) -> None:
    """Delete the project integrations of each project, then the user's own integrations.

    delete_project_cascade leaves integrations behind, so they go first. Only user-scope
    integrations whose user_id (the owner) is this user's are deleted, so the teardown
    never removes another user's integration even if the list returns one. A failure is
    logged, so the rest of the teardown still runs.
    """
    user_project_utils = ProjectUtils(user_client)
    for project in projects:
        try:
            user_project_utils.remove_all_project_integrations(project)
        except Exception as e:
            logger.warning(f"{TEARDOWN}: integrations of project {project}: {e}")
    integration_utils = IntegrationUtils(user_client)
    try:
        own_integrations = _list_user_integrations(integration_utils)
    except Exception as e:
        logger.warning(f"{TEARDOWN}: listing user integrations: {e}")
        return
    for integration in own_integrations:
        if integration.user_id != user_id:
            continue
        try:
            integration_utils.delete_integration(integration)
        except Exception as e:
            logger.warning(f"{TEARDOWN}: user integration {integration.id}: {e}")


@contextmanager
def isolated_user_session(
    user_lifecycle: UserLifecycleUtils,
    admin_user_utils: UserUtils,
    admin_project_utils: ProjectUtils,
) -> Iterator[IsolatedUser]:
    """Create an IsolatedUser, yield it, then remove everything it owns and the user.

    The user is a platform admin built like admin_user in tests/conftest.py: created with
    the admin role, promoted by the harness admin (admin_user_utils), and yielded only once
    the role is active on every backend replica. It creates its two projects itself, so it
    is their creator and a member of both.

    Teardown order: the user's conversations, the project integrations of each project, the user-scope and global
    integrations this user owns, each project with everything scoped to it (as the harness
    admin, admin_project_utils), and last the user, with its backend record on an auth-server stand. Tests get a client logged in after the
    projects exist, so its token carries both memberships.
    """
    with new_logged_in_user(
        user_lifecycle,
        user_email("isolated"),
        admin=True,
        admin_users=admin_user_utils,
    ) as user:
        admin_user_utils.update_admin_user(user.user_id, is_admin=True)
        UserUtils(user.client).wait_until_user_management_effective()
        user_project_utils = ProjectUtils(user.client)
        projects: list[str] = []
        user_client = user.client
        try:
            for _ in range(PROJECT_COUNT):
                name = get_random_name()
                user_project_utils.create_project(name=name)
                projects.append(name)
            user_client = get_client(username=user.email, password=user.password)
            yield IsolatedUser(
                client=user_client,
                user_id=user.user_id,
                email=user.email,
                password=user.password,
                project_a=projects[0],
                project_b=projects[1],
                assistant_utils=AssistantUtils(user_client),
                workflow_utils=WorkflowUtils(user_client),
                conversation_utils=ConversationUtils(user_client),
                analytics_utils=AnalyticsUtils(user_client),
                integration_utils=IntegrationUtils(user_client),
                datasource_utils=DataSourceUtils(user_client),
            )
        finally:
            try:
                ConversationUtils(user_client).delete_all_conversations()
            except Exception as e:
                logger.warning(f"{TEARDOWN}: conversations: {e}")
            _remove_integrations(user_client, user.user_id, projects)
            for project in projects:
                try:
                    admin_project_utils.delete_project_cascade(project)
                except Exception as e:
                    logger.warning(f"{TEARDOWN}: project {project}: {e}")
