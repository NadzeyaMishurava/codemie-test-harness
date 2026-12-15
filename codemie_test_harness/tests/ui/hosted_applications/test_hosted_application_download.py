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

"""UI tests for downloading the original file of a hosted application, as its owner.

tests/ui/conftest.py logs the browser in as the primary account, which owns the applications.
The applications and their versions are made through the API and deleted through the API.
"""

from types import SimpleNamespace

import pytest
from hamcrest import assert_that, equal_to

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    html_artifact,
    server_code_zip,
    two_root_zip,
)
from codemie_test_harness.tests.ui.pageobject.components.saved_download import (
    DownloadWatch,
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
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_download_failure import (
    HostedDownloadFailure,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_version_list import (
    HostedVersionList,
)
from codemie_test_harness.tests.ui.test_data.hosted_application_ui_test_data import (
    CHOOSE_CONFIGURATION_ITEM,
    DOWNLOAD_BUSY,
    DOWNLOAD_FAILURES,
    DOWNLOAD_LIVE_ITEM,
    DOWNLOAD_VERSION_ITEM,
    VALIDATION_DETAILS_ITEM,
)

CAPABILITY = "features:hostedApplications"

# Each opens the More options menu of an application on one surface and returns the menu.
APP_MENU_SURFACES = [
    pytest.param(
        lambda page, app: HostedApplicationsPage(page)
        .open_my_apps()
        .open_card_menu(app.name),
        id="card",
    ),
    pytest.param(
        lambda page, app: HostedApplicationDetailsPage(page)
        .open(app.id)
        .open_more_options_menu(app.name),
        id="details-header",
    ),
    pytest.param(
        lambda page, app: HostedApplicationViewerPage(page)
        .open(app.id)
        .open_actions_menu(),
        id="viewer",
    ),
]


@pytest.fixture
def ui_named_live_app(ui_owner_apps, ui_project):
    """An application of the UI user whose live version was uploaded under a name of its own.

    Yields ``(application, artifact, version)``; the name is not the default one, so a saved file
    can only carry it when it is the uploaded name.
    """
    artifact = html_artifact(filename="uploaded-page.html")
    app = ui_owner_apps.create_app(ui_project)
    version = ui_owner_apps.go_live(app.id, artifact)
    return ui_owner_apps.get_app(app.id), artifact, version


@pytest.fixture
def ui_versioned_app(ui_owner_apps, ui_named_live_app):
    """The live application plus an accepted version that is not live, a rejected one and one
    waiting for its configuration.

    Yields a namespace: ``app``, ``live`` and ``accepted`` as ``(artifact, version)``, and the
    ``rejected`` and ``awaiting`` versions.
    """
    app, live_artifact, live_version = ui_named_live_app
    accepted_artifact = html_artifact(filename="accepted-page.html")
    accepted_version = ui_owner_apps.upload_accepted_version(app.id, accepted_artifact)
    rejected = ui_owner_apps.upload_version(app.id, server_code_zip())
    awaiting = ui_owner_apps.upload_version(app.id, two_root_zip())
    assert_that(
        rejected.validation_state, equal_to("rejected"), "one version is rejected"
    )
    assert_that(
        awaiting.validation_state,
        equal_to("awaiting_configuration"),
        "one version waits for its configuration",
    )
    return SimpleNamespace(
        app=app,
        live=(live_artifact, live_version),
        accepted=(accepted_artifact, accepted_version),
        rejected=rejected,
        awaiting=awaiting,
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("open_menu", APP_MENU_SURFACES)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_owner_downloads_the_live_version_from_the_app_menu(
    page, ui_named_live_app, open_menu
):
    # @case download-hosted-app-version_TC_006
    app, artifact, _ = ui_named_live_app

    saved = open_menu(page, app).choose_item_to_save_file(DOWNLOAD_LIVE_ITEM)

    saved.should_be_named(artifact.filename).should_hold(artifact.content)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_version_list_downloads_each_accepted_version_and_offers_no_download_on_the_others(
    page, ui_versioned_app
):
    # @case download-hosted-app-version_TC_007
    world = ui_versioned_app
    live_artifact, live_version = world.live
    accepted_artifact, accepted_version = world.accepted
    HostedApplicationDetailsPage(page).open(world.app.id)
    versions = HostedVersionList(page)

    live_saved = versions.open_version_menu(
        live_version.sequence
    ).choose_item_to_save_file(DOWNLOAD_VERSION_ITEM)
    live_saved.should_be_named(live_artifact.filename).should_hold(
        live_artifact.content
    )
    accepted_saved = versions.open_version_menu(
        accepted_version.sequence
    ).choose_item_to_save_file(DOWNLOAD_VERSION_ITEM)
    accepted_saved.should_be_named(accepted_artifact.filename).should_hold(
        accepted_artifact.content
    )

    versions.open_version_menu(world.rejected.sequence).should_list_item(
        VALIDATION_DETAILS_ITEM
    ).should_not_list_item(DOWNLOAD_VERSION_ITEM).close()
    versions.open_version_menu(world.awaiting.sequence).should_list_item(
        CHOOSE_CONFIGURATION_ITEM
    ).should_not_list_item(DOWNLOAD_VERSION_ITEM)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_app_without_a_live_version_has_no_download_in_its_menus_but_its_version_downloads(
    page, ui_unreleased_app
):
    # @case download-hosted-app-version_TC_008
    app, artifact, version = ui_unreleased_app

    HostedApplicationsPage(page).open_my_apps().open_card_menu(
        app.name
    ).should_not_list_item(DOWNLOAD_LIVE_ITEM).close()
    HostedApplicationDetailsPage(page).open(app.id).open_more_options_menu(
        app.name
    ).should_not_list_item(DOWNLOAD_LIVE_ITEM).close()
    saved = (
        HostedVersionList(page)
        .open_version_menu(version.sequence)
        .choose_item_to_save_file(DOWNLOAD_VERSION_ITEM)
    )

    saved.should_be_named(artifact.filename).should_hold(artifact.content)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "failure", DOWNLOAD_FAILURES, ids=[item.id for item in DOWNLOAD_FAILURES]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_failed_download_from_the_app_menu_shows_the_message_and_saves_no_file(
    page, ui_named_live_app, failure
):
    # @case download-hosted-app-version_TC_010
    app, _, _ = ui_named_live_app
    failing = HostedDownloadFailure(page).answer_downloads_with(
        failure.status, failure.code
    )
    watch = DownloadWatch(page)

    HostedApplicationsPage(page).open_my_apps().open_card_menu(app.name).choose_item(
        DOWNLOAD_LIVE_ITEM
    )

    failing.should_show_message(failure.message)
    watch.should_have_saved_nothing()


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_failed_download_from_the_version_list_shows_the_message_and_saves_no_file(
    page, ui_named_live_app
):
    # @case download-hosted-app-version_TC_010
    app, _, version = ui_named_live_app
    failing = HostedDownloadFailure(page).answer_downloads_with(
        DOWNLOAD_BUSY.status, DOWNLOAD_BUSY.code
    )
    watch = DownloadWatch(page)
    HostedApplicationDetailsPage(page).open(app.id)

    HostedVersionList(page).open_version_menu(version.sequence).choose_item(
        DOWNLOAD_VERSION_ITEM
    )

    failing.should_show_message(DOWNLOAD_BUSY.message)
    watch.should_have_saved_nothing()
