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

"""Test data for workflow conversation starter API tests."""

from dataclasses import dataclass
from typing import List

import pytest

from codemie_test_harness.tests.utils.base_utils import get_random_name

# Server limits on starters (workflow_conversation_starters.py MAX_CONVERSATION_STARTERS,
# MAX_CONVERSATION_STARTER_LENGTH)
MAX_CONVERSATION_STARTERS = 4
MAX_CONVERSATION_STARTER_LENGTH = 200

# Sent on create with surrounding spaces on the first entry; stored trimmed, in order.
CREATED_STARTERS = [
    "  Summarize release notes ",
    "Draft a test plan",
    "List open risks",
]
STORED_STARTERS = ["Summarize release notes", "Draft a test plan", "List open risks"]
EDITED_STARTERS = ["Draft a test plan", "List open risks"]

# A workflow owner's list, and the change a user without WRITE tries to make.
OWNER_STARTERS = ["Summarize release notes"]
NON_WRITER_STARTERS = ["Changed by non-writer"]

# Exactly at both limits: four starters, one of 200 characters plus surrounding spaces.
LIMIT_STARTER = "a" * MAX_CONVERSATION_STARTER_LENGTH
LIMIT_STARTERS_SENT = [
    f"  {LIMIT_STARTER}  ",
    "Summarize release notes",
    "Draft a test plan",
    "List open risks",
]
LIMIT_STARTERS_STORED = [
    LIMIT_STARTER,
    "Summarize release notes",
    "Draft a test plan",
    "List open risks",
]


@dataclass
class ConversationStartersWorkflowData:
    """Name, description and start hint of a workflow created by a starters test."""

    name: str
    description: str
    start_hint: str


class ConversationStartersDataFactory:
    """Factory producing unique workflow data for conversation starter tests."""

    @staticmethod
    def create() -> ConversationStartersWorkflowData:
        name = get_random_name()
        return ConversationStartersWorkflowData(
            name=name,
            description=f"Workflow conversation starters test {name}",
            start_hint=f"Start hint {name}",
        )


@dataclass
class InvalidStartersCase:
    """Starters a save must reject, and the rule message the 422 response carries."""

    starters: List[str]
    expected_message: str


INVALID_STARTERS_PARAMS = [
    pytest.param(
        InvalidStartersCase(
            [f"Starter {i}" for i in range(1, MAX_CONVERSATION_STARTERS + 2)],
            "At most 4 conversation starters are allowed, got 5",
        ),
        id="five_starters",
    ),
    pytest.param(
        InvalidStartersCase(
            ["Summarize release notes", "   "],
            "Conversation starter 2 is empty: enter text or remove it",
        ),
        id="blank_second_starter",
    ),
    pytest.param(
        InvalidStartersCase(
            ["a" * (MAX_CONVERSATION_STARTER_LENGTH + 1)],
            "Conversation starter 1 is 201 characters long, the limit is 200",
        ),
        id="first_starter_201_characters",
    ),
]
