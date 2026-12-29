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

"""Test data for the Audit tab of the project details page (UI tests)."""

import re
from datetime import datetime, timedelta, timezone
from itertools import permutations

import pytest

# Browser login of each acting role: (username key, password key) in the settings.
# The maintainer is the default login of the UI tests; the project admin is the
# preconfigured persona that is made administrator of the project under test.
ROLE_CREDENTIAL_KEYS = {
    "maintainer": ("AUTH_USERNAME", "AUTH_PASSWORD"),
    "project_admin": ("AUTH_USERNAME_PROJECT", "AUTH_PASSWORD_PROJECT"),
}

# Marks a test whose browser signs in as the project administrator persona.
AS_PROJECT_ADMIN = pytest.mark.parametrize(
    "acting_credentials", ["project_admin"], indirect=True
)

AUDIT_COLUMNS = ["When", "Who", "Area", "Subject", "Action", "Values"]
# Filter controls of the tab; there is no Domain filter (the tab sends no domain).
AUDIT_FILTER_LABELS = ["Area", "Action", "Actor", "From", "To"]
DOMAIN_FILTER_LABEL = "Domain"
ANY_AREA_PLACEHOLDER = "Any area"
ANY_ACTION_PLACEHOLDER = "Any action"
ANYONE_PLACEHOLDER = "Anyone"

SETTINGS_AREA = "Settings"
MEMBERS_AREA = "Members"
BUDGET_AREA = "Budget"

# The Audit tab lists 50 events per page until another size is chosen.
DEFAULT_PAGE_SIZE = 50
# Events by which the trail exceeds the default page size, so a stray extra event
# or two cannot bring it back to a single page.
PAGE_OVERFLOW_MARGIN = 5

# Budget limits the project budget is raised to (it is created with 100.00 / 50.00).
BUDGET_CATEGORY = "platform"
PREVIOUS_MAX_BUDGET_TEXT = "$100.00"
PREVIOUS_SOFT_BUDGET_TEXT = "$50.00"
RAISED_MAX_BUDGET = 1234.56
RAISED_SOFT_BUDGET = 600.25
RAISED_MAX_BUDGET_TEXT = "$1,234.56"
RAISED_SOFT_BUDGET_TEXT = "$600.25"

# One update of the budget group that changes its name, description, duration and limits.
GROUP_UPDATE_MAX_BUDGET = 150.0
GROUP_UPDATE_SOFT_BUDGET = 75.0
GROUP_UPDATE_DURATION = "7d"
GROUP_UPDATE_DESCRIPTION = "Group description changed by the audit test"

# A budget group of two categories that split a total of 12 evenly, then the same
# group at a total of 14, then at an uneven split of that total.
SPLIT_GROUP_CATEGORIES = {
    "cli": {"max_budget": 6.0, "soft_budget": 3.0},
    "platform": {"max_budget": 6.0, "soft_budget": 3.0},
}
RAISED_GROUP_TOTAL = 14.0
EVEN_SPLIT = {"cli": 50.0, "platform": 50.0}
UNEVEN_SPLIT = {"cli": 40.0, "platform": 60.0}

# Chargeback attribution modes of a project; a new project is attributed to itself.
CHARGEBACK_PROJECT = "project"
CHARGEBACK_COST_CENTER = "cost_center"

# What the settings actions of one project set.
PROJECT_DISPLAY_NAME = "Audit display name"
PROJECT_DESCRIPTION = "Description changed by the audit actions test"

# Allocation a project member gets from the budget override of the audit actions test.
MEMBER_ALLOCATED_MAX_BUDGET = 20.0
MEMBER_ALLOCATED_SOFT_BUDGET = 10.0
# Allocation used only to wait until the override is accepted; it differs from the one above.
WAIT_ALLOCATED_MAX_BUDGET = 30.0
WAIT_ALLOCATED_SOFT_BUDGET = 15.0

# Action labels of the events the tab shows with a concise label of its own.
PROJECT_UPDATED_ACTION = "Project updated"
BUDGET_UPDATED_ACTION = "Budget updated"
ROLE_UPDATED_ACTION = "Role updated"
GROUP_CREATED_ACTION = "Project Budget Group Created"
GROUP_UPDATED_ACTION = "Project Budget Group Updated"
ASSIGNED_ACTION = "User Project Assigned"
REMOVED_ACTION = "User Project Removed"
OVERRIDE_SET_ACTION = "User Model Override Set"
OVERRIDE_REMOVED_ACTION = "User Model Override Removed"
ENFORCEMENT_ACTION = "Member Spend Enforcement Updated"
OWNERSHIP_ACTION = "Project Ownership Changed"

# Backend event types the tests pick out of a trail.
ASSIGNED_EVENT_TYPE = "user.project.assigned"
BUDGET_UPDATED_EVENT_TYPE = "budget.project_budget.updated"
BUDGET_REBALANCED_EVENT_TYPE = "budget.project_budget.rebalanced"
BUDGET_RESET_EVENT_TYPE = "budget.project_budget.reset"
GROUP_UPDATED_EVENT_TYPE = "budget.project_budget_group.updated"
GROUP_REBALANCED_EVENT_TYPE = "budget.project_budget_group.rebalanced"
GROUP_RESET_EVENT_TYPE = "budget.project_budget_group.reset"
GROUP_DELETED_EVENT_TYPE = "budget.project_budget_group.deleted"
MEMBER_OVERRIDDEN_EVENT_TYPE = "budget.member_allocation.overridden"
MEMBER_OVERRIDE_CLEARED_EVENT_TYPE = "budget.member_allocation.override_cleared"

# Lines the Values cell shows beside the field changes.
DESCRIPTION_CHANGED_TEXT = "Description changed"
CATEGORY_ALLOCATION_CHANGED_TEXT = "Category allocation changed"
ACTOR_ID_LABEL = "Actor ID"
# The label of a changed cost center on the stand (recon-report.md): the field change is not
# upper-cased like the attribute rows ('Actor ID'; the member row reads 'User id').
COST_CENTER_CHANGE_LABEL = "Cost center id"
# Never shown in a Values cell: plumbing attributes and the domain of the event.
HIDDEN_VALUES_TEXT = re.compile(r"Correlation|currency|Domain", re.IGNORECASE)

# Rows of one Values cell shown before "+N more"; the leading Category row does not count.
VALUES_ROW_LIMIT = 3

EMPTY_STATE_TEXT = "No audit events match the selected filters."
RECORDING_DISABLED_TEXT = "Activity recording is disabled for this project."
PERSONAL_PROJECT_MESSAGE = "This section is not available for personal projects."

# Years ahead of today used as a date with no events.
FUTURE_YEARS = 10

# What the Values cell shows for a previous or new value the event holds none of: an em dash
# for a value recorded as empty, "Unavailable" for one that was not recorded at all.
NO_VALUE = re.compile(r"(?:—|Unavailable)")

# The backend attributes the tab does not show as Values rows.
SERVICE_ATTRIBUTE_KEYS = {"correlation_id", "currency"}

# event_type -> the label the Action column shows instead of the backend label.
CONCISE_ACTIONS = {
    "budget.project_budget.updated": BUDGET_UPDATED_ACTION,
    "user.project.role_updated": ROLE_UPDATED_ACTION,
    "project.updated": PROJECT_UPDATED_ACTION,
    "user.login": "Login",
}

_DATE_TIME = r"\d{2}/\d{2}/\d{4},?\s*\d{2}:\d{2}:\d{2}"


def role_credential_keys(role: str) -> tuple[str, str]:
    """Settings keys of the username and password the browser signs in with."""
    return ROLE_CREDENTIAL_KEYS[role]


def local_midnight(days_from_today: int) -> datetime:
    """Local midnight `days_from_today` days from today, timezone-aware."""
    today = (
        datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    )
    return today + timedelta(days=days_from_today)


def ui_datetime(moment: datetime) -> str:
    """The 'MM/DD/YYYY HH:mm' text a date filter of the tab accepts and shows."""
    return moment.strftime("%m/%d/%Y %H:%M")


def api_timestamp(moment: datetime) -> str:
    """ISO 8601 UTC timestamp the activity events API takes as a time bound."""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def far_future_datetime() -> str:
    """A date and time, in the filter's input format, on which no event can exist."""
    today = datetime.now()
    return ui_datetime(today.replace(year=today.year + FUTURE_YEARS))


def concise_action(event) -> str:
    """The Action column text of an event: the concise label, else the backend label."""
    mapped = CONCISE_ACTIONS.get(event.event_type)
    if mapped:
        return mapped
    label = (event.label or "").strip()
    if label:
        return label
    words = event.event_type.replace("_", " ").strip()
    return words[:1].upper() + words[1:]


def who_pattern(name, email) -> str:
    """Regex of a Who cell: the name over the e-mail, or the one that exists, else 'system'."""
    if name and email:
        return rf"{re.escape(name)}\s*{re.escape(email)}"
    return re.escape(name or email or "system")


def description_update_count(events) -> int:
    """Events of `events` that changed nothing but the description."""
    return len(
        [
            event
            for event in events
            if (event.attributes or {}).get("updated_fields") == ["description"]
        ]
    )


def event_row_pattern(event) -> re.Pattern:
    """What the table row of `event` reads: When, Who (name over email), Area, Subject, Action."""
    who = who_pattern(event.actor_name, event.actor_email)
    area = re.escape(event.category) if event.category else "—"
    subject = rf".*{re.escape(event.entity_label)}" if event.entity_label else ""
    return re.compile(
        rf"^\s*{_DATE_TIME}\s*{who}\s*{area}{subject}.*{re.escape(concise_action(event))}",
        re.DOTALL,
    )


def usd(amount: float) -> str:
    """An amount as the tab formats it: '$1,234.56'."""
    return f"${amount:,.2f}"


def first_event_of_type(events, event_type: str):
    """The newest event of `event_type` in `events` (newest first)."""
    return next(event for event in events if event.event_type == event_type)


def group_amounts(group: dict) -> dict[str, tuple[float, float]]:
    """{category: (max budget, soft budget)} of a budget group as the API returns it."""
    return {
        category["category"]: (category["max_budget"], category["soft_budget"])
        for category in group["categories"]
    }


def values_row_count(event) -> int:
    """Rows the Values cell holds for `event`, without the leading Category row and the
    Actor ID row: one per updated field, then one per attribute that is not a field value."""
    attributes = event.attributes or {}
    fields = [
        field
        for field in attributes.get("updated_fields", [])
        if isinstance(field, str)
    ]
    consumed = {"updated_fields", *SERVICE_ATTRIBUTE_KEYS}
    for field in fields:
        consumed.update({f"previous_{field}", f"new_{field}"})
    if event.event_type.startswith("budget.project_budget."):
        consumed.add("budget_category")
    return len(fields) + len([key for key in attributes if key not in consumed])


def _fragment(value) -> str:
    """A value as a regex fragment: a compiled pattern as it is, anything else literal."""
    if isinstance(value, re.Pattern):
        return value.pattern
    return re.escape(str(value))


def _label(label: str) -> str:
    """A field label as a regex that matches it as it is written, case included."""
    return re.escape(label)


def models_text(models: list[str]) -> re.Pattern:
    """A model list as the Values cell shows it: names joined by ', ', in the stored order."""
    orders = (re.escape(", ".join(order)) for order in permutations(models))
    return re.compile("(?:" + "|".join(orders) + ")")


def change_line(field: str, previous, new) -> re.Pattern:
    """A field change as the Values cell reads it: '<field> previous value: <a> new value: <b>'."""
    return re.compile(
        rf"{_label(field)}\s*previous value:\s*{_fragment(previous)}"
        rf"\s*new value:\s*{_fragment(new)}",
        re.DOTALL,
    )


def attribute_line(label: str, value) -> re.Pattern:
    """An attribute row of the Values cell: the label over its value."""
    return re.compile(rf"{_label(label)}\s*{_fragment(value)}", re.DOTALL)


def in_order(*lines: re.Pattern) -> re.Pattern:
    """Lines that follow one another in this order within a Values cell."""
    return re.compile(".*".join(line.pattern for line in lines), re.DOTALL)


def text_line(text: str) -> re.Pattern:
    """A line of the Values cell that is plain text, such as 'Description changed'."""
    return re.compile(re.escape(text))
