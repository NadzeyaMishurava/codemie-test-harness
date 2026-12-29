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

"""UI tests for sharing a hosted application by each of its managers, and for what others see.

Sharing includes allowing a person to download the original of the live version.

tests/ui/conftest.py's autouse ``login`` signs in as the AUTH_USERNAME account. This module
overrides it: the browser signs in as the person of the test's ``view``, a user created for the
test, so the creator of the application is always someone else unless the view says ``creator``.
Users, projects and applications are made through the API and removed after the test.
"""

import pytest
from hamcrest import (
    assert_that,
    contains_exactly,
    empty,
    equal_to,
    has_entries,
    is_,
    not_none,
)

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    HTML_CONTENT_TYPE,
    SHARE_SUSPENDED_MESSAGE,
    SHARING_SUSPENSION_REASON,
    html_artifact,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_application_details_page import (
    HostedApplicationDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_application_viewer_page import (
    HostedApplicationViewerPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_applications_page import (
    HostedApplicationsPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_go_live_dialogs import (
    HostedReinstateDialog,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_share_dialog import (
    HostedShareDialog,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_shared_with_stub import (
    HostedSharedWithStub,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_usage_tab import (
    HostedUsageTab,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_version_list import (
    HostedVersionList,
)
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.test_data.hosted_application_ui_test_data import (
    ALLOW_DOWNLOAD_SUSPENDED_MESSAGE,
    CANCELLED_ACCESS_STILL_ANNOUNCED_BUG,
    CLIPBOARD_PERMISSIONS,
    CREATOR_VIEWS,
    DOWNLOAD_GRANTEE_NO_LIVE_VIEWS,
    DOWNLOAD_GRANTEE_VIEWS,
    DOWNLOAD_LIVE_ITEM,
    DOWNLOAD_SHARER_VIEWS,
    DOWNLOAD_VERSION_ITEM,
    MANY_DOWNLOADERS,
    MAX_DIALOG_WIDTH_PX,
    MODERATOR_VIEWS,
    NON_MANAGER_VIEWS,
    PRIVATE_APP_HINT_VIEWS,
    PRIVATE_APP_SHARER_VIEWS,
    REINSTATE_MENU_ITEM,
    REINSTATE_REASON,
    REVOKE_LINK_MENU_ITEM,
    SHARE_DIALOG_VIEWS,
    SHARE_LINK_ROUTE,
    SHARE_MANAGER_VIEWS,
    SHARE_MENU_ITEM,
    SUSPEND_MENU_ITEM,
    VIEW_AND_DOWNLOAD,
    VIEW_ONLY,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.hosted_content_utils import (
    HostedContentSession,
)
from codemie_test_harness.tests.utils.hosted_sharing_utils import SharingWorld
from codemie_test_harness.tests.utils.hosted_verification_utils import (
    should_be_hidden,
    should_be_the_original,
)

CAPABILITY = "features:hostedApplications"

# Signing in as a platform admin needs PUT /v1/admin/users, which the PROD account may not call.
PROD_UNSAFE_ROLES = {"platform_admin"}


def prod_safe_params(views):
    """Parametrize ``views``, marking only those that can run on PROD as ``prod_regression``."""
    return [
        pytest.param(
            view,
            id=view.id,
            marks=[]
            if view.role in PROD_UNSAFE_ROLES
            else [pytest.mark.prod_regression],
        )
        for view in views
    ]


@pytest.fixture
def ui_sharing_world(hosted_people, view):
    """An application of another user, shaped by the test's ``view``; see ``SharingWorld``.

    Its file has a name of its own, so a saved download can only carry it when it is the uploaded one.
    """
    return SharingWorld(
        hosted_people,
        shared=view.shared,
        live=view.live,
        artifact=html_artifact(filename="shared-page.html"),
    )


@pytest.fixture
def second_version(ui_sharing_world):
    """An accepted version of the application that is not live, as ``(artifact, version)``."""
    world = ui_sharing_world
    artifact = html_artifact(filename="second-page.html")
    return artifact, world.creator.apps.upload_accepted_version(world.app_id, artifact)


@pytest.fixture
def signed_in(ui_sharing_world, view):
    """The person in the role of the test's ``view``, created before the browser signs in."""
    return ui_sharing_world.person(view.role)


@pytest.fixture(autouse=True)
def login(page, signed_in):
    """Override tests/ui/conftest.py login: sign in as the person of the test's view."""
    LoginPage(page).login_suppressing_popups(
        signed_in.email,
        signed_in.password,
        signed_in.user_id,
        CredentialsManager.get_required_parameter("FRONTEND_URL"),
    )


@pytest.fixture
def clipboard_permissions(context):
    """Let the page read and write the clipboard so the copied link can be checked."""
    context.grant_permissions(CLIPBOARD_PERMISSIONS)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("view", prod_safe_params(SHARE_MANAGER_VIEWS))
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_manager_who_is_not_the_creator_is_offered_share_and_sees_who_has_access(
    page, ui_sharing_world, view
):
    # @case hosted-app-managers-share_TC_010
    world = ui_sharing_world
    grantee = world.people.user()
    world.creator.service.share_with_users(world.app_id, [grantee.user_id])

    applications = HostedApplicationsPage(page).open_collection(
        view.collection, world.app_name
    )
    applications.open_card_menu(world.app_name).should_list_item(
        SHARE_MENU_ITEM
    ).choose_item(SHARE_MENU_ITEM)
    HostedShareDialog(page, world.app_name).should_be_open().should_list(grantee.email)

    details = HostedApplicationDetailsPage(page).open(world.app_id)
    details.should_list_shared_with(grantee.email)
    details.open_more_options_menu(world.app_name).should_list_item(SHARE_MENU_ITEM)

    HostedApplicationViewerPage(page).open(world.app_id).should_offer_share()


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", MODERATOR_VIEWS, ids=[item.id for item in MODERATOR_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_platform_admin_menus_offer_suspend_and_no_revoke_share_link(
    page, ui_sharing_world, view
):
    # @case hosted-app-managers-share_TC_010
    world = ui_sharing_world
    world.creator.service.create_share_link(world.app_id)

    applications = HostedApplicationsPage(page).open_collection(
        view.collection, world.app_name
    )
    applications.open_card_menu(world.app_name).should_list_item(
        SUSPEND_MENU_ITEM
    ).should_not_list_item(REVOKE_LINK_MENU_ITEM)

    details = HostedApplicationDetailsPage(page).open(world.app_id)
    details.open_more_options_menu(world.app_name).should_list_item(
        SUSPEND_MENU_ITEM
    ).should_not_list_item(REVOKE_LINK_MENU_ITEM)

    viewer = HostedApplicationViewerPage(page).open(world.app_id)
    viewer.open_actions_menu().should_list_item(SUSPEND_MENU_ITEM).should_not_list_item(
        REVOKE_LINK_MENU_ITEM
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", SHARE_DIALOG_VIEWS, ids=[item.id for item in SHARE_DIALOG_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_manager_who_is_not_the_creator_manages_people_and_the_link_in_the_share_dialog(
    page, clipboard_permissions, ui_sharing_world, view
):
    # @case hosted-app-managers-share_TC_011
    world = ui_sharing_world
    person = world.people.user()
    latecomer = world.people.user()
    reviewer = world.people.user(admin=True)
    details = HostedApplicationDetailsPage(page).open(world.app_id)
    details.open_more_options_menu(world.app_name).choose_item(SHARE_MENU_ITEM)
    dialog = HostedShareDialog(page, world.app_name).should_be_open()

    dialog.search(person.email).should_offer(person.name)
    dialog.search(world.creator.email).should_offer_nobody_instead_of(person.name)

    dialog.add(person.email, person.name).should_be_closed_after_sharing()
    assert_that(
        world.shared_with_ids(),
        contains_exactly(person.user_id),
        "the platform holds the grant the dialog made",
    )

    details.open_more_options_menu(world.app_name).choose_item(SHARE_MENU_ITEM)
    dialog.should_list(person.email)
    dialog.remove(person.name).should_not_list(person.email).should_confirm_removal()
    assert_that(
        world.shared_with_ids(), empty(), "the platform no longer holds the grant"
    )

    dialog.copy_link().should_have_link()
    token = world.live_link_token()
    assert_that(token, not_none(), "copying created the application's share link")
    dialog.should_have_copied(SHARE_LINK_ROUTE + token)

    dialog.revoke_link().should_have_no_link()
    assert_that(world.live_link_token(), is_(None), "the platform has no live link")

    reviewer.service.suspend_application(world.app_id, SHARING_SUSPENSION_REASON)
    dialog.add(latecomer.email, latecomer.name).should_show_error(
        SHARE_SUSPENDED_MESSAGE
    )
    assert_that(world.shared_with_ids(), empty(), "the refused share granted nobody")


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", NON_MANAGER_VIEWS, ids=[item.id for item in NON_MANAGER_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_non_manager_is_offered_no_share_and_sees_the_signed_in_members_hint(
    page, ui_sharing_world, view
):
    # @case hosted-app-managers-share_TC_012
    # @case download-hosted-app-version_TC_009
    world = ui_sharing_world

    applications = HostedApplicationsPage(page).open_collection(
        view.collection, world.app_name
    )
    applications.open_card_menu(world.app_name).should_not_list_item(
        SHARE_MENU_ITEM
    ).should_not_list_item(DOWNLOAD_LIVE_ITEM)

    details = HostedApplicationDetailsPage(page).open(world.app_id)
    details.should_offer_no_actions(world.app_name)
    details.should_not_show_shared_with()
    details.should_show_access_hint(view.hint)
    HostedVersionList(page).should_be_absent()

    HostedApplicationViewerPage(page).open(
        world.app_id
    ).open_actions_menu().should_not_list_item(DOWNLOAD_LIVE_ITEM).should_not_list_item(
        DOWNLOAD_VERSION_ITEM
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", PRIVATE_APP_HINT_VIEWS, ids=[item.id for item in PRIVATE_APP_HINT_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_access_hint_of_a_private_unshared_application_follows_the_readers_role(
    page, ui_sharing_world, view
):
    # @case hosted-app-managers-share_TC_013
    HostedApplicationDetailsPage(page).open(
        ui_sharing_world.app_id
    ).should_show_access_hint(view.hint)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", NON_MANAGER_VIEWS, ids=[item.id for item in NON_MANAGER_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_non_manager_sees_no_usage_tab_on_the_details_page(
    page, ui_sharing_world, view
):
    # @case hosted-app-usage-analytics_TC_015
    HostedApplicationDetailsPage(page).open(ui_sharing_world.app_id)

    HostedUsageTab(page).should_show_no_usage_tab(ui_sharing_world.app_name)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", DOWNLOAD_SHARER_VIEWS, ids=[item.id for item in DOWNLOAD_SHARER_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_sharer_allows_download_after_confirming_and_the_person_downloads_the_application(
    page, ui_sharing_world, view
):
    # @case grant-download-of-hosted-app_TC_001
    world = ui_sharing_world
    person = world.people.user()
    downloader = world.person("download_grantee")
    visitor = world.people.user()
    link = world.creator.service.create_share_link(world.app_id).link
    visitor.service.open_share_link(link.token)
    details = HostedApplicationDetailsPage(page).open(world.app_id)
    details.open_more_options_menu(world.app_name).choose_item(SHARE_MENU_ITEM)
    dialog = HostedShareDialog(page, world.app_name).should_be_open()

    dialog.add(person.email, person.name).should_be_closed_after_sharing()
    details.open_more_options_menu(world.app_name).choose_item(SHARE_MENU_ITEM)
    dialog.should_show_access(person.email, VIEW_ONLY)
    dialog.should_show_access(downloader.email, VIEW_AND_DOWNLOAD)
    dialog.should_show_access_by_link(visitor.email)

    dialog.ask_to_allow_download(person.email).should_explain_allowing_download()
    dialog.should_have_confirmation_no_wider_than_itself(MAX_DIALOG_WIDTH_PX)
    dialog.cancel_allowing_download().should_show_access(person.email, VIEW_ONLY)
    assert_that(
        world.download_flags(),
        has_entries({person.user_id: False}),
        "nothing is allowed before the confirmation",
    )

    dialog.ask_to_allow_download(person.email).confirm_allowing_download()
    dialog.should_show_access(person.email, VIEW_AND_DOWNLOAD)
    HostedContentSession.open(person.service, world.app_id).should_serve(
        world.artifact.marker
    )
    should_be_the_original(
        person.apps.download_original(world.app_id),
        world.artifact,
        HTML_CONTENT_TYPE,
        "the live original for the person allowed in the dialog",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("view", CREATOR_VIEWS, ids=[item.id for item in CREATOR_VIEWS])
@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason=CANCELLED_ACCESS_STILL_ANNOUNCED_BUG
)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_cancelled_download_confirmation_leaves_the_access_a_screen_reader_gets_unchanged(
    page, ui_sharing_world, view
):
    # @case grant-download-of-hosted-app_TC_001
    world = ui_sharing_world
    viewer = world.person("named_grantee")
    details = HostedApplicationDetailsPage(page).open(world.app_id)
    details.open_more_options_menu(world.app_name).choose_item(SHARE_MENU_ITEM)
    dialog = HostedShareDialog(page, world.app_name).should_be_open()
    dialog.should_name_access(viewer.email, viewer.name, VIEW_ONLY)

    dialog.ask_to_allow_download(viewer.email).cancel_allowing_download()

    dialog.should_show_access(viewer.email, VIEW_ONLY)
    dialog.should_tell_screen_readers_access_is_unchanged(
        viewer.email, viewer.name, VIEW_ONLY, refused=VIEW_AND_DOWNLOAD
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", PRIVATE_APP_SHARER_VIEWS, ids=[item.id for item in PRIVATE_APP_SHARER_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_stopping_download_and_removing_a_person_in_the_share_dialog_take_effect_at_once(
    page, ui_sharing_world, view
):
    # @case grant-download-of-hosted-app_TC_002
    world = ui_sharing_world
    stopped = world.person("download_grantee")
    removed = world.people.user()
    world.creator.service.allow_download(world.app_id, [removed.user_id])
    details = HostedApplicationDetailsPage(page).open(world.app_id)
    details.open_more_options_menu(world.app_name).choose_item(SHARE_MENU_ITEM)
    dialog = HostedShareDialog(page, world.app_name).should_be_open()
    dialog.should_show_access(stopped.email, VIEW_AND_DOWNLOAD)
    dialog.should_show_access(removed.email, VIEW_AND_DOWNLOAD)

    dialog.stop_download(stopped.email).should_ask_no_confirmation()
    dialog.should_show_access(stopped.email, VIEW_ONLY)
    should_be_hidden(
        lambda: stopped.service.download_original(world.app_id),
        "the live original after the download was stopped",
    )
    HostedContentSession.open(stopped.service, world.app_id).should_serve(
        world.artifact.marker
    )

    dialog.remove(removed.name).should_not_list(removed.email)
    should_be_hidden(
        lambda: removed.service.download_original(world.app_id),
        "the live original after the person was removed",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", DOWNLOAD_GRANTEE_VIEWS, ids=[item.id for item in DOWNLOAD_GRANTEE_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_person_with_download_access_downloads_the_live_version_from_the_menus(
    page, ui_sharing_world, view
):
    # @case grant-download-of-hosted-app_TC_003
    world = ui_sharing_world

    saved = (
        HostedApplicationsPage(page)
        .open_collection(view.collection, world.app_name)
        .open_card_menu(world.app_name)
        .choose_item_to_save_file(DOWNLOAD_LIVE_ITEM)
    )
    saved.should_be_named(world.artifact.filename).should_hold(world.artifact.content)

    details = HostedApplicationDetailsPage(page).open(world.app_id)
    HostedVersionList(page).should_be_absent()
    details.should_not_show_shared_with()
    details.open_more_options_menu(world.app_name).should_list_item(
        DOWNLOAD_LIVE_ITEM
    ).should_not_list_item(SHARE_MENU_ITEM)

    HostedApplicationViewerPage(page).open(
        world.app_id
    ).open_actions_menu().should_list_item(DOWNLOAD_LIVE_ITEM).should_not_list_item(
        DOWNLOAD_VERSION_ITEM
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view",
    DOWNLOAD_GRANTEE_NO_LIVE_VIEWS,
    ids=[item.id for item in DOWNLOAD_GRANTEE_NO_LIVE_VIEWS],
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_person_with_download_access_is_offered_no_download_without_a_live_version(
    page, ui_sharing_world, signed_in, view
):
    # @case grant-download-of-hosted-app_TC_004
    world = ui_sharing_world
    assert_that(
        world.download_flags(),
        equal_to({signed_in.user_id: True}),
        "the person has download access",
    )

    HostedApplicationsPage(page).open_collection(
        view.collection, world.app_name
    ).open_card_menu(world.app_name).should_not_list_item(DOWNLOAD_LIVE_ITEM)

    HostedApplicationDetailsPage(page).open(world.app_id).should_offer_no_actions(
        world.app_name
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", DOWNLOAD_GRANTEE_VIEWS, ids=[item.id for item in DOWNLOAD_GRANTEE_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_person_with_download_access_loses_sight_of_a_suspended_application(
    page, ui_sharing_world, view
):
    # @case grant-download-of-hosted-app_TC_004
    world = ui_sharing_world
    reviewer = world.people.user(admin=True)
    applications = HostedApplicationsPage(page).open_collection(
        view.collection, world.app_name
    )

    reviewer.service.suspend_application(world.app_id, SHARING_SUSPENSION_REASON)

    applications.open_collection_without_match(
        view.collection, world.app_name
    ).should_not_list_cards([world.app_name])
    HostedApplicationDetailsPage(page).open_unavailable(
        world.app_id
    ).should_offer_nothing(world.app_name)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", DOWNLOAD_SHARER_VIEWS, ids=[item.id for item in DOWNLOAD_SHARER_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_activation_window_reminds_who_can_download_and_they_get_the_version_made_live(
    page, ui_sharing_world, second_version, view
):
    # @case grant-download-of-hosted-app_TC_005
    world = ui_sharing_world
    second_artifact, second = second_version
    viewer = world.person("named_grantee")
    downloader = world.people.user()
    details = HostedApplicationDetailsPage(page).open(world.app_id)
    details.should_list_shared_with(viewer.email)
    versions = HostedVersionList(page)

    versions.press_activate(second.sequence).should_show_no_reminder().cancel()

    world.creator.service.allow_download(world.app_id, [downloader.user_id])
    window = versions.press_activate(second.sequence)
    window.should_remind_about([downloader.name])
    window.should_be_no_wider_than(MAX_DIALOG_WIDTH_PX)

    window.activate()
    details.should_have_live_version(second.sequence)
    assert_that(
        world.creator.apps.get_app(world.app_id).active_version_id,
        equal_to(second.id),
        "the second version is live",
    )
    should_be_the_original(
        downloader.apps.download_original(world.app_id),
        second_artifact,
        HTML_CONTENT_TYPE,
        "the live original after the activation",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", MODERATOR_VIEWS, ids=[item.id for item in MODERATOR_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_reinstate_window_reminds_the_moderator_who_can_download(
    page, ui_sharing_world, view
):
    # @case grant-download-of-hosted-app_TC_006
    world = ui_sharing_world
    downloader = world.person("download_grantee")
    reviewer = world.people.user(admin=True)
    reviewer.service.suspend_application(world.app_id, SHARING_SUSPENSION_REASON)
    assert_that(
        world.creator.apps.get_app(world.app_id).suspended,
        is_(True),
        "the application is suspended",
    )

    HostedApplicationsPage(page).open_collection(
        view.collection, world.app_name
    ).open_card_menu(world.app_name).choose_item(REINSTATE_MENU_ITEM)
    window = HostedReinstateDialog(page).should_be_open()
    window.should_remind_about([downloader.name])
    window.should_be_no_wider_than(MAX_DIALOG_WIDTH_PX)

    window.reinstate(REINSTATE_REASON)
    assert_that(
        world.creator.apps.get_app(world.app_id).suspended,
        is_(False),
        "the application is no longer suspended",
    )
    should_be_the_original(
        downloader.apps.download_original(world.app_id),
        world.artifact,
        HTML_CONTENT_TYPE,
        "the live original after the reinstatement",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("view", CREATOR_VIEWS, ids=[item.id for item in CREATOR_VIEWS])
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_long_list_of_people_in_the_activation_window_scrolls_inside_the_screen(
    page, ui_sharing_world, second_version, view
):
    # @case grant-download-of-hosted-app_TC_007
    _, second = second_version
    HostedApplicationDetailsPage(page).open(ui_sharing_world.app_id)
    HostedSharedWithStub(page).answer_with_downloaders(MANY_DOWNLOADERS)

    window = HostedVersionList(page).press_activate(second.sequence)

    window.should_remind_about(MANY_DOWNLOADERS)
    window.should_scroll_people_inside_the_screen()


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "view", SHARE_DIALOG_VIEWS, ids=[item.id for item in SHARE_DIALOG_VIEWS]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_allowing_download_of_an_application_suspended_meanwhile_shows_the_real_state(
    page, ui_sharing_world, view
):
    # @case grant-download-of-hosted-app_TC_008
    world = ui_sharing_world
    viewer = world.person("named_grantee")
    reviewer = world.people.user(admin=True)
    details = HostedApplicationDetailsPage(page).open(world.app_id)
    details.open_more_options_menu(world.app_name).choose_item(SHARE_MENU_ITEM)
    dialog = HostedShareDialog(page, world.app_name).should_be_open()
    dialog.should_show_access(viewer.email, VIEW_ONLY)

    reviewer.service.suspend_application(world.app_id, SHARING_SUSPENSION_REASON)
    dialog.should_be_open()
    dialog.ask_to_allow_download(viewer.email).confirm_allowing_download()

    dialog.should_notify(ALLOW_DOWNLOAD_SUSPENDED_MESSAGE)
    dialog.should_show_access(viewer.email, VIEW_ONLY)
    assert_that(
        world.download_flags(),
        equal_to({viewer.user_id: False}),
        "the refused change allowed nobody",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("view", CREATOR_VIEWS, ids=[item.id for item in CREATOR_VIEWS])
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_activation_window_reminds_without_names_when_the_people_cannot_be_loaded(
    page, ui_sharing_world, second_version, view
):
    # @case grant-download-of-hosted-app_TC_018
    world = ui_sharing_world
    _, second = second_version
    details = HostedApplicationDetailsPage(page).open(world.app_id)
    HostedSharedWithStub(page).answer_with_failure()

    window = HostedVersionList(page).press_activate(second.sequence)
    window.should_remind_without_names()

    window.activate()
    details.should_have_live_version(second.sequence)
    assert_that(
        world.creator.apps.get_app(world.app_id).active_version_id,
        equal_to(second.id),
        "the version is live although the people could not be loaded",
    )
