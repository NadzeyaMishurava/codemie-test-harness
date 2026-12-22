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

"""Page object for the bulk 'Assign Budgets' dialog of the Users Management page.

Opened with 'Bulk Actions' > 'Assign Budgets' for the selected users. It has one row per
category (Platform, CLI, Premium models); each row loads its own options from
`GET /api/v1/admin/budgets?page=0&per_page=100&category=<category>` and is in exactly one
state: a spinner (an <output> named 'Loading'), the loaded and enabled select, or the error
'Could not load budgets.' with a 'Retry' button. The select stays shown but disabled while the
row loads or has failed.

The budgets requests can be intercepted per category (`intercept_budget_requests`): held
(`hold`, sent on to the real backend by `release`), answered with HTTP 500 (`fail`), or passed
through (`pass_through`). Requests are counted per category from the moment of interception.
"""

import json
import re
from collections import Counter, defaultdict
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.administration.user_management_page import (
    UserManagementPage,
)
from codemie_test_harness.tests.ui.pageobject.base_page import BasePage

CATEGORY_LABELS = {
    "platform": "Platform",
    "cli": "CLI",
    "premium_models": "Premium models",
}
_BUDGETS_REQUEST = re.compile(r"/v1/admin/budgets\?(?=.*\bcategory=)")
_ERROR_TEXT = "Could not load budgets."
_FAILURE_BODY = json.dumps({"error": {"message": "Injected budgets failure"}})


class AssignBudgetsDialog(BasePage):
    """The bulk 'Assign Budgets' dialog and the interception of its budgets requests."""

    def __init__(self, page):
        super().__init__(page)
        self._modes: dict[str, str] = defaultdict(lambda: "pass")
        self._held: dict[str, list] = defaultdict(list)
        self._counts: Counter = Counter()
        self._delivered: Counter = Counter()
        self._intercepting = False
        self._save_requests: list = []

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def dialog(self):
        """The 'Assign Budgets' dialog."""
        return self.page.get_by_role("dialog", name="Assign Budgets", exact=True)

    def _row(self, category: str):
        """Table row of the category."""
        label = self.page.get_by_text(CATEGORY_LABELS[category], exact=True)
        return self.dialog.get_by_role("row").filter(has=label)

    def _spinner(self, category: str):
        return self._row(category).get_by_role("status", name="Loading")

    def _error(self, category: str):
        return self._row(category).get_by_text(_ERROR_TEXT)

    def _retry(self, category: str):
        return self._row(category).get_by_role("button", name="Retry", exact=True)

    def _select_trigger(self, category: str):
        """The select's trigger (opens the option list)."""
        # CSS: the trigger's accessible name changes with the selection and no role-based
        # handle tells it from the row's other controls.
        return self._row(category).locator('[role="button"][aria-haspopup="listbox"]')

    def _select_root(self, category: str):
        """The select itself; it stays shown but disabled while the row loads or has failed."""
        # CSS: the primereact dropdown root carries the only disabled state it exposes.
        return self._row(category).locator('[data-pc-name="dropdown"]')

    @property
    def _save_button(self):
        return self.dialog.get_by_role("button", name="Save", exact=True)

    # ── Interception of the budgets requests ──────────────────────────────────

    @step
    def intercept_budget_requests(self):
        """Count the budgets requests per category and apply the mode of each category
        (passed through until `hold` or `fail`). Call before the dialog opens."""
        self.page.route(_BUDGETS_REQUEST, self._handle_budgets_request)
        self._intercepting = True
        return self

    def _handle_budgets_request(self, route):
        category = parse_qs(urlparse(route.request.url).query)["category"][0]
        self._counts[category] += 1
        mode = self._modes[category]
        if mode == "hold":
            self._held[category].append(route)
        elif mode == "fail":
            route.fulfill(
                status=500, content_type="application/json", body=_FAILURE_BODY
            )
        else:
            route.continue_()

    @step
    def hold(self, *categories: str):
        """Hold every budgets request of the categories, unanswered, from now on."""
        for category in categories:
            self._modes[category] = "hold"
        return self

    @step
    def release(self, *categories: str):
        """Send the held requests of the categories to the real backend and stop holding."""
        for category in categories:
            self._modes[category] = "pass"
            for held in self._held.pop(category, []):
                held.continue_()
        return self

    @step
    def fail_held(self, category: str):
        """Answer the held requests of the category with HTTP 500 and stop holding."""
        self._modes[category] = "fail"
        for held in self._held.pop(category, []):
            held.fulfill(
                status=500, content_type="application/json", body=_FAILURE_BODY
            )
        return self

    @step
    def fail(self, category: str):
        """Answer every budgets request of the category with HTTP 500, from now on."""
        self._modes[category] = "fail"
        return self

    @step
    def pass_through(self, category: str):
        """Let the budgets requests of the category reach the real backend again."""
        self._modes[category] = "pass"
        return self

    @step
    def share_interception_of(self, other):
        """Use the interception (modes, held requests, counts) another dialog object of the
        same page has set up: one route per page, one set of counters."""
        self._modes = other._modes
        self._held = other._held
        self._counts = other._counts
        self._delivered = other._delivered
        return self

    @step
    def stop_holding(self, category: str):
        """Let new requests of the category pass; the requests already held stay held."""
        self._modes[category] = "pass"
        return self

    @step
    def reset_counts(self):
        """Count the budgets requests of every category from now on."""
        self._counts.clear()
        return self

    @step
    def settle(self):
        """Let the page run its handlers for what it has already received (two animation
        frames), so a state read next is the settled one."""
        self.page.evaluate(
            "() => new Promise(done => requestAnimationFrame("
            "() => requestAnimationFrame(done)))"
        )
        return self

    @step
    def deliver_held_with_only(self, category: str, budget_ids: list[str]):
        """Answer the held requests of the category late with a success that lists only these
        budgets (the real list, filtered), once the browser has received the answer."""
        for held in self._held.pop(category, []):
            with self.page.expect_response(
                lambda r, req=held.request: r.request == req
            ):
                response = held.fetch()
                body = response.json()
                body["data"] = [b for b in body["data"] if b["budget_id"] in budget_ids]
                held.fulfill(response=response, json=body)
            self._delivered[category] += 1
        return self.settle()

    @step
    def deliver_held_failure(self, category: str):
        """Answer the held requests of the category late with HTTP 500, once the browser has
        received the answer; the mode of the category does not change."""
        for held in self._held.pop(category, []):
            with self.page.expect_response(
                lambda r, req=held.request: r.request == req
            ):
                held.fulfill(
                    status=500, content_type="application/json", body=_FAILURE_BODY
                )
            self._delivered[category] += 1
        return self.settle()

    @step
    def click_retry_and_wait_for_answer(self, category: str):
        """Click 'Retry' of the row (its request is not held) and wait for the answer."""
        with self.page.expect_response(
            lambda r: _BUDGETS_REQUEST.search(r.url)
            and parse_qs(urlparse(r.url).query)["category"][0] == category
        ):
            self._retry(category).click()
        return self.settle()

    @step
    def stop_intercepting(self):
        """Send any held request on and remove the interception (teardown)."""
        if not self._intercepting:
            return self
        self._intercepting = False
        for held_routes in self._held.values():
            for held in held_routes:
                try:
                    held.continue_()
                except PlaywrightError:
                    pass  # the page is already gone
        self._held.clear()
        try:
            self.page.unroute(_BUDGETS_REQUEST, self._handle_budgets_request)
        except PlaywrightError:
            pass  # the page is already closed
        return self

    @step
    def apply_cli_state(self, state: str):
        """Make the CLI list 'pending' (held) or 'failed' (HTTP 500) from now on."""
        if state == "pending":
            return self.hold("cli")
        return self.fail("cli")

    @step
    def observe_save_request(self):
        """Record the bulk save request (`PUT .../users/budgets/bulk`) the page sends."""
        self._save_requests.clear()
        self.page.on("request", self._record_save_request)
        return self

    def _record_save_request(self, request):
        if request.method == "PUT" and request.url.split("?")[0].endswith(
            "/v1/admin/users/budgets/bulk"
        ):
            self._save_requests.append(request)

    @step
    def observed_save_payload(self) -> str:
        """The body of the recorded bulk save request, for the test notes (not asserted)."""
        self.page.remove_listener("request", self._record_save_request)
        return " | ".join(request.post_data or "" for request in self._save_requests)

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def open_for_users(self, search_token: str, emails: list[str]):
        """Users management: find the users by the token, tick them, 'Bulk Actions' >
        'Assign Budgets'."""
        users_page = UserManagementPage(self.page).navigate_to()
        users_page.dismiss_guided_tour_if_shown()
        users_page.search_input.fill(search_token)
        users_page.select_users(emails)
        users_page.bulk_actions_button.click()
        self.page.get_by_role("link", name="Assign Budgets", exact=True).click()
        expect(self.dialog).to_be_visible(timeout=10000)
        return self

    @step
    def click_retry(self, category: str):
        """Click 'Retry' of the category's row."""
        self._retry(category).click()
        return self

    @step
    def select_budget(self, category: str, budget_name: str):
        """Open the category's select and choose the budget."""
        self._select_trigger(category).click()
        self.page.get_by_role("option", name=budget_name, exact=True).click()
        return self

    @step
    def save(self):
        """Click Save."""
        self._save_button.click()
        return self

    @step
    def close_without_saving(self):
        """Close the dialog with its close button."""
        self.dialog.get_by_role("button", name="Close", exact=True).click()
        expect(self.dialog).to_be_hidden(timeout=10000)
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_be_open_with_category_rows(self):
        """The dialog is open with a row per category."""
        expect(self.dialog).to_be_visible()
        for category in CATEGORY_LABELS:
            expect(self._row(category)).to_have_count(1)
        return self

    @step
    def should_show_spinner_only(self, category: str):
        """The row is loading: its spinner shows, with no error and no Retry."""
        expect(self._spinner(category)).to_be_visible(timeout=10000)
        expect(self._error(category)).to_have_count(0)
        expect(self._retry(category)).to_have_count(0)
        return self

    @step
    def should_show_spinner_on_every_row(self):
        """All three rows are loading: each shows its spinner and no empty select."""
        for category in CATEGORY_LABELS:
            self.should_show_spinner_only(category)
        return self

    @step
    def should_show_loaded_list_on_every_row(self):
        """All three rows have loaded: no spinner, no error."""
        for category in CATEGORY_LABELS:
            self.should_show_loaded_list(category)
        return self

    @step
    def should_show_cli_state(self, state: str):
        """The CLI row is 'pending' (spinner) or 'failed' (error with Retry)."""
        if state == "pending":
            return self.should_show_spinner_only("cli")
        return self.should_show_error_with_retry("cli")

    @step
    def should_show_loaded_list(self, category: str):
        """The row has loaded: the select is enabled, with no spinner, no error and no Retry."""
        expect(self._select_root(category)).to_have_attribute(
            "data-p-disabled", "false", timeout=15000
        )
        expect(self._spinner(category)).to_have_count(0)
        expect(self._error(category)).to_have_count(0)
        expect(self._retry(category)).to_have_count(0)
        return self

    @step
    def should_show_error_with_retry(self, category: str):
        """The row failed: the error and Retry show, with no spinner."""
        expect(self._error(category)).to_be_visible(timeout=15000)
        expect(self._retry(category)).to_be_visible()
        expect(self._spinner(category)).to_have_count(0)
        return self

    @step
    def should_offer_budget(self, category: str, budget_name: str):
        """The loaded select offers the budget as an option."""
        self._select_trigger(category).click()
        expect(
            self.page.get_by_role("option", name=budget_name, exact=True)
        ).to_have_count(1)
        self.page.keyboard.press("Escape")
        return self

    @step
    def should_show_selected(self, category: str, budget_name: str):
        """The category's select shows the budget as selected."""
        # CSS: the trigger's aria-label keeps 'No budget'; only the label shows the selection.
        label = self._row(category).locator(".p-dropdown-label")
        expect(label).to_have_text(budget_name)
        return self

    @step
    def should_show_selected_budgets(self, names: dict):
        """Each listed category's select shows its budget (category -> budget name)."""
        for category, budget_name in names.items():
            self.should_show_selected(category, budget_name)
        return self

    @step
    def should_not_offer_budget(self, category: str, budget_name: str):
        """The loaded select does not offer the budget as an option."""
        self._select_trigger(category).click()
        expect(self.page.get_by_role("listbox")).to_be_visible()
        expect(
            self.page.get_by_role("option", name=budget_name, exact=True)
        ).to_have_count(0)
        self.page.keyboard.press("Escape")
        return self

    @step
    def should_show_no_budget(self, category: str):
        """The category's select shows the 'No budget' placeholder."""
        # CSS: the selection label is a bare span of the primereact dropdown.
        label = self._row(category).locator(".p-dropdown-label")
        expect(label).to_have_text("No budget")
        return self

    @step
    def wait_for_toast_to_go(self):
        """Every toast has left the screen (so the next toast check sees a new toast)."""
        self.toast.should_disappear()
        return self

    @step
    def should_have_requested(self, category: str, count: int):
        """Exactly `count` budgets requests of the category were sent since interception."""
        assert self._counts[category] == count, (
            f"{category}: {self._counts[category]} budgets requests, expected {count}"
        )
        return self

    # The checks below tell the row states apart by role only (spinner = status named
    # 'Loading', failure = the button named 'Retry'); the product marks the error text with no
    # role or alert, so the error wording is never asserted and 'no failure' cannot pass
    # vacuously after a rewording.

    @step
    def should_be_loading(self, category: str):
        """The row is loading: its spinner shows and there is no Retry button."""
        expect(self._spinner(category)).to_be_visible(timeout=10000)
        expect(self._retry(category)).to_have_count(0)
        return self

    @step
    def should_be_loading_on_every_row(self):
        """All three rows are loading (spinner, no Retry)."""
        for category in CATEGORY_LABELS:
            self.should_be_loading(category)
        return self

    @step
    def should_be_loaded(self, category: str):
        """The row has loaded: the select is enabled, with no spinner and no Retry button."""
        expect(self._select_root(category)).to_have_attribute(
            "data-p-disabled", "false", timeout=15000
        )
        expect(self._spinner(category)).to_have_count(0)
        expect(self._retry(category)).to_have_count(0)
        return self

    @step
    def should_be_loaded_on_every_row(self):
        """All three rows have loaded (enabled select, no spinner, no Retry)."""
        for category in CATEGORY_LABELS:
            self.should_be_loaded(category)
        return self

    @step
    def should_show_failed(self, category: str):
        """The row failed: its Retry button shows and there is no spinner."""
        expect(self._retry(category)).to_be_visible(timeout=15000)
        expect(self._spinner(category)).to_have_count(0)
        return self

    @step
    def should_show_budget_or_none(self, category: str, budget_name: str | None):
        """The row shows the budget as selected, or the 'No budget' placeholder for None."""
        if budget_name is None:
            return self.should_show_no_budget(category)
        return self.should_show_selected(category, budget_name)

    @step
    def should_have_save_enabled(self):
        """Save is enabled (at least one category has loaded)."""
        expect(self._save_button).to_be_enabled(timeout=10000)
        return self

    @step
    def should_have_save_disabled(self):
        """Save is disabled (no category has loaded)."""
        expect(self._save_button).to_be_disabled(timeout=10000)
        return self

    @step
    def should_have_delivered(self, category: str, count: int):
        """Exactly `count` late answers of the category were delivered by the test."""
        assert self._delivered[category] == count, (
            f"{category}: {self._delivered[category]} late answers delivered, expected {count}"
        )
        return self

    @step
    def should_be_closed(self):
        """The dialog is gone."""
        expect(self.dialog).to_be_hidden(timeout=10000)
        return self

    @step
    def should_show_update_toast(self, user_count: int):
        """The success toast of a bulk budgets update shows."""
        self.toast.should_show(f"Updated budgets for {user_count} user(s) successfully")
        return self


_ASSIGNMENT_HEADER = "Budget Category"
_NO_BUDGET_CELL = "-"


class AssignUserBudgetsDialog(AssignBudgetsDialog):
    """The single-user 'Assign budgets - <email>' dialog (Users management row action).

    Same rows and loading states as the bulk dialog; it starts from the user's current
    budgets, so each loaded select shows the current budget.
    """

    def __init__(self, page):
        super().__init__(page)
        self._email = None

    @property
    def dialog(self):
        """The 'Assign budgets - <email>' dialog (the title carries an em dash)."""
        return self.page.get_by_role(
            "dialog", name=f"Assign budgets \u2014 {self._email}", exact=True
        )

    @step
    def open_for_user(self, email: str):
        """Users management: find the user, row menu 'More options' > 'Assign budgets'."""
        self._email = email
        users_page = UserManagementPage(self.page).navigate_to()
        users_page.dismiss_guided_tour_if_shown()
        users_page.choose_row_action(email, "Assign budgets")
        expect(self.dialog).to_be_visible(timeout=10000)
        return self

    @step
    def reopen(self):
        """Open the row action again on the same page (no reload), after the dialog was closed."""
        UserManagementPage(self.page).choose_row_action(self._email, "Assign budgets")
        expect(self.dialog).to_be_visible(timeout=10000)
        return self

    @step
    def should_show_user_budgets_toast(self):
        """The success toast of a single-user budgets update shows."""
        self.toast.should_show("User budgets updated successfully")
        return self


class UserBudgetsEditor(AssignBudgetsDialog):
    """The 'Budget assignments' section of the User Details dialog: a read-only table with an
    Edit button, and an editor (Budget Name selects, Cancel, Save) after Edit."""

    @property
    def dialog(self):
        """The 'User Details' dialog."""
        return self.page.get_by_role("dialog", name="User Details", exact=True)

    @property
    def _assignments_table(self):
        return self.dialog.locator("table").filter(
            has=self.page.get_by_role("columnheader", name=_ASSIGNMENT_HEADER)
        )

    @property
    def _edit_button(self):
        return self.dialog.get_by_role("button", name="Edit", exact=True)

    @property
    def _cancel_button(self):
        return self.dialog.get_by_role("button", name="Cancel", exact=True)

    @step
    def open_details(self, email: str):
        """Users management (freshly loaded): find the user, row menu > 'View details'."""
        users_page = UserManagementPage(self.page).navigate_to()
        users_page.dismiss_guided_tour_if_shown()
        users_page.choose_row_action(email, "View details")
        expect(self.dialog).to_be_visible(timeout=10000)
        expect(self._assignments_table).to_be_visible(timeout=10000)
        return self

    @step
    def click_edit(self):
        """Click Edit in 'Budget assignments'."""
        self._edit_button.click()
        return self

    @step
    def cancel_edit(self):
        """Click Cancel in the budgets editor."""
        self._cancel_button.click()
        return self

    @step
    def should_show_editor(self):
        """The editor is open: a row per category, with Cancel and Save, without Edit."""
        for category in CATEGORY_LABELS:
            expect(self._row(category)).to_have_count(1, timeout=10000)
        expect(self._cancel_button).to_be_visible()
        expect(self._save_button).to_be_visible()
        expect(self._edit_button).to_have_count(0)
        return self

    @step
    def should_show_assignments(self, expected: dict):
        """The read-only table shows the budget id per category (None: no budget, '-')."""
        expect(self._edit_button).to_be_visible(timeout=10000)
        expect(self._cancel_button).to_have_count(0)
        for category, budget_id in expected.items():
            cell = self._row(category).get_by_role("cell").nth(1)
            expect(cell).to_have_text(budget_id or _NO_BUDGET_CELL, timeout=10000)
        return self


class AssignBudgetsDialogListChecks(AssignBudgetsDialog):
    """The bulk dialog with checks of what each loaded category lists (real responses)."""

    @step
    def should_offer_only(self, category: str, budget_names: list[str]):
        """The loaded select lists exactly these budgets (any order), no 'No budget' entry."""
        self._select_trigger(category).click()
        options = self.page.get_by_role("listbox").get_by_role("option")
        expect(options).to_have_count(len(budget_names))
        assert sorted(options.all_text_contents()) == sorted(budget_names), (
            f"{category} lists {options.all_text_contents()}, expected {budget_names}"
        )
        self.page.keyboard.press("Escape")
        return self

    @step
    def should_show_no_budget_without_error(self, category: str):
        """The loaded category shows 'No budget', no error, no Retry, no spinner."""
        self.should_show_loaded_list(category)
        self.should_show_no_budget(category)
        return self

    @step
    def should_show_clear_control(self, category: str):
        """The selected value carries a clear (x) control."""
        # CSS: the primereact clear icon has no role or accessible name.
        expect(self._row(category).locator(".p-dropdown-clear-icon")).to_be_visible()
        return self
