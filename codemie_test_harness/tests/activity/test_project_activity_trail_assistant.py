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


"""API tests for assistant events in a project's activity trail.

Covers:
    Granting and revoking assistant access are readable in the project trail, newest first
    Each assistant event carries the project name, label, category and entity of the assistant
    A project administrator reads the assistant events
    The project metadata lists the assistant domain and its two event types

Each test creates its own project and assistant, so the trail holds only what the test did.
"""

import pytest
from hamcrest import (
    assert_that,
    contains_exactly,
    equal_to,
    has_entries,
    has_item,
    has_length,
)

from codemie_test_harness.tests.test_data.project_activity_test_data import (
    ASSISTANT_GRANT_ADDED,
    ASSISTANT_GRANT_REMOVED,
    EVENT_TAXONOMY,
)
from codemie_test_harness.tests.utils.activity_utils import ActivityUtils


# @case project-scoped-assistant-audit-trail_TC_001
@pytest.mark.activity
@pytest.mark.api
def test_assistant_grant_and_revoke_are_listed_newest_first(assistant_grant_trail):
    events = assistant_grant_trail.events

    assert_that(
        [event.event_type for event in events],
        contains_exactly(ASSISTANT_GRANT_REMOVED, ASSISTANT_GRANT_ADDED),
        "the revoke is listed before the grant it follows",
    )
    timestamps = [event.created_at for event in events]
    assert_that(
        timestamps,
        equal_to(sorted(timestamps, reverse=True)),
        "events are ordered by creation time, newest first",
    )


# @case project-scoped-assistant-audit-trail_TC_002
@pytest.mark.activity
@pytest.mark.api
@pytest.mark.parametrize(
    "event_type",
    [ASSISTANT_GRANT_ADDED, ASSISTANT_GRANT_REMOVED],
    ids=["grant", "revoke"],
)
def test_assistant_event_carries_project_label_category_and_entity(
    assistant_grant_trail, event_type
):
    label, category = EVENT_TAXONOMY[event_type]
    matching = [e for e in assistant_grant_trail.events if e.event_type == event_type]
    assert_that(matching, has_length(1), f"exactly one {event_type} event")
    event = matching[0]

    assert_that(event.domain, equal_to("assistant"), "domain")
    assert_that(
        event.project_name,
        equal_to(assistant_grant_trail.project.name),
        "the project of the assistant",
    )
    assert_that(event.label, equal_to(label), "label of the event type")
    assert_that(event.category, equal_to(category), "category of the event type")
    assert_that(event.entity_type, equal_to("assistant"), "entity type")
    assert_that(
        event.entity_id, equal_to(assistant_grant_trail.assistant_id), "entity id"
    )
    assert_that(
        event.entity_label,
        equal_to(assistant_grant_trail.assistant_name),
        "the assistant name at the time of the change",
    )
    assert_that(
        event.actor_id, equal_to(assistant_grant_trail.owner_id), "actor is the owner"
    )
    assert_that(
        event.attributes,
        has_entries(principal_id=assistant_grant_trail.grantee_id),
        "the user the access was granted to or revoked from",
    )


# @case project-scoped-assistant-audit-trail_TC_003
@pytest.mark.activity
@pytest.mark.api
def test_project_admin_reads_assistant_events(
    assistant_grant_trail, trail_project_admin
):
    reader = ActivityUtils(trail_project_admin.client)

    events = reader.list_all_project_events(
        assistant_grant_trail.project.instance_id, domain=["assistant"]
    )

    assert_that(
        [event.event_type for event in events],
        contains_exactly(ASSISTANT_GRANT_REMOVED, ASSISTANT_GRANT_ADDED),
        "a project administrator who is not the actor reads both events",
    )


# @case project-scoped-assistant-audit-trail_TC_004
@pytest.mark.activity
@pytest.mark.api
def test_metadata_lists_assistant_domain_and_event_types(
    assistant_grant_trail, trail_project_admin
):
    reader = ActivityUtils(trail_project_admin.client)

    metadata = reader.get_project_event_metadata(
        assistant_grant_trail.project.instance_id
    )

    assert_that(metadata.domains, has_item("assistant"), "the assistant domain")
    assistant_types = {
        info.event_type: (info.label, info.category)
        for info in metadata.event_types
        if info.event_type.startswith("assistant.")
    }
    assert_that(
        assistant_types,
        equal_to(
            {
                event_type: EVENT_TAXONOMY[event_type]
                for event_type in (ASSISTANT_GRANT_ADDED, ASSISTANT_GRANT_REMOVED)
            }
        ),
        "both assistant event types with their label and category",
    )
    assert_that(
        [t for t in metadata.event_types if t.event_type.startswith("assistant.")],
        has_length(2),
        "each assistant event type is listed once, with no duplicate",
    )
