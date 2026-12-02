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

"""Test data for Transform Node tests that read user_input holding surrogate escapes.

The user_input strings below are raw text: the backslash-u escapes travel to the server
as escape text and are decoded only when the transform node parses user_input as JSON.
The server sanitizes the decoded value: an unpaired surrogate becomes U+FFFD
(REPLACEMENT CHARACTER). The escaped high+low pair row is a control only: Python's
json.loads already joins a valid pair into one character, so it passes without the fix.
"""

from dataclasses import dataclass

import pytest

# Name of the user_input key the transform node extracts, and the field it writes to
SURROGATE_SOURCE_KEY = "pr_description"
SURROGATE_OUTPUT_FIELD = "pr_text"


# Built from parts so no editor or encoder can collapse the escape text into the
# character it encodes. ESCAPED_SURROGATE_PAIR is 12 ASCII chars: a backslash-u escape
# for the high surrogate U+D83D, then one for the low surrogate U+DCDA (together U+1F4DA).
BACKSLASH = "\\"
ESCAPED_SURROGATE_PAIR = BACKSLASH + "uD83D" + BACKSLASH + "uDCDA"
ESCAPED_LONE_HIGH_SURROGATE = BACKSLASH + "ud83d"


@dataclass(frozen=True)
class SurrogateUserInput:
    user_input: str
    expected_text: str


SURROGATE_USER_INPUTS = [
    pytest.param(
        SurrogateUserInput(
            user_input='{"pr_description": "' + ESCAPED_SURROGATE_PAIR + '"}',
            expected_text="\U0001f4da",
        ),
        id="escaped-surrogate-pair-control",
    ),
    pytest.param(
        SurrogateUserInput(
            user_input='{"pr_description": "x ' + ESCAPED_LONE_HIGH_SURROGATE + ' y"}',
            expected_text="x \ufffd y",
        ),
        id="lone-high-surrogate",
    ),
]
