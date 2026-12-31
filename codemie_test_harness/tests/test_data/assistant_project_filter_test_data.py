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

"""Letter-case variants of a user's personal project name for the assistant list project filter."""

import pytest

# The two list scopes whose project filter grants the assistants shared with the user by name.
VISIBLE_TO_USER_SCOPE = "visible_to_user"
MARKETPLACE_SCOPE = "project_with_marketplace"


def mixed_case(value: str) -> str:
    """`value` with every other character upper-cased, so it differs from its lower-case form."""
    return "".join(
        char.upper() if index % 2 else char.lower() for index, char in enumerate(value)
    )


def same_case(value: str) -> str:
    """`value` unchanged."""
    return value


# How the recipient's personal project name is cased against the e-mail stored for the user.
PERSONAL_PROJECT_NAME_CASINGS = [
    pytest.param(mixed_case, id="project_name_differs_in_case_from_email"),
    pytest.param(same_case, id="project_name_same_casing_as_email"),
]

# Casings of another user's e-mail used as the project filter.
OTHER_USER_EMAIL_CASINGS = {
    "lower": str.lower,
    "upper": str.upper,
    "mixed": mixed_case,
}

LIST_SCOPES = [
    pytest.param(VISIBLE_TO_USER_SCOPE, id="visible_to_user"),
    pytest.param(MARKETPLACE_SCOPE, id="project_with_marketplace"),
]
