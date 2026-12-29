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

"""Hosted applications API: the favorites list of a user, what it leaves out and who may read it."""

import logging
from types import SimpleNamespace

import pytest
from codemie_sdk.models.skill import SkillVisibility
from codemie_sdk.models.workflow import WorkflowMode
from hamcrest import (
    assert_that,
    contains_exactly,
    contains_string,
    empty,
    equal_to,
    has_entries,
    is_,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.hosted_application_category_test_data import (
    INVALID_FILTER_CODE,
    INVALID_FILTER_TEXT,
    REFUSED_STATUS,
)
from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    html_artifact,
)
from codemie_test_harness.tests.test_data.hosted_application_favorites_test_data import (
    ACCESS_DENIED_MESSAGE,
    FAVORITES_FILTERS,
    INVALID_FAVORITE_FILTERS,
    LOST_READ_ACCESS,
    MANAGER_ROLES,
    PROD_SAFE_LOSSES,
    SUSPENSION_REASON,
    simple_workflow_yaml,
)
from codemie_test_harness.tests.utils.assistant_utils import AssistantUtils
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.hosted_application_utils import (
    error_code,
    error_message,
    error_status,
    error_text,
)
from codemie_test_harness.tests.utils.hosted_favorites_utils import (
    HostedFavoritesUtils,
)
from codemie_test_harness.tests.utils.skill_utils import SkillsUtils
from codemie_test_harness.tests.utils.user_lifecycle_utils import new_user, user_email
from codemie_test_harness.tests.utils.workflow_utils import WorkflowUtils

logger = logging.getLogger(__name__)

CAPABILITY = "features:hostedApplications"


def favorites_of(user) -> HostedFavoritesUtils:
    return HostedFavoritesUtils(user.client, user.user_id)


def lost_access_params():
    """Each way a favorite stops being readable; the ones that finish in time run on production."""
    return [
        pytest.param(
            loss,
            id=loss.id,
            marks=[pytest.mark.prod_regression] if loss.id in PROD_SAFE_LOSSES else [],
        )
        for loss in LOST_READ_ACCESS
    ]


@pytest.fixture
def external_account_client(keycloak_utils):
    """Client of an external account, a kind of user the feature does not serve.

    The user is created for the test and deleted after it.
    """
    email = user_email("external")
    with new_user(keycloak_utils, email, admin=False, external=True) as password:
        yield get_client(username=email, password=password)


@pytest.fixture
def older_favorites(hosted_owner, default_llm):
    """An assistant, a skill and a workflow of ``hosted_owner``, each in the user's own project.

    Teardown deletes them while the user still exists.
    """
    client, project = hosted_owner.client, hosted_owner.personal_project
    assistants, skills, workflows = (
        AssistantUtils(client),
        SkillsUtils(client),
        WorkflowUtils(client),
    )
    assistant = assistants.create_assistant(project_name=project)
    skill = skills.create_skill(
        project_name=project, visibility=SkillVisibility.PRIVATE
    )
    workflow = workflows.create_workflow(
        workflow_type=WorkflowMode.SEQUENTIAL,
        workflow_yaml=simple_workflow_yaml(default_llm.base_name),
        project_name=project,
    )
    yield SimpleNamespace(assistants=assistant, skills=skill, workflows=workflow)
    for delete, entity in (
        (assistants.delete_assistant, assistant),
        (skills.delete_skill, skill),
        (workflows.delete_workflow, workflow),
    ):
        try:
            delete(entity)
        except Exception as error:
            logger.warning(
                f"Failed to delete {entity.id} of the favorites test: {error}"
            )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("revocation", lost_access_params())
@pytest.mark.hosted_applications
@pytest.mark.api
def test_favorite_the_user_can_no_longer_read_is_not_listed_or_counted(
    hosted_live_app, hosted_owner, hosted_reader, revocation
):
    # @case hosted-apps-favorites_TC_006
    app, _ = hosted_live_app
    revocation.grant(hosted_owner, hosted_reader, app.id)
    favorites = favorites_of(hosted_reader)
    favorites.add_hosted(app.id)
    readable = favorites.list_hosted()
    assert_that(
        [card["id"] for card in readable.data],
        contains_exactly(app.id),
        "before the loss the favorite is listed",
    )
    assert_that(readable.total, equal_to(1), "before the loss the favorite is counted")

    revocation.revoke(hosted_owner, hosted_reader, app.id)

    after = favorites.list_hosted()
    assert_that(after.data, is_(empty()), "the unreadable favorite is not listed")
    assert_that(after.total, equal_to(0), "the unreadable favorite is not counted")
    assert_that(after.pages, equal_to(0), "no page is left for it")
    assert_that(
        favorites.stored().hosted_applications,
        contains_exactly(app.id),
        "the list leaves the stored favorite alone and answers without a placeholder",
    )


@pytest.fixture
def suspended_world(sharing_world):
    """A live application shared with the project, favorited by its creator and a project member, then suspended.

    The suspension is made by a second platform administrator. Yields the world, the creator's and the
    member's favorites, and the suspending administrator.
    """
    world = sharing_world()
    member = world.person("project_member")
    reviewer = world.people.platform_admin()
    creator_favorites = favorites_of(world.creator)
    member_favorites = favorites_of(member)
    creator_favorites.add_hosted(world.app_id)
    member_favorites.add_hosted(world.app_id)
    assert_that(
        member_favorites.hosted_ids(),
        contains_exactly(world.app_id),
        "the member lists the favorite before the suspension",
    )
    reviewer.service.suspend_application(world.app_id, SUSPENSION_REASON)
    return SimpleNamespace(
        world=world,
        creator=creator_favorites,
        member=member_favorites,
        reviewer=reviewer,
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_suspended_favorite_is_not_listed_for_a_user_who_does_not_manage_the_app(
    suspended_world,
):
    # @case hosted-apps-favorites_TC_007
    member_list = suspended_world.member.list_hosted()

    assert_that(member_list.data, is_(empty()), "the member does not see the app")
    assert_that(member_list.total, equal_to(0), "the member does not count it")
    assert_that(
        suspended_world.creator.hosted_ids(),
        contains_exactly(suspended_world.world.app_id),
        "its creator, who manages it, still lists it",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("role", MANAGER_ROLES)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_suspended_favorite_is_listed_with_suspended_true_for_each_manager_role(
    sharing_world, role
):
    # @case hosted-apps-favorites_TC_009
    world = sharing_world()
    manager = world.person(role)
    favorites = favorites_of(manager)
    favorites.add_hosted(world.app_id)
    before = favorites.list_hosted().data
    assert_that(
        before,
        contains_exactly(has_entries(id=world.app_id, suspended=False)),
        "before the suspension the favorite is listed and not suspended",
    )

    world.people.platform_admin().service.suspend_application(
        world.app_id, SUSPENSION_REASON
    )

    assert_that(
        favorites.list_hosted().data,
        contains_exactly(has_entries(id=world.app_id, suspended=True)),
        "the manager lists the favorite, marked suspended",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
@pytest.mark.prod_regression
def test_user_cannot_list_another_users_hosted_favorites(
    hosted_live_app, hosted_owner, hosted_reader
):
    # @case hosted-apps-favorites_TC_010
    app, _ = hosted_live_app
    owners_favorites = favorites_of(hosted_owner)
    owners_favorites.add_hosted(app.id)
    assert_that(
        owners_favorites.hosted_ids(),
        contains_exactly(app.id),
        "the owner lists the favorite, so there is something to protect",
    )

    with pytest.raises(HTTPError) as denied:
        hosted_reader.client.users.get_favorites(
            hosted_owner.user_id, "hosted-applications"
        )

    assert_that(error_status(denied.value), equal_to(403), "the list is forbidden")
    assert_that(
        error_message(denied.value),
        equal_to(ACCESS_DENIED_MESSAGE),
        "the refusal names the missing access",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_writing_a_hosted_favorite_keeps_the_other_favorites_and_their_lists(
    hosted_live_app, hosted_owner, older_favorites
):
    # @case hosted-apps-favorites_TC_012
    app, _ = hosted_live_app
    favorites = favorites_of(hosted_owner)
    seeded = {
        kind: getattr(older_favorites, kind).id
        for kind in ("assistants", "skills", "workflows")
    }
    favorites.save(**{kind: [entity_id] for kind, entity_id in seeded.items()})
    before = {kind: favorites.list_kind(kind) for kind in seeded}
    assert_that(
        {kind: [card["id"] for card in found.data] for kind, found in before.items()},
        equal_to({kind: [entity_id] for kind, entity_id in seeded.items()}),
        "before the hosted write each older list holds its favorite",
    )

    favorites.add_hosted(app.id)

    stored = favorites.stored()
    assert_that(
        {kind: getattr(stored, kind) for kind in seeded},
        equal_to({kind: [entity_id] for kind, entity_id in seeded.items()}),
        "the stored favorites of the older kinds are unchanged",
    )
    assert_that(
        stored.hosted_applications,
        contains_exactly(app.id),
        "and the hosted one is added",
    )
    after = {kind: favorites.list_kind(kind) for kind in seeded}
    assert_that(
        {kind: [card["id"] for card in found.data] for kind, found in after.items()},
        equal_to({kind: [entity_id] for kind, entity_id in seeded.items()}),
        "each older list still holds exactly its favorite",
    )
    assert_that(
        {kind: found.model_dump(exclude={"data"}) for kind, found in after.items()},
        equal_to(
            {kind: found.model_dump(exclude={"data"}) for kind, found in before.items()}
        ),
        "each older list keeps its envelope: page, per_page, total and pages",
    )
    assert_that(
        {kind: found.data[0] for kind, found in after.items()},
        has_entries(
            {
                kind: has_entries(id=entity_id, is_favorited=True)
                for kind, entity_id in seeded.items()
            }
        ),
        "each older card keeps its shape",
    )


@pytest.fixture
def filtered_favorites(
    hosted_owner, hosted_user_factory, hosted_project_factory, hosted_categories
):
    """Two favorites of ``hosted_owner`` that differ in every filter.

    ``plain`` is the owner's own application in their personal project and not shared;
    ``other`` was created by another user in a project both belong to, shared with that project
    and tagged with a category.
    """
    creator = hosted_user_factory()
    project = hosted_project_factory(hosted_owner, creator)
    category = hosted_categories[0]
    plain = hosted_owner.apps.create_app(hosted_owner.personal_project)
    other = creator.apps.create_app(project, shared=True, categories=[category.id])
    creator.apps.go_live(other.id, html_artifact())
    favorites = favorites_of(hosted_owner)
    favorites.add_hosted(plain.id, other.id)
    assert_that(
        sorted(favorites.hosted_ids()),
        equal_to(sorted([plain.id, other.id])),
        "without a filter both favorites are listed",
    )
    return SimpleNamespace(
        favorites=favorites,
        plain=plain,
        other=other,
        project=project,
        category_id=category.id,
        creator_name=creator.name,
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "case", FAVORITES_FILTERS, ids=[item.id for item in FAVORITES_FILTERS]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_hosted_favorites_filter_narrows_the_list(filtered_favorites, case):
    # @case hosted-apps-favorites_TC_015
    kept = getattr(filtered_favorites, case.keeps)

    narrowed = filtered_favorites.favorites.list_hosted(
        **case.arguments(filtered_favorites)
    )

    assert_that(
        [card["id"] for card in narrowed.data],
        contains_exactly(kept.id),
        "the list keeps only the favorite that matches the filter",
    )
    assert_that(narrowed.total, equal_to(1), "and counts only that favorite")


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "malformed",
    INVALID_FAVORITE_FILTERS,
    ids=[item.id for item in INVALID_FAVORITE_FILTERS],
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_malformed_hosted_favorites_filter_is_an_invalid_filter(
    hosted_owner, malformed
):
    # @case hosted-apps-favorites_TC_015
    with pytest.raises(HTTPError) as refused:
        favorites_of(hosted_owner).list_hosted(**malformed.arguments())

    assert_that(error_status(refused.value), equal_to(REFUSED_STATUS), "the status")
    assert_that(
        error_code(refused.value), equal_to(INVALID_FILTER_CODE), "the error code"
    )
    assert_that(
        error_text(refused.value), contains_string(INVALID_FILTER_TEXT), "the reason"
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_external_account_is_refused_the_hosted_favorites_list(external_account_client):
    # @case hosted-apps-favorites_TC_016
    user_id = external_account_client.users.about_me().user_id

    with pytest.raises(HTTPError) as refused:
        external_account_client.users.get_favorites(user_id, "hosted-applications")

    assert_that(
        error_status(refused.value),
        equal_to(403),
        "the list is refused as forbidden, not as an expired sign-in",
    )
