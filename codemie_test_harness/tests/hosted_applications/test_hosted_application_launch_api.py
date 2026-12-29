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

"""Hosted applications API: launching an application at one of its pages."""

import pytest
from hamcrest import assert_that, empty, equal_to, is_not
from requests import HTTPError

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    INVALID_LAUNCH_CODE,
    INVALID_LAUNCH_STATUS,
    LONGEST_PATH_LENGTHS,
    MALFORMED_PATHS,
    SERVED_LAUNCHES,
    UNSERVED_LAUNCHES,
    multi_page_site,
    padded_page,
)
from codemie_test_harness.tests.utils.hosted_application_utils import (
    error_code,
    error_status,
)
from codemie_test_harness.tests.utils.hosted_content_utils import (
    HostedContentSession,
)

CAPABILITY = "features:hostedApplications"


@pytest.fixture
def launch_site(hosted_owner):
    """Factory ``(site) -> application``: a live application of the owner that serves the site."""

    def create(site):
        return hosted_owner.apps.create_live_site(hosted_owner.personal_project, site)

    return create


def should_be_invalid_launch(refused: HTTPError) -> None:
    assert_that(
        error_status(refused),
        equal_to(INVALID_LAUNCH_STATUS),
        "the launch is refused as unprocessable",
    )
    assert_that(
        error_code(refused),
        equal_to(INVALID_LAUNCH_CODE),
        "the refusal says the launch is invalid",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "launch", UNSERVED_LAUNCHES, ids=[item.id for item in UNSERVED_LAUNCHES]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_launch_at_a_page_the_version_does_not_serve_is_refused(
    hosted_owner, launch_site, launch
):
    # @case hosted-app-page-addresses_TC_017
    app = launch_site(launch.build())

    with pytest.raises(HTTPError) as refused:
        hosted_owner.service.launch(app.id, path=launch.path)

    should_be_invalid_launch(refused.value)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "launch", SERVED_LAUNCHES, ids=[item.id for item in SERVED_LAUNCHES]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_launch_at_a_served_page_opens_a_session_that_serves_it(
    hosted_owner, launch_site, launch
):
    """Guards behavior that must stay unchanged: a served page can be launched."""
    # @case hosted-app-page-addresses_TC_018
    site = launch.build()
    app = launch_site(site)

    session = HostedContentSession.open(hosted_owner.service, app.id, path=launch.path)

    session.should_serve(site.heading(launch.heading), launch.served)

    # Only a launch in its own tab names the page in the redirect; an embedded one opens it by script.
    own_tab = HostedContentSession.open(
        hosted_owner.service, app.id, path=launch.path, embedded=False
    )
    assert_that(
        own_tab.location_page,
        equal_to(launch.path or "/"),
        "redeeming the ticket leads to the launched page",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("length", LONGEST_PATH_LENGTHS)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_launch_path_up_to_the_length_limit_gets_a_ticket(
    hosted_owner, launch_site, length
):
    """Guards behavior that must stay unchanged: the length limit of a launch path."""
    # @case hosted-app-page-addresses_TC_019
    app = launch_site(multi_page_site())

    launch = hosted_owner.service.launch(app.id, path=padded_page(length))

    assert_that(launch.ticket, is_not(empty()), "the launch returns a ticket")


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "malformed", MALFORMED_PATHS, ids=[item.id for item in MALFORMED_PATHS]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_launch_with_a_malformed_path_is_refused(hosted_owner, launch_site, malformed):
    """Guards behavior that must stay unchanged: the shape check of a launch path."""
    # @case hosted-app-page-addresses_TC_019
    app = launch_site(multi_page_site())

    with pytest.raises(HTTPError) as refused:
        hosted_owner.service.launch(app.id, path=malformed.path)

    should_be_invalid_launch(refused.value)
