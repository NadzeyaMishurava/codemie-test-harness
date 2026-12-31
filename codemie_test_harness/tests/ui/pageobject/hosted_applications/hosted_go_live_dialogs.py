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

"""Page objects for the windows that make a version live: Activate a version and Reinstate.

Both remind whoever acts of the people who will be able to download the version's original.
"""

from hamcrest import assert_that, greater_than, less_than_or_equal_to
from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_page_base import (
    HostedPageBase,
)
from codemie_test_harness.tests.ui.test_data.hosted_application_ui_test_data import (
    DOWNLOAD_REMINDER,
    DOWNLOAD_REMINDER_INTRO,
)

# The window reads the application again before it opens, which is slow on a loaded stand.
OPEN_TIMEOUT_MS = 30_000


class HostedGoLiveDialog(HostedPageBase):
    """What the windows share: the reminder about downloads and the size of the window."""

    title: str
    confirm_label: str

    @property
    def dialog(self) -> Locator:
        """The window, named by its title."""
        return self.page.get_by_role("dialog", name=self.title, exact=True)

    @property
    def confirm_button(self) -> Locator:
        """The button that makes the version live."""
        return self.dialog.get_by_role("button", name=self.confirm_label, exact=True)

    @property
    def dismiss_button(self) -> Locator:
        """Cancel button of the window."""
        return self.dialog.get_by_role("button", name="Cancel", exact=True)

    @property
    def reminder(self) -> Locator:
        """The sentence that says what people with download access can download."""
        return self.dialog.get_by_text(DOWNLOAD_REMINDER, exact=True)

    @property
    def people_intro(self) -> Locator:
        """The line above the names."""
        return self.dialog.get_by_text(DOWNLOAD_REMINDER_INTRO, exact=True)

    @property
    def people_list(self) -> Locator:
        """The list of the people who can download."""
        return self.dialog.get_by_role("list", name="Users with download access")

    @property
    def people(self) -> Locator:
        """The name of each person who can download."""
        return self.people_list.get_by_role("listitem")

    @step
    def cancel(self):
        """Press Cancel; the window closes."""
        self.dismiss_button.click()
        expect(self.dialog).to_be_hidden()
        return self

    @step
    def should_be_open(self):
        """The window is shown."""
        expect(self.dialog).to_be_visible(timeout=OPEN_TIMEOUT_MS)
        return self

    @step
    def should_remind_about(self, names: list[str]):
        """The window reminds of downloads and lists exactly these people, in this order."""
        expect(self.reminder).to_be_visible()
        expect(self.people_intro).to_be_visible()
        expect(self.people).to_have_text(names)
        return self

    @step
    def should_remind_without_names(self):
        """The window reminds of downloads but has no line and no list for the people."""
        expect(self.reminder).to_be_visible()
        expect(self.people_intro).to_have_count(0)
        expect(self.people_list).to_have_count(0)
        return self

    @step
    def should_show_no_reminder(self):
        """The window says nothing about downloads."""
        expect(self.dialog).to_be_visible()
        expect(self.reminder).to_have_count(0)
        expect(self.people_list).to_have_count(0)
        return self

    @step
    def should_be_no_wider_than(self, width: int):
        """The layout width of the window, which its opening animation does not scale."""
        assert_that(
            self.dialog.evaluate("element => element.offsetWidth"),
            less_than_or_equal_to(width),
            f"the width of the window '{self.title}'",
        )
        return self

    @step
    def should_scroll_people_inside_the_screen(self):
        """The list is taller than its box and scrolls to its last name; the window fits the screen."""
        expect(self.dialog).to_be_in_viewport(ratio=1)
        expect(self.dismiss_button).to_be_in_viewport(ratio=1)
        expect(self.confirm_button).to_be_in_viewport(ratio=1)
        hidden_height = self.people_list.evaluate(
            "element => element.scrollHeight - element.clientHeight"
        )
        assert_that(hidden_height, greater_than(0), "the part of the list out of sight")
        expect(self.people.last).not_to_be_in_viewport()
        self.people.last.scroll_into_view_if_needed()
        expect(self.people.last).to_be_in_viewport()
        return self


class HostedActivateDialog(HostedGoLiveDialog):
    """'Activate this version?', opened from the version list."""

    title = "Activate this version?"
    confirm_label = "Activate version"

    @step
    def activate(self):
        """Press 'Activate version', wait for the platform's answer; the window closes."""
        with self.page.expect_response(
            lambda response: response.url.endswith("/activate")
            and response.request.method == "POST"
        ):
            self.confirm_button.click()
        expect(self.dialog).to_be_hidden()
        return self


class HostedReinstateDialog(HostedGoLiveDialog):
    """'Reinstate this application?', opened by a moderator from the application's menu."""

    title = "Reinstate this application?"
    confirm_label = "Reinstate"

    @property
    def reason_input(self) -> Locator:
        """The required reason."""
        return self.dialog.get_by_role("textbox", name="Reason")

    @step
    def reinstate(self, reason: str):
        """Type a reason, press Reinstate, wait for the platform's answer; the window closes."""
        self.reason_input.fill(reason)
        with self.page.expect_response(
            lambda response: response.url.endswith("/security/reinstate")
            and response.request.method == "POST"
        ):
            self.confirm_button.click()
        expect(self.dialog).to_be_hidden()
        return self
