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

"""Page object for the Versions section of the hosted application details page."""

import re

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.components.options_menu import (
    OptionsMenu,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_go_live_dialogs import (
    HostedActivateDialog,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_page_base import (
    HostedPageBase,
)


class HostedVersionList(HostedPageBase):
    """The versions of an application, newest first, each with an actions menu (managers only)."""

    @property
    def heading(self) -> Locator:
        """Heading of the Versions section."""
        return self.page.get_by_role("heading", name="Versions", exact=True)

    @property
    def access_link_heading(self) -> Locator:
        """Heading of the 'ACCESS LINK' section, drawn in the same pass as the Versions section."""
        return self.page.get_by_role("heading", name="ACCESS LINK", exact=True)

    def actions_button(self, sequence: int) -> Locator:
        """Button that opens the actions menu of one version row."""
        return self.page.get_by_role(
            "button", name=f"Version {sequence} actions", exact=True
        )

    @property
    def action_buttons(self) -> Locator:
        """The actions button of every version row."""
        return self.page.get_by_role("button", name=re.compile(r"Version \d+ actions"))

    def activate_button(self, sequence: int) -> Locator:
        """'Activate version' button of one version row; absent on the live version."""
        return self.page.get_by_role(
            "article", name=f"Version {sequence}", exact=True
        ).get_by_role("button", name="Activate version", exact=True)

    @step
    def press_activate(self, sequence: int) -> HostedActivateDialog:
        """Press 'Activate version' on a row; the window opens and has its answer about the people.

        The window asks who the application is shared with. Two drawn frames after that answer it
        shows what it makes of it, so a check that something is absent reads the final window.
        """
        with self.page.expect_response(
            lambda response: response.url.endswith("/shared-with")
        ) as answered:
            self.activate_button(sequence).click()
        answered.value.finished()
        self.page.evaluate(
            "() => new Promise(done => "
            "requestAnimationFrame(() => requestAnimationFrame(done)))"
        )
        dialog = HostedActivateDialog(self.page)
        dialog.should_be_open()
        return dialog

    @step
    def open_version_menu(self, sequence: int) -> OptionsMenu:
        """Open the actions menu of the version with this sequence number."""
        self.actions_button(sequence).click()
        menu = OptionsMenu(self.page)
        menu.should_be_open()
        return menu

    @step
    def should_be_absent(self):
        """The loaded page shows no Versions section and no version actions."""
        expect(self.access_link_heading).to_be_visible()
        expect(self.heading).to_have_count(0)
        expect(self.action_buttons).to_have_count(0)
        return self
