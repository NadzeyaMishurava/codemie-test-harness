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

"""Test data for the project details member budget override UI tests."""

import re
from dataclasses import dataclass


@dataclass
class MemberOverrideData:
    """Hard/soft limits entered in the member budget override modal."""

    hard_limit: float
    soft_limit: float


def make_member_override_data() -> MemberOverrideData:
    """Return the override values used by the UI scenarios."""
    return MemberOverrideData(hard_limit=40.0, soft_limit=20.0)


# Note the modal shows while 'Use project allocation' is pending; {categories} lists
# the categories to reset in table order ("Platform", "Platform and CLI").
RESETS_ON_SAVE_NOTE = (
    "{categories} will return to the project allocation when you save. "
    "Final limits are confirmed after saving."
)
RESETS_ON_SAVE_NOTE_PATTERN = re.compile(
    r"will return to the project allocation when you save\."
)

# Hard limit typed into a reset category to keep it overridden.
MEMBER_OVERRIDE_EDITED_MAX = 35.0

# 'Enforce member spend limits' states the 'Use project allocation' previews are run in.
ENFORCEMENT_STATES = [True, False]
ENFORCEMENT_STATE_IDS = ["enforced", "not_enforced"]

# Project limits (hard, soft) per category of the three-member scenarios: the project admin
# and two members share every category. The group total is the sum of the hard limits.
ALLOCATION_PROJECT_LIMITS = {
    "platform": (300.0, 240.0),
    "cli": (600.0, 480.0),
    "premium_models": (100.0, 80.0),
}

# Text a category's allocation button on the Members page starts with. 'Premium' is matched
# as a word, so it also matches a 'Premium Models' label.
MEMBERS_PAGE_CATEGORY_LABELS = {
    "platform": "Platform",
    "cli": "CLI",
    "premium_models": "Premium",
}

# Ticket scenario with a discriminating override: the first member holds Platform 50/40, so
# the other two members hold (300 - 50) / 2 = 125 and (240 - 40) / 2 = 100 before the reset,
# and 300 / 3 = 100, 240 / 3 = 80 after it (enforcement on).
TICKET_FIRST_OVERRIDES = {"platform": (50.0, 40.0)}
TICKET_OTHER_MEMBERS_BEFORE_RESET = (125.0, 100.0)
TICKET_PLATFORM_SHARE = (100.0, 80.0)

# Every category: the first member overrides all three, the second member only Platform.
ALL_CATEGORIES_FIRST_OVERRIDES = {
    "platform": (50.0, 40.0),
    "cli": (100.0, 80.0),
    "premium_models": (30.0, 24.0),
}
ALL_CATEGORIES_SECOND_OVERRIDES = {"platform": (40.0, 30.0)}
# Enforcement on, for the first member: (limit - overrides that stay) / members of the pool,
# floored to cents. Platform (300 - 40) / 2 and (240 - 30) / 2; CLI 600 / 3 and 480 / 3;
# Premium Models 100 / 3 = 33.33 and 80 / 3 = 26.66 (floored, not rounded to 26.67).
ENFORCED_PREVIEW = {
    "platform": (130.0, 105.0),
    "cli": (200.0, 160.0),
    "premium_models": (33.33, 26.66),
}
# Enforcement off: the project's own hard and soft limits.
NOT_ENFORCED_PREVIEW = ALLOCATION_PROJECT_LIMITS
