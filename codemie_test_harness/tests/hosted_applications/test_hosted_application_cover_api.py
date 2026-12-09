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

"""Hosted applications API: which cover an application shows on its thumbnail.

The cover order is the uploaded cover, then a raster bundled in the version, then the automatic
preview the validator captures from the start page. The tests need a stand whose validator has
preview capture switched on (see ``environments.md``); with it off, every case that expects a
preview is answered with 204. The preview is stored in the same step that accepts the version,
so each case reads the thumbnail once, after the version is accepted.
"""

import pytest
from hamcrest import assert_that, equal_to, is_, is_not
from requests import HTTPError

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    HIDDEN_FROM_READER,
    NOT_FOUND_CODE,
    html_artifact,
)
from codemie_test_harness.tests.test_data.hosted_cover_test_data import (
    BUNDLED_COLOR,
    BUNDLED_COVER_NAMES,
    COVER_FALLBACKS,
    INVALID_UPLOADS_BY_ID,
    NO_COVER_UPLOAD_IDS,
    PNG_MEDIA_TYPE,
    REPLACEMENT_COLOR,
    SECOND_PAGE_COLOR,
    UPLOADED_COLOR,
    CoverFallback,
    blank_bundle_with_cover,
    blank_page_artifact,
    bundle_with_cover,
    painted_page_artifact,
    solid_png,
)
from codemie_test_harness.tests.utils.hosted_application_utils import (
    error_code,
    error_status,
)
from codemie_test_harness.tests.utils.hosted_cover_utils import (
    should_be_automatic_preview,
    should_be_image,
    should_fall_back_to,
    should_have_no_cover,
    should_not_be_modified,
)

CAPABILITY = "features:hostedApplications"


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_version_without_cover_is_served_an_automatic_preview(
    hosted_live_app, hosted_owner
):
    # @case automatic-preview-cover-hosted-applications_TC_001
    app, _ = hosted_live_app

    preview = hosted_owner.service.get_thumbnail(app.id)

    should_be_automatic_preview(preview)
    repeated = hosted_owner.service.get_thumbnail(
        app.id, if_none_match=preview.headers["ETag"]
    )
    should_not_be_modified(repeated)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("name", BUNDLED_COVER_NAMES, ids=BUNDLED_COVER_NAMES)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_bundled_cover_image_wins_over_automatic_preview(hosted_owner, name):
    # @case automatic-preview-cover-hosted-applications_TC_002
    bundled = solid_png(BUNDLED_COLOR)
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)

    hosted_owner.apps.go_live(app.id, bundle_with_cover(bundled, f"{name}.png"))

    served = hosted_owner.service.get_thumbnail(app.id)
    should_be_image(served, bundled, PNG_MEDIA_TYPE)
    unchanged = hosted_owner.service.get_thumbnail(
        app.id, if_none_match=served.headers["ETag"]
    )
    should_not_be_modified(unchanged)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_uploaded_cover_wins_over_bundled_image_and_replacement_is_served(hosted_owner):
    # @case automatic-preview-cover-hosted-applications_TC_003
    bundled = solid_png(BUNDLED_COLOR)
    uploaded = solid_png(UPLOADED_COLOR)
    replacement = solid_png(REPLACEMENT_COLOR)
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)
    hosted_owner.apps.go_live(app.id, bundle_with_cover(bundled))
    should_be_image(
        hosted_owner.service.get_thumbnail(app.id),
        bundled,
        PNG_MEDIA_TYPE,
    )

    hosted_owner.apps.upload_cover(app.id, uploaded, PNG_MEDIA_TYPE)

    should_be_image(
        hosted_owner.service.get_thumbnail(app.id),
        uploaded,
        PNG_MEDIA_TYPE,
    )
    hosted_owner.apps.upload_cover(app.id, replacement, PNG_MEDIA_TYPE)
    should_be_image(
        hosted_owner.service.get_thumbnail(app.id),
        replacement,
        PNG_MEDIA_TYPE,
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "fallback", COVER_FALLBACKS, ids=[item.id for item in COVER_FALLBACKS]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_removed_cover_falls_back_to_bundled_image_or_automatic_preview(
    hosted_owner, fallback: CoverFallback
):
    # @case automatic-preview-cover-hosted-applications_TC_004
    bundled = solid_png(BUNDLED_COLOR)
    uploaded = solid_png(UPLOADED_COLOR)
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)
    hosted_owner.apps.go_live(app.id, fallback.artifact(bundled))
    hosted_owner.apps.upload_cover(app.id, uploaded, PNG_MEDIA_TYPE)
    should_be_image(
        hosted_owner.service.get_thumbnail(app.id),
        uploaded,
        PNG_MEDIA_TYPE,
    )

    hosted_owner.apps.remove_cover(app.id)

    should_fall_back_to(
        hosted_owner.service.get_thumbnail(app.id), fallback.served(bundled)
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_manager_gets_preview_before_any_version_is_active_and_project_member_gets_not_found(
    hosted_user_factory, hosted_project_factory
):
    # @case automatic-preview-cover-hosted-applications_TC_005
    owner, member = hosted_user_factory(), hosted_user_factory()
    project = hosted_project_factory(owner, member)
    app = owner.apps.create_app(project, shared=True)

    owner.apps.upload_accepted_version(app.id, html_artifact())

    assert_that(
        owner.apps.get_app(app.id).active_version_id, is_(None), "no version is active"
    )
    should_be_automatic_preview(owner.service.get_thumbnail(app.id))
    assert_that(
        member.service.get_application(app.id).id,
        equal_to(app.id),
        "the member can read the application",
    )
    with pytest.raises(HTTPError) as hidden:
        member.service.get_thumbnail(app.id)
    assert_that(
        error_status(hidden.value),
        equal_to(HIDDEN_FROM_READER),
        "a member who does not manage the application gets no picture of an unreleased version",
    )
    assert_that(
        error_code(hidden.value),
        equal_to(NOT_FOUND_CODE),
        "the refusal names the missing cover",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_viewer_sees_active_version_preview_and_manager_sees_selected_version_preview(
    sharing_world,
):
    # @case automatic-preview-cover-hosted-applications_TC_006
    world = sharing_world()
    manager = world.creator
    viewer = world.person("named_grantee")
    first = viewer.service.get_thumbnail(world.app_id)
    should_be_automatic_preview(first)
    first_etag = first.headers["ETag"]

    second_page = painted_page_artifact(SECOND_PAGE_COLOR)
    second = manager.apps.upload_accepted_version(world.app_id, second_page)
    manager.apps.select_version(world.app_id, second.id)

    selected = manager.service.get_thumbnail(world.app_id)
    should_be_automatic_preview(selected)
    assert_that(
        selected.headers["ETag"],
        is_not(equal_to(first_etag)),
        "the manager sees another picture than the viewer",
    )
    assert_that(
        viewer.service.get_thumbnail(world.app_id).headers.get("ETag"),
        equal_to(first_etag),
        "the viewer still sees the preview of the live version",
    )

    manager.apps.activate(world.app_id, second.id)

    activated = viewer.service.get_thumbnail(world.app_id)
    should_be_automatic_preview(activated)
    assert_that(
        activated.headers["ETag"],
        equal_to(selected.headers["ETag"]),
        "once the version is live the viewer sees the picture the manager saw",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_page_that_renders_nothing_is_accepted_and_keeps_its_bundled_image(
    hosted_owner,
):
    # @case automatic-preview-cover-hosted-applications_TC_007
    bundled = solid_png(BUNDLED_COLOR)
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)

    version = hosted_owner.apps.go_live(app.id, blank_bundle_with_cover(bundled))

    assert_that(
        version.validation_state,
        equal_to("accepted"),
        "a page that draws nothing is accepted as usual",
    )
    should_be_image(hosted_owner.service.get_thumbnail(app.id), bundled, PNG_MEDIA_TYPE)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_page_that_renders_nothing_is_accepted_and_has_no_cover(hosted_owner):
    # @case automatic-preview-cover-hosted-applications_TC_007
    # Control: a page that draws something gets a preview on this stand, so the missing cover
    # below is the blank page's doing and not a stand that takes no previews.
    painted = hosted_owner.apps.create_app(hosted_owner.personal_project)
    hosted_owner.apps.go_live(painted.id, painted_page_artifact(SECOND_PAGE_COLOR))
    should_be_automatic_preview(hosted_owner.service.get_thumbnail(painted.id))
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)

    version = hosted_owner.apps.go_live(app.id, blank_page_artifact())

    assert_that(
        version.validation_state,
        equal_to("accepted"),
        "a page that draws nothing is accepted as usual",
    )
    should_have_no_cover(hosted_owner.service.get_thumbnail(app.id))


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("upload_id", NO_COVER_UPLOAD_IDS)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_application_with_only_rejected_version_has_no_thumbnail(
    hosted_owner, upload_id
):
    # @case automatic-preview-cover-hosted-applications_TC_008
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)

    version = hosted_owner.apps.upload_version(
        app.id, INVALID_UPLOADS_BY_ID[upload_id].build()
    )

    assert_that(
        version.validation_state, equal_to("rejected"), "the version is rejected"
    )
    with pytest.raises(HTTPError) as missing:
        hosted_owner.service.get_thumbnail(app.id)
    assert_that(
        error_status(missing.value),
        equal_to(HIDDEN_FROM_READER),
        "no picture exists for an application whose only version was rejected",
    )
    assert_that(
        error_code(missing.value),
        equal_to(NOT_FOUND_CODE),
        "the answer names the missing cover",
    )
