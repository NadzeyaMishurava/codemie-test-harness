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

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage


class SignUpPage(BasePage):
    """Sign Up page of a deployment with local authentication."""

    page_url = "/auth/sign-up"

    @property
    def username_input(self):
        """Username field."""
        return self.page.get_by_role("textbox", name="Username")

    @property
    def email_input(self):
        """Email address field."""
        return self.page.get_by_role("textbox", name="Email address")

    @property
    def password_input(self):
        """Password field."""
        return self.page.get_by_label("Password", exact=True)

    @property
    def password_requirements_icon(self):
        """Info icon that shows the password requirements on hover."""
        return self.page.get_by_role("button", name="Show password requirements")

    @property
    def password_requirements(self):
        """Password requirements checklist shown in the tooltip."""
        return self.page.locator("#password-requirements")

    @property
    def sign_up_button(self):
        """Sign Up submit button."""
        return self.page.get_by_role("button", name="Create account")

    @step
    def navigate_to(self):
        """Open the Sign Up page."""
        self.page.goto(self.page_url, timeout=60000)
        expect(self.password_input).to_be_visible(timeout=60000)
        return self

    @step
    def fill_form(self, username: str, email: str, password: str):
        """Fill the username, email and password fields."""
        self.username_input.fill(username)
        self.email_input.fill(email)
        self.password_input.fill(password)
        return self

    @step
    def change_password(self, password: str):
        """Replace the password."""
        self.password_input.fill(password)
        return self

    @step
    def show_password_requirements(self):
        """Hover the info icon so the requirements checklist is shown."""
        self.password_requirements_icon.hover()
        expect(self.password_requirements).to_be_visible()
        return self

    @step
    def should_show_min_length_requirement(self, min_length: int):
        """The checklist states the given minimum password length."""
        expect(self.password_requirements).to_contain_text(
            f"Min. {min_length} characters"
        )
        return self

    @step
    def should_have_sign_up_disabled(self):
        """The Sign Up button cannot be clicked."""
        expect(self.sign_up_button).to_be_disabled()
        return self

    @step
    def should_have_sign_up_enabled(self):
        """The Sign Up button can be clicked."""
        expect(self.sign_up_button).to_be_enabled()
        return self
