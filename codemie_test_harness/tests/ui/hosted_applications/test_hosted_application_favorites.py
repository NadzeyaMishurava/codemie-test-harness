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

"""UI tests for the favorites of hosted applications: the star on the card and on the details page,
the Favorites page and its Applications tab, removal, and the other kinds of favorite beside them.

tests/ui/conftest.py logs the browser in as the primary account. This module overrides that login:
the browser session is a fresh user, a member of the project the application is shared with, so the
favorites in its preferences are private to the test. A test that asks for ``suspended_favorite``
signs in as the platform administrator who created that application instead.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from codemie_sdk.models.skill import SkillVisibility
from hamcrest import assert_that, contains_exactly, contains_inanyorder, empty, is_

from codemie_test_harness.tests.test_data.hosted_application_favorites_test_data import (
    SUSPENSION_REASON,
)
from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    html_artifact,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_application_details_page import (
    HostedApplicationDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_applications_page import (
    HostedApplicationsPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_favorite_origins import (
    ORIGINS,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_favorites_page import (
    HostedFavoritesPage,
)
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.pageobject.skills.skills_page import SkillsPage
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.hosted_favorites_utils import (
    HostedFavoritesUtils,
)
from codemie_test_harness.tests.utils.hosted_sharing_utils import SharingWorld
from codemie_test_harness.tests.utils.skill_utils import SkillsUtils

logger = logging.getLogger(__name__)

CAPABILITY = "features:hostedApplications"
FAVORITES = "features:favorites"
FAVORITES_PAGE = "features:favoritesPage"
# One more application than the 12 a page of the favorites holds.
APPLICATIONS_ON_TWO_PAGES = 13
PAGE_SIZE = 12
BULK_WORKERS = 8
COLLECTION = "project"


@pytest.fixture
def favorites_world(hosted_people):
    """A live application of a plain user, shared with their project; see ``SharingWorld``."""
    return SharingWorld(hosted_people, shared=True)


@pytest.fixture
def viewer(favorites_world):
    """A fresh member of the project the application is shared with: the user the browser signs in as."""
    return favorites_world.person("project_member")


@pytest.fixture
def app(favorites_world):
    """The application of ``favorites_world``: its id and its name."""
    return SimpleNamespace(id=favorites_world.app_id, name=favorites_world.app_name)


@pytest.fixture
def viewer_favorites(viewer):
    """The favorites of the signed-in user, to seed and to read through the API."""
    return HostedFavoritesUtils(viewer.client, viewer.user_id)


@pytest.fixture
def suspended_favorite(hosted_people):
    """A live application of a platform administrator that the administrator favorited and a second one suspended."""
    manager = hosted_people.platform_admin()
    reviewer = hosted_people.platform_admin()
    app = manager.apps.create_app(manager.personal_project)
    manager.apps.go_live(app.id, html_artifact())
    HostedFavoritesUtils(manager.client, manager.user_id).add_hosted(app.id)
    reviewer.service.suspend_application(app.id, SUSPENSION_REASON)
    return SimpleNamespace(manager=manager, app=app)


@pytest.fixture(autouse=True)
def login(request, page):
    """Override tests/ui/conftest.py login: sign in as the user of the test, a fresh one."""
    if "suspended_favorite" in request.fixturenames:
        user = request.getfixturevalue("suspended_favorite").manager
    else:
        user = request.getfixturevalue("viewer")
    LoginPage(page).login_suppressing_popups(
        user.email,
        user.password,
        user.user_id,
        CredentialsManager.get_required_parameter("FRONTEND_URL"),
    )


@pytest.fixture
def second_favorite(favorites_world, viewer_favorites, app):
    """A second live application of the same project, and both applications in the viewer's favorites."""
    creator = favorites_world.creator
    other = creator.apps.create_app(favorites_world.project, shared=True)
    creator.apps.go_live(other.id, html_artifact())
    viewer_favorites.add_hosted(app.id, other.id)
    return other


@pytest.fixture
def favorited_page_of_apps(favorites_world, viewer_favorites):
    """``APPLICATIONS_ON_TWO_PAGES`` applications of the project, all in the viewer's favorites.

    The applications have no live version: the list shows an application the user may read
    whatever its version. Yields their names.
    """
    creator = favorites_world.creator

    def create(_):
        return creator.apps.create_app(favorites_world.project, shared=True)

    with ThreadPoolExecutor(max_workers=BULK_WORKERS) as pool:
        created = list(pool.map(create, range(APPLICATIONS_ON_TWO_PAGES)))
    viewer_favorites.add_hosted(*[item.id for item in created])
    return [item.name for item in created]


@pytest.fixture
def starred_skill(viewer):
    """A private skill of the viewer, in the viewer's skill favorites. Deleted after the test."""
    skills = SkillsUtils(viewer.client)
    skill = skills.create_skill(
        project_name=viewer.personal_project, visibility=SkillVisibility.PRIVATE
    )
    HostedFavoritesUtils(viewer.client, viewer.user_id).save(skills=[skill.id])
    yield skill
    try:
        skills.delete_skill(skill)
    except Exception as error:
        logger.warning(f"Failed to delete skill {skill.id}: {error}")


@pytest.mark.requires_capability(CAPABILITY, FAVORITES)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_star_on_a_hosted_card_adds_the_favorite_and_shows_on_the_details_page(
    page, app, viewer_favorites
):
    # @case hosted-apps-favorites_TC_001
    applications = HostedApplicationsPage(page).open_collection(COLLECTION, app.name)
    applications.should_show_card_not_favorited(app.name)

    applications.favorite_application(app.name)

    applications.should_show_card_favorited(app.name)
    HostedApplicationDetailsPage(page).open(app.id).should_show_favorited()
    assert_that(
        viewer_favorites.hosted_ids(),
        contains_exactly(app.id),
        "the favorite is stored for the user",
    )


@pytest.mark.requires_capability(CAPABILITY, FAVORITES)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_star_on_the_details_page_toggles_the_favorite_and_the_card_shows_it_after_a_reload(
    page, app
):
    # @case hosted-apps-favorites_TC_002
    details = HostedApplicationDetailsPage(page).open(app.id)
    details.should_show_not_favorited()

    details.favorite_application()

    details.should_show_favorited()
    applications = HostedApplicationsPage(page).open_collection(COLLECTION, app.name)
    applications.reload_collection(app.name)
    applications.should_show_card_favorited(app.name)


@pytest.mark.requires_capability(CAPABILITY, FAVORITES, FAVORITES_PAGE)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_favorites_page_lists_favorited_hosted_apps_as_cards_under_applications(
    page, app, second_favorite
):
    # @case hosted-apps-favorites_TC_003
    favorites = HostedFavoritesPage(page).open_all_favorites()
    favorites.should_name_applications_for_hosted_favorites()

    favorites.open_applications_tab()

    favorites.should_list_cards([app.name, second_favorite.name])
    favorites.should_show_favorite_on_card(app.name)
    favorites.should_show_favorite_on_card(second_favorite.name)


@pytest.mark.requires_capability(CAPABILITY, FAVORITES, FAVORITES_PAGE)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_favorites_list_is_paged_when_there_are_more_favorites_than_one_page(
    page, favorited_page_of_apps
):
    # @case hosted-apps-favorites_TC_004
    favorites = HostedFavoritesPage(page).open_applications_favorites()

    favorites.should_have_card_count(PAGE_SIZE)
    favorites.should_show_pagination(pages=2)
    first_page = favorites.listed_names()

    favorites.go_to_page(2)

    favorites.should_have_card_count(APPLICATIONS_ON_TWO_PAGES - PAGE_SIZE)
    assert_that(
        first_page + favorites.listed_names(),
        contains_inanyorder(*favorited_page_of_apps),
        "the two pages together list every favorite once",
    )


@pytest.mark.requires_capability(CAPABILITY, FAVORITES, FAVORITES_PAGE)
@pytest.mark.parametrize("origin", ORIGINS, ids=list(ORIGINS))
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_unstar_asks_for_confirmation_and_removes_the_app_from_the_list(
    page, app, viewer_favorites, origin
):
    # @case hosted-apps-favorites_TC_005
    viewer_favorites.add_hosted(app.id)
    removal = ORIGINS[origin](page).open(app)

    removal.request_removal()
    removal.should_ask_to_confirm_removal()
    removal.confirm_removal()

    favorites = HostedFavoritesPage(page).open_applications_favorites()
    favorites.should_show_no_favorites_on_tab()
    favorites.should_not_list_cards([app.name])
    assert_that(
        viewer_favorites.hosted_ids(), is_(empty()), "the favorite is gone for the user"
    )


@pytest.mark.requires_capability(CAPABILITY, FAVORITES, FAVORITES_PAGE)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_favorites_page_shows_a_suspended_favorite_with_the_suspended_mark_to_a_manager(
    page, suspended_favorite
):
    # @case hosted-apps-favorites_TC_008
    name = suspended_favorite.app.name

    favorites = HostedFavoritesPage(page).open_applications_favorites()

    favorites.should_list_cards([name])
    favorites.should_mark_suspended(name)


@pytest.mark.requires_capability(CAPABILITY, FAVORITES)
@pytest.mark.skill
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_hosted_favorite_leaves_the_skill_favorite_alone_when_added_and_removed(
    page, app, starred_skill
):
    # @case hosted-apps-favorites_TC_011
    skills = SkillsPage(page)
    skills.should_see_skill_with_name(starred_skill.name)
    skills.should_show_skill_favorited(starred_skill.name)
    applications = HostedApplicationsPage(page).open_collection(COLLECTION, app.name)

    applications.favorite_application(app.name)

    skills.should_see_skill_with_name(starred_skill.name)
    skills.should_show_skill_favorited(starred_skill.name)

    HostedApplicationsPage(page).open_collection(COLLECTION, app.name).favorite_star(
        app.name
    ).unfavorite()

    skills.should_see_skill_with_name(starred_skill.name)
    skills.should_show_skill_favorited(starred_skill.name)


@pytest.mark.requires_capability(CAPABILITY, FAVORITES)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_applications_favorites_page_shows_the_empty_state_then_a_favorited_app(
    page, app
):
    # @case hosted-apps-favorites_TC_017
    favorites = HostedFavoritesPage(page).open_collection()
    favorites.should_show_empty_collection()
    HostedApplicationsPage(page).open_collection(
        COLLECTION, app.name
    ).favorite_application(app.name)

    favorites.open_collection()

    favorites.should_list_cards([app.name])
