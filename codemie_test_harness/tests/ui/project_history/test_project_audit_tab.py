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

"""UI tests for the Audit tab of the project details page.

Covers:
    The project administrator opens the tab: unfiltered, newest first, six columns, the total
    A budget event shows its category line above readable field-level changes
    Event details list their attributes; a description change shows one name-only line
    A Values cell shows three rows, then '+N more' and 'Show less'
    Area, Action, Actor and date filters narrow the table; a filter with no match shows the
    empty state; there is no Domain filter
    Paging keeps the applied filter and the total
    A failed request shows an error with Retry
    A notice replaces the table when activity recording is off
    The events reload after the project is saved
    The Who column shows the actor's name over their e-mail
    A Values cell shows no Actor ID row (the actor is in the Who column)

The trail is made through the API (see conftest.py) and every expectation about rows and
totals is read from the SDK for the same project, so the browser is compared with the API
and not with a number written in the test.
"""

import pytest
from hamcrest import (
    assert_that,
    empty,
    equal_to,
    greater_than,
    has_items,
    is_,
    less_than,
    not_,
)

from codemie_test_harness.tests.test_data.project_activity_test_data import (
    ADMIN_UPDATES,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.test_data.project_history_test_data import (
    AS_PROJECT_ADMIN,
    ASSIGNED_ACTION,
    ASSIGNED_EVENT_TYPE,
    BUDGET_AREA,
    BUDGET_CATEGORY,
    BUDGET_UPDATED_ACTION,
    BUDGET_UPDATED_EVENT_TYPE,
    CATEGORY_ALLOCATION_CHANGED_TEXT,
    DEFAULT_PAGE_SIZE,
    DESCRIPTION_CHANGED_TEXT,
    GROUP_CREATED_ACTION,
    GROUP_UPDATED_ACTION,
    GROUP_UPDATED_EVENT_TYPE,
    MEMBERS_AREA,
    PREVIOUS_MAX_BUDGET_TEXT,
    PREVIOUS_SOFT_BUDGET_TEXT,
    RAISED_MAX_BUDGET_TEXT,
    RAISED_SOFT_BUDGET_TEXT,
    VALUES_ROW_LIMIT,
    api_timestamp,
    attribute_line,
    change_line,
    description_update_count,
    far_future_datetime,
    first_event_of_type,
    in_order,
    local_midnight,
    text_line,
    ui_datetime,
    values_row_count,
)

SAVED_DESCRIPTION_SUFFIX = " (saved from the details page)"


def open_audit(page, project_name):
    """Open the Audit tab of the project directly by its URL."""
    details_page = ProjectDetailsPage(page)
    audit = details_page.navigate_to_audit(project_name)
    audit.should_be_open()
    return details_page, audit


# @case project-audit-tab_TC_003
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_audit_tab_lists_the_events_newest_first_with_six_columns_and_the_total(
    page, history_trail
):
    _, audit = open_audit(page, history_trail.project.name)

    audit.should_show_columns()
    audit.should_show_no_active_filter()
    audit.should_show_total(len(history_trail.events))
    audit.should_list_events(history_trail.events)


# @case project-audit-tab_TC_004
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_budget_event_shows_its_category_above_readable_changes_and_group_event_has_none(
    page, raised_budget_trail
):
    project = raised_budget_trail.project
    budget_event = first_event_of_type(
        raised_budget_trail.events, BUDGET_UPDATED_EVENT_TYPE
    )
    _, audit = open_audit(page, project.name)
    audit.should_show_total(len(raised_budget_trail.events))

    audit.expand_all_values()

    audit.should_show_event(
        BUDGET_UPDATED_ACTION,
        [
            in_order(
                attribute_line("Category", BUDGET_CATEGORY),
                change_line(
                    "Max budget", PREVIOUS_MAX_BUDGET_TEXT, RAISED_MAX_BUDGET_TEXT
                ),
                change_line(
                    "Soft budget", PREVIOUS_SOFT_BUDGET_TEXT, RAISED_SOFT_BUDGET_TEXT
                ),
            ),
            attribute_line("Project name", project.name),
        ],
        area=BUDGET_AREA,
        subject=budget_event.entity_label,
    )
    audit.should_show_event(
        GROUP_CREATED_ACTION,
        [attribute_line("Project name", project.name)],
        area=BUDGET_AREA,
    )
    audit.should_not_show_in_values("Category", GROUP_CREATED_ACTION)


# @case project-audit-tab_TC_005
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_event_details_list_their_attributes_and_a_description_change_shows_one_name_only_line(
    page, history_trail
):
    project = history_trail.project
    _, audit = open_audit(page, project.name)
    audit.should_show_total(len(history_trail.events))

    audit.expand_all_values()

    audit.should_show_name_only_rows(
        DESCRIPTION_CHANGED_TEXT, description_update_count(history_trail.events)
    )
    audit.should_show_event(
        ASSIGNED_ACTION,
        [
            attribute_line("Project name", project.name),
            attribute_line("Is project admin", "true"),
        ],
        area=MEMBERS_AREA,
    )
    audit.should_show_no_internal_values()
    audit.should_show_no_raw_json()


# @case project-audit-tab_TC_006
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_values_cell_shows_three_rows_then_more_and_show_less(page, group_update_trail):
    group_event = first_event_of_type(
        group_update_trail.events, GROUP_UPDATED_EVENT_TYPE
    )
    rows = values_row_count(group_event)
    # The Actor ID row is one more row for as long as the tab shows it (see the xfail test below).
    hidden_counts = [rows - VALUES_ROW_LIMIT, rows + 1 - VALUES_ROW_LIMIT]
    assert_that(
        rows,
        greater_than(VALUES_ROW_LIMIT),
        "the group update has more rows than the Values cell shows at once",
    )
    _, audit = open_audit(page, group_update_trail.project.name)
    audit.should_show_total(len(group_update_trail.events))

    audit.should_show_more_button(GROUP_UPDATED_ACTION, hidden_counts)
    audit.expand_values_of(GROUP_UPDATED_ACTION)

    audit.should_show_less_button(GROUP_UPDATED_ACTION)
    audit.should_show_event(
        GROUP_UPDATED_ACTION,
        [
            text_line(CATEGORY_ALLOCATION_CHANGED_TEXT),
            text_line(DESCRIPTION_CHANGED_TEXT),
        ],
        area=BUDGET_AREA,
    )

    audit.collapse_values_of(GROUP_UPDATED_ACTION)

    audit.should_show_more_button(GROUP_UPDATED_ACTION, hidden_counts)


# @case project-audit-tab_TC_008
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_area_and_action_filters_narrow_the_audit_table(
    page, history_trail, activity_utils
):
    project = history_trail.project
    members_events = activity_utils.list_all_project_events(
        project.instance_id, category=[MEMBERS_AREA], sort_dir="desc"
    )
    assigned_events = activity_utils.list_all_project_events(
        project.instance_id, event_type=[ASSIGNED_EVENT_TYPE], sort_dir="desc"
    )
    assert_that(
        len(members_events),
        less_than(len(history_trail.events)),
        "the trail has events outside the Members area",
    )
    _, audit = open_audit(page, project.name)
    audit.should_show_total(len(history_trail.events))

    audit.filter_by_area(MEMBERS_AREA)

    audit.should_show_active_filters()
    audit.should_show_total(len(members_events))
    audit.should_list_events(members_events)

    audit.clear_filters()
    audit.should_show_total(len(history_trail.events))
    audit.filter_by_action(ASSIGNED_ACTION)

    audit.should_show_active_filters()
    audit.should_show_total(len(assigned_events))
    audit.should_list_events(assigned_events)


# @case project-audit-tab_TC_008
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_from_and_to_filters_narrow_the_audit_table_to_the_range(
    page, history_trail, activity_utils
):
    project = history_trail.project
    yesterday, tomorrow, day_after = (
        local_midnight(-1),
        local_midnight(1),
        local_midnight(2),
    )
    events_in_range = activity_utils.list_all_project_events(
        project.instance_id,
        from_dt=api_timestamp(yesterday),
        to_dt=api_timestamp(tomorrow),
        sort_dir="desc",
    )
    events_after_today = activity_utils.list_all_project_events(
        project.instance_id,
        from_dt=api_timestamp(tomorrow),
        to_dt=api_timestamp(day_after),
        sort_dir="desc",
    )
    _, audit = open_audit(page, project.name)
    audit.should_show_total(len(history_trail.events))

    audit.set_to(ui_datetime(tomorrow))
    audit.set_from(ui_datetime(yesterday))

    audit.should_show_active_filters()
    audit.should_show_total(len(events_in_range))
    audit.should_list_events(events_in_range)

    audit.set_to(ui_datetime(day_after))
    audit.set_from(ui_datetime(tomorrow))

    audit.should_show_total(len(events_after_today))
    audit.should_show_no_events()


# @case project-audit-tab_TC_008
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_actor_filter_returns_only_the_chosen_actors_events(
    page, history_trail, activity_utils
):
    project = history_trail.project
    admin_events = activity_utils.list_all_project_events(
        project.instance_id, actor_id=history_trail.admin_user_id, sort_dir="desc"
    )
    assert_that(
        len(admin_events), equal_to(ADMIN_UPDATES), "the administrator made the updates"
    )
    assert_that(
        len(history_trail.events),
        greater_than(len(admin_events)),
        "other actors have events in the trail",
    )
    _, audit = open_audit(page, project.name)
    audit.should_show_total(len(history_trail.events))

    audit.filter_by_actor(admin_events[0].actor_email)

    audit.should_show_active_filters()
    audit.should_show_total(len(admin_events))
    audit.should_list_events(admin_events)


# @case project-audit-tab_TC_008
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_filter_without_a_match_shows_the_empty_state_and_there_is_no_domain_filter(
    page, history_trail, activity_utils
):
    project = history_trail.project
    metadata = activity_utils.get_project_event_metadata(project.instance_id)
    assert_that(
        metadata.recording_enabled,
        is_(True),
        "recording is on, so the empty state below comes from the filter and not from a disabled trail",
    )
    _, audit = open_audit(page, project.name)
    audit.should_show_total(len(history_trail.events))

    audit.should_offer_filters()
    assert_that(
        metadata.categories,
        not_(empty()),
        "the API reports the categories the Area filter offers",
    )
    audit.should_offer_areas(metadata.categories)
    audit.should_not_offer_domain_filter()

    audit.set_from(far_future_datetime())

    audit.should_show_total(0)
    audit.should_show_no_events()


# @case project-audit-tab_TC_009
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_paging_keeps_the_applied_filter_and_the_total(
    page, long_history_trail, activity_utils, client
):
    project = long_history_trail.project
    maintainer_id = client.users.about_me().user_id
    first_page = activity_utils.list_project_events(
        project.instance_id,
        actor_id=maintainer_id,
        sort_dir="desc",
        limit=DEFAULT_PAGE_SIZE,
        offset=0,
    )
    second_page = activity_utils.list_project_events(
        project.instance_id,
        actor_id=maintainer_id,
        sort_dir="desc",
        limit=DEFAULT_PAGE_SIZE,
        offset=DEFAULT_PAGE_SIZE,
    )
    total = first_page.pagination.total
    assert_that(
        total,
        greater_than(DEFAULT_PAGE_SIZE),
        "the maintainer made more events than one page holds",
    )
    assert_that(
        {event.id for event in first_page.data}.isdisjoint(
            {event.id for event in second_page.data}
        ),
        is_(True),
        "the two pages of the API hold different events",
    )
    _, audit = open_audit(page, project.name)
    audit.should_show_total(len(long_history_trail.events))

    audit.filter_by_actor(first_page.data[0].actor_email)

    audit.should_show_active_filters()
    audit.should_show_total(total)
    audit.should_list_events(first_page.data)

    audit.go_to_next_page()

    audit.should_show_active_filters()
    audit.should_show_total(total)
    audit.should_list_events(second_page.data)


# @case project-audit-tab_TC_010
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_failed_events_request_shows_error_with_retry_and_retry_restores_the_table(
    page, history_trail
):
    project = history_trail.project
    details_page = ProjectDetailsPage(page)
    details_page.fail_event_requests()

    audit = details_page.navigate_to_audit(project.name)

    audit.should_show_load_error_with_retry()

    details_page.restore_event_requests()
    audit.retry()

    audit.should_be_open()
    audit.should_show_total(len(history_trail.events))
    audit.should_list_events(history_trail.events)

    details_page.open_members_tab()
    details_page.should_have_members_tab_selected()


# @case audit-durability-and-retention_TC_009
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_audit_tab_shows_a_notice_instead_of_the_table_when_recording_is_off(
    page, history_trail
):
    details_page = ProjectDetailsPage(page)
    details_page.serve_recording_disabled()

    audit = details_page.navigate_to_audit(history_trail.project.name)

    audit.should_show_recording_disabled_instead_of_table()


# @case project-audit-tab_TC_013
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_audit_events_reload_after_a_project_save(page, history_trail, activity_utils):
    project = history_trail.project
    total_before = len(history_trail.events)
    details_page, audit = open_audit(page, project.name)
    audit.should_show_total(total_before)
    modal = details_page.open_edit_project()
    modal.append_to_edit_description(SAVED_DESCRIPTION_SUFFIX)

    modal.save_edit_capturing_request(project.name)

    modal.should_show_project_updated_toast(project.name)
    events_after = activity_utils.list_all_project_events(
        project.instance_id, sort_dir="desc"
    )
    assert_that(
        len(events_after), equal_to(total_before + 1), "the save recorded one event"
    )
    assert_that(
        events_after[0].actor_id,
        equal_to(history_trail.admin_user_id),
        "the project administrator is the actor of the newest event",
    )
    audit.should_show_total(len(events_after))
    audit.should_show_first_event(events_after[0])
    audit.should_show_first_event_values(text_line(DESCRIPTION_CHANGED_TEXT))


# @case project-audit-tab_TC_014
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_who_column_shows_the_actors_name_over_their_email(
    page, budget_history_trail, client
):
    trail, _ = budget_history_trail
    maintainer_id = client.users.about_me().user_id
    _, audit = open_audit(page, trail.project.name)
    audit.should_show_total(len(trail.events))
    assert_that(
        {event.actor_id for event in trail.events},
        has_items(trail.admin_user_id, maintainer_id),
        "the trail has events of the project administrator and of the maintainer",
    )

    audit.should_show_actors(trail.events)


# @case project-audit-tab_TC_014
@AS_PROJECT_ADMIN
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_values_cells_show_no_actor_id_row(page, budget_history_trail):
    trail, _ = budget_history_trail
    _, audit = open_audit(page, trail.project.name)
    audit.should_show_total(len(trail.events))

    audit.should_show_no_actor_id()
