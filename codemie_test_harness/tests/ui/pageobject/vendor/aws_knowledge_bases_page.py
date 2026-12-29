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

"""Page object for Settings > AWS > Knowledge Bases of one AWS setting.

URL: /settings/aws/data-sources/<setting id>. Each knowledge base is a card (role "button")
showing "ID: <knowledge base id>", with Install / Uninstall / Details / Open in Codemie actions.
"""

import re

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage


class AwsKnowledgeBasesPage(BasePage):
    """Knowledge bases of one AWS setting."""

    def page_url(self, setting_id: str) -> str:
        return f"/settings/aws/data-sources/{setting_id}"

    def knowledge_base_card(self, knowledge_base_id: str):
        """Card of the knowledge base, found by its 'ID: <id>' subtitle."""
        return self.page.get_by_role("button").filter(
            has_text=f"ID: {knowledge_base_id}"
        )

    def uninstall_button(self, knowledge_base_id: str):
        """Uninstall action on the knowledge base card (shown once it is installed)."""
        return self.knowledge_base_card(knowledge_base_id).get_by_role(
            "button", name="Uninstall"
        )

    def install_button(self, knowledge_base_id: str):
        """Install action on the knowledge base card."""
        return self.knowledge_base_card(knowledge_base_id).get_by_role(
            "button", name="Install"
        )

    @property
    def not_found_heading(self):
        """'Page Not Found' heading of the 404 page."""
        return self.page.get_by_role("heading", name="Page Not Found")

    @step
    def navigate_to(self, setting_id: str):
        """Open the knowledge base list of the AWS setting."""
        self.page.goto(self.page_url(setting_id))
        self.page.wait_for_load_state("domcontentloaded", timeout=30000)
        self.dismiss_guided_tour_if_shown()
        return self

    @step
    def install(self, knowledge_base_id: str):
        """Click Install on the knowledge base card."""
        self.install_button(knowledge_base_id).click()
        return self

    @step
    def require_install_offered(self, knowledge_base_id: str):
        """The knowledge base card is listed and offers Install (prepared, not installed).

        Calls pytest.fail instead of raising AssertionError, so an expected-failure marker
        limited to AssertionError cannot absorb a broken setup.
        """
        try:
            self.install_button(knowledge_base_id).wait_for(
                state="visible", timeout=30000
            )
        except PlaywrightTimeoutError:
            pytest.fail(
                f"Precondition not met: knowledge base {knowledge_base_id} is not listed "
                "with an Install action (missing, or already installed)"
            )
        return self

    @step
    def require_toast(self, text: str):
        """The confirmation toast is shown; pytest.fail otherwise (not AssertionError)."""
        try:
            self.toast.should_show(text)
        except AssertionError as error:
            pytest.fail(f"Install did not show the '{text}' toast: {error}")
        return self

    @step
    def should_land_on_valid_page_after_install(
        self, setting_id: str, knowledge_base_id: str
    ):
        """After Install the user is on a valid page with the knowledge base installed.

        Valid landing pages (codemie-ui src/router.tsx):
        - the knowledge base list of the setting, route
          'settings/aws/data-sources/:settingId' (id 'aws-data-source-settings-detail');
        - the installed knowledge base view, route 'data-sources/:id'
          (id 'data-source-details'), which "Open in Codemie" opens with the CodeMie id.
        The faulty navigation happens on the Install click itself, so by the time the
        caller has seen the success toast the URL has settled.
        """
        valid_landing_url = re.compile(
            rf"(/settings/aws/data-sources/{re.escape(setting_id)}"
            r"|(?<!/aws)/data-sources/[^/?#]+)/?([?#].*)?$"
        )
        expect(self.page).to_have_url(valid_landing_url)
        expect(self.not_found_heading).to_have_count(0)
        if self.page.url.split("?")[0].rstrip("/").endswith(setting_id):
            expect(self.uninstall_button(knowledge_base_id)).to_be_visible(
                timeout=30000
            )
        return self
