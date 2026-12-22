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

"""Test data for the bulk 'Budget Override — N users' UI tests."""

# Category split of the budget group for the two-category bulk scenario.
BULK_TWO_CATEGORY_DISTRIBUTION = {"platform": 60.0, "cli": 40.0}

# Hard limit typed into the CLI card of the bulk modal. The modal caps each selected member at
# the category share divided by the number of selected members: 40.0 / 2 = 20.0 per member.
BULK_CLI_TYPED_HARD_LIMIT = 20.0

# Per-member overrides for two selected members, sized so that the two members together fit
# each category share above (platform 60.0 -> 30.0 each, cli 40.0 -> 20.0 each). The cli
# override stays below BULK_CLI_TYPED_HARD_LIMIT, so saving the typed value is a real change.
BULK_PLATFORM_MEMBER_MAX = 30.0
BULK_PLATFORM_MEMBER_SOFT = 15.0
BULK_CLI_MEMBER_MAX = 15.0
BULK_CLI_MEMBER_SOFT = 7.5

# Undo/Cancel scenario: the project admin and the two selected members share a Platform
# budget of 100/80 (hard/soft). Both selected members hold a Platform override
# (MEMBER_OVERRIDE_*) and the project admin none, so after 'Use project allocation' all
# three share it equally: 100 / 3 = 33.33 and 80 / 3 = 26.66 (floored to cents, not
# rounded to 26.67).
BULK_UNDO_PROJECT_LIMITS = {"platform": (100.0, 80.0)}
BULK_UNDO_PREVIEW = (33.33, 26.66)

# Share scenario (project limits are ALLOCATION_PROJECT_LIMITS: Platform 300/240, CLI 600/480).
# The project admin is not selected and keeps a fixed Platform override. The two selected
# members hold different Platform and CLI overrides, so both categories read 'Mixed'.
BULK_SHARE_ADMIN_OVERRIDES = {"platform": (60.0, 48.0)}
BULK_SHARE_FIRST_OVERRIDES = {"platform": (50.0, 40.0), "cli": (100.0, 80.0)}
BULK_SHARE_SECOND_OVERRIDES = {"platform": (40.0, 30.0), "cli": (80.0, 60.0)}
# Enforcement on: the two reset members split what the project admin's override leaves,
# (300 - 60) / 2 and (240 - 48) / 2.
BULK_SHARE_ENFORCED_PLATFORM_PREVIEW = (120.0, 96.0)


def bulk_saved_toast(user_count: int) -> str:
    """Success toast text of a bulk override saved for the given number of users."""
    return f"Updated budget overrides for {user_count} user(s) successfully"
