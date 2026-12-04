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

"""UI tests for the unique-user count of a published hosted application and for its Usage tab.

The signed-in UI user (tests/ui/conftest.py ``login``) owns the application. The people who open
it are users created for the test, and they open it through the API.
"""

import pytest

from codemie_test_harness.tests.test_data.hosted_usage_test_data import USAGE_VIEWS
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_application_details_page import (
    HostedApplicationDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_applications_page import (
    HostedApplicationsPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_usage_tab import (
    HostedUsageTab,
)
from codemie_test_harness.tests.utils.hosted_usage_utils import (
    open_as_new_users,
    open_app,
    wait_for_opens,
)

CAPABILITY = "features:hostedApplications"
# Openers, the card caption, its accessible name and the details header, for one and two users.
USE_COUNTS = [
    pytest.param(1, "1 use", "1 total use", id="one_user"),
    pytest.param(2, "2 uses", "2 total uses", id="two_users"),
]


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("openers, caption, total", USE_COUNTS)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_marketplace_card_and_details_show_the_unique_user_count_with_the_uses_wording(
    page, ui_live_app, ui_owner_apps, hosted_people, openers, caption, total
):
    # @case hosted-app-usage-analytics_TC_005
    app, _ = ui_live_app
    ui_owner_apps.publish(app.id)
    open_as_new_users(hosted_people, app.id, openers)

    HostedApplicationsPage(page).open_collection_searched_by(
        "marketplace", app.name
    ).should_show_uses_on_card(app.name, caption, total)

    HostedApplicationDetailsPage(page).open(app.id).should_show_total_uses(total)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("view", USAGE_VIEWS, ids=[item.id for item in USAGE_VIEWS])
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_owner_usage_tab_shows_views_tiles_bucket_caption_and_the_tracking_note(
    page, client, ui_live_app, ui_owner_apps, hosted_people, view
):
    # @case hosted-app-usage-analytics_TC_014
    app, _ = ui_live_app
    ui_owner_apps.publish(app.id)
    first, second = hosted_people.user(), hosted_people.user()
    open_app(first, app.id, times=2)
    open_app(second, app.id)
    wait_for_opens(client, app.id, 3)

    HostedApplicationDetailsPage(page).open(app.id)
    usage = HostedUsageTab(page).open_tab()

    usage.should_offer_exactly_the_two_views()
    usage.choose_view(view).should_show_tiles_for(view, opens=3, unique_users=2)
    usage.should_show_since_tracking_figures(unique_users=2)
    usage.should_explain_the_figures()
