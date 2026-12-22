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


"""UI test: a user without an administrator role cannot reach Assign Budgets or budgets data.

Only 'not available' is asserted. The form of the refusal (redirect, message, hidden menu,
status code) is an observation: it is recorded in the test's properties, not asserted.

Suite: assign-budgets-loading

assign-budgets-loading/TC-008 coverage: steps 1-3 (step 1: the Profile page shows the signed-in plain user, and
    'Super Admin = No' is read through the API: this build's Profile page has no such line)
"""

import pytest
from hamcrest import assert_that, greater_than_or_equal_to, has_entries, is_

from codemie_test_harness.tests.ui.pageobject.administration.non_admin_administration_access import (
    BUDGETS_PATH,
    USERS_PATH,
    NonAdminAdministrationAccess,
)


@pytest.mark.budget
@pytest.mark.ui
@pytest.mark.parametrize("acting_credentials", ["platform_user"], indirect=True)
def test_non_admin_cannot_reach_assign_budgets(page, plain_ui_user, record_property):
    # @case assign-budgets-loading_TC_008
    """
    assign-budgets-loading/TC-008 coverage: steps 1-3
    catches: Users management with Bulk Actions / Assign Budgets, or Budgets management with
    budgets data, being served to a user without an administrator role.
    """
    # Steps:
    # 1. The signed-in user is a plain user: Profile shows it, it is not a Super Admin
    # 2. Users management by its URL: no Bulk Actions, no Assign Budgets, no users table
    # 3. Budgets management by its URL: no budgets table, no Create budget
    access = NonAdminAdministrationAccess(page)

    # Step 1
    access.open_profile().should_show_user(plain_ui_user.user_id)
    assert_that(plain_ui_user.client.users.about_me().is_admin, is_(False))

    # Step 2
    access.open_by_url(USERS_PATH).should_not_offer_assign_budgets()
    record_property("refusal_users_page", access.observation(USERS_PATH))

    # Step 3
    access.open_by_url(BUDGETS_PATH).should_not_show_budgets_data()
    record_property("refusal_budgets_page", access.observation(BUDGETS_PATH))


# Support control for TC-008 (not a case): the same handles, on an administrator's pages.
@pytest.mark.budget
@pytest.mark.ui
def test_tc008_absence_handles_resolve_for_administrator(page):
    # @case assign-budgets-loading_TC_008 (support control, not a case)
    """
    Support control for assign-budgets-loading/TC-008, no coverage of its own.
    catches: a renamed or removed handle (heading, Bulk Actions, Assign Budgets link,
    Create button, table) that would turn TC-008's absence checks vacuous.
    """
    access = NonAdminAdministrationAccess(page)
    at_least_one = greater_than_or_equal_to(1)

    access.open_by_url(USERS_PATH).open_bulk_actions_menu()
    assert_that(
        access.users_handle_counts(),
        has_entries(
            {
                "users heading": at_least_one,
                "bulk actions button": at_least_one,
                "assign budgets link": at_least_one,
                "users table": at_least_one,
            }
        ),
    )

    access.open_by_url(BUDGETS_PATH).wait_for_budgets_table()
    assert_that(
        access.budgets_handle_counts(),
        has_entries(
            {
                "budgets heading": at_least_one,
                "create button": at_least_one,
                "budgets table": at_least_one,
            }
        ),
    )
