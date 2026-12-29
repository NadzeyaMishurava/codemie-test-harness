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

"""Page object for the scheduler forms: 'New Scheduler' (User or Project scope, chosen in the
form) and the edit forms 'Edit Scheduler' and 'Edit Project Scheduler'.

The pages mount the shared SettingsForm (src/pages/schedulers/NewSchedulerPage.tsx), so the form
fields and the Resource picker come from CreateIntegrationPage.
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
from codemie_test_harness.tests.ui.pageobject.integrations.scope_toggle import (
    ScopeToggleMixin,
)
from codemie_test_harness.tests.ui.test_data.scheduler_resource_search_test_data import (
    SCHEDULER_CREATED_TOAST,
)
from codemie_test_harness.tests.ui.test_data.schedulers_unified_list_test_data import (
    EDIT_HEADING_BY_SCOPE,
    NEW_SCHEDULER_HEADING,
)

NEW_SCHEDULER_PATH = "/schedulers/new"
EDIT_USER_SCHEDULER_PATH = "/schedulers/user/edit"


# noinspection PyArgumentList
class SchedulerFormPage(ScopeToggleMixin, CreateIntegrationPage):
    """The scheduler create and edit forms."""

    @property
    def new_form_heading(self) -> Locator:
        """Heading 'New Scheduler'."""
        return self.page.get_by_role("heading", name=NEW_SCHEDULER_HEADING, exact=True)

    @property
    def form_cancel_button(self) -> Locator:
        """'Cancel' button in the page header."""
        return self.page.get_by_role("button", name="Cancel", exact=True)

    def edit_heading(self, scope_label: str) -> Locator:
        """Heading of the edit form of a 'User' or 'Project' scheduler."""
        return self.page.get_by_role(
            "heading", name=EDIT_HEADING_BY_SCOPE[scope_label], exact=True
        )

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
    def navigate_to_legacy_new_form(self, kind: str):
        """Open the address the separate create pages had, '/schedulers/user/new' or
        '/schedulers/project/new', which redirects to the New Scheduler form."""
        self.page.goto(f"/schedulers/{kind.lower()}/new")
        return self

    @step
    def cancel(self):
        """Press Cancel, which returns to the Schedulers list."""
        self.form_cancel_button.click()
        return self

    @step
    def wait_until_new_form_open(self):
        """Wait for the New Scheduler form and clear the guided tour a fresh user sees on it."""
        self.should_show_new_form()
        self.dismiss_guided_tour_if_shown()
        return self

    @step
    def should_show_new_form(self):
        """The New Scheduler form is open."""
        expect(self.new_form_heading).to_be_visible(timeout=30000)
        return self

    @step
    def should_be_on_new_form_for_scope(self, label: str):
        """The address is '/schedulers/new?scope=<user|project>' and the form shows the scope."""
        expect(self.page).to_have_url(
            re.compile(rf"{re.escape(NEW_SCHEDULER_PATH)}/?\?scope={label.lower()}$")
        )
        self.should_show_new_form()
        self.should_have_scope_selected(label)
        return self

    @step
    def should_not_allow_project_scope(self):
        """The Project option of the Scope toggle is marked unavailable and a click leaves User chosen."""
        project_button = self.scope_button("Project")
        expect(project_button).to_have_attribute("aria-disabled", "true")
        project_button.click(force=True)
        self.should_have_scope_selected("User")
        return self

    @step
    def should_show_edit_form(self, scope_label: str):
        """The edit form of the 'User' or 'Project' scheduler is open, at its own address."""
        expect(self.page).to_have_url(
            re.compile(rf"/schedulers/{scope_label.lower()}/edit\?")
        )
        expect(self.edit_heading(scope_label)).to_be_visible(timeout=30000)
        return self

    @step
    def should_stay_on_new_user_scheduler_form(self):
        """The browser is still on the New Scheduler form of User scope, in its only tab (AC-10)."""
        self.should_be_on_new_form_for_scope("User")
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
