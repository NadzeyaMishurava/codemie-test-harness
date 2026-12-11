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

"""Hosted applications API: a manager downloads the original of a version, everyone else is refused.

The original is the file the owner uploaded. Only a manager of the application (its creator or an
admin of its project) gets it; a version that was not accepted has no original to serve.
"""

from uuid import uuid4

import pytest
from hamcrest import (
    assert_that,
    equal_to,
    is_,
    none,
    starts_with,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    APPLICATION_NOT_FOUND_MESSAGE,
    ATTACHMENT_DISPOSITION,
    DOWNLOAD_MANAGERS,
    DOWNLOAD_REFUSED_PERSONAS,
    HIDDEN_FROM_READER,
    HTML_CONTENT_TYPE,
    NO_LIVE_VERSION_CODE,
    NOT_DOWNLOADABLE_UPLOADS,
    NOT_FOUND_CODE,
    VERSION_NOT_DOWNLOADABLE_CODE,
    ZIP_CONTENT_TYPE,
    html_artifact,
    single_page_zip,
)
from codemie_test_harness.tests.utils.hosted_application_utils import (
    error_code,
    error_message,
    error_status,
)

CAPABILITY = "features:hostedApplications"
JSON_CONTENT_TYPE = "application/json"


def should_be_the_original(downloaded, artifact, content_type: str, what: str) -> None:
    """The download is the uploaded file: its bytes, its name, its kind as the type, as an attachment."""
    assert_that(downloaded.content, equal_to(artifact.content), f"{what}: the bytes")
    assert_that(downloaded.filename, equal_to(artifact.filename), f"{what}: the name")
    assert_that(
        downloaded.content_type,
        starts_with(content_type),
        f"{what}: the type follows the kind of the artifact",
    )
    assert_that(
        downloaded.disposition,
        starts_with(ATTACHMENT_DISPOSITION),
        f"{what}: the file is sent as an attachment",
    )


def should_be_hidden(call, what: str) -> None:
    """``call`` is answered as if the application did not exist: 404 NOT_FOUND, a JSON error, no file."""
    with pytest.raises(HTTPError) as hidden:
        with call():
            pass
    response = hidden.value.response
    assert_that(
        error_status(hidden.value), equal_to(HIDDEN_FROM_READER), f"{what}: status"
    )
    assert_that(
        error_code(hidden.value), equal_to(NOT_FOUND_CODE), f"{what}: error code"
    )
    assert_that(
        error_message(hidden.value),
        equal_to(APPLICATION_NOT_FOUND_MESSAGE),
        f"{what}: the refusal does not tell the application exists",
    )
    assert_that(
        response.headers.get("Content-Type", ""),
        starts_with(JSON_CONTENT_TYPE),
        f"{what}: the answer is a JSON error",
    )
    assert_that(
        response.headers.get("Content-Disposition"),
        none(),
        f"{what}: no file is announced",
    )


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
