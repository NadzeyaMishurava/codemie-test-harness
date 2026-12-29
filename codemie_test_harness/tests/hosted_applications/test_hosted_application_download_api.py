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

"""Hosted applications API: who downloads the original of a version, and who is refused.

The original is the file the owner uploaded. A manager of the application (its creator or an admin
of its project) gets the original of any accepted version; a version that was not accepted has none
to serve. A person a manager allowed to download gets the original of the live version only.
Everyone else is refused.
"""

from uuid import uuid4

import pytest
from hamcrest import (
    assert_that,
    equal_to,
    has_entries,
    has_key,
    is_,
    is_not,
    none,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    APP_SUSPENDED_CODE,
    APP_SUSPENDED_STATUS,
    DOWNLOAD_MANAGERS,
    DOWNLOAD_RECIPIENTS,
    DOWNLOAD_REFUSED_PERSONAS,
    HIDDEN_FROM_READER,
    HTML_CONTENT_TYPE,
    NO_LIVE_VERSION_CODE,
    NO_LIVE_VERSION_MESSAGE,
    NOT_DOWNLOADABLE_UPLOADS,
    NOT_FOUND_CODE,
    SHARE_SUSPENDED_MESSAGE,
    SHARING_SUSPENSION_REASON,
    VERSION_NOT_DOWNLOADABLE_CODE,
    ZIP_CONTENT_TYPE,
    html_artifact,
    single_page_zip,
)
from codemie_test_harness.tests.utils.hosted_application_utils import (
    error_code,
    error_status,
)
from codemie_test_harness.tests.utils.hosted_content_utils import (
    HostedContentSession,
)
from codemie_test_harness.tests.utils.hosted_sharing_utils import download_flags
from codemie_test_harness.tests.utils.hosted_verification_utils import (
    should_be_hidden,
    should_be_the_original,
    should_refuse,
    should_refuse_download,
)

CAPABILITY = "features:hostedApplications"


def should_be_hidden_on_both_routes(service, app_id: str, version_id: str) -> None:
    """The live original and the original of one version are both hidden from ``service``."""
    should_be_hidden(lambda: service.download_original(app_id), "the live original")
    should_be_hidden(
        lambda: service.download_original(app_id, version_id), "a version original"
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("manager_role", DOWNLOAD_MANAGERS)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_manager_downloads_the_original_of_the_live_and_of_a_not_live_version(
    sharing_world, manager_role
):
    # @case download-hosted-app-version_TC_001
    world = sharing_world()
    zip_artifact = single_page_zip()
    zip_version = world.creator.apps.upload_accepted_version(world.app_id, zip_artifact)
    live_version_id = world.creator.apps.get_app(world.app_id).active_version_id
    assert_that(
        zip_version.id != live_version_id,
        is_(True),
        "the ZIP version is accepted and stays not live",
    )
    manager = world.person(manager_role)

    live = manager.apps.download_original(world.app_id, live_version_id)
    not_live = manager.apps.download_original(world.app_id, zip_version.id)
    live_route = manager.apps.download_original(world.app_id)

    should_be_the_original(live, world.artifact, HTML_CONTENT_TYPE, "the live version")
    should_be_the_original(
        live_route, world.artifact, HTML_CONTENT_TYPE, "the live original route"
    )
    should_be_the_original(
        not_live, zip_artifact, ZIP_CONTENT_TYPE, "the version that is not live"
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_live_original_is_the_live_version_when_another_accepted_version_exists(
    hosted_owner,
):
    # @case download-hosted-app-version_TC_002
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)
    live_artifact = html_artifact(filename="live-page.html")
    hosted_owner.apps.go_live(app.id, live_artifact)
    hosted_owner.apps.upload_accepted_version(app.id, single_page_zip())

    downloaded = hosted_owner.apps.download_original(app.id)

    should_be_the_original(
        downloaded, live_artifact, HTML_CONTENT_TYPE, "the live original"
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_live_original_of_an_application_without_a_live_version_is_not_found(
    hosted_owner,
):
    # @case download-hosted-app-version_TC_002
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)
    hosted_owner.apps.upload_accepted_version(app.id, html_artifact())

    with pytest.raises(HTTPError) as refused:
        with hosted_owner.service.download_original(app.id):
            pass

    assert_that(
        error_status(refused.value),
        equal_to(HIDDEN_FROM_READER),
        "there is no live version to send",
    )
    assert_that(
        error_code(refused.value),
        equal_to(NO_LIVE_VERSION_CODE),
        "the refusal names the missing live version",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "persona",
    DOWNLOAD_REFUSED_PERSONAS,
    ids=[item.id for item in DOWNLOAD_REFUSED_PERSONAS],
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_non_manager_who_can_read_the_application_is_refused_both_download_routes(
    sharing_world, persona
):
    # @case download-hosted-app-version_TC_003
    world = sharing_world(shared=persona.shared, published=persona.published)
    reader = world.person(persona.role)
    version_id = world.creator.apps.get_app(world.app_id).active_version_id

    should_be_hidden_on_both_routes(reader.service, world.app_id, version_id)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_unrelated_user_is_refused_both_download_routes(hosted_live_app, hosted_reader):
    # @case download-hosted-app-version_TC_003
    app, _ = hosted_live_app

    should_be_hidden_on_both_routes(
        hosted_reader.service, app.id, app.active_version_id
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "upload",
    NOT_DOWNLOADABLE_UPLOADS,
    ids=[item.id for item in NOT_DOWNLOADABLE_UPLOADS],
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_version_that_is_not_accepted_is_refused_and_flagged_not_downloadable(
    hosted_owner, upload
):
    # @case download-hosted-app-version_TC_004
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)
    live = hosted_owner.apps.go_live(app.id, html_artifact())
    version = hosted_owner.apps.upload_version(app.id, upload.build())
    assert_that(
        version.validation_state, equal_to(upload.state), "the version settled here"
    )

    with pytest.raises(HTTPError) as refused:
        with hosted_owner.service.download_original(app.id, version.id):
            pass

    assert_that(
        error_status(refused.value), equal_to(HIDDEN_FROM_READER), "no original to send"
    )
    assert_that(
        error_code(refused.value),
        equal_to(VERSION_NOT_DOWNLOADABLE_CODE),
        "the refusal says the version cannot be downloaded",
    )
    assert_that(
        version.can_download, is_(False), "the version is flagged not downloadable"
    )
    assert_that(
        hosted_owner.service.get_version(app.id, live.id).can_download,
        is_(True),
        "an accepted version is flagged downloadable",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_unknown_version_original_is_not_found(hosted_live_app, hosted_owner):
    # @case download-hosted-app-version_TC_004
    app, _ = hosted_live_app

    with pytest.raises(HTTPError) as refused:
        with hosted_owner.service.download_original(app.id, str(uuid4())):
            pass

    assert_that(
        error_status(refused.value),
        equal_to(HIDDEN_FROM_READER),
        "a version the application does not have is not found",
    )
    assert_that(
        error_code(refused.value),
        equal_to(NOT_FOUND_CODE),
        "the refusal is a plain not-found, not a not-downloadable version",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "recipient", DOWNLOAD_RECIPIENTS, ids=[item.id for item in DOWNLOAD_RECIPIENTS]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_person_allowed_to_download_opens_the_application_and_gets_the_live_original(
    sharing_world, recipient
):
    # @case grant-download-of-hosted-app_TC_009
    world = sharing_world(shared=recipient.shared, published=recipient.published)
    sharer = world.person(recipient.sharer)
    person = world.person(recipient.role)
    viewer = world.people.user()
    world.creator.service.share_with_users(world.app_id, [viewer.user_id])

    allowed = sharer.service.allow_download(world.app_id, [person.user_id])

    assert_that(
        download_flags(allowed),
        has_entries({person.user_id: True}),
        "the answer lists the person as allowed to download",
    )
    seen = person.service.get_application(world.app_id)
    assert_that(
        seen.can_download_live, is_(True), "the person is told they can download"
    )
    assert_that(
        seen.active_version_id, none(), "the person is not told the managers' fields"
    )
    HostedContentSession.open(person.service, world.app_id).should_serve(
        world.artifact.marker
    )
    should_be_the_original(
        person.apps.download_original(world.app_id),
        world.artifact,
        HTML_CONTENT_TYPE,
        "the live original",
    )
    assert_that(
        download_flags(sharer.service.shared_with(world.app_id)),
        equal_to({person.user_id: True, viewer.user_id: False}),
        "the sharer sees who may download and who may only view",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_download_access_follows_the_live_version_and_never_reaches_a_named_version(
    sharing_world,
):
    # @case grant-download-of-hosted-app_TC_010
    world = sharing_world()
    zip_artifact = single_page_zip()
    zip_version = world.creator.apps.upload_accepted_version(world.app_id, zip_artifact)
    person = world.person("download_grantee")

    should_be_hidden(
        lambda: person.service.download_original(world.app_id, world.version.id),
        "the live version by its id",
    )
    should_be_hidden(
        lambda: person.service.download_original(world.app_id, zip_version.id),
        "the version that is not live by its id",
    )
    should_be_the_original(
        person.apps.download_original(world.app_id),
        world.artifact,
        HTML_CONTENT_TYPE,
        "the live original",
    )

    world.creator.apps.activate(world.app_id, zip_version.id)

    should_be_the_original(
        person.apps.download_original(world.app_id),
        zip_artifact,
        ZIP_CONTENT_TYPE,
        "the live original after another version went live",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("role", ["download_grantee", "creator"])
@pytest.mark.hosted_applications
@pytest.mark.api
def test_without_a_live_version_a_person_with_download_access_gets_the_managers_reason(
    sharing_world, role
):
    # @case grant-download-of-hosted-app_TC_011
    world = sharing_world(live=False)
    person = world.person(role)

    assert_that(
        person.service.get_application(world.app_id).can_download_live,
        is_(False),
        "there is nothing live to download",
    )
    should_refuse_download(
        lambda: person.service.download_original(world.app_id),
        HIDDEN_FROM_READER,
        NO_LIVE_VERSION_CODE,
        NO_LIVE_VERSION_MESSAGE,
        "the live original",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_suspended_application_refuses_download_access_but_lets_managers_stop_it_and_download(
    sharing_world,
):
    # @case grant-download-of-hosted-app_TC_012
    world = sharing_world()
    stopped = world.person("download_grantee")
    removed = world.people.user()
    world.creator.service.allow_download(world.app_id, [removed.user_id])
    viewer = world.person("named_grantee")
    reviewer = world.people.user(admin=True)
    reviewer.service.suspend_application(world.app_id, SHARING_SUSPENSION_REASON)

    should_be_hidden(
        lambda: stopped.service.download_original(world.app_id),
        "the live original of a suspended application",
    )
    should_be_the_original(
        world.creator.apps.download_original(world.app_id),
        world.artifact,
        HTML_CONTENT_TYPE,
        "the creator's live original",
    )
    should_be_the_original(
        world.creator.apps.download_original(world.app_id, world.version.id),
        world.artifact,
        HTML_CONTENT_TYPE,
        "the creator's original of the live version by its id",
    )
    should_refuse(
        lambda: world.creator.service.allow_download(world.app_id, [viewer.user_id]),
        APP_SUSPENDED_STATUS,
        APP_SUSPENDED_CODE,
        SHARE_SUSPENDED_MESSAGE,
        "allowing download of a suspended application",
    )
    assert_that(
        world.download_flags(),
        equal_to({stopped.user_id: True, removed.user_id: True, viewer.user_id: False}),
        "the refused call allowed nobody",
    )

    after_stop = world.creator.service.stop_download(world.app_id, [stopped.user_id])
    after_removal = world.creator.service.unshare(world.app_id, [removed.user_id])

    assert_that(
        download_flags(after_stop),
        has_entries({stopped.user_id: False}),
        "the person keeps the view access without the download",
    )
    assert_that(
        download_flags(after_removal),
        is_not(has_key(removed.user_id)),
        "the removed person is no longer listed",
    )
