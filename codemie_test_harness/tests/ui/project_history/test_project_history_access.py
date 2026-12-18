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
"""UI tests for who is offered the project Audit tab and where.

Covers:
    A maintainer and a project administrator see the same Audit tab of a project
    The details page of a personal project offers no Audit tab; its /audit URL says so
"""

import pytest
from hamcrest import assert_that, not_none

from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.utils.marketplace_management_utils import (
    personal_project_of,
)


# @case project-audit-tab_TC_001
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.parametrize(
    "acting_credentials",
    ["maintainer", "project_admin"],
    indirect=True,
    ids=["maintainer", "project_admin"],
)
@pytest.mark.ui
def test_maintainer_and_project_admin_see_the_same_history(
    page, trail_outside_maintainer_membership, activity_utils
):
    project = trail_outside_maintainer_membership.project
    events = activity_utils.list_all_project_events(
        project.instance_id, sort_dir="desc"
    )
    details_page = ProjectDetailsPage(page).navigate_to(project.name)
    details_page.should_be_on_project_details_page(project.name)

    details_page.should_have_audit_tab()
    details_page.should_not_have_history_button()
    audit = details_page.open_audit_tab()

    audit.should_be_open()
    audit.should_show_columns()
    audit.should_offer_filters()
    audit.should_show_total(len(events))
    audit.should_list_events(events)
    audit.should_show_no_internal_values()
    audit.should_show_no_raw_json()


# @case project-audit-tab_TC_011
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_personal_project_has_no_audit_tab_and_its_audit_url_is_not_available(
    page, client
):
    personal_project = personal_project_of(client.users.about_me())
    assert_that(personal_project, not_none(), "the maintainer has a personal project")

    details_page = ProjectDetailsPage(page).navigate_to(personal_project)

    details_page.should_be_on_project_details_page(personal_project)
    details_page.should_not_have_audit_tab()
    details_page.should_not_have_history_button()

    details_page.navigate_to_audit(personal_project)

    details_page.should_show_audit_not_available_for_personal_project()
