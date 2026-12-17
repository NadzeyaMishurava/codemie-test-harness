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

"""Page object for the user scheduler form: 'New User Scheduler' and 'Edit Scheduler'.

Both pages mount the shared SettingsForm (src/pages/schedulers/NewUserSchedulerPage.tsx:69), so
the form fields and the Resource picker come from CreateIntegrationPage.
"""

import re
from urllib.parse import urlencode

from codemie_sdk.models.integration import CredentialTypes
from hamcrest import assert_that, has_length
from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.integrations.create_integration_page import (
    CreateIntegrationPage,
)
from codemie_test_harness.tests.ui.test_data.scheduler_resource_search_test_data import (
    SCHEDULER_CREATED_TOAST,
)

NEW_USER_SCHEDULER_URL = re.compile(r"/schedulers/user/new/?$")
EDIT_USER_SCHEDULER_PATH = "/schedulers/user/edit"


# noinspection PyArgumentList
class SchedulerFormPage(CreateIntegrationPage):
    """The user scheduler create and edit form."""

    @property
    def new_form_heading(self) -> Locator:
        """Heading 'New User Scheduler'."""
        return self.page.get_by_role("heading", name="New User Scheduler")

    @property
    def edit_form_heading(self) -> Locator:
        """Heading 'Edit Scheduler'."""
        return self.page.get_by_role("heading", name="Edit Scheduler")

    @property
    def save_button(self) -> Locator:
        """'Save' button in the page header."""
        return self.page.get_by_role("button", name="Save", exact=True)

    @step
    def navigate_to_edit_user_scheduler(self, project_name: str, alias: str):
        """Open the edit page of the user scheduler.

        The page takes credential_type 'Scheduler'; a lowercase value redirects to the list
        with 'Setting not found'.
        """
        query = urlencode(
            {
                "project_name": project_name,
                "credential_type": CredentialTypes.SCHEDULER.value,
                "alias": alias,
            }
        )
        self.page.goto(f"{EDIT_USER_SCHEDULER_PATH}?{query}")
        expect(self.edit_form_heading).to_be_visible(timeout=30000)
        return self

    @step
    def save(self):
        """Save the scheduler."""
        self.save_button.click()
        return self

    @step
    def should_stay_on_new_user_scheduler_form(self):
        """The browser is still on the New User Scheduler form, in its only tab (AC-10)."""
        expect(self.page).to_have_url(NEW_USER_SCHEDULER_URL)
        expect(self.new_form_heading).to_be_visible()
        assert_that(
            self.page.context.pages,
            has_length(1),
            "Selecting a resource opened another browser tab",
        )
        return self

    @step
    def should_show_scheduler_created(self):
        """The 'Scheduler created successfully' toast is shown (an info toast)."""
        self.toast.should_show(SCHEDULER_CREATED_TOAST, ("info",))
        return self
