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

"""Parameters and expected texts of the service-account personal-charge tests.

A service account is never charged to its personal budget while it belongs to a project that
has an active budget: a request that would fall through to the personal charge is rejected
with HTTP 403 and a message that starts with ``Request blocked:``.
"""

import pytest

from codemie_test_harness.tests.test_data.budget_test_data import (
    DEFAULT_CLI_BUDGET_ID,
    DEFAULT_PREMIUM_BUDGET_ID,
)

# Prefix of every rejection. The rest of the wording for a project that has no budget at all
# depends on which budgets the account holds, so only the prefix is asserted for it.
BLOCKED_PREFIX = "Request blocked:"

# Exact wording when the request falls to the account's own (personal) default project.
PERSONAL_BUDGET_MESSAGE = (
    "Request blocked: this service account can't use its personal budget."
)

# The rejection is the same whatever "Enforce member spend limits" says: the guard never reads it.
ROLE_PARAMS = [
    pytest.param(False, id="member"),
    pytest.param(True, id="project_admin"),
]
ENFORCE_MEMBER_SPEND_LIMITS_PARAMS = [
    pytest.param(True, id="enforce_on"),
    pytest.param(False, id="enforce_off"),
]


def personal_default_details(personal_project: str) -> str:
    """Details of the rejection of a request that falls to the personal default project."""
    return (
        f"Its default project '{personal_project}' is personal. "
        "Set a default project with a budget."
    )


def personal_customers(email: str) -> dict[str, str]:
    """The three LiteLLM customers of a user's personal budgets, by label."""
    return {
        "personal": email,
        "personal_cli": f"{email}_{DEFAULT_CLI_BUDGET_ID}",
        "personal_premium": f"{email}_{DEFAULT_PREMIUM_BUDGET_ID}",
    }
