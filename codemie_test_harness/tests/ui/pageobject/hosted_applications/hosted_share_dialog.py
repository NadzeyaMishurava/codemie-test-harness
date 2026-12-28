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

"""Page object for the share dialog of a hosted application: people by name and the share link.

Adding a person takes effect on Save; removing one takes effect on the click. So does the access of
a person, view only or view and download, but allowing the download asks for a confirmation first.
The share link is created by the first copy when the application has none.
"""

import re

from hamcrest import assert_that, contains_string, less_than_or_equal_to
from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.test_data.hosted_application_ui_test_data import (
    ALLOW_DOWNLOAD_CONFIRMATION,
    ALLOW_DOWNLOAD_TITLE,
    LINK_COPIED_TOAST,
    LINK_REVOKED_TOAST,
    REVOKE_LINK_CONFIRMATION,
    SEARCH_EMPTY_TEXT,
    SHARING_UPDATED_TOAST,
    USER_REMOVED_TOAST,
    VIA_LINK_BADGE,
    VIEW_AND_DOWNLOAD,
    VIEW_ONLY,
)
from codemie_test_harness.tests.ui.pageobject.components.toast import ALL_VARIANTS


# The text of the control that shows and changes the access of a person.
ACCESS_VALUE = re.compile(rf"^({re.escape(VIEW_ONLY)}|{re.escape(VIEW_AND_DOWNLOAD)})$")


class HostedShareDialog(BasePage):
    """The 'Share "<application name>"' dialog."""

    def __init__(self, page, app_name: str):
        super().__init__(page)
        self.app_name = app_name

    # ------------------------------------------------------------------
    # Locators
    # ------------------------------------------------------------------
    @property
    def heading(self) -> Locator:
        """Dialog title: 'Share "<application name>"'."""
        return self.page.get_by_role("heading", name=f'Share "{self.app_name}"')

    @property
    def dialog(self) -> Locator:
        """The dialog, scoped by its title."""
        return self.page.get_by_role("dialog").filter(has=self.heading)

    @property
    def search_input(self) -> Locator:
        """People search of the dialog: a multiselect whose own input is read-only and hidden.

        It takes no click; its visible label container opens the search panel.
        """
        return self.dialog.get_by_role("combobox", name="Search users by name or email")

    @property
    def search_trigger(self) -> Locator:
        """Visible label of the people search, beside its hidden input; a click opens or closes the panel.

        The dialog holds one multiselect, the people search.
        """
        return self.dialog.locator('[data-pc-section="labelcontainer"]')

    @property
    def search_panel(self) -> Locator:
        """Panel of the people search; rendered at the end of the page, outside the dialog."""
        return self.page.locator('[data-pc-section="panel"]').filter(
            has=self.page.get_by_role("listbox")
        )

    @property
    def search_box(self) -> Locator:
        """Text box of the search panel that takes the query."""
        return self.search_panel.get_by_role("searchbox")

    @property
    def options(self) -> Locator:
        """Every person the search offers."""
        return self.search_panel.get_by_role("option")

    def option(self, name: str) -> Locator:
        """The person the search offers under this display name."""
        return self.search_panel.get_by_role("option", name=name)

    @property
    def search_empty_text(self) -> Locator:
        """Text the search shows when it offers nobody."""
        return self.search_panel.get_by_text(SEARCH_EMPTY_TEXT)

    def access_entry(self, email: str) -> Locator:
        """The 'People With Access' entry of the person with this e-mail."""
        return self.dialog.get_by_role("listitem").filter(has_text=email)

    def remove_button(self, name: str) -> Locator:
        """'Remove <name>' button of a 'People With Access' entry.

        Scoped to the list: a person picked in the search but not saved yet carries a chip with
        the same label.
        """
        return self.dialog.get_by_role("listitem").get_by_role(
            "button", name=f"Remove {name}", exact=True
        )

    def access_controls(self, email: str) -> Locator:
        """Every select control in the entry of a person; none for one who came through the link."""
        return self.access_entry(email).get_by_role("combobox")

    def access_value(self, email: str) -> Locator:
        """The visible access of a person, which opens the choices on a click.

        The control has three comboboxes: the visible one, a hidden input named 'Access for <name>',
        which has no text, and a hidden native select, which holds the text of the choice too but is
        not part of the "input" section.
        """
        return (
            self.access_controls(email)
            .and_(self.page.locator('[data-pc-section="input"]'))
            .filter(has_text=ACCESS_VALUE)
        )

    def access_input(self, email: str, name: str) -> Locator:
        """The input named 'Access for <name>', which a screen reader reads as the person's access.

        Name from frontend src/components/sharing/SharedWithList.tsx:88.
        """
        return self.access_entry(email).get_by_role(
            "combobox", name=f"Access for {name}", exact=True
        )

    def access_announcement(self, email: str) -> Locator:
        """Live region of the entry, which announces a chosen access to a screen reader."""
        return self.access_entry(email).get_by_role("status")

    def access_choice(self, access: str) -> Locator:
        """A choice of the open access list, rendered at the end of the page, outside the dialog.

        Scoped to the list: the hidden native select of every entry holds an option too.
        """
        return self.page.get_by_role("listbox").get_by_role(
            "option", name=access, exact=True
        )

    @property
    def allow_confirmation(self) -> Locator:
        """Confirmation asked before a person may download: its own dialog, named by its title."""
        return self.page.get_by_role("dialog", name=ALLOW_DOWNLOAD_TITLE, exact=True)

    @property
    def confirm_allow_button(self) -> Locator:
        """'Allow download' button of the confirmation."""
        return self.allow_confirmation.get_by_role(
            "button", name="Allow download", exact=True
        )

    @property
    def cancel_allow_button(self) -> Locator:
        """Cancel button of the confirmation."""
        return self.allow_confirmation.get_by_role("button", name="Cancel", exact=True)

    @property
    def save_button(self) -> Locator:
        """Save; disabled until a person is picked."""
        return self.dialog.get_by_role("button", name="Save")

    @property
    def copy_link_button(self) -> Locator:
        """Copy share link; creates the link first when the application has none."""
        return self.dialog.get_by_role("button", name="Copy share link")

    @property
    def revoke_link_button(self) -> Locator:
        """Revoke link; present only while the application has a live link."""
        return self.dialog.get_by_role("button", name="Revoke link", exact=True)

    @property
    def revoke_confirmation(self) -> Locator:
        """Confirmation asked before the link is revoked: its own dialog, named by its title.

        Title from frontend src/components/sharing/ShareLinkSection.tsx:39.
        """
        return self.page.get_by_role(
            "dialog", name=REVOKE_LINK_CONFIRMATION, exact=True
        )

    @property
    def confirm_revoke_button(self) -> Locator:
        """'Revoke link' button of the confirmation.

        Label from frontend src/components/sharing/ShareLinkSection.tsx:150.
        """
        return self.revoke_confirmation.get_by_role(
            "button", name="Revoke link", exact=True
        )

    def error_text(self, message: str) -> Locator:
        """The refusal message the dialog shows under the list after a failed Save.

        Only the paragraph: while the dialog is open it also holds the screen-reader copy of every
        notification, with the same text. The paragraph holds the server's message (frontend
        src/components/sharing/SharePopup.tsx:213 and :296).
        """
        return self.dialog.locator("p").filter(
            has_text=re.compile(rf"^{re.escape(message)}$")
        )

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    @step
    def open_search(self):
        """Open the search panel; a panel already open stays open."""
        if not self.search_box.is_visible():
            self.search_trigger.click()
        expect(self.search_box).to_be_visible()
        return self

    @step
    def search(self, query: str):
        """Type a search into the panel and wait until the platform has answered it."""
        self.open_search()
        with self.page.expect_response(
            lambda response: "/sharable-users" in response.url
        ):
            self.search_box.fill(query)
        return self

    @step
    def pick(self, name: str):
        """Pick a person the search offers."""
        self.option(name).click()
        return self

    @step
    def save(self):
        """Close the search list, press Save and wait for the platform's answer."""
        # The open search list covers Save.
        self.heading.click()
        with self.page.expect_response(
            lambda response: response.url.endswith("/share")
            and response.request.method == "POST"
        ):
            self.save_button.click()
        return self

    @step
    def add(self, query: str, name: str):
        """Search a person, pick them and press Save."""
        return self.search(query).pick(name).save()

    @step
    def remove(self, name: str):
        """Remove a person from 'People With Access'; it takes effect on the click."""
        with self.page.expect_response(
            lambda response: response.url.endswith("/share")
            and response.request.method == "DELETE"
        ):
            self.remove_button(name).click()
        return self

    @step
    def choose_access(self, email: str, access: str):
        """Open the access list of a person and choose an entry."""
        self.access_value(email).click()
        self.access_choice(access).click()
        return self

    @step
    def ask_to_allow_download(self, email: str):
        """Choose 'View and download' for a person; the confirmation opens."""
        self.choose_access(email, VIEW_AND_DOWNLOAD)
        expect(self.allow_confirmation).to_be_visible()
        return self

    @step
    def cancel_allowing_download(self):
        """Press Cancel in the confirmation; it closes."""
        self.cancel_allow_button.click()
        expect(self.allow_confirmation).to_be_hidden()
        return self

    @step
    def confirm_allowing_download(self):
        """Press 'Allow download' and wait for the platform's answer, whatever it is."""
        with self.page.expect_response(
            lambda response: response.url.endswith("/download-access")
            and response.request.method == "POST"
        ):
            self.confirm_allow_button.click()
        expect(self.allow_confirmation).to_be_hidden()
        return self

    @step
    def stop_download(self, email: str):
        """Choose 'View only' for a person and wait for the platform's answer.

        The request goes out with no other press, so it only comes when nothing is asked first.
        """
        with self.page.expect_response(
            lambda response: response.url.endswith("/download-access")
            and response.request.method == "DELETE"
        ):
            self.choose_access(email, VIEW_ONLY)
        return self

    @step
    def copy_link(self):
        """Press Copy share link and wait for the copy to be confirmed."""
        self.copy_link_button.click()
        self.toast.should_show(LINK_COPIED_TOAST, ALL_VARIANTS, exact=True)
        return self

    @step
    def revoke_link(self):
        """Press Revoke link, confirm, and wait for the platform's answer."""
        self.revoke_link_button.click()
        with self.page.expect_response(
            lambda response: response.url.endswith("/share-link")
            and response.request.method == "DELETE"
        ):
            self.confirm_revoke_button.click()
        return self

    def clipboard_text(self) -> str:
        """What the browser's clipboard holds; the context needs the clipboard permissions."""
        return self.page.evaluate("() => navigator.clipboard.readText()")

    # ------------------------------------------------------------------
    # Assertions
    # ------------------------------------------------------------------
    @step
    def should_be_open(self):
        expect(self.heading).to_be_visible()
        return self

    @step
    def should_offer(self, name: str):
        """The search offers the person with this display name."""
        expect(self.option(name)).to_be_visible()
        return self

    @step
    def should_offer_nobody_instead_of(self, previous: str):
        """The latest search offers no person.

        The panel keeps the options of the search before until the new answer replaces them, and
        shows the empty-search text before any search too. Waiting for ``previous``, a person the
        search before offered, to go first makes sure the checks read the latest answer.
        """
        expect(self.option(previous)).to_have_count(0)
        expect(self.options).to_have_count(0)
        expect(self.search_empty_text).to_be_visible()
        return self

    @step
    def should_list(self, email: str):
        """'People With Access' lists the person."""
        expect(self.access_entry(email)).to_be_visible()
        return self

    @step
    def should_not_list(self, email: str):
        """'People With Access' does not list the person."""
        expect(self.access_entry(email)).to_have_count(0)
        return self

    @step
    def should_show_access(self, email: str, access: str):
        """The entry of the person shows this access."""
        expect(self.access_value(email)).to_have_text(access)
        return self

    @step
    def should_name_access(self, email: str, name: str, access: str):
        """The input a screen reader reads holds this access."""
        expect(self.access_input(email, name)).to_have_value(access)
        return self

    @step
    def should_tell_screen_readers_access_is_unchanged(
        self, email: str, name: str, access: str, refused: str
    ):
        """A screen reader still gets ``access``, and ``refused`` is not announced as selected."""
        self.should_name_access(email, name, access)
        expect(self.access_announcement(email)).not_to_have_text(f"{refused} selected")
        return self

    @step
    def should_show_access_by_link(self, email: str):
        """The person came through the share link: the entry says so and offers no access choice."""
        expect(
            self.access_entry(email).get_by_text(VIA_LINK_BADGE, exact=True)
        ).to_be_visible()
        expect(self.access_controls(email)).to_have_count(0)
        return self

    @step
    def should_explain_allowing_download(self):
        """The confirmation says what the person will get."""
        expect(
            self.allow_confirmation.get_by_text(ALLOW_DOWNLOAD_CONFIRMATION, exact=True)
        ).to_be_visible()
        return self

    @step
    def should_ask_no_confirmation(self):
        """No confirmation is open."""
        expect(self.allow_confirmation).to_have_count(0)
        return self

    @step
    def should_have_confirmation_no_wider_than_itself(self, max_width: int):
        """The confirmation is no wider than the share dialog, and neither exceeds ``max_width``."""
        share_width = self.layout_width(self.dialog)
        assert_that(
            share_width,
            less_than_or_equal_to(max_width),
            "the width of the share dialog",
        )
        assert_that(
            self.layout_width(self.allow_confirmation),
            less_than_or_equal_to(share_width),
            "the width of the confirmation",
        )
        return self

    @staticmethod
    def layout_width(dialog: Locator) -> int:
        """Width of a dialog in the layout, which its opening animation does not scale."""
        return dialog.evaluate("element => element.offsetWidth")

    @step
    def should_be_closed_after_sharing(self):
        """Save closed the dialog and said the sharing was updated."""
        self.toast.should_show(SHARING_UPDATED_TOAST, ALL_VARIANTS, exact=True)
        expect(self.heading).to_be_hidden()
        return self

    @step
    def should_confirm_removal(self):
        self.toast.should_show(USER_REMOVED_TOAST, ALL_VARIANTS, exact=True)
        return self

    @step
    def should_have_link(self):
        """The application has a live link: the dialog offers to revoke it."""
        expect(self.revoke_link_button).to_be_visible()
        return self

    @step
    def should_have_no_link(self):
        """The link is revoked: the dialog says so and no longer offers to revoke it."""
        self.toast.should_show(LINK_REVOKED_TOAST, ALL_VARIANTS, exact=True)
        expect(self.revoke_link_button).to_have_count(0)
        return self

    @step
    def should_have_copied(self, text: str):
        """The clipboard holds a link containing ``text``."""
        assert_that(
            self.clipboard_text(),
            contains_string(text),
            "the copied share link is in the clipboard",
        )
        return self

    @step
    def should_show_error(self, message: str):
        """The dialog stays open and shows the refusal message, also as a notification."""
        expect(self.heading).to_be_visible()
        expect(self.error_text(message)).to_be_visible()
        self.toast.should_show(message, ALL_VARIANTS, exact=True)
        return self

    @step
    def should_notify(self, message: str):
        """The dialog stays open and a notification shows this message."""
        expect(self.heading).to_be_visible()
        self.toast.should_show(message, ALL_VARIANTS, exact=True)
        return self
