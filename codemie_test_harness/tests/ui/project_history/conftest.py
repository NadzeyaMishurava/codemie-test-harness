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

"""UI fixtures for the project Audit tab tests.

`login` is overridden so a test chooses who the browser signs in as through the
`acting_credentials` fixture (indirect parametrization): the maintainer by default,
or the project administrator persona (`AS_PROJECT_ADMIN`). The persona is made
administrator of the project under test *before* the browser signs in, because the
frontend reads project admin rights once, at login.

Every project is created through the API by the maintainer and deleted after the test;
the events of the trail are made through the API as well, so a test reads the same
trail the browser shows from the SDK.
"""

import contextlib
from collections import Counter
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Dict, List

import pytest
from codemie_sdk.models.activity_event import ActivityEventListItem
from hamcrest import assert_that, empty, equal_to, not_

from codemie_test_harness.tests.test_data.project_activity_test_data import (
    ADMIN_UPDATES,
    ENFORCEMENT_EVENT,
)
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.test_data.project_history_test_data import (
    ASSIGNED_EVENT_TYPE,
    BUDGET_CATEGORY,
    BUDGET_REBALANCED_EVENT_TYPE,
    BUDGET_RESET_EVENT_TYPE,
    BUDGET_UPDATED_EVENT_TYPE,
    CHARGEBACK_COST_CENTER,
    CHARGEBACK_PROJECT,
    DEFAULT_PAGE_SIZE,
    EVEN_SPLIT,
    GROUP_DELETED_EVENT_TYPE,
    GROUP_REBALANCED_EVENT_TYPE,
    GROUP_RESET_EVENT_TYPE,
    GROUP_UPDATE_DESCRIPTION,
    GROUP_UPDATE_DURATION,
    GROUP_UPDATE_MAX_BUDGET,
    GROUP_UPDATE_SOFT_BUDGET,
    GROUP_UPDATED_EVENT_TYPE,
    MEMBER_ALLOCATED_MAX_BUDGET,
    MEMBER_ALLOCATED_SOFT_BUDGET,
    MEMBER_OVERRIDDEN_EVENT_TYPE,
    MEMBER_OVERRIDE_CLEARED_EVENT_TYPE,
    PAGE_OVERFLOW_MARGIN,
    PROJECT_DESCRIPTION,
    PROJECT_DISPLAY_NAME,
    RAISED_GROUP_TOTAL,
    RAISED_MAX_BUDGET,
    RAISED_SOFT_BUDGET,
    SPLIT_GROUP_CATEGORIES,
    UNEVEN_SPLIT,
    WAIT_ALLOCATED_MAX_BUDGET,
    WAIT_ALLOCATED_SOFT_BUDGET,
    group_amounts,
    role_credential_keys,
)
from codemie_test_harness.tests.utils.activity_utils import ActivityUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name, poll_until
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.user_model_override_utils import (
    pick_override_models,
)

# Seconds the persona may need before every instance serves its new membership.
MEMBERSHIP_WAIT = 90
# Seconds an action may need before the event it records can be read.
EVENT_RECORD_WAIT = 20


@dataclass(frozen=True)
class HistoryProject:
    name: str
    instance_id: str
    """``project_instance_id`` of the project detail; the project trail is addressed by it."""


@dataclass(frozen=True)
class ProjectAdminPersona:
    user_id: str
    client: object
    """CodeMieClient signed in as the persona."""


@dataclass(frozen=True)
class HistoryTrail:
    project: HistoryProject
    admin_user_id: str
    """Project administrator who made ADMIN_UPDATES of the project's updates."""
    events: List[ActivityEventListItem]
    """The whole trail read as maintainer, newest first."""


@dataclass(frozen=True)
class DeletedActorTrail:
    project: HistoryProject
    actor_id: str
    actor_email: str
    events_by_actor: List[ActivityEventListItem]
    """The events the actor made, read before the account was deleted, newest first."""


@pytest.fixture(scope="session")
def activity_utils(client):
    """ActivityUtils on the maintainer client: reads the trail of any project."""
    return ActivityUtils(client)


@pytest.fixture
def history_project(project_utils):
    """A fresh shared project created by the maintainer; deleted after the test.

    Its events stay readable after the delete, so teardown does not affect the trail.
    """
    name = get_random_name()
    project_utils.create_project(name, description="Project history UI test")
    detail = project_utils.get_project_detail(name)
    yield HistoryProject(name=name, instance_id=str(detail.project_instance_id))
    with contextlib.suppress(Exception):
        project_utils.delete_project_cascade(name)


@pytest.fixture
def project_admin_persona(history_project, project_utils):
    """The configured project administrator persona, made administrator of the project.

    Waits until the persona may read the project's trail (the membership can lag
    behind on instances that cache it), and unassigns the persona on teardown.
    """
    client = get_client(
        username=CredentialsManager.get_parameter("AUTH_USERNAME_PROJECT"),
        password=CredentialsManager.get_parameter("AUTH_PASSWORD_PROJECT"),
    )
    user_id = client.users.about_me().user_id
    project_utils.assign_user_to_project(
        history_project.name, user_id, is_project_admin=True
    )
    reader = ActivityUtils(client)
    status = poll_until(
        lambda: reader.project_events_denial(history_project.instance_id).status_code,
        lambda code: code == 200,
        timeout=MEMBERSHIP_WAIT,
        interval=2.0,
    )
    assert_that(
        status,
        equal_to(200),
        "the project administrator persona should read the trail of its project",
    )
    yield ProjectAdminPersona(user_id=user_id, client=client)
    with contextlib.suppress(Exception):
        project_utils.remove_user_from_project(history_project.name, user_id)


@pytest.fixture
def acting_credentials(request):
    """(username, password) the browser signs in with; the maintainer unless parametrized."""
    role = getattr(request, "param", "maintainer")
    if role == "project_admin":
        # signed in only after the grant: the frontend reads project admin rights at login
        request.getfixturevalue("project_admin_persona")
    username_key, password_key = role_credential_keys(role)
    return (
        CredentialsManager.get_parameter(username_key),
        CredentialsManager.get_parameter(password_key),
    )


@pytest.fixture(autouse=True)
def login(page, acting_credentials):
    """Override tests/ui/conftest.py login: sign in as the acting role."""
    username, password = acting_credentials
    user_id = get_client(username=username, password=password).users.about_me().user_id
    LoginPage(page).login_suppressing_popups(
        username,
        password,
        user_id,
        CredentialsManager.get_parameter("FRONTEND_URL", ""),
    )


def read_trail(activity_utils, project, admin_user_id) -> HistoryTrail:
    """The project's whole trail as it is now."""
    return HistoryTrail(
        project=project,
        admin_user_id=admin_user_id,
        events=activity_utils.list_all_project_events(
            project.instance_id, sort_dir="desc"
        ),
    )


@pytest.fixture
def history_trail(
    history_project, project_admin_persona, project_utils, activity_utils
):
    """A project whose trail has events of two actors, in three categories.

    The maintainer creates the project, assigns the project administrator, updates the
    description twice and turns member spend enforcement on; the administrator updates
    the description ADMIN_UPDATES times. Categories: Settings, Members and Budget.
    """
    name = history_project.name
    project_utils.update_project(name, description="Maintainer update 1")
    project_utils.update_project(name, description="Maintainer update 2")
    project_utils.set_enforce_member_spend_limits(name, True)
    admin_projects = ProjectUtils(project_admin_persona.client)
    for number in range(1, ADMIN_UPDATES + 1):
        admin_projects.update_project(name, description=f"Admin update {number}")
    return read_trail(activity_utils, history_project, project_admin_persona.user_id)


@pytest.fixture
def long_history_trail(history_trail, project_utils, activity_utils):
    """history_trail plus description updates (one event each) until the whole trail
    exceeds the default page size (50) by PAGE_OVERFLOW_MARGIN events, so the Audit tab
    spans several pages; the extra events are the maintainer's, Settings events."""
    paged_updates = (
        DEFAULT_PAGE_SIZE + PAGE_OVERFLOW_MARGIN + 1 - len(history_trail.events)
    )
    for number in range(1, paged_updates + 1):
        project_utils.update_project(
            history_trail.project.name, description=f"Paged update {number}"
        )
    return read_trail(
        activity_utils, history_trail.project, history_trail.admin_user_id
    )


@pytest.fixture
def budget_history_trail(history_trail, project_budget_groups, activity_utils):
    """history_trail plus a project budget group: budget events beside the enforcement one."""
    budget = project_budget_groups.create(history_trail.project.name)
    return (
        read_trail(activity_utils, history_trail.project, history_trail.admin_user_id),
        budget,
    )


@pytest.fixture
def raised_budget_trail(
    budget_history_trail, admin_project_budget_utils, activity_utils
):
    """budget_history_trail after the platform budget limits were raised through the API."""
    trail, budget = budget_history_trail
    admin_project_budget_utils.update_budget_group_category(
        budget.group_id,
        "platform",
        max_budget=RAISED_MAX_BUDGET,
        soft_budget=RAISED_SOFT_BUDGET,
    )
    return read_trail(activity_utils, trail.project, trail.admin_user_id)


@pytest.fixture
def group_update_trail(
    budget_history_trail, admin_project_budget_utils, activity_utils
):
    """budget_history_trail plus one update of the budget group that changes its name,
    description, duration and limits in a single call (one group-updated event)."""
    trail, budget = budget_history_trail
    admin_project_budget_utils.update_budget_group_category(
        budget.group_id,
        BUDGET_CATEGORY,
        max_budget=GROUP_UPDATE_MAX_BUDGET,
        soft_budget=GROUP_UPDATE_SOFT_BUDGET,
        budget_duration=GROUP_UPDATE_DURATION,
        name=get_random_name(),
        description=GROUP_UPDATE_DESCRIPTION,
    )
    return read_trail(activity_utils, trail.project, trail.admin_user_id)


@pytest.fixture
def trail_outside_maintainer_membership(
    history_trail, platform_user, project_utils, client, activity_utils
):
    """history_trail of a project the maintainer is not a member of (a creator is a member
    of the project they create; reading the history must not depend on it).

    The platform rejects removing the owner, so ownership moves to a fixture user first and
    the maintainer is unassigned afterwards. Ownership goes back to the maintainer on teardown,
    which the project cascade delete of `history_project` needs.
    """
    name = history_trail.project.name
    maintainer_id = client.users.about_me().user_id
    project_utils.transfer_ownership(name, platform_user.user_id)
    member_ids = {
        member.user_id for member in project_utils.get_project_detail(name).members
    }
    if maintainer_id in member_ids:
        project_utils.remove_user_from_project(name, maintainer_id)
    yield history_trail
    with contextlib.suppress(Exception):
        project_utils.transfer_ownership(name, maintainer_id)


@pytest.fixture
def delete_account(client, keycloak_utils):
    """Factory ``(LoggedInUser) -> None``: deactivate the account in the platform (the soft
    delete the admin API offers) and remove it from the identity provider."""

    def _delete(user):
        client.admin.delete_user(user.user_id)
        keycloak_utils.delete_user(user.email)

    return _delete


@pytest.fixture
def deleted_actor_trail(history_project, platform_user, project_utils, activity_utils):
    """A project whose trail holds events made by `platform_user` (project administrator)
    before the test deletes that account; the events are read before any deletion."""
    name = history_project.name
    project_utils.assign_user_to_project(
        name, platform_user.user_id, is_project_admin=True
    )
    actor_projects = ProjectUtils(platform_user.client)
    for number in range(1, ADMIN_UPDATES + 1):
        actor_projects.update_project(name, description=f"Actor update {number}")
    events = activity_utils.list_all_project_events(
        history_project.instance_id, actor_id=platform_user.user_id
    )
    yield DeletedActorTrail(
        project=history_project,
        actor_id=platform_user.user_id,
        actor_email=platform_user.email,
        events_by_actor=events,
    )
    with contextlib.suppress(Exception):
        project_utils.remove_user_from_project(name, platform_user.user_id)


# -- Trails of one action per call (TC-015 to TC-019) ---------------------------


@dataclass(frozen=True)
class ActionTrail:
    """A project whose actions were made one call at a time, each call recorded."""

    project_name: str
    """The name of the project."""
    instance_id: str
    events: List[ActivityEventListItem]
    """The whole trail read as maintainer, newest first."""
    steps: Dict[str, List[ActivityEventListItem]]
    """Step name -> the events that call recorded, newest first."""
    facts: SimpleNamespace
    """What the calls set, for the test to expect."""


class TrailRecorder:
    """Runs the calls of an action trail one by one and keeps the events each one recorded."""

    def __init__(self, activity_utils, project_instance_id: str):
        self._activity_utils = activity_utils
        self._instance_id = project_instance_id
        self.steps: Dict[str, List[ActivityEventListItem]] = {}

    def _read(self) -> List[ActivityEventListItem]:
        return self._activity_utils.list_all_project_events(
            self._instance_id, sort_dir="desc"
        )

    def run(self, step_name: str, call, *args, expect_types=(), **kwargs):
        """Make `call`, wait for its events and keep them under `step_name`.

        `expect_types` are the event types the call records, one entry per event (a type listed
        twice must appear twice). The recorder waits until every one of them has been read,
        and fails naming the missing types once `EVENT_RECORD_WAIT` seconds have passed. With
        no `expect_types` it waits for at least one new event.
        """
        expected = Counter(expect_types)
        known = {event.id for event in self._read()}
        result = call(*args, **kwargs)

        def missing(events) -> Counter:
            return expected - Counter(event.event_type for event in events)

        recorded = poll_until(
            lambda: [event for event in self._read() if event.id not in known],
            lambda events: bool(events) and not missing(events),
            timeout=EVENT_RECORD_WAIT,
            interval=1.0,
        )
        assert_that(recorded, not_(empty()), f"step {step_name!r} records an event")
        still_missing = sorted(missing(recorded).elements())
        assert_that(
            still_missing,
            empty(),
            f"step {step_name!r} records every expected event within "
            f"{EVENT_RECORD_WAIT}s; missing {still_missing}, "
            f"recorded {sorted(event.event_type for event in recorded)}",
        )
        self.steps[step_name] = recorded
        return result

    def trail(self, project_name: str, **facts) -> ActionTrail:
        """The recorded steps and the whole trail as it is now."""
        return ActionTrail(
            project_name=project_name,
            instance_id=self._instance_id,
            events=self._read(),
            steps=dict(self.steps),
            facts=SimpleNamespace(**facts),
        )


@pytest.fixture
def settings_trail(project_utils, cost_center, platform_user, client, activity_utils):
    """One project changed through every settings call: display name, description,
    cost center added and changed, chargeback attribution set and set back, cost center
    removed, CLI analytics, ownership transfer last.

    There is no rename: creating a project assigns its creator to it, and the backend
    rejects a rename while any user is assigned (409, "Project name cannot be changed while
    users are assigned to it"). The new owner is `platform_user`; ownership goes back to the
    maintainer on teardown, which the project cascade delete needs.
    """
    original_name = get_random_name()
    project_utils.create_project(
        original_name, description="Project audit actions test"
    )
    instance_id = str(
        project_utils.get_project_detail(original_name).project_instance_id
    )
    maintainer = client.users.about_me()
    new_owner = platform_user.client.users.about_me()
    cost_center_a = cost_center()
    cost_center_b = cost_center()
    current_name = original_name
    recorder = TrailRecorder(activity_utils, instance_id)
    try:
        recorder.run(
            "display_name",
            project_utils.update_project,
            current_name,
            display_name=PROJECT_DISPLAY_NAME,
        )
        recorder.run(
            "description",
            project_utils.update_project,
            current_name,
            description=PROJECT_DESCRIPTION,
        )
        recorder.run(
            "cost_center_added",
            project_utils.update_project,
            current_name,
            cost_center_id=cost_center_a,
        )
        recorder.run(
            "cost_center_changed",
            project_utils.update_project,
            current_name,
            cost_center_id=cost_center_b,
        )
        recorder.run(
            "chargeback_cost_center",
            project_utils.update_project,
            current_name,
            chargeback_attribution=CHARGEBACK_COST_CENTER,
        )
        recorder.run(
            "chargeback_project",
            project_utils.update_project,
            current_name,
            chargeback_attribution=CHARGEBACK_PROJECT,
        )
        recorder.run(
            "cost_center_removed",
            project_utils.update_project,
            current_name,
            clear_cost_center=True,
        )
        recorder.run(
            "cli_analytics",
            project_utils.update_project,
            current_name,
            cli_analytics_enabled=True,
        )
        recorder.run(
            "ownership",
            project_utils.transfer_ownership,
            current_name,
            platform_user.user_id,
        )
        yield recorder.trail(
            current_name,
            display_name=PROJECT_DISPLAY_NAME,
            cost_center_a=str(cost_center_a),
            cost_center_b=str(cost_center_b),
            previous_owner_username=maintainer.username,
            new_owner_username=new_owner.username,
        )
    finally:
        with contextlib.suppress(Exception):
            project_utils.transfer_ownership(current_name, maintainer.user_id)
        with contextlib.suppress(Exception):
            project_utils.delete_project_cascade(current_name)


@pytest.fixture
def model_settings_trail(history_project, project_utils, client, activity_utils):
    """A project limited to two models, given the second one as default, then reset."""
    models = pick_override_models(2, client)
    if len(models) < 2:
        pytest.skip("Fewer than two regular enabled chat models on this stand")
    first, second = models
    name = history_project.name
    recorder = TrailRecorder(activity_utils, history_project.instance_id)
    recorder.run(
        "restrict", project_utils.restrict_models, name, [first, second], first
    )
    recorder.run("default", project_utils.set_default_model, name, second)
    recorder.run("reset", project_utils.reset_model_settings, name)
    return recorder.trail(name, allowed_models=[first, second], default_model=second)


@pytest.fixture
def member_trail(history_project, platform_user, project_utils, client, activity_utils):
    """A second user assigned to a project, made project admin, given a model override that
    is then removed, and removed from the project."""
    models = pick_override_models(2, client, platform_user.client)
    if len(models) < 2:
        pytest.skip("Fewer than two regular enabled chat models on this stand")
    first, second = models
    name = history_project.name
    user_id = platform_user.user_id
    recorder = TrailRecorder(activity_utils, history_project.instance_id)
    recorder.run(
        "assign",
        project_utils.assign_user_to_project,
        name,
        user_id,
        is_project_admin=False,
        expect_types=[ASSIGNED_EVENT_TYPE],
    )
    recorder.run(
        "role",
        project_utils.update_user_project_assignment,
        name,
        user_id,
        is_project_admin=True,
    )
    recorder.run(
        "override_set",
        project_utils.set_user_model_override,
        name,
        user_id,
        [first, second],
        first,
    )
    recorder.run(
        "override_removed", project_utils.delete_user_model_override, name, user_id
    )
    recorder.run("removed", project_utils.remove_user_from_project, name, user_id)
    return recorder.trail(
        name, user_id=user_id, allowed_models=[first, second], default_model=first
    )


@pytest.fixture
def budget_switch_trail(
    history_project,
    project_budget_groups,
    admin_project_budget_utils,
    project_utils,
    activity_utils,
):
    """A budget group of two categories (cli and platform, 50% each, total 12), then member
    spend enforcement on, the total raised to 14, the split changed, enforcement off.

    `amounts` holds {category: (max, soft)} as the API reports it before the total change
    ("initial"), after it ("raised") and after the split change ("split").
    """
    name = history_project.name
    budget = project_budget_groups.create(name, categories=SPLIT_GROUP_CATEGORIES)
    group_id = budget.group_id
    recorder = TrailRecorder(activity_utils, history_project.instance_id)
    initial = group_amounts(admin_project_budget_utils.get_group(group_id))
    recorder.run(
        "enforcement_on",
        project_utils.set_enforce_member_spend_limits,
        name,
        True,
        expect_types=[ENFORCEMENT_EVENT],
    )
    recorder.run(
        "total_change",
        admin_project_budget_utils.update_group_total,
        group_id,
        RAISED_GROUP_TOTAL,
        EVEN_SPLIT,
        expect_types=[GROUP_UPDATED_EVENT_TYPE, BUDGET_UPDATED_EVENT_TYPE],
    )
    raised = group_amounts(admin_project_budget_utils.get_group(group_id))
    recorder.run(
        "split_change",
        admin_project_budget_utils.update_group_split,
        group_id,
        UNEVEN_SPLIT,
        expect_types=[GROUP_UPDATED_EVENT_TYPE, BUDGET_UPDATED_EVENT_TYPE],
    )
    split = group_amounts(admin_project_budget_utils.get_group(group_id))
    recorder.run(
        "enforcement_off",
        project_utils.set_enforce_member_spend_limits,
        name,
        False,
        expect_types=[ENFORCEMENT_EVENT],
    )
    return recorder.trail(
        name,
        amounts={"initial": initial, "raised": raised, "split": split},
    )


@pytest.fixture
def budget_actions_trail(
    history_project,
    platform_user,
    project_budget_groups,
    admin_project_budget_utils,
    project_utils,
    activity_utils,
):
    """A budget group and a member with a budget allocation, then rebalance of the budget and
    of the group, the allocation of the member overridden and cleared, reset of the budget and
    of the group, the member removed, and the group deleted last."""
    name = history_project.name
    member_id = platform_user.user_id
    budget = project_budget_groups.create(name)
    budget_id = budget.budget_ids[BUDGET_CATEGORY]
    group = admin_project_budget_utils.get_group(budget.group_id)
    project_utils.enable_member_budget_tracking(name)
    project_utils.assign_user_to_project(name, member_id, is_project_admin=False)
    permitted = admin_project_budget_utils.wait_until_member_override_permitted(
        budget_id, member_id, WAIT_ALLOCATED_MAX_BUDGET, WAIT_ALLOCATED_SOFT_BUDGET
    )
    assert_that(permitted, equal_to(True), "the member allocation accepts an override")
    recorder = TrailRecorder(activity_utils, history_project.instance_id)
    recorder.run(
        "rebalance_budget",
        admin_project_budget_utils.rebalance_budget,
        budget_id,
        expect_types=[BUDGET_REBALANCED_EVENT_TYPE],
    )
    recorder.run(
        "rebalance_group",
        admin_project_budget_utils.rebalance_budget_group,
        budget.group_id,
        expect_types=[GROUP_REBALANCED_EVENT_TYPE],
    )
    recorder.run(
        "override",
        admin_project_budget_utils.override_member,
        budget_id,
        member_id,
        MEMBER_ALLOCATED_MAX_BUDGET,
        MEMBER_ALLOCATED_SOFT_BUDGET,
        expect_types=[MEMBER_OVERRIDDEN_EVENT_TYPE],
    )
    recorder.run(
        "clear_override",
        admin_project_budget_utils.clear_member_override,
        budget_id,
        member_id,
        expect_types=[MEMBER_OVERRIDE_CLEARED_EVENT_TYPE],
    )
    recorder.run(
        "reset_budget",
        admin_project_budget_utils.reset_budget,
        budget_id,
        expect_types=[BUDGET_RESET_EVENT_TYPE],
    )
    recorder.run(
        "reset_group",
        admin_project_budget_utils.reset_budget_group,
        budget.group_id,
        expect_types=[GROUP_RESET_EVENT_TYPE],
    )
    recorder.run(
        "remove_member", project_utils.remove_user_from_project, name, member_id
    )
    recorder.run(
        "delete_group",
        project_budget_groups.delete,
        budget,
        expect_types=[GROUP_DELETED_EVENT_TYPE],
    )
    return recorder.trail(
        name,
        member_id=member_id,
        group_name=group["name"],
        budget_duration=group["budget_duration"],
        category_count=len(group["categories"]),
    )
