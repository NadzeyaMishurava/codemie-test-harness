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

"""Test data for the project administrator's "set project as default for members" route."""

import pytest

DEFAULT_FOR_MEMBERS_MAX_USERS = 100

# Lists the route refuses with 422 before looking at any user.
INVALID_SIZE_USER_ID_LISTS = [
    pytest.param([], id="empty_list"),
    pytest.param(
        [f"autotest-id-{index}" for index in range(DEFAULT_FOR_MEMBERS_MAX_USERS + 1)],
        id="over_limit",
    ),
]

NOT_A_MEMBER_MESSAGE = "One or more users not found in this project"
NO_ACTIVE_BUDGET_MESSAGE = "Project has no active budget assignment"
PERSONAL_PROJECT_MESSAGE = (
    "Cannot set a personal project as default through project administration"
)
