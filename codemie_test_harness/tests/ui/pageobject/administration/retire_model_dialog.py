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

"""Page object for the Retire model popup of the Model management page.

Opened from the row actions menu of a Deprecated chat model. The admin chooses a
Replacement model; confirming moves assistants and workflows to it and retires the
source (RetireModelModal.tsx). Locators follow the live walk of the popup (recon of
2026-12-12): role=dialog, a Select labelled "Replacement model", Cancel and the
"Retire model" confirm button, and role=alert for the image-model warning and errors.
"""

import re
import time
from typing import Iterable

from hamcrest import assert_that, contains_inanyorder, empty, is_not
from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.test_data.model_management_test_data import (
    IMAGE_WARNING_TEXT,
    RETIRE_CLOSE_BUTTON,
    RETIRE_CONFIRM_BUTTON,
    RETIRE_DIALOG_TEXT,
    RETIRE_MODEL_URL,
    RETIRE_PROGRESS_TEXT,
    RETIRE_RESULT_TEXT,
)

_OPEN_TIMEOUT_MS = 10000
# A retire moves every asset of the model in one transaction.
_RETIRE_TIMEOUT_MS = 60000
_HOLD_POLL_MS = 100


class RetireModelDialog(BasePage):
    """Settings → Administration → Model management → row '...' → Retire model."""

    def __init__(self, page):
        super().__init__(page)
        self._held_retire_routes = []

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def dialog(self) -> Locator:
        """The popup; it is the only dialog with a Replacement model select."""
        return self.page.get_by_role("dialog").filter(has_text=RETIRE_DIALOG_TEXT)

    @property
    def replacement_select(self) -> Locator:
        """Replacement model select: the visible dropdown control of the popup.

        Not found by its placeholder text: the dropdown also renders a hidden native
        <option> with the same text, so a text match is ambiguous.
        """
        return self.dialog.locator("div.p-dropdown").filter(
            has=self.page.locator("span.p-dropdown-label")
        )

    @property
    def replacement_options(self) -> Locator:
        """Options of the open Replacement model list.

        Scoped to the open list: every table row also holds hidden native select options.
        """
        return self.page.get_by_role("listbox", name="Option List").get_by_role(
            "option"
        )

    def replacement_option(self, label: str) -> Locator:
        """Option of the open Replacement model list, by the model label."""
        return self.page.get_by_role("listbox", name="Option List").get_by_role(
            "option", name=label, exact=True
        )

    @property
    def confirm_button(self) -> Locator:
        """'Retire model' confirm button; disabled until a replacement is chosen."""
        return self.dialog.get_by_role("button", name=RETIRE_CONFIRM_BUTTON, exact=True)

    @property
    def cancel_button(self) -> Locator:
        """'Cancel' button."""
        return self.dialog.get_by_role("button", name="Cancel", exact=True)

    @property
    def image_warning(self) -> Locator:
        """Warning that the replacement has no image generation."""
        return self.dialog.get_by_role("alert").filter(has_text=IMAGE_WARNING_TEXT)

    def alert_matching(self, pattern: re.Pattern) -> Locator:
        """An alert of the popup whose text matches the pattern."""
        return self.dialog.get_by_role("alert").filter(has_text=pattern)

    @property
    def progress_text(self) -> Locator:
        """'Retiring model...' in the popup footer, shown while the retire request runs."""
        return self.dialog.get_by_text(RETIRE_PROGRESS_TEXT, exact=True)

    @property
    def result_dialog(self) -> Locator:
        """The popup after a successful retire: the replacement select gives way to the result."""
        return self.page.get_by_role("dialog").filter(has_text=RETIRE_RESULT_TEXT)

    def result_line(self, text: str) -> Locator:
        """One line of the result body, matched as a whole."""
        return self.result_dialog.get_by_text(text, exact=True)

    @property
    def close_button(self) -> Locator:
        """'Close' button that replaces Cancel and Retire model after a success."""
        return self.result_dialog.get_by_role(
            "button", name=RETIRE_CLOSE_BUTTON, exact=True
        )

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def open_replacement_list(self):
        """Open the Replacement model list and wait for its options."""
        self.replacement_select.click()
        expect(self.replacement_options.first).to_be_visible(timeout=_OPEN_TIMEOUT_MS)
        return self

    @step
    def choose_replacement(self, label: str):
        """Pick a model in the open Replacement model list."""
        self.replacement_option(label).click()
        return self

    @step
    def confirm(self):
        """Click the 'Retire model' confirm button."""
        self.confirm_button.click()
        return self

    @step
    def cancel(self):
        """Click 'Cancel'."""
        self.cancel_button.click()
        return self

    @step
    def close(self):
        """Click 'Close' on the result of a successful retire."""
        self.close_button.click()
        return self

    @step
    def hold_retire_requests(self):
        """Hold the retire request until ``release_held_retire_requests``, so the
        popup stays in its running state long enough to be read."""

        def _hold(route):
            if route.request.method != "POST":
                route.fallback()
                return
            self._held_retire_routes.append(route)

        self.page.route(RETIRE_MODEL_URL, _hold)
        return self

    @step
    def release_held_retire_requests(self):
        """Let the held retire request through, wait for its answer and stop holding new ones.

        The request is sent in the same tick that shows 'Retiring model...', but the
        route handler only runs while Playwright dispatches events, so the held request
        is polled for (each short wait dispatches them) before it is released.
        """
        deadline = time.monotonic() + _OPEN_TIMEOUT_MS / 1000
        while not self._held_retire_routes and time.monotonic() < deadline:
            self.page.wait_for_timeout(_HOLD_POLL_MS)
        held, self._held_retire_routes = self._held_retire_routes, []
        assert_that(held, is_not(empty()), "the retire request was never sent")
        with self.page.expect_response(RETIRE_MODEL_URL, timeout=_RETIRE_TIMEOUT_MS):
            for route in held:
                route.continue_()
        self.page.unroute(RETIRE_MODEL_URL)
        return self

    # ── Verifications ─────────────────────────────────────────────────────────

    @step
    def should_be_open(self):
        """Assert the popup is shown."""
        expect(self.dialog).to_be_visible(timeout=_OPEN_TIMEOUT_MS)
        return self

    @step
    def should_be_closed(self):
        """Assert the popup is no longer shown."""
        expect(self.dialog).to_have_count(0, timeout=_OPEN_TIMEOUT_MS)
        return self

    @step
    def should_offer_exactly_replacements(self, labels: Iterable[str]):
        """Assert the open Replacement model list offers exactly these labels."""
        labels = list(labels)
        expect(self.replacement_options).to_have_count(len(labels))
        offered = [text.strip() for text in self.replacement_options.all_inner_texts()]
        assert_that(
            offered,
            contains_inanyorder(*labels),
            "the Replacement model options must be the Enabled chat models but the source",
        )
        return self

    @step
    def should_have_confirm_disabled(self):
        """Assert the confirm button is disabled."""
        expect(self.confirm_button).to_be_disabled()
        return self

    @step
    def should_have_confirm_enabled(self):
        """Assert the confirm button is enabled."""
        expect(self.confirm_button).to_be_enabled()
        return self

    @step
    def should_show_image_warning(self, text: str):
        """Assert the image-model warning reads `text`."""
        expect(self.image_warning).to_contain_text(text)
        return self

    @step
    def should_not_show_image_warning(self):
        """Assert no image-model warning is shown."""
        expect(self.image_warning).to_have_count(0)
        return self

    @step
    def should_show_progress(self):
        """Assert the popup reads 'Retiring model...' while the request runs."""
        expect(self.progress_text).to_be_visible(timeout=_OPEN_TIMEOUT_MS)
        return self

    @step
    def should_show_result(self, lines: Iterable[str]):
        """Assert the result body shows each line, and the Close button."""
        for line in lines:
            expect(self.result_line(line)).to_be_visible(timeout=_RETIRE_TIMEOUT_MS)
        expect(self.close_button).to_be_visible()
        return self

    @step
    def should_show_error_matching(self, pattern: re.Pattern):
        """Assert the popup shows an alert whose text matches the pattern."""
        expect(self.alert_matching(pattern)).to_be_visible(timeout=_OPEN_TIMEOUT_MS)
        return self
