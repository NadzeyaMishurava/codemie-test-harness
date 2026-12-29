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

"""UI test data for the Usage column of Settings > Categories management.

Texts are the page's own (CategoriesManagementPage.tsx, CategoryModal.tsx), confirmed by the
recon walk of the page.
"""

from dataclasses import dataclass

USAGE_COLUMN_HEADER = "Usage"
NO_USAGE_TEXT = "-"
USAGE_UNAVAILABLE_TEXT = "Usage unavailable"
LIST_FAILED_ALERT = (
    "Usage unavailable: categories could not be loaded. Delete is disabled."
)
DELETE_IN_USE_TOOLTIP = (
    "This category is in use by assistants, workflows, hosted apps or skills and cannot "
    "be deleted. Remove it from all of them first."
)
DELETE_USAGE_UNAVAILABLE_TOOLTIP = "Cannot delete category: usage data unavailable"
EDIT_IN_USE_WARNING = (
    "This category is in use by assistants, workflows, hosted apps or skills. "
    "Changes may affect them."
)
DELETE_DIALOG_HEADING = "Delete Category?"
EDIT_MENU_ITEM = "Edit"
DELETE_MENU_ITEM = "Delete"
HOSTED_PROJECT_ONLY_CHIP = "Project-created apps only"


def delete_dialog_message(category_name: str) -> str:
    return f'Are you sure you want to delete "{category_name}"?'


# The tooltip of each counter, by the SDK count it shows.
COUNTER_TOOLTIPS = {
    "project_assistant_count": "Project assistants",
    "marketplace_assistant_count": "Marketplace assistants",
    "project_workflow_count": "Project workflows",
    "marketplace_workflow_count": "Marketplace workflows",
    "project_hosted_app_count": "Project hosted apps",
    "marketplace_hosted_app_count": "Marketplace hosted apps",
}

# Seeded usage of the category whose six counters are read: the cheap project kinds get more
# than one item, so a counter that shows the wrong field shows the wrong number.
SEEDED_USAGE = {
    "project_assistant_count": 2,
    "marketplace_assistant_count": 1,
    "project_workflow_count": 3,
    "marketplace_workflow_count": 1,
    "project_hosted_app_count": 2,
    "marketplace_hosted_app_count": 1,
}


@dataclass(frozen=True)
class Counter:
    """A usage counter as the page shows it: its tooltip and its number."""

    tooltip: str
    count: int


SEEDED_COUNTERS = {
    field: Counter(COUNTER_TOOLTIPS[field], count)
    for field, count in SEEDED_USAGE.items()
}

# Lists the counters open (recon walk; CategoriesManagementPage.tsx USAGE_DESTINATIONS).
ASSISTANTS_PROJECT_PATH = "/assistants/project"
ASSISTANTS_MARKETPLACE_PATH = "/assistants/marketplace"
ALL_WORKFLOWS_PATH = "/workflows/all"
MARKETPLACE_WORKFLOWS_PATH = "/workflows/marketplace"
HOSTED_PROJECT_PATH = "/apps/project"
HOSTED_MARKETPLACE_PATH = "/apps/marketplace"

# Count field the list response is rewritten without, for the "count missing" case.
MISSING_COUNT_KEY = "projectHostedAppCount"

# Saved list filters the page writes before opening a list (``<userId>_filters_<key>``).
ASSISTANTS_FILTER_KEY = "assistants.visible_to_user"
ALL_WORKFLOWS_FILTER_KEY = "workflows.all"
MARKETPLACE_WORKFLOWS_FILTER_KEY = "workflows.marketplace"

# Assistants search term no assistant name holds, and the list's text when nothing matches.
NO_MATCH_SEARCH_TERM = "zz-autotest-nomatch-7f3a"
NO_ASSISTANTS_FOUND_TEXT = "No assistants found."


@dataclass(frozen=True)
class SingleKindUsage:
    """A category only one kind of item uses: the item seeded and the counter that shows it."""

    id: str
    count_field: str
    tooltip: str


WORKFLOW_ONLY_USAGE = SingleKindUsage(
    "workflow_only", "project_workflow_count", "Project workflows"
)
HOSTED_APP_ONLY_USAGE = SingleKindUsage(
    "hosted_app_only", "project_hosted_app_count", "Project hosted apps"
)
