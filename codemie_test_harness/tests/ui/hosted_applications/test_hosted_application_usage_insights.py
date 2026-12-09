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

"""UI test for the Hosted Applications Usage widget of Analytics > Insights, as a plain user.

tests/ui/conftest.py's autouse ``login`` signs in as the AUTH_USERNAME account. This module
overrides it: the browser signs in as a user created for the test, who opened two applications of
other people. Users, projects and applications are made through the API and removed after the test.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.analytics.hosted_usage_widget import (
    HostedUsageWidget,
)
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.hosted_sharing_utils import SharingWorld
from codemie_test_harness.tests.utils.hosted_usage_utils import (
    open_app,
    wait_for_hidden_name,
    wait_for_rows,
)

CAPABILITY = "features:hostedApplications"


@pytest.fixture
def opener(hosted_people):
    """A plain user the browser signs in as, created before the sign-in."""
    return hosted_people.user()


@pytest.fixture(autouse=True)
def login(page, opener):
    """Override tests/ui/conftest.py login: sign in as the opener."""
    LoginPage(page).login_suppressing_popups(
        opener.email,
        opener.password,
        opener.user_id,
        CredentialsManager.get_required_parameter("FRONTEND_URL"),
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_insights_widget_lists_the_apps_the_user_opened_with_a_hidden_identity_row(
    page, hosted_people, opener
):
    # @case hosted-app-usage-analytics_TC_016
    published = SharingWorld(hosted_people, shared=False, published=True)
    revoked = SharingWorld(hosted_people, shared=False, published=False)
    revoked.creator.service.share_with_users(revoked.app_id, [opener.user_id])
    open_app(opener, published.app_id)
    open_app(opener, revoked.app_id)
    revoked.creator.service.unshare(revoked.app_id, [opener.user_id])
    wait_for_rows(opener.client, {published.app_id: 1, revoked.app_id: 1})
    wait_for_hidden_name(opener.client, revoked.app_id)

    widget = HostedUsageWidget(page).open()

    widget.should_list(published.app_name, opens=1, unique_users=1, linked=False)
    widget.should_list_private_row(opens=1, unique_users=1)
