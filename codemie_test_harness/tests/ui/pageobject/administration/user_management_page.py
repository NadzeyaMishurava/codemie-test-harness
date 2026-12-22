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

"""Page object for the Users Management administration page.

URL: /settings/administration/users

Locators derived from live UI inspection on 2026-08-18.
For the Auditor role:
  - Create user button is ABSENT
  - 'More options' menu only exposes 'View details' (no Edit/Deactivate/role-change)

Status actions: the row menu ('More options') offers 'Deactivate user' / 'Reactivate user'; each
opens a confirmation dialog titled '<Action> user?' and ends in an info toast
'User deactivated|reactivated successfully' (or an error toast with the backend message). A
deactivated user carries a 'Deactivated' badge under the name.

Default project: the users list marks the stored default inside the Projects cell
(`default-project-marker`); the User Details projects table has one 'Default' radio per project
(`default-radio-<project>`).

Bulk assign (platform admin only, UsersManagementPage.tsx renders row checkboxes and 'Bulk
Actions' under isAdmin): select rows, 'Bulk Actions' > 'Assign to Project' opens a dialog with
a Project select, a Role select, a 'Set as default project' checkbox (no test id, unchecked by
default, reset on reopen) and Cancel / Assign. The 'Bulk Actions' button sits past the right
edge of the viewport at rest; Playwright scrolls it into view on click. A successful Assign
shows an info toast and reloads the list.

Selected member: 'Details' on a project member opens this page with
`?search=<member e-mail>&user_id=<member id>` (ProjectMembersManager.tsx:1002-1005). The row of
that id carries `data-highlighted="true"` (Table.tsx:139) and its name cell
(`#user-name-<id>`) adds a 'Selected member' label (UsersManagementPage.tsx:330-337). A
`user_id` without `search` is ignored (useUsersManagementFilters.ts:63-67); any filter change,
typing in the search box included, clears the selection (:84). When the selected id is not in
the loaded page, `<output class="block" aria-live="polite">` shows a hint (UsersManagementPage.tsx:60, :530).
"""

import re
from typing import List
from urllib.parse import parse_qs, quote, urlencode, urlparse

from hamcrest import assert_that, has_item
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage

# The project name must sit on exactly one rendered line and must not overflow its element.
_SINGLE_LINE_JS = """
el => {
    const text = [...el.childNodes].find(n => n.nodeType === Node.TEXT_NODE);
    if (!text) return false;
    const range = document.createRange();
    range.selectNodeContents(text);
    const lines = new Set([...range.getClientRects()].map(r => Math.round(r.top)));
    return lines.size === 1 && el.scrollWidth <= el.clientWidth + 1;
}
"""

# Project, Default, Role and actions sit left-to-right without overlap and inside the table.
_COLUMNS_LAID_OUT_JS = """
({name, defaultControl, role, unassign, table, headers}) => {
    const box = el => el.getBoundingClientRect();
    const [projectHead, defaultHead, roleHead] = headers.map(box);
    const tableBox = box(table);
    const cells = [name, defaultControl, role, unassign].map(box);
    const ordered = cells.every((b, i) => i === 0 || cells[i - 1].right <= b.left + 1);
    const headersOrdered = projectHead.left < defaultHead.left && defaultHead.left < roleHead.left;
    const inside = cells.every(b => b.left >= tableBox.left - 1 && b.right <= tableBox.right + 1);
    return ordered && headersOrdered && inside;
}
"""


# POST target of the bulk add (the single-user route is '/assignment/<user id>').
_BULK_ASSIGNMENTS_URL = re.compile(r"/v1/projects/[^/?]+/assignments(\?|$)")

# GET of the users list the page loads (src/store/user.ts:453 forwards `search` as is).
_USER_LIST_PATH = "/v1/admin/users"

SELECTED_MEMBER_LABEL = "Selected member"
SELECTED_MEMBER_MISSING_HINT = "Selected user is not on this page, refine the search"


class UserManagementPage(BasePage):
    """Administration > Users Management page."""

    PATH = "/settings/administration/users"

    def __init__(self, page):
        super().__init__(page)
        self._user_list_urls: List[str] = []

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def page_heading(self):
        """'Users management' page heading."""
        return self.page.get_by_role("heading", name="Users management")

    @property
    def user_table(self):
        """The users data table."""
        return self.page.locator("table").first

    @property
    def user_rows(self):
        """All data rows inside the users table body."""
        return self.page.locator("tbody tr")

    def _user_row(self, email: str):
        """Table row of the user with the given email."""
        return self.user_rows.filter(has_text=email)

    def _user_email_button(self, email: str):
        """Button labelled with the user's email address (opens User Details dialog).

        Must be exact: the row's 'More options' button has an `aria-labelledby` that
        includes the user-name element, so its computed accessible name contains the
        email too and a substring match resolves to both buttons.
        """
        return self._user_row(email).get_by_role("button", name=email, exact=True)

    def _row_menu_button(self, email: str):
        """'More options' button in the actions cell of the user's row."""
        return self._user_row(email).get_by_role("button", name="More options")

    @property
    def _row_menu(self):
        """The currently open row action menu."""
        return self.page.locator('[role="menu"]').first

    def _row_menu_item(self, title: str):
        """Item of the open row action menu with the given title."""
        return self._row_menu.locator("button").filter(has_text=title)

    def _status_dialog(self, action: str):
        """Confirmation dialog of a status change ('Deactivate user?' / 'Reactivate user?')."""
        return self.page.get_by_role("dialog", name=f"{action.capitalize()} user?")

    def _deactivated_badge(self, email: str):
        """'Deactivated' status badge in the Name cell of the user's row."""
        return self._user_row(email).get_by_text("Deactivated", exact=True)

    @property
    def user_details_dialog(self):
        """'User Details' dialog panel."""
        return self.page.get_by_role("dialog", name="User Details")

    @property
    def close_user_details_button(self):
        """'Close' button inside the User Details dialog."""
        return self.user_details_dialog.get_by_role("button", name="Close")

    @property
    def search_input(self):
        """Free-text search box above the users table."""
        return self.page.get_by_placeholder("Search", exact=True)

    def _list_project_chip(self, email: str, project: str):
        """Project chip inside the user's Projects cell of the users list."""
        return self._user_row(email).get_by_role("link").filter(has_text=project)

    def _list_default_markers(self, email: str):
        """All 'Default' markers inside the user's Projects cell of the users list."""
        return self._user_row(email).get_by_test_id("default-project-marker")

    @property
    def details_projects_table(self):
        """Projects table inside the User Details dialog (the one with a 'Default' column)."""
        return self.user_details_dialog.locator("table").filter(
            has=self.page.get_by_role("columnheader", name="Default", exact=True)
        )

    def _details_project_row(self, project: str):
        """Row of the project in the User Details projects table."""
        return self.details_projects_table.locator("tbody tr").filter(has_text=project)

    def _project_name_cell(self, project: str):
        """Element holding the project name inside its row of the details table."""
        return self._details_project_row(project).get_by_text(project, exact=True)

    def _default_radio(self, project: str):
        """'Default' radio input of a project row in the User Details projects table."""
        return self.user_details_dialog.locator(f'input[id="default-radio-{project}"]')

    def _default_radio_label(self, project: str):
        """Clickable label of the project's 'Default' radio."""
        return self.user_details_dialog.locator(f'label[for="default-radio-{project}"]')

    @property
    def _default_radios(self):
        """All 'Default' radios of the details projects table."""
        return self.user_details_dialog.get_by_role("radio")

    @property
    def add_project_button(self):
        """'Add Project' button in the User Details dialog."""
        return self.user_details_dialog.get_by_role("button", name="Add Project")

    @property
    def unassign_buttons(self):
        """'Unassign' buttons of all project rows in the User Details dialog."""
        return self.user_details_dialog.get_by_role("button", name="Unassign")

    @property
    def role_selectors(self):
        """Per-project role dropdowns in the User Details projects table."""
        return self.user_details_dialog.locator('[id^="role-"]')

    @property
    def add_project_dialog(self):
        """'Add Project' dialog."""
        return self.page.get_by_role("dialog", name="Add Project")

    @property
    def set_as_default_switch(self):
        """'Set as default' switch inside the Add Project dialog."""
        return self.add_project_dialog.get_by_role("switch", name="Set as default")

    @property
    def unassign_confirmation_dialog(self):
        """Confirmation dialog shown before a project is unassigned."""
        return self.page.get_by_role("dialog", name="Unassign from Project?")

    def _row_checkbox(self, email: str):
        """Selection checkbox of the user's row (rendered for a platform admin only)."""
        return self._user_row(email).get_by_role("checkbox")

    @property
    def row_checkboxes(self):
        """Selection checkboxes of all rows in the users table."""
        return self.user_rows.get_by_role("checkbox")

    @property
    def bulk_actions_button(self):
        """'Bulk Actions' dropdown trigger shown above the table."""
        return self.page.get_by_role("button", name="Bulk Actions")

    @property
    def assign_to_project_menu_item(self):
        """'Assign to Project' item of the open 'Bulk Actions' menu."""
        return self.page.get_by_role("menuitem", name="Assign to Project", exact=True)

    @property
    def assign_to_project_dialog(self):
        """'Assign to Project' bulk dialog."""
        return self.page.get_by_role("dialog", name="Assign to Project")

    @property
    def set_as_default_project_checkbox(self):
        """'Set as default project' checkbox of the Assign to Project dialog (its only checkbox)."""
        return self.assign_to_project_dialog.get_by_role("checkbox")

    @property
    def _set_as_default_project_label(self):
        """Clickable label of the 'Set as default project' checkbox."""
        return self.assign_to_project_dialog.get_by_text(
            "Set as default project", exact=True
        )

    @property
    def set_as_default_project_text(self):
        """Any 'Set as default project' text on the page."""
        return self.page.get_by_text("Set as default project", exact=True)

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def navigate_to(self):
        """Navigate to the Users Management page and wait for the heading."""
        self.page.goto(self.PATH)
        self.page.wait_for_load_state("networkidle", timeout=30000)
        expect(self.page_heading).to_be_visible(timeout=15000)
        return self

    @step
    def open_first_user_detail(self):
        """Click the first visible user email button in the table.

        The user table is paginated — rather than searching for a specific user that
        may not appear on page 1, this method clicks the first email button on the
        current page to open the User Details dialog.
        """
        # Each row contains an email button (first button in the row) followed by
        # a 'More options' button.  Grab the email button from the first row.
        first_row = self.user_rows.first
        expect(first_row).to_be_visible(timeout=10000)
        email_btn = first_row.get_by_role("button").first
        email_btn.click()
        expect(self.user_details_dialog).to_be_visible(timeout=10000)
        return self

    @step
    def search_user(self, email: str):
        """Filter the users list by email and wait for the user's row."""
        self.search_input.fill(email)
        expect(self._user_row(email)).to_have_count(1, timeout=15000)
        return self

    @step
    def open_row_menu(self, email: str):
        """Open the 'More options' menu of the user's row (the user must already be listed).

        Does not search again: re-filling the search box could reload the list and drop a stale row.
        """
        expect(self._user_row(email)).to_have_count(1, timeout=15000)
        self._row_menu_button(email).click()
        self._row_menu.wait_for(state="visible", timeout=5000)
        return self

    @step
    def choose_row_action(self, email: str, title: str):
        """Search for the user and pick the item of the row menu ('View details', 'Assign
        budgets', 'Reset budget', ...)."""
        # The unfiltered list can still show the row while the debounced search reloads it; a menu
        # opened then is placed at the top of the page (over the filter bar, which intercepts the
        # click) and stays there. So the menu is opened only once the list holds just this user.
        self.search_input.fill(email)
        expect(self.user_rows).to_have_count(1, timeout=15000)
        expect(self._user_row(email)).to_have_count(1, timeout=15000)
        self.open_row_menu(email)
        item = self._row_menu_item(title)
        expect(item).to_be_visible(timeout=5000)
        item.click(timeout=10000)
        return self

    @step
    def choose_status_action(self, email: str, action: str):
        """Pick 'Deactivate user' / 'Reactivate user' from the row menu; wait for the dialog."""
        self.open_row_menu(email)
        self._row_menu_item(f"{action.capitalize()} user").click(force=True)
        expect(self._status_dialog(action)).to_be_visible(timeout=10000)
        return self

    @step
    def cancel_status_change(self, action: str):
        """Cancel the status confirmation dialog and wait until it is gone."""
        dialog = self._status_dialog(action)
        dialog.get_by_role("button", name="Cancel", exact=True).click()
        expect(dialog).to_be_hidden(timeout=10000)
        return self

    @step
    def confirm_status_change(self, action: str):
        """Confirm the status dialog and wait until it closes."""
        dialog = self._status_dialog(action)
        dialog.get_by_role("button", name=action.capitalize(), exact=True).click()
        expect(dialog).to_be_hidden(timeout=15000)
        return self

    @step
    def open_user_details(self, email: str):
        """Search for the user and open the User Details dialog."""
        self.search_user(email)
        self._user_email_button(email).click()
        expect(self.user_details_dialog).to_be_visible(timeout=10000)
        expect(self.details_projects_table).to_be_visible(timeout=10000)
        return self

    @step
    def close_user_details(self):
        """Close the User Details dialog."""
        self.close_user_details_button.click()
        expect(self.user_details_dialog).to_be_hidden(timeout=10000)
        return self

    @step
    def set_default_project(self, project: str):
        """Select the project's 'Default' radio in the User Details projects table."""
        self._default_radio_label(project).click()
        expect(self._default_radio(project)).to_be_checked(timeout=10000)
        return self

    @step
    def click_default_control_forcing(self, project: str):
        """Click the project's 'Default' control even when it is disabled (read-only role checks)."""
        self._default_radio_label(project).click(force=True)
        return self

    @step
    def unassign_project(self, project: str):
        """Unassign the user from the project and confirm; wait until its row disappears."""
        self._details_project_row(project).get_by_role(
            "button", name="Unassign"
        ).click()
        dialog = self.unassign_confirmation_dialog
        expect(dialog).to_be_visible(timeout=10000)
        dialog.get_by_role("button", name="Unassign", exact=True).click()
        expect(dialog).to_be_hidden(timeout=15000)
        expect(self._details_project_row(project)).to_have_count(0, timeout=15000)
        return self

    @step
    def add_project(self, project: str, set_as_default: bool):
        """Add the user to a project through the Add Project dialog."""
        self.add_project_button.click()
        dialog = self.add_project_dialog
        expect(dialog).to_be_visible(timeout=10000)
        # The project selector is a PrimeReact MultiSelect without a test id.
        dialog.locator(".p-multiselect").click()
        self.page.get_by_placeholder("Search for project").fill(project)
        self.page.get_by_role("option", name=project, exact=True).click()
        # Escape would close the whole dialog; clicking its title only closes the dropdown panel.
        dialog.get_by_text("Add Project", exact=True).first.click()
        if set_as_default:
            dialog.get_by_text("Set as default", exact=True).click()
            expect(self.set_as_default_switch).to_be_checked()
        dialog.get_by_role("button", name="Add", exact=True).click()
        expect(dialog).to_be_hidden(timeout=15000)
        expect(self._details_project_row(project)).to_be_visible(timeout=15000)
        return self

    @step
    def select_users(self, emails: list[str]):
        """Tick the row checkbox of each listed user (the rows must be on the current page)."""
        for email in emails:
            expect(self._user_row(email)).to_have_count(1, timeout=15000)
            self._row_checkbox(email).click()
            expect(self._row_checkbox(email)).to_be_checked(timeout=5000)
        return self

    @step
    def open_assign_to_project_dialog(self):
        """Open 'Bulk Actions' > 'Assign to Project' for the selected users."""
        self.bulk_actions_button.click()
        self.assign_to_project_menu_item.click()
        expect(self.assign_to_project_dialog).to_be_visible(timeout=10000)
        return self

    @step
    def start_recording_bulk_assignment_requests(self):
        """Record every POST to /v1/projects/<name>/assignments from now on, for
        `should_have_sent_bulk_assignment_requests`, which also stops the recording."""
        self._stop_recording_bulk_assignment_requests()
        self._bulk_assignment_requests = []
        self.page.on("request", self._record_bulk_assignment_request)
        self._recording_bulk_assignments = True
        return self

    def _record_bulk_assignment_request(self, request):
        if request.method == "POST" and _BULK_ASSIGNMENTS_URL.search(request.url):
            self._bulk_assignment_requests.append(request.url)

    def _stop_recording_bulk_assignment_requests(self):
        if getattr(self, "_recording_bulk_assignments", False):
            self.page.remove_listener("request", self._record_bulk_assignment_request)
            self._recording_bulk_assignments = False

    def _choose_project_in_assign_dialog(self, project: str):
        """Pick the project in the open Assign to Project dialog and close the dropdown."""
        dialog = self.assign_to_project_dialog
        # The project selector is a PrimeReact MultiSelect (single value) without a test id.
        dialog.locator(".p-multiselect").click()
        self.page.get_by_placeholder("Search for project").fill(project)
        option = self.page.get_by_role("option").filter(has_text=project)
        expect(option).to_have_count(1, timeout=15000)
        option.click()
        # Escape would close the whole dialog; clicking its title only closes the dropdown panel.
        dialog.get_by_text("Assign to Project", exact=True).first.click()

    def _tick_set_as_default_project(self):
        self._set_as_default_project_label.click()
        expect(self.set_as_default_project_checkbox).to_be_checked(timeout=5000)

    @step
    def fill_assign_dialog_and_cancel(self, project: str):
        """Pick the project, tick 'Set as default project', then leave the open Assign to
        Project dialog with its footer Cancel button; wait until the dialog closes."""
        self._choose_project_in_assign_dialog(project)
        self._tick_set_as_default_project()
        # Popup's footer cancel button (cancelText defaults to 'Cancel', no test id here).
        self.assign_to_project_dialog.get_by_role(
            "button", name="Cancel", exact=True
        ).click()
        expect(self.assign_to_project_dialog).to_be_hidden(timeout=10000)
        return self

    @step
    def assign_selected_users_to_project(self, project: str, set_as_default: bool):
        """Pick the project in the open Assign to Project dialog, tick 'Set as default project'
        when asked, and submit; wait until the dialog closes."""
        self._choose_project_in_assign_dialog(project)
        if set_as_default:
            self._tick_set_as_default_project()
        dialog = self.assign_to_project_dialog
        dialog.get_by_role("button", name="Assign", exact=True).click()
        expect(dialog).to_be_hidden(timeout=15000)
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_see_set_as_default_project_unchecked(self):
        """Assert the open Assign to Project dialog offers 'Set as default project', unchecked."""
        expect(self._set_as_default_project_label).to_be_visible(timeout=10000)
        expect(self.set_as_default_project_checkbox).not_to_be_checked(timeout=5000)
        return self

    @step
    def should_have_sent_bulk_assignment_requests(self, count: int):
        """Assert exactly `count` POSTs to /v1/projects/<name>/assignments were sent since
        `start_recording_bulk_assignment_requests`, then stop recording."""
        self.page.wait_for_load_state("networkidle", timeout=15000)
        self._stop_recording_bulk_assignment_requests()
        sent = list(self._bulk_assignment_requests)
        assert len(sent) == count, (
            f"Expected {count} bulk assignment request(s), got {len(sent)}: {sent}"
        )
        return self

    @step
    def should_see_bulk_assign_toast(self, text: str):
        """Assert the info toast of a finished bulk assignment shows the text."""
        self.toast.should_show(text, ("info",))
        return self

    @step
    def should_not_see_bulk_assign_controls(self):
        """Assert no row selection, no 'Bulk Actions' and no 'Set as default project' option
        is offered on the page."""
        expect(self.bulk_actions_button).to_have_count(0)
        expect(self.row_checkboxes).to_have_count(0)
        expect(self.set_as_default_project_text).to_have_count(0)
        return self

    @step
    def should_see_status_confirmation(self, action: str, display_name: str):
        """Assert the status dialog asks to confirm the action for exactly this user."""
        dialog = self._status_dialog(action)
        expect(dialog).to_be_visible(timeout=10000)
        expect(
            dialog.get_by_text(
                f"Are you sure you want to {action} {display_name}?", exact=True
            )
        ).to_be_visible(timeout=10000)
        return self

    @step
    def should_see_status_toast(self, action: str):
        """Assert the success toast of the status change is shown."""
        past = "deactivated" if action == "deactivate" else "reactivated"
        self.toast.should_show(f"User {past} successfully", ("info",))
        return self

    @step
    def should_see_error_toast_with_text(self, text: str):
        """Assert an error toast is shown and its text contains ``text``."""
        self.toast.should_show_error_text(text)
        return self

    @step
    def should_see_deactivated_badge(self, email: str):
        """Assert the user's row carries the 'Deactivated' badge."""
        expect(self._deactivated_badge(email)).to_be_visible(timeout=15000)
        return self

    @step
    def should_not_see_deactivated_badge(self, email: str):
        """Assert the user's row is shown without the 'Deactivated' badge."""
        expect(self._user_row(email)).to_have_count(1, timeout=15000)
        expect(self._deactivated_badge(email)).to_have_count(0, timeout=15000)
        return self

    @step
    def should_offer_row_action(self, email: str, title: str):
        """Assert the user's row menu contains the item, then dismiss the menu."""
        self.open_row_menu(email)
        expect(self._row_menu_item(title)).to_have_count(1)
        self.page.keyboard.press("Escape")
        return self

    @step
    def should_not_offer_row_action(self, email: str, title: str):
        """Assert the user's row menu is open with items but without the given one, then dismiss it."""
        self.open_row_menu(email)
        expect(self._row_menu.locator("button").first).to_be_visible(timeout=5000)
        expect(self._row_menu_item(title)).to_have_count(0)
        self.page.keyboard.press("Escape")
        return self

    @step
    def should_see_user_list_not_empty(self):
        """Assert the users table contains at least one row."""
        expect(self.user_table).to_be_visible(timeout=10000)
        expect(self.user_rows.first).to_be_visible(timeout=10000)
        return self

    @step
    def should_see_user_detail_fields(self):
        """Assert the User Details dialog is open and shows all expected sections."""
        dialog = self.user_details_dialog
        expect(dialog).to_be_visible(timeout=10000)
        expect(dialog.get_by_text("Budget assignments", exact=False)).to_be_visible(
            timeout=5000
        )
        expect(dialog.get_by_text("User spending", exact=False)).to_be_visible(
            timeout=5000
        )
        expect(dialog.get_by_text("Projects", exact=False)).to_be_visible(timeout=5000)
        return self

    def _identity_value(self, label: str):
        """Value span that follows a label ('ID:' / 'Email:') in the User Details identity block."""
        return self.user_details_dialog.get_by_text(label, exact=True).locator(
            "xpath=following-sibling::span[1]"
        )

    @step
    def should_see_user_identity(self, user_id: str, email: str):
        """Assert the open User Details dialog shows the opened user's ID and email.

        The identity block under the name heading has no test id: each field is a label span
        ('ID:' / 'Email:') followed by a value span.
        """
        expect(self._identity_value("ID:")).to_have_text(user_id, timeout=10000)
        expect(self._identity_value("Email:")).to_have_text(email, timeout=10000)
        return self

    @step
    def should_not_see_write_controls(self):
        """Assert no user write controls are exposed for the auditor role.

        Verifies:
        - No 'Invite', 'Create user', or 'Add user' button on the page
        - The 'More options' menus do not contain Edit/Deactivate/role-change items
        """
        # No create/invite button
        expect(
            self.page.get_by_role("button", name="Invite", exact=True)
        ).to_have_count(0)
        expect(
            self.page.get_by_role("button", name="Create user", exact=True)
        ).to_have_count(0)
        expect(
            self.page.get_by_role("button", name="Add user", exact=True)
        ).to_have_count(0)
        return self

    @step
    def should_see_default_in_users_list(self, email: str, project: str):
        """Assert the project chip carries the default marker and no other chip does."""
        marker = self._list_project_chip(email, project).get_by_test_id(
            "default-project-marker"
        )
        expect(marker).to_be_visible(timeout=15000)
        expect(self._list_default_markers(email)).to_have_count(1, timeout=10000)
        return self

    @step
    def should_see_default_selected_only_for(self, project: str):
        """Assert exactly the given project's Default radio is selected in the details table."""
        expect(self._default_radio(project)).to_be_checked(timeout=10000)
        expect(
            self.user_details_dialog.locator("input[type=radio]:checked")
        ).to_have_count(1, timeout=10000)
        return self

    @step
    def should_see_single_project_in_details(self, project: str):
        """Assert the User Details projects table lists exactly one project: the given one."""
        expect(self.details_projects_table.locator("tbody tr")).to_have_count(
            1, timeout=10000
        )
        expect(self._details_project_row(project)).to_have_count(1, timeout=10000)
        return self

    @step
    def should_see_default_controls_enabled(self):
        """Assert the details dialog exposes project-management controls.

        The radio of the current default is checked and disabled by design, so only the
        unchecked radios are required to be enabled.
        """
        expect(self.add_project_button).to_be_visible(timeout=10000)
        expect(self.unassign_buttons.first).to_be_visible(timeout=10000)
        unchecked = self.user_details_dialog.locator("input[type=radio]:not(:checked)")
        expect(unchecked.first).to_be_visible(timeout=10000)
        for radio in unchecked.all():
            expect(radio).to_be_enabled()
        return self

    @step
    def should_see_default_read_only(self):
        """Assert the details dialog shows default markers but offers no way to change projects."""
        expect(self._default_radios.first).to_be_visible(timeout=10000)
        for radio in self._default_radios.all():
            expect(radio).to_be_disabled()
        expect(self.add_project_button).to_have_count(0)
        expect(self.unassign_buttons).to_have_count(0)
        expect(self.role_selectors).to_have_count(0)
        return self

    @step
    def should_see_not_found(self):
        """Assert the Users management page is not available to the current user."""
        expect(self.page.get_by_text("Not found", exact=True)).to_be_visible(
            timeout=15000
        )
        expect(self.page_heading).to_have_count(0)
        return self

    @step
    def should_see_project_names_on_single_line(self, projects: list[str]):
        """Assert none of the given project names wraps or overflows in the details table."""
        for project in projects:
            name = self._project_name_cell(project)
            name.wait_for(state="visible", timeout=10000)
            self._expect_layout(
                _SINGLE_LINE_JS,
                name.element_handle(),
                f"Project name '{project}' wraps onto several lines or overflows its cell",
            )
        return self

    @step
    def should_see_projects_table_columns_laid_out(self, project: str):
        """Assert, on the given project's row, that Project, Default, Role and Unassign sit
        left-to-right without overlap and inside the table, with headers in the same order."""
        row = self._details_project_row(project)
        table = self.details_projects_table
        headers = [
            table.get_by_role("columnheader", name=title, exact=True).element_handle()
            for title in ("Project", "Default", "Role")
        ]
        self._expect_layout(
            _COLUMNS_LAID_OUT_JS,
            {
                "name": self._project_name_cell(project).element_handle(),
                "defaultControl": self._default_radio_label(project).element_handle(),
                "role": row.locator(".p-dropdown").first.element_handle(),
                "unassign": row.get_by_role("button", name="Unassign").element_handle(),
                "table": table.element_handle(),
                "headers": headers,
            },
            f"Columns of the projects table overlap or leave the table (row '{project}')",
        )
        return self

    def _expect_layout(self, predicate_js: str, arg, message: str) -> None:
        """Retry a layout predicate in the browser; raise AssertionError if it never holds."""
        try:
            self.page.wait_for_function(predicate_js, arg=arg, timeout=5000)
        except PlaywrightTimeoutError as error:
            raise AssertionError(message) from error

    # ── Project filter ────────────────────────────────────────────────────────
    # FE: usersManagement/components/UsersManagementFilters.tsx renders ProjectSelector
    # (label 'Project', id 'project-selector'); the selected projects show in its label.

    @property
    def project_filter(self):
        """Project filter multiselect above the users table."""
        return self.page.locator("#project-selector")

    @property
    def project_filter_value(self):
        """Label of the project filter that lists the selected project names."""
        return self.project_filter.locator(".p-multiselect-label")

    @step
    def should_be_filtered_by_project_in_url(self, project: str):
        """Assert the browser is on the Users management page with ?projects=<project>."""
        expect(self.page).to_have_url(
            re.compile(
                re.escape(self.PATH)
                + r"\?(.*&)?projects="
                + re.escape(quote(project, safe="-_.~"))
                + r"(&.*)?$"
            ),
            timeout=15000,
        )
        return self

    @step
    def should_show_project_selected_in_filter(self, project: str):
        """Assert the project filter control displays the project as selected."""
        expect(self.page_heading).to_be_visible(timeout=15000)
        expect(self.project_filter).to_be_visible(timeout=15000)
        expect(self.project_filter_value).to_contain_text(project, timeout=15000)
        return self

    @step
    def should_list_user(self, email: str):
        """Search the (filtered) users list by email and assert the user's row is shown."""
        self.search_input.fill(email)
        expect(self._user_row(email)).to_have_count(1, timeout=15000)
        return self

    @step
    def should_not_list_user(self, email: str):
        """Search the (filtered) users list by email and assert no row matches.

        Only meaningful after `should_list_user` for another user in the same view, because
        an empty result also looks like an unfinished load.
        """
        self.search_input.fill(email)
        self.page.wait_for_load_state("networkidle", timeout=15000)
        expect(self._user_row(email)).to_have_count(0, timeout=15000)
        return self

    @step
    def should_list_users_in_order(self, search_token: str, emails: list[str]):
        """Search the list by the token and assert exactly these users are listed in this order."""
        self.search_input.fill(search_token)
        expect(self.user_rows.filter(has_text=search_token)).to_contain_text(
            emails, timeout=30000
        )
        return self

    # ── Selected member (Details arrival) ─────────────────────────────────────

    @property
    def highlighted_rows(self):
        """Users table rows marked as the selected member (`data-highlighted="true"`)."""
        return self.page.locator('tbody tr[data-highlighted="true"]')

    def _user_name_cell(self, user_id: str):
        """Name cell of the user with this id (`#user-name-<user id>`)."""
        return self.page.locator(f"#user-name-{user_id}")

    @property
    def selected_member_labels(self):
        """Every 'Selected member' label on the page."""
        return self.page.get_by_text(SELECTED_MEMBER_LABEL, exact=True)

    @property
    def selected_member_hint_region(self):
        """Live region above the table that holds the 'selected user is not on this page' hint.

        `output.block` (UsersManagementPage.tsx:530): the page also renders a global
        `output.sr-only[aria-live="polite"]` announcer, so the bare attribute is ambiguous.
        """
        return self.page.locator('output.block[aria-live="polite"]')

    @step
    def navigate_with_selection(self, user_id: str, search: str | None = None):
        """Open the page with a `user_id` seed, and a `search` seed when one is given, the
        way 'Details' on a project member does; wait for the heading and the list load."""
        query = (
            {"search": search, "user_id": user_id} if search else {"user_id": user_id}
        )
        self.page.goto(f"{self.PATH}?{urlencode(query)}")
        self.page.wait_for_load_state("networkidle", timeout=30000)
        expect(self.page_heading).to_be_visible(timeout=15000)
        return self

    @step
    def capture_user_list_requests(self):
        """Record every GET /v1/admin/users request the page makes from now on."""
        self.page.on("request", self._record_user_list_request)
        return self

    def _record_user_list_request(self, request):
        if request.method == "GET" and urlparse(request.url).path.rstrip("/").endswith(
            _USER_LIST_PATH
        ):
            self._user_list_urls.append(request.url)

    @step
    def type_search(self, text: str):
        """Type a new query into the search box (replacing what it holds)."""
        self.search_input.fill(text)
        return self

    @step
    def should_be_seeded_with_member(self, email: str, user_id: str):
        """Assert the page was opened for one member: the URL query is exactly
        `?search=<member e-mail>&user_id=<member id>` (encoded the way the app's
        URLSearchParams does), the search box holds the e-mail, and the member's row is listed.
        Nothing is typed into the search box."""
        expect(self.page).to_have_url(
            re.compile(
                re.escape(self.PATH)
                + r"/?\?search="
                + re.escape(_url_search_params_encode(email))
                + r"&user_id="
                + re.escape(_url_search_params_encode(user_id))
                + r"$"
            ),
            timeout=15000,
        )
        expect(self.page_heading).to_be_visible(timeout=15000)
        expect(self.search_input).to_have_value(email, timeout=15000)
        expect(self._user_row(email)).to_have_count(1, timeout=15000)
        return self

    @step
    def should_highlight_only_member(self, user_id: str, name: str):
        """Assert exactly one row is highlighted, it is the row of this user id, and its name
        cell shows the stored name followed by the 'Selected member' label (the only label on
        the page)."""
        expect(self.highlighted_rows).to_have_count(1, timeout=15000)
        expect(self.highlighted_rows.locator(f"#user-name-{user_id}")).to_have_count(1)
        expect(self._user_name_cell(user_id)).to_have_text(
            re.compile(
                r"^\s*" + re.escape(name) + r"\s*" + SELECTED_MEMBER_LABEL + r"\s*$"
            ),
            timeout=15000,
        )
        expect(self.selected_member_labels).to_have_count(1)
        return self

    @step
    def should_list_without_highlight(self, emails: List[str]):
        """Assert each of these users is listed and its row is not highlighted."""
        for email in emails:
            expect(self._user_row(email)).to_have_count(1, timeout=15000)
            expect(self._user_row(email)).not_to_have_attribute(
                "data-highlighted", "true"
            )
        return self

    @step
    def should_not_highlight_any_member(self):
        """Assert, once the list has loaded, that no row is highlighted, no 'Selected member'
        label is shown and the live region holds no hint."""
        expect(self.page_heading).to_be_visible(timeout=15000)
        self.page.wait_for_load_state("networkidle", timeout=30000)
        expect(self.user_rows.first).to_be_visible(timeout=30000)
        expect(self.highlighted_rows).to_have_count(0, timeout=15000)
        expect(self.selected_member_labels).to_have_count(0)
        expect(self.selected_member_hint_region).to_have_text("")
        return self

    @step
    def should_show_selected_member_missing_hint(self):
        """Assert the live region shows the 'Selected user is not on this page, refine the
        search' hint and no row is highlighted."""
        expect(self.selected_member_hint_region).to_have_text(
            SELECTED_MEMBER_MISSING_HINT, timeout=30000
        )
        expect(self.highlighted_rows).to_have_count(0)
        expect(self.selected_member_labels).to_have_count(0)
        return self

    @step
    def should_have_requested_users_with_search(self, text: str):
        """Assert the page sent GET /v1/admin/users with exactly this text as `search`
        (the list request of a typed search, sent after the input debounce)."""
        if not any(self._search_of(url) == text for url in self._user_list_urls):
            self.page.wait_for_event(
                "request",
                predicate=lambda request: request.method == "GET"
                and urlparse(request.url).path.rstrip("/").endswith(_USER_LIST_PATH)
                and self._search_of(request.url) == text,
                timeout=15000,
            )
        assert_that(
            [self._search_of(url) for url in self._user_list_urls],
            has_item(text),
            "The typed text must be sent as the `search` of GET /v1/admin/users",
        )
        return self

    @staticmethod
    def _search_of(url: str):
        values = parse_qs(urlparse(url).query).get("search")
        return values[0] if values else None

    # ── Budget filter ─────────────────────────────────────────────────────────
    # FE: usersManagement/components/UsersManagementFilters.tsx:139 renders BudgetSelector
    # (label 'Budget', id 'budget-selector', search 'Search for budget', multi-select with
    # checkboxes, option label = budget name; BudgetSelector.tsx:98-112, store/budgets.ts:216).
    # The selection is the `budgets` URL query key; 'Clear All' resets every filter.
    # Recon: the Project filter opens a 'Search for project' box the same way; an empty
    # filtered list shows the cell 'No data available' (components/Table/EmptyList.tsx:32).

    @property
    def budget_filter(self):
        """Budget filter multiselect above the users table."""
        return self.page.locator("#budget-selector")

    @property
    def budget_filter_value(self):
        """Label of the budget filter that lists the selected budget names."""
        return self.budget_filter.locator(".p-multiselect-label")

    @property
    def clear_all_filters_button(self):
        """'Clear All' button of the filter bar (shown while any filter is set)."""
        return self.page.get_by_role("button", name="Clear All")

    @property
    def empty_list_cell(self):
        """Empty-state cell of the users table."""
        return self.page.get_by_role("cell", name="No data available", exact=True)

    def _filter_option(self, label: str):
        """Option of the open filter dropdown whose text contains `label`."""
        return self.page.get_by_role("option").filter(has_text=label)

    def _toggle_filter_option(self, multiselect, search_placeholder: str, label: str):
        """Open a filter multiselect, search for `label`, click its option, close the panel."""
        multiselect.click()
        self.page.get_by_placeholder(search_placeholder).fill(label)
        option = self._filter_option(label)
        expect(option).to_have_count(1, timeout=15000)
        option.click()
        self.page.keyboard.press("Escape")
        self.page.wait_for_load_state("networkidle", timeout=15000)

    @step
    def toggle_budget_in_filter(self, budget_name: str):
        """Check or uncheck a budget in the Budget filter (it is a multi-select)."""
        self._toggle_filter_option(self.budget_filter, "Search for budget", budget_name)
        return self

    @step
    def select_project_in_filter(self, project: str):
        """Check a project in the Project filter; the page keeps it for later visits."""
        self._toggle_filter_option(self.project_filter, "Search for project", project)
        return self

    @step
    def clear_all_filters(self):
        """Click 'Clear All' in the filter bar."""
        expect(self.clear_all_filters_button).to_be_visible(timeout=15000)
        self.clear_all_filters_button.click()
        self.page.wait_for_load_state("networkidle", timeout=15000)
        return self

    @step
    def should_be_filtered_by_budget_only_in_url(self, budget_id: str):
        """Assert the browser is on the Users management page with exactly ?budgets=<id> and
        no other query parameter."""
        expect(self.page).to_have_url(
            re.compile(
                re.escape(self.PATH)
                + r"\?budgets="
                + re.escape(quote(budget_id, safe="-_.~"))
                + r"$"
            ),
            timeout=15000,
        )
        return self

    @step
    def should_not_be_filtered_by_budget_in_url(self):
        """Assert the browser is on the Users management page with no `budgets` parameter."""
        expect(self.page).to_have_url(
            re.compile(re.escape(self.PATH) + r"(\?(?!(.*&)?budgets=).*)?$"),
            timeout=15000,
        )
        return self

    @step
    def should_show_budget_selected_in_filter(self, budget_name: str):
        """Assert the Budget filter control displays the budget as selected."""
        expect(self.budget_filter).to_be_visible(timeout=15000)
        expect(self.budget_filter_value).to_contain_text(budget_name, timeout=15000)
        return self

    @step
    def should_not_show_budget_selected_in_filter(self, budget_name: str):
        """Assert the Budget filter control does not display the budget as selected."""
        expect(self.budget_filter).to_be_visible(timeout=15000)
        expect(self.budget_filter_value).not_to_contain_text(budget_name, timeout=15000)
        return self

    @step
    def should_not_show_project_selected_in_filter(self, project: str):
        """Assert the Project filter control does not display the project as selected."""
        expect(self.project_filter).to_be_visible(timeout=15000)
        expect(self.project_filter_value).not_to_contain_text(project, timeout=15000)
        return self

    @step
    def should_list_only_users(self, emails: list[str]):
        """Assert the (filtered) users table lists exactly these users and no other row,
        without typing in the search box (which would add a filter of its own)."""
        expect(self.page_heading).to_be_visible(timeout=15000)
        expect(self.user_rows).to_have_count(len(emails), timeout=30000)
        for email in emails:
            expect(self._user_row(email)).to_have_count(1, timeout=15000)
        return self

    @step
    def should_show_empty_list_without_error(self):
        """Assert the users table shows its empty state ('No data available') and that no
        error toast or 'Not found' page is shown instead.

        Waits for the page's requests to finish first: the table shows the same empty cell
        while the list is still loading, and a failed request is reported by an error toast
        ('Failed to fetch users') only once it has returned."""
        expect(self.page_heading).to_be_visible(timeout=15000)
        self.page.wait_for_load_state("networkidle", timeout=30000)
        expect(self.empty_list_cell).to_be_visible(timeout=30000)
        expect(self.page.get_by_text("Not found", exact=True)).to_have_count(0)
        self.toast.should_not_show(variants=("error",))
        return self

    @step
    def should_be_open(self):
        """Assert the browser is on the Users management page: the URL path is `PATH` and the
        'Users management' heading is shown (not the 'Not found' page)."""
        expect(self.page).to_have_url(
            re.compile(re.escape(self.PATH) + r"/?(\?.*)?$"), timeout=15000
        )
        expect(self.page_heading).to_be_visible(timeout=15000)
        expect(self.page.get_by_text("Not found", exact=True)).to_have_count(0)
        return self


# Characters URLSearchParams leaves as they are (application/x-www-form-urlencoded).
_URL_SEARCH_PARAMS_SAFE = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789*-._"
)


def _url_search_params_encode(value: str) -> str:
    """Encode a query value as the browser's URLSearchParams does: '*-._' and ASCII letters
    and digits stay, a space becomes '+', every other byte of the UTF-8 form is
    percent-encoded (so '~', '!', "'", '(' and ')' are encoded, unlike urllib's quote_plus)."""
    return "".join(
        char
        if char in _URL_SEARCH_PARAMS_SAFE
        else "+"
        if char == " "
        else "".join(f"%{byte:02X}" for byte in char.encode("utf-8"))
        for char in value
    )
