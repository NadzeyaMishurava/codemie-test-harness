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

"""Datasource schedule edited by another member of the datasource's project.

A shared datasource has one schedule row owned by its project. When a second
project member changes its cron, the row is updated in place: no second row
appears for the datasource, the row keeps its id, name and project, it stays a
project-owned row (the editor gets no personal row), and both members read the
new cron. The scheduler API exposes no owner user, so the row's project
ownership is what the test can check.
"""

import pytest
from codemie_sdk.models.integration import CredentialTypes, IntegrationType
from hamcrest import assert_that, empty, equal_to, has_length

from codemie_test_harness.tests.test_data.datasource_schedule_test_data import (
    datasource_schedule_edit,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.datasource_utils import DataSourceUtils
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.utils.integration_utils import IntegrationUtils
from codemie_test_harness.tests.utils.scheduler_utils import SchedulerUtils

PROJECT_OWNER = "project"
USER_OWNER = "user"


@pytest.fixture
def shared_project(platform_user, second_platform_user, project, user_utils):
    """A project both plain members belong to, without project admin rights.

    The users are requested before ``project`` so they outlive its teardown, which
    unassigns every member before deleting the project.

    A pod that cached a member before the assignment lists no schedules of the project. The
    cache is keyed by token, so each member gets a new one that no pod has cached.
    """
    shared = project()
    for member in (platform_user, second_platform_user):
        user_utils.assign_user_to_project(
            member.user_id, shared.name, is_project_admin=False
        )
        member.client.refresh_token()
    return shared


@pytest.fixture
def schedule_edit():
    return datasource_schedule_edit()


@pytest.fixture
def project_jira_integration(client, shared_project, scoped_integrations):
    """Project-level Jira integration of the shared project, created by the admin client.

    Plain members cannot create PROJECT settings; both members can use the integration.
    """
    return scoped_integrations.create(
        IntegrationUtils(client),
        IntegrationType.PROJECT,
        shared_project.name,
        get_random_name(),
        credential_type=CredentialTypes.JIRA,
        credential_values=CredentialsManager.jira_credentials(),
    )


@pytest.fixture
def shared_jira_datasource(
    platform_user,
    shared_project,
    project_jira_integration,
    jira_seed_issue,
    schedule_edit,
):
    """Jira datasource of platform_user shared with the project, with a schedule.

    Sharing makes the schedule a PROJECT row, which the second member can list.
    The JQL selects the seed issue, so indexing has an issue to fetch.
    """
    datasource_utils = DataSourceUtils(platform_user.client)
    datasource = datasource_utils.create_jira_datasource(
        project_name=shared_project.name,
        setting_id=project_jira_integration.id,
        jql=jira_seed_issue.jql,
        project_space_visible=True,
        cron_expression=schedule_edit.initial_cron,
        timezone=schedule_edit.timezone,
    )
    yield datasource
    datasource_utils.safe_delete_datasource(datasource)


@pytest.mark.scheduler
@pytest.mark.jira
@pytest.mark.requires_capability("retrieval")
@pytest.mark.api
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
def test_edit_datasource_schedule_by_second_member_keeps_one_schedule(
    client,
    platform_user,
    second_platform_user,
    shared_project,
    project_jira_integration,
    shared_jira_datasource,
    schedule_edit,
):
    # @case datasource-reindex-schedule-ownership-switches_TC_001
    # The project scope lists only the rows of projects the caller administers,
    # so project-owned rows are read as the admin; members list their own scope.
    admin_schedulers = SchedulerUtils(client)
    creator_schedulers = SchedulerUtils(platform_user.client)
    editor_schedulers = SchedulerUtils(second_platform_user.client)
    datasource_id = shared_jira_datasource.id

    created_rows = admin_schedulers.list_schedulers_for_resource(
        datasource_id, owner_type=PROJECT_OWNER
    )
    assert_that(
        created_rows,
        has_length(1),
        "A new scheduled shared datasource must have exactly one project-owned schedule row.",
    )
    created = created_rows[0]
    assert_that(
        created.project.name,
        equal_to(shared_project.name),
        "The schedule row must belong to the datasource's project.",
    )
    assert_that(
        created.schedule.cron,
        equal_to(schedule_edit.initial_cron),
        "The schedule row must hold the cron the datasource was created with.",
    )

    # Edit only the cron, as the other member, without a reindex.
    DataSourceUtils(second_platform_user.client).update_jira_datasource(
        datasource_id,
        setting_id=project_jira_integration.id,
        cron_expression=schedule_edit.edited_cron,
        timezone=schedule_edit.timezone,
    )

    for member, schedulers in (
        ("creator", creator_schedulers),
        ("editing member", editor_schedulers),
    ):
        rows = schedulers.list_schedulers_for_resource(datasource_id)
        assert_that(
            rows,
            has_length(1),
            f"The {member} must see one schedule row after the edit, not a second one.",
        )
        row = rows[0]
        assert_that(
            row.id,
            equal_to(created.id),
            f"The {member} must see the original schedule row, updated in place.",
        )
        assert_that(
            (row.name, row.project.name),
            equal_to((created.name, created.project.name)),
            f"The {member} must see the schedule row keep its name and project.",
        )
        assert_that(
            row.schedule.cron,
            equal_to(schedule_edit.edited_cron),
            f"The {member} must see the edited cron on the schedule row.",
        )

    project_owned_rows = admin_schedulers.list_schedulers_for_resource(
        datasource_id, owner_type=PROJECT_OWNER
    )
    assert_that(
        [row.id for row in project_owned_rows],
        equal_to([created.id]),
        "The edit must keep the schedule as its one original project-owned row.",
    )
    assert_that(
        editor_schedulers.list_schedulers_for_resource(
            datasource_id, owner_type=USER_OWNER
        ),
        empty(),
        "The edit must not move the schedule to a personal row of the editing member.",
    )

    stored = platform_user.client.datasources.get(datasource_id)
    assert_that(
        stored.cron_expression,
        equal_to(schedule_edit.edited_cron),
        "The datasource must report the edited cron.",
    )
