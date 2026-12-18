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

"""UI tests: every project action the Audit tab can show appears there, once.

Covers:
    Settings: display name, description, cost center added, changed and removed,
    chargeback attribution, CLI analytics, ownership transfer
    Model settings: allowed models, default model, reset to defaults
    Members: assign, role change, per-user model override set and removed, remove
    Budget: spend enforcement on and off, total change and split change of a group
    Budget: rebalance, member allocation override and clear, reset, group delete

Each trail is made through the API one call at a time (see conftest.py); the maintainer
account makes the calls and opens the tab. Every value a row shows is the one a call set
or the amount the API reports for the group, and the rows and the total equal the SDK trail.
The Values cell lists three rows before '+N more', so each test expands every cell first.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.test_data.project_history_test_data import (
    ASSIGNED_ACTION,
    BUDGET_AREA,
    BUDGET_CATEGORY,
    BUDGET_REBALANCED_EVENT_TYPE,
    BUDGET_RESET_EVENT_TYPE,
    CATEGORY_ALLOCATION_CHANGED_TEXT,
    CHARGEBACK_COST_CENTER,
    CHARGEBACK_PROJECT,
    COST_CENTER_CHANGE_LABEL,
    DESCRIPTION_CHANGED_TEXT,
    ENFORCEMENT_ACTION,
    GROUP_DELETED_EVENT_TYPE,
    GROUP_REBALANCED_EVENT_TYPE,
    GROUP_RESET_EVENT_TYPE,
    GROUP_UPDATED_ACTION,
    MEMBER_ALLOCATED_MAX_BUDGET,
    MEMBER_ALLOCATED_SOFT_BUDGET,
    MEMBER_OVERRIDDEN_EVENT_TYPE,
    MEMBER_OVERRIDE_CLEARED_EVENT_TYPE,
    MEMBERS_AREA,
    NO_VALUE,
    OVERRIDE_REMOVED_ACTION,
    OVERRIDE_SET_ACTION,
    OWNERSHIP_ACTION,
    PROJECT_UPDATED_ACTION,
    RAISED_GROUP_TOTAL,
    REMOVED_ACTION,
    ROLE_UPDATED_ACTION,
    SETTINGS_AREA,
    attribute_line,
    change_line,
    concise_action,
    first_event_of_type,
    models_text,
    text_line,
    usd,
)


def open_trail(page, trail):
    """Open the Audit tab of the trail's project; every row and the total equal the SDK's."""
    audit = ProjectDetailsPage(page).navigate_to_audit(trail.project_name)
    audit.should_be_open()
    audit.should_show_total(len(trail.events))
    audit.should_list_events(trail.events)
    return audit


# @case project-audit-tab_TC_015
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_settings_actions_all_appear_in_the_audit_tab(page, settings_trail):
    facts = settings_trail.facts
    audit = open_trail(page, settings_trail)

    audit.should_show_first_action(OWNERSHIP_ACTION)
    audit.expand_all_values()

    audit.should_show_event(
        OWNERSHIP_ACTION,
        [
            attribute_line("New owner username", facts.new_owner_username),
            attribute_line("Previous owner username", facts.previous_owner_username),
        ],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line("Display name", NO_VALUE, facts.display_name)],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [text_line(DESCRIPTION_CHANGED_TEXT)],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line(COST_CENTER_CHANGE_LABEL, NO_VALUE, facts.cost_center_a)],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [
            change_line(
                COST_CENTER_CHANGE_LABEL, facts.cost_center_a, facts.cost_center_b
            )
        ],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [
            change_line(
                "Chargeback attribution", CHARGEBACK_PROJECT, CHARGEBACK_COST_CENTER
            )
        ],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [
            change_line(
                "Chargeback attribution", CHARGEBACK_COST_CENTER, CHARGEBACK_PROJECT
            )
        ],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line(COST_CENTER_CHANGE_LABEL, facts.cost_center_b, NO_VALUE)],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line("Cli analytics enabled", "false", "true")],
        area=SETTINGS_AREA,
    )


# @case project-audit-tab_TC_016
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_model_settings_actions_appear_in_the_audit_tab(page, model_settings_trail):
    first, second = model_settings_trail.facts.allowed_models
    allowed = models_text([first, second])
    audit = open_trail(page, model_settings_trail)

    audit.should_show_first_action(PROJECT_UPDATED_ACTION)
    audit.expand_all_values()

    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line("Allowed models", NO_VALUE, allowed)],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line("Default model", first, second)],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line("Allowed models", allowed, NO_VALUE)],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line("Default model", second, NO_VALUE)],
        area=SETTINGS_AREA,
    )


# @case project-audit-tab_TC_017
@pytest.mark.requires_capability("features:userModelOverride")
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.ui
def test_member_actions_appear_in_the_audit_tab(page, member_trail):
    facts = member_trail.facts
    allowed = models_text(facts.allowed_models)
    project_name = attribute_line("Project name", member_trail.project_name)
    audit = open_trail(page, member_trail)

    audit.should_show_first_action(REMOVED_ACTION)
    audit.expand_all_values()

    audit.should_show_event(
        ASSIGNED_ACTION,
        [project_name, attribute_line("Is project admin", "false")],
        area=MEMBERS_AREA,
    )
    audit.should_show_event(
        ROLE_UPDATED_ACTION,
        [project_name, attribute_line("Is project admin", "true")],
        area=MEMBERS_AREA,
    )
    audit.should_show_event(
        OVERRIDE_SET_ACTION,
        [
            change_line("Allowed models", NO_VALUE, allowed),
            change_line("Default model", NO_VALUE, facts.default_model),
        ],
        area=MEMBERS_AREA,
        subject=facts.user_id,
    )
    audit.should_show_event(
        OVERRIDE_REMOVED_ACTION,
        [
            attribute_line("Previous allowed models", allowed),
            attribute_line("Previous default model", facts.default_model),
        ],
        area=MEMBERS_AREA,
        subject=facts.user_id,
    )
    audit.should_show_event(REMOVED_ACTION, [project_name], area=MEMBERS_AREA)


# @case project-audit-tab_TC_018
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.budget
@pytest.mark.ui
def test_budget_enforcement_total_and_split_actions_appear_in_the_audit_tab(
    page, budget_switch_trail
):
    amounts = budget_switch_trail.facts.amounts
    initial, raised, split = amounts["initial"], amounts["raised"], amounts["split"]
    initial_total = sum(max_budget for max_budget, _ in initial.values())
    audit = open_trail(page, budget_switch_trail)

    audit.expand_all_values()

    audit.should_show_event(
        ENFORCEMENT_ACTION,
        [
            attribute_line("New enforce member spend limits", "true"),
            attribute_line("Previous enforce member spend limits", "false"),
        ],
        area=BUDGET_AREA,
    )
    audit.should_show_event(
        ENFORCEMENT_ACTION,
        [
            attribute_line("New enforce member spend limits", "false"),
            attribute_line("Previous enforce member spend limits", "true"),
        ],
        area=BUDGET_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line("Enforce member spend limits", "false", "true")],
        area=SETTINGS_AREA,
    )
    audit.should_show_event(
        PROJECT_UPDATED_ACTION,
        [change_line("Enforce member spend limits", "true", "false")],
        area=SETTINGS_AREA,
    )
    # the total from 12 to 14 changes each category by the same share
    audit.should_show_budget_update(
        "cli",
        (initial["cli"][0], raised["cli"][0]),
        (initial["cli"][1], raised["cli"][1]),
    )
    audit.should_show_budget_update(
        BUDGET_CATEGORY,
        (initial["platform"][0], raised["platform"][0]),
        (initial["platform"][1], raised["platform"][1]),
    )
    audit.should_show_event(
        GROUP_UPDATED_ACTION,
        [
            change_line("Total amount", usd(initial_total), usd(RAISED_GROUP_TOTAL)),
            text_line(CATEGORY_ALLOCATION_CHANGED_TEXT),
        ],
        area=BUDGET_AREA,
    )
    # the split change moves amounts between the categories and leaves the total alone
    audit.should_show_budget_update(
        "cli", (raised["cli"][0], split["cli"][0]), (raised["cli"][1], split["cli"][1])
    )
    audit.should_show_budget_update(
        BUDGET_CATEGORY,
        (raised["platform"][0], split["platform"][0]),
        (raised["platform"][1], split["platform"][1]),
    )
    audit.should_show_event_count(GROUP_UPDATED_ACTION, 2)


# @case project-audit-tab_TC_019
@pytest.mark.activity
@pytest.mark.project
@pytest.mark.budget
@pytest.mark.ui
def test_budget_rebalance_override_reset_and_delete_actions_appear_in_the_audit_tab(
    page, budget_actions_trail
):
    facts = budget_actions_trail.facts
    steps = budget_actions_trail.steps
    project_name = attribute_line("Project name", budget_actions_trail.project_name)
    category = attribute_line("Category", BUDGET_CATEGORY)
    category_count = attribute_line("Category count", facts.category_count)
    member = attribute_line("User id", facts.member_id)
    audit = open_trail(page, budget_actions_trail)

    # Each Action is the text the page shows for the event the call recorded: the concise
    # label of its type, else the label the API returns with the event.
    group_deleted = concise_action(
        first_event_of_type(steps["delete_group"], GROUP_DELETED_EVENT_TYPE)
    )
    member_overridden = concise_action(
        first_event_of_type(steps["override"], MEMBER_OVERRIDDEN_EVENT_TYPE)
    )
    override_cleared = concise_action(
        first_event_of_type(steps["clear_override"], MEMBER_OVERRIDE_CLEARED_EVENT_TYPE)
    )
    audit.should_show_first_action(group_deleted)
    audit.expand_all_values()

    audit.should_show_event(
        concise_action(
            first_event_of_type(steps["rebalance_budget"], BUDGET_REBALANCED_EVENT_TYPE)
        ),
        [category, project_name],
        area=BUDGET_AREA,
    )
    audit.should_show_event(
        concise_action(
            first_event_of_type(steps["rebalance_group"], GROUP_REBALANCED_EVENT_TYPE)
        ),
        [project_name, category_count],
        area=BUDGET_AREA,
    )
    audit.should_show_event(
        member_overridden,
        [
            member,
            attribute_line("Allocated max budget", usd(MEMBER_ALLOCATED_MAX_BUDGET)),
            attribute_line("Allocated soft budget", usd(MEMBER_ALLOCATED_SOFT_BUDGET)),
        ],
        area=BUDGET_AREA,
    )
    audit.should_show_event(override_cleared, [member], area=BUDGET_AREA)
    audit.should_show_event(
        concise_action(
            first_event_of_type(steps["reset_budget"], BUDGET_RESET_EVENT_TYPE)
        ),
        [category, project_name],
        area=BUDGET_AREA,
    )
    audit.should_show_event(
        concise_action(
            first_event_of_type(steps["reset_group"], GROUP_RESET_EVENT_TYPE)
        ),
        [project_name, category_count],
        area=BUDGET_AREA,
    )
    audit.should_show_event(
        group_deleted,
        [
            project_name,
            attribute_line("Name", facts.group_name),
            attribute_line("Budget duration", facts.budget_duration),
            category_count,
        ],
        area=BUDGET_AREA,
    )
