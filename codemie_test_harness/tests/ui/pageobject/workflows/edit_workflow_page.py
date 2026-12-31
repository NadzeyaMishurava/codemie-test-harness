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

import re

from hamcrest import assert_that
from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.workflows.base_workflow_form_page import (
    BaseWorkflowFormPage,
)


# The integrations list the editor loads for its tool and assistant nodes.
INTEGRATIONS_URL_PATTERN = re.compile(r"/v1/settings/user/available(\?.*)?$")

_INTEGRATIONS_TIMEOUT_MS = 30000


class EditWorkflowPage(BaseWorkflowFormPage):
    """Page object for the Edit Workflow page.

    The Edit Workflow page uses the same visual editor as Create Workflow page.
    All form fields, toolbar buttons, canvas, and nodes are inherited from BaseWorkflowFormPage.
    """

    page_url = "/workflows"

    def __init__(self, page):
        super().__init__(page)
        self._held_integrations_routes = []

    # ====================
    # PROPERTIES
    # ====================

    @property
    def page_title(self) -> Locator:
        """Page title 'Edit Workflow'."""
        return self.page.get_by_role("heading", name="Edit Workflow")

    # ====================
    # NAVIGATION METHODS
    # ====================

    @step
    def navigate_to(self, workflow_id: str, wait_for_network_idle: bool = True):
        """Navigate to the Edit Workflow page with workflow ID.

        Pass ``wait_for_network_idle=False`` while a request is held (the network never
        goes idle then); the method waits for the canvas instead.
        """
        url = f"{self.page_url}/{workflow_id}/edit"
        self.page.goto(url)
        if not wait_for_network_idle:
            expect(self.canvas).to_be_visible()
            return
        # Wait for the visual editor canvas to finish loading before returning
        self.wait_for_page_load()

    @step
    def navigate_to_with_integrations_loaded(self, workflow_id: str):
        """Open the editor and wait for the integrations list and the workflow's nodes.

        A Tool node opened before the integrations have loaded shows no saved integration
        (known defect, see ``test_tool_node_integration_load_order.py``). Unlike
        ``navigate_to`` this does not need the network to go idle.
        """
        with self.page.expect_response(
            INTEGRATIONS_URL_PATTERN, timeout=_INTEGRATIONS_TIMEOUT_MS
        ) as integrations:
            self.navigate_to(workflow_id, wait_for_network_idle=False)
        response = integrations.value
        assert_that(
            response.ok,
            f"The integrations list request answered HTTP {response.status}",
        )
        response.finished()
        self.wait_for_workflow_nodes()
        return self

    @step
    def save_workflow(self):
        """Save the workflow from the header and wait for the update confirmation."""
        self.click_save()
        self.toast.should_show("Workflow has been updated successfully!", ("info",))
        return self

    @step
    def save_workflow_with_warnings(self, count: int):
        """Save the workflow from the header when the save reports ``count`` contract warnings.

        Such a save succeeds, but the info toast reads 'Workflow saved with <n> warning(s)'
        instead of the update confirmation (EditWorkflowPage.tsx warningsToast).
        """
        self.click_save()
        noun = "warning" if count == 1 else "warnings"
        self.toast.should_show(f"Workflow saved with {count} {noun}", ("info",))
        return self

    @step
    def hold_integrations_requests(self):
        """Hold every integrations-list request until ``release_held_integrations_requests``,
        so the editor opens a node before its integrations have loaded."""
        self.page.route(
            INTEGRATIONS_URL_PATTERN,
            lambda route: self._held_integrations_routes.append(route),
        )
        return self

    @step
    def release_held_integrations_requests(self):
        """Let the held integrations-list requests through, wait for the last answer and
        stop holding new ones."""
        held, self._held_integrations_routes = self._held_integrations_routes, []
        if held:
            with self.page.expect_response(INTEGRATIONS_URL_PATTERN):
                for route in held:
                    route.continue_()
        # Unrouting also lets through any request held after the list was taken.
        self.page.unroute(INTEGRATIONS_URL_PATTERN)
        return self

    # ====================
    # VERIFICATION METHODS
    # ====================

    @step
    def should_be_on_edit_workflow_page(self):
        """Verify that we are on the Edit Workflow page."""
        expect(self.page_title).to_be_visible()
        expect(self.save_button).to_be_visible()
        expect(self.cancel_button).to_be_visible()
        expect(self.canvas).to_be_visible()
        return self
