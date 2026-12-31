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

"""Test data for scheduler list tests."""

from codemie_sdk.models.integration import CredentialValues

from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager

# Daily at midnight: a valid cron that runs at most once an hour. The schedulers built
# from it are created disabled, so the schedule never fires during a test.
DAILY_SCHEDULE = "0 0 * * *"


def scheduler_credential_values(
    assistant_id: str, prompt: str
) -> list[CredentialValues]:
    """Credentials of a disabled scheduler that targets the given assistant."""
    return [
        CredentialValues(key="url", value=CredentialsManager.AUTO_GENERATED),
        CredentialValues(key="is_enabled", value=False),
        CredentialValues(key="schedule", value=DAILY_SCHEDULE),
        CredentialValues(key="resource_type", value="assistant"),
        CredentialValues(key="resource_id", value=assistant_id),
        CredentialValues(key="prompt", value=prompt),
    ]


# The scope a scheduler row states (``scope`` of GET /v1/schedulers and of the PATCH response).
SCOPE_USER = "user"
SCOPE_PROJECT = "project"

# Scope views a project admin lists: the ownerType sent, and the seeded rows that must come
# back with the scope each states. A seeded row not named here must be absent. ``ALL`` is
# the same view in capitals, and an unknown value matches nothing.
PROJECT_ADMIN_LIST_VIEWS = [
    ("all", {"own_user": SCOPE_USER, "project_a": SCOPE_PROJECT}),
    ("ALL", {"own_user": SCOPE_USER, "project_a": SCOPE_PROJECT}),
    ("user", {"own_user": SCOPE_USER}),
    ("project", {"project_a": SCOPE_PROJECT}),
    ("unknown-scope", {}),
]
PROJECT_ADMIN_LIST_VIEW_IDS = ["all", "all_upper_case", "user", "project", "unknown"]

# The same for a platform admin or a maintainer, by ownerType: their own User row and the
# Project rows of every project, never another user's User row.
PLATFORM_ADMIN_LIST_VIEWS = {
    "all": {"own_user": SCOPE_USER, "project_a": SCOPE_PROJECT},
    "user": {"own_user": SCOPE_USER},
    "project": {"project_a": SCOPE_PROJECT},
}

# The same for a plain member who administers no project: only their own User row, and
# nothing at all in the Project view.
MEMBER_LIST_VIEWS = [
    ("all", {"own_user": SCOPE_USER}),
    ("user", {"own_user": SCOPE_USER}),
    ("project", {}),
]
MEMBER_LIST_VIEW_IDS = ["all", "user", "project"]

# Filter-options views of a project admin: the seeded rows whose resource must be offered.
PROJECT_ADMIN_FILTER_OPTION_VIEWS = [
    ("all", {"own_user", "project_a"}),
    ("user", {"own_user"}),
    ("project", {"project_a"}),
]
PROJECT_ADMIN_FILTER_OPTION_VIEW_IDS = ["all", "user", "project"]
