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
