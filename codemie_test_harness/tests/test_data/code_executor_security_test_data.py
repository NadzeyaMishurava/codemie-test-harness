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

"""Code and run data for the Code Executor security validation of Jinja-rendered workflow code."""

import json
from dataclasses import dataclass

from codemie_test_harness.tests.utils.base_utils import get_random_name

# The run's JSON prompt lands in the context store, and the state's ``code`` arg renders
# ``{{ data | default(none) | tojson }}`` from it (dynamic_value_utils.process_values).
DATA_KEY = "data"
TEXT_FIELD = "text"

# The state code: the injected data sits inside a raw string literal, the script prints it back.
TOJSON_SCRIPT = (
    "import json\n"
    'data = json.loads(r"""{{ data | default(none) | tojson }}""")\n'
    'print(data["text"])\n'
)
# The line of the rendered code the author's own code is appended on.
AUTHOR_CODE_LINE = 4

# Header of the POLICY_DENIED message (security_violation.format_policy_denial).
SECURITY_VALIDATION_ERROR = "Code failed security validation"


def located_violation_pattern(fragment_pattern: str) -> str:
    """Regex of one located violation on the author's line (security_violation.format_violation)."""
    return (
        rf"at line {AUTHOR_CODE_LINE}, column \d+ \(rendered code\): {fragment_pattern}"
    )


@dataclass
class InjectedData:
    """The text a run injects through ``tojson``, and the JSON prompt that carries it."""

    text: str
    prompt: str


def injected_data(payload: str = "") -> InjectedData:
    """A unique text holding ``payload`` (none: the marker only), wrapped as the run's ``data``."""
    text = f"{get_random_name()} {payload}".strip()
    return InjectedData(text=text, prompt=json.dumps({DATA_KEY: {TEXT_FIELD: text}}))
