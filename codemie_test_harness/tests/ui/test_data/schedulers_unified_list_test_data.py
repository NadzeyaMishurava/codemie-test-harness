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

"""UI test data for the unified Schedulers list and the New Scheduler form.

Grounding (frontend): src/pages/schedulers/SchedulersPage.tsx (one table with a Scope column,
a single Create button, the Create link carries ``scope=project`` at Project scope and
``scope=user`` otherwise);
src/pages/schedulers/SchedulerFilters.tsx (Scope radios All, User, Project; Status radios All,
Enabled, Disabled); src/pages/schedulers/NewSchedulerPage.tsx (title "New Scheduler", info toast
"Scheduler created successfully"); src/pages/schedulers/EditUserSchedulerPage.tsx and
EditProjectSchedulerPage.tsx (titles "Edit Scheduler" and "Edit Project Scheduler");
src/pages/schedulers/SchedulersPage.tsx handleDeleteConfirm (info toast "Scheduler deleted
successfully"); src/router.tsx (the legacy create addresses redirect to /schedulers/new?scope=).
"""

from dataclasses import dataclass

from codemie_sdk import CodeMieClient

from codemie_test_harness.tests.ui.test_data.unified_integrations_ui_test_data import (
    SCOPE_PROJECT,
    SCOPE_USER,
)

STATUS_ENABLED = "Enabled"
STATUS_DISABLED = "Disabled"

NEW_SCHEDULER_HEADING = "New Scheduler"
EDIT_HEADING_BY_SCOPE = {
    SCOPE_USER: "Edit Scheduler",
    SCOPE_PROJECT: "Edit Project Scheduler",
}
SCHEDULER_DELETED_TOAST = "Scheduler deleted successfully"

ROW_ACTIONS_OF_A_MANAGED_ROW = ["Edit", "Delete"]

# The address filters of the Schedulers list (the keys the list reads from its query).
FILTERS_OF_THE_PROJECT_SCOPE_LIST = {"scope": "project", "status": "disabled"}


@dataclass(frozen=True)
class SeededScheduler:
    """A scheduler created through the API for the test.

    ``alias`` is the name its row shows, ``resource_name`` the assistant it runs (the name
    the Resource filter offers) and ``owner_client`` the client that can read it back.
    """

    id: str
    alias: str
    project: str
    resource_name: str
    owner_client: CodeMieClient
