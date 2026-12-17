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

"""
UI tests for the menus of an OSS standalone deployment.

OSS standalone offers integrations and analytics in the left menu, and Profile, Projects
management and Users management in Settings. Everything else the full platform has must
be absent, and a menu item outside these lists fails a test too.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.settings_sidebar_page import (
    SettingsSidebarPage,
)
from codemie_test_harness.tests.ui.pageobject.integrations.integrations_page import (
    IntegrationsPage,
)
from codemie_test_harness.tests.ui.pageobject.navigation.navigation_menu_page import (
    NavigationMenuPage,
)
from codemie_test_harness.tests.ui.test_data.oss_standalone_menu_test_data import (
    FULL_PLATFORM_SETTINGS_ITEMS,
    OSS_LEFT_MENU_ITEMS,
    OSS_SETTINGS_GROUPS,
    OSS_SETTINGS_ITEMS,
)
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver

pytestmark = pytest.mark.skipif(
    not EnvironmentResolver.is_oss_standalone(),
    reason="Checks the menus of an OSS standalone deployment",
)

# Items shown on OSS standalone although the deployment does not offer them.
_SHOWN_ON_OSS = {
    "Activity events": "known bug: oss-standalone-shows-activity-events",
    "Customer Configuration": "known bug: oss-standalone-shows-customer-configuration",
    "Model management": "known bug: oss-standalone-shows-model-management",
}

FULL_PLATFORM_SETTINGS_PARAMS = [
    pytest.param(
        item,
        marks=pytest.mark.xfail(strict=True, reason=_SHOWN_ON_OSS[item])
        if item in _SHOWN_ON_OSS
        else (),
        id=item,
    )
    for item in FULL_PLATFORM_SETTINGS_ITEMS
]


@pytest.mark.oss_standalone
@pytest.mark.ui
def test_left_menu_shows_only_integrations_and_analytics(page):
    IntegrationsPage(page).navigate_to().should_have_page_title()
    nav = NavigationMenuPage(page)
    nav.ensure_expanded()

    nav.should_have_only_nav_items(OSS_LEFT_MENU_ITEMS)


@pytest.mark.oss_standalone
@pytest.mark.ui
def test_settings_menu_shows_profile_project_and_user_management(page):
    sidebar = SettingsSidebarPage(page).open_with_administration_expanded()

    sidebar.should_have_sidebar_items(OSS_SETTINGS_ITEMS)


@pytest.mark.parametrize("item", FULL_PLATFORM_SETTINGS_PARAMS)
@pytest.mark.oss_standalone
@pytest.mark.ui
def test_settings_menu_hides_full_platform_item(page, item):
    sidebar = SettingsSidebarPage(page).open_with_administration_expanded()

    sidebar.should_not_see_sidebar_item(item)


@pytest.mark.oss_standalone
@pytest.mark.ui
def test_settings_menu_has_no_unknown_item_or_group(page):
    sidebar = SettingsSidebarPage(page).open_with_administration_expanded()

    sidebar.should_have_no_item_outside(
        OSS_SETTINGS_ITEMS + FULL_PLATFORM_SETTINGS_ITEMS, OSS_SETTINGS_GROUPS
    )
