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

"""Fixtures for activity events tests."""

import contextlib
import secrets
from dataclasses import dataclass
from typing import Dict, List

import pytest
from hamcrest import assert_that, has_items
from codemie_sdk.models.activity_event import ActivityEventListItem

from codemie_test_harness.tests.utils.activity_utils import ActivityUtils
from codemie_test_harness.tests.utils.admin_budget_utils import AdminBudgetUtils
from codemie_test_harness.tests.utils.admin_project_budget_utils import (
    AdminProjectBudgetUtils,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    get_user_lifecycle_utils,
)
from codemie_test_harness.tests.test_data.activity_retention_test_data import (
    DEFAULT_RETENTION_DAYS,
    DEFAULT_RETENTION_DOMAINS,
    EXPIRED_AFTER_DAYS,
    LONG_RETENTION_DOMAINS,
    NEAR_LIMIT_FROM_DAYS,
    days_ago,
)
from codemie_test_harness.tests.test_data.budget_test_data import (
    project_key_alias,
)
from codemie_test_harness.tests.test_data.project_activity_test_data import (
    ADMIN_UPDATES,
    ASSISTANT_GRANT_ADDED,
    ASSISTANT_GRANT_REMOVED,
)
from codemie_test_harness.tests.utils.base_utils import poll_until


@pytest.fixture(scope="session")
def maintainer_client():
    """Session-scoped CodeMieClient authenticated with maintainer credentials.

    AUTH_USERNAME / AUTH_PASSWORD in .env are the maintainer-role user.
    """
    return get_client(
        username=CredentialsManager.get_parameter("AUTH_USERNAME"),
        password=CredentialsManager.get_parameter("AUTH_PASSWORD"),
    )


@pytest.fixture(scope="session")
def activity_utils(maintainer_client):
    """ActivityUtils wrapping the session-scoped maintainer client."""
    return ActivityUtils(maintainer_client)


@pytest.fixture(scope="session")
def activity_project(maintainer_client):
    """Session-scoped project for activity event tests.

    Creates one project at session start and deletes it on teardown.
    Yields the project name (str).
    """
    project_utils = ProjectUtils(maintainer_client)
    name = get_random_name()
    project_utils.create_project(name)
    yield name
    try:
        project_utils.delete_project_cascade(name)
    except Exception:
        pass


@pytest.fixture(scope="session")
def keycloak_utils(maintainer_client):
    """Session-scoped user-lifecycle helper.

    Same choice as the root fixture (by domain), but local-IdP users are created
    through the maintainer client.
    """
    return get_user_lifecycle_utils(maintainer_client)


@pytest.fixture(scope="session")
def project_utils(maintainer_client):
    """Session-scoped ProjectUtils wrapping the maintainer client."""
    return ProjectUtils(maintainer_client)


@pytest.fixture(scope="session")
def admin_budget_utils(maintainer_client):
    """Session-scoped AdminBudgetUtils wrapping the maintainer client."""
    return AdminBudgetUtils(maintainer_client)


@pytest.fixture(scope="session")
def admin_project_budget_utils(maintainer_client):
    """Session-scoped AdminProjectBudgetUtils wrapping the maintainer client."""
    return AdminProjectBudgetUtils(maintainer_client)


@pytest.fixture
def disposable_budget(manual_budgets):
    """Function-scoped platform budget; ``manual_budgets`` deletes it after the test."""
    return manual_budgets.create()["budget_id"]


@pytest.fixture
def disposable_project_budget(
    admin_project_budget_utils, lite_llm_budget_utils, activity_project
):
    """Function-scoped project budget group tied to activity_project; deleted after each test."""
    admin_project_budget_utils.cleanup_active_budget_groups(activity_project)
    group_response = admin_project_budget_utils.create_budget_group(
        activity_project, name=f"autotest-pb-{secrets.token_hex(4)}"
    )
    group_id = group_response["group_id"]
    budget_id = admin_project_budget_utils.budget_ids_by_category(group_response)[
        "platform"
    ]
    yield budget_id
    admin_project_budget_utils.delete_budget_group(group_id)
    lite_llm_budget_utils.delete_key_by_alias(
        project_key_alias(activity_project, "platform")
    )


@dataclass(frozen=True)
class TrailProject:
    name: str
    instance_id: str
    """``project_instance_id`` of the project detail; the project trail is addressed by it."""


@pytest.fixture
def trail_project(project_utils):
    """A fresh shared project created by the maintainer, deleted after the test.

    The project may already be deleted by the test itself; its activity events stay.
    """
    name = get_random_name()
    project_utils.create_project(name, description="Activity trail test")
    detail = project_utils.get_project_detail(name)
    yield TrailProject(name=name, instance_id=str(detail.project_instance_id))
    with contextlib.suppress(Exception):
        project_utils.delete_project_cascade(name)


@pytest.fixture
def trail_project_admin(trail_project, platform_user, project_utils):
    """platform_user, made administrator of trail_project; unassigned again on teardown."""
    project_utils.assign_user_to_project(
        trail_project.name, platform_user.user_id, is_project_admin=True
    )
    yield platform_user
    with contextlib.suppress(Exception):
        project_utils.remove_user_from_project(
            trail_project.name, platform_user.user_id
        )


@pytest.fixture
def trail_project_member(trail_project, platform_user, project_utils):
    """platform_user, a plain member (not administrator) of trail_project."""
    project_utils.assign_user_to_project(
        trail_project.name, platform_user.user_id, is_project_admin=False
    )
    yield platform_user
    with contextlib.suppress(Exception):
        project_utils.remove_user_from_project(
            trail_project.name, platform_user.user_id
        )


@pytest.fixture
def fresh_maintainer_client(maintainer_user):
    """A login of maintainer_user made after the maintainer flag was set.

    Unlike the session ``maintainer_client`` this user is not a member of any test project.
    """
    return get_client(username=maintainer_user.email, password=maintainer_user.password)


@dataclass(frozen=True)
class PopulatedTrail:
    project: TrailProject
    admin_user_id: str
    """Project administrator who made ADMIN_UPDATES of the project's updates."""
    events: List[ActivityEventListItem]
    """The whole trail read as maintainer, newest first."""


@pytest.fixture
def populated_trail(trail_project, trail_project_admin, project_utils, activity_utils):
    """A project whose trail has events of two actors in project_management and user_management.

    The maintainer creates the project, assigns the administrator, updates the description
    twice and turns member spend enforcement on; the administrator updates the description
    ADMIN_UPDATES times. Project categories: Settings, Members and Budget.
    """
    name = trail_project.name
    project_utils.update_project(name, description="Maintainer update 1")
    project_utils.update_project(name, description="Maintainer update 2")
    project_utils.set_enforce_member_spend_limits(name, True)
    admin_projects = ProjectUtils(trail_project_admin.client)
    for number in range(1, ADMIN_UPDATES + 1):
        admin_projects.update_project(name, description=f"Admin update {number}")
    return PopulatedTrail(
        project=trail_project,
        admin_user_id=trail_project_admin.user_id,
        events=activity_utils.list_all_project_events(trail_project.instance_id),
    )


@dataclass(frozen=True)
class AssistantGrantTrail:
    project: TrailProject
    assistant_id: str
    assistant_name: str
    owner_id: str
    """User who owns the assistant and made both changes."""
    grantee_id: str
    events: List[ActivityEventListItem]
    """The assistant events of the project trail, newest first."""


@pytest.fixture
def assistant_grant_trail(
    trail_project,
    second_platform_user,
    assistant_factory,
    client,
    activity_utils,
):
    """A fresh project whose trail holds one assistant grant followed by its revoke.

    The assistant is created in the project, shared with a second user and the share is
    revoked again. Each test gets its own project, so the trail holds no other assistant.
    """
    assistant = assistant_factory.create(project_name=trail_project.name)
    grantee_id = second_platform_user.user_id
    client.assistants.share(assistant.id, [grantee_id])
    client.assistants.revoke_share(assistant.id, [grantee_id])

    def read_assistant_events():
        return activity_utils.list_all_project_events(
            trail_project.instance_id, domain=["assistant"]
        )

    # Activity events are written asynchronously, so wait until both are readable.
    events = poll_until(
        read_assistant_events,
        lambda found: {ASSISTANT_GRANT_ADDED, ASSISTANT_GRANT_REMOVED}
        <= {event.event_type for event in found},
        timeout=20.0,
    )
    assert_that(
        {event.event_type for event in events},
        has_items(ASSISTANT_GRANT_ADDED, ASSISTANT_GRANT_REMOVED),
        "both assistant events should be readable in the project trail",
    )
    return AssistantGrantTrail(
        project=trail_project,
        assistant_id=assistant.id,
        assistant_name=assistant.name,
        owner_id=client.users.about_me().user_id,
        grantee_id=grantee_id,
        events=events,
    )


@pytest.fixture
def direct_project_budget(
    admin_project_budget_utils, lite_llm_budget_utils, trail_project
):
    """A single platform budget created directly for trail_project, deleted after the test.

    Yields the created budget as returned by the admin API.
    """
    budget = admin_project_budget_utils.create_project_budget(
        trail_project.name, f"autotest-pbd-{secrets.token_hex(4)}"
    )
    yield budget
    try:
        admin_project_budget_utils.delete_project_budget(budget["budget_id"])
    finally:
        with contextlib.suppress(Exception):
            lite_llm_budget_utils.delete_key_by_alias(
                project_key_alias(trail_project.name, "platform")
            )


@dataclass(frozen=True)
class RetentionSnapshot:
    """What the global log holds beyond the default retention period."""

    long_retention_totals: Dict[str, int]
    """Records older than EXPIRED_AFTER_DAYS of each long-retention group."""
    expired_records: Dict[str, str]
    """Total and oldest record of each default-retention group that still holds records
    older than EXPIRED_AFTER_DAYS; empty when the purge works."""


@pytest.fixture
def retention_snapshot(activity_utils):
    """Read-only look at the old records of the stand, one event per request.

    Skips off preview, before any request: the retention settings are unknown there.
    An expired record of a default-retention group is conclusive, so it is read first and
    never skipped over. Only when there is none does the fixture skip for a stand that
    cannot prove anything: it has no old record of a long-retention group, or no record of
    a default-retention group is close enough to its limit for a stopped purge to show.
    """
    if not EnvironmentResolver.is_preview():
        pytest.skip(
            "not applicable: only preview is known to use the default retention"
        )

    expired_before = days_ago(EXPIRED_AFTER_DAYS)
    expired_records = {}
    for domain in DEFAULT_RETENTION_DOMAINS:
        expired = activity_utils.list_activity_events(
            domain=[domain], to_dt=expired_before, sort_dir="asc", limit=1
        )
        if expired.pagination.total:
            oldest = expired.data[0]
            expired_records[domain] = (
                f"{expired.pagination.total} record(s), oldest {oldest.event_type} "
                f"{oldest.id} of {oldest.created_at}"
            )

    long_retention_totals = {
        domain: activity_utils.list_activity_events(
            domain=[domain], to_dt=expired_before, limit=1
        ).pagination.total
        for domain in LONG_RETENTION_DOMAINS
    }
    if not expired_records and not any(long_retention_totals.values()):
        pytest.skip(
            f"not applicable: no record of {LONG_RETENTION_DOMAINS} is older than "
            f"{EXPIRED_AFTER_DAYS} days"
        )

    if not expired_records:
        near_limit = activity_utils.list_activity_events(
            domain=DEFAULT_RETENTION_DOMAINS,
            from_dt=days_ago(DEFAULT_RETENTION_DAYS),
            to_dt=days_ago(NEAR_LIMIT_FROM_DAYS),
            limit=1,
        )
        if not near_limit.pagination.total:
            pytest.skip(
                f"not applicable: no record of {DEFAULT_RETENTION_DOMAINS} is "
                f"{NEAR_LIMIT_FROM_DAYS}-{DEFAULT_RETENTION_DAYS} days old"
            )

    return RetentionSnapshot(
        long_retention_totals=long_retention_totals, expired_records=expired_records
    )
