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

"""Scripts and prompts of the tokenless code_executor workflow states (``pass_user_input``)."""

# The limit on the user input handed to a script, in UTF-8 bytes.
USER_INPUT_MAX_BYTES = 32768

# Each code_executor step provisions a sandbox (20-30 s on a loaded stand), so a run of
# several such steps outlasts the shared DEFAULT_TIMEOUT. Wait this long for those runs.
CODE_EXECUTOR_RUN_TIMEOUT = 180

# Prompts longer than this many characters are classified "long" by CLASSIFY_SCRIPT.
LONG_PROMPT_THRESHOLD = 200

# Reads a JSON prompt and prints a value derived from one of its fields.
JSON_FIELD = "amount"
JSON_FIELD_VALUE = 20
DERIVED_OUTPUT = f"total={JSON_FIELD_VALUE * 3 + 1}"
READ_JSON_SCRIPT = f"""\
import json
import os

data = json.loads(os.environ.get("USER_INPUT", "{{}}"))
print(f"total={{data['{JSON_FIELD}'] * 3 + 1}}")
"""

# Reports whether the USER_INPUT env var reached the script.
REPORT_USER_INPUT_SCRIPT = """\
import os

print("USER_INPUT=" + ("set" if os.environ.get("USER_INPUT") is not None else "unset"))
"""
USER_INPUT_UNSET_OUTPUT = "USER_INPUT=unset"

# Prints {"output": "long", "length": N} for a prompt over the threshold, otherwise
# {"output": "short", "length": N}, where N is the length of the prompt the script received.
# A JSON object, because a condition binds a bare `output` only to a top-level key of a
# JSON-object tool output; a plain-text output does not bind it.
CLASSIFY_SCRIPT = f"""\
import json
import os

text = os.environ.get("USER_INPUT", "")
print(json.dumps({{"output": "long" if len(text) > {LONG_PROMPT_THRESHOLD} else "short", "length": len(text)}}))
"""
LENGTH_FIELD = "length"
CLASSIFY_STATE = "classify"
LONG_BRANCH_STATE = "long_branch"
SHORT_BRANCH_STATE = "short_branch"
LONG_OUTPUT = "long"
SHORT_OUTPUT = "short"
LONG_BRANCH_SCRIPT = 'print("long branch ran")'
SHORT_BRANCH_SCRIPT = 'print("short branch ran")'
LONG_PROMPT = "word " * 60
SHORT_PROMPT = "a short prompt"

# What a state fails with when the prompt is over the limit / the tool cannot take the prompt.
OVERSIZED_INPUT_ERROR = f"exceeds the {USER_INPUT_MAX_BYTES} byte limit"
UNSUPPORTED_TOOL_ERROR = "does not support pass_user_input"
