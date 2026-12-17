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

"""Test data for the category usage counts: assistants, workflows and hosted apps, each split
into project and marketplace, plus their total."""

from dataclasses import dataclass

# The six per-kind counts of a category, as the SDK names them. Marketplace means the item
# is published (``is_global`` true); project is every other item.
USAGE_COUNT_FIELDS = (
    "project_assistant_count",
    "marketplace_assistant_count",
    "project_workflow_count",
    "marketplace_workflow_count",
    "project_hosted_app_count",
    "marketplace_hosted_app_count",
)
TOTAL_FIELD = "total_usage_count"

CONFLICT_STATUS = 409
# Message and details of the refused delete (category_service.py, delete_category).
CATEGORY_IN_USE_MESSAGE = "Cannot delete category"
HOSTED_APPLICATIONS_IN_USE_TEXT = "1 assigned hosted applications"


def usage_counts(**counts: int) -> dict[str, int]:
    """The six counts (unnamed ones 0) and their sum as the total."""
    unknown = set(counts) - set(USAGE_COUNT_FIELDS)
    assert not unknown, f"not a usage count: {sorted(unknown)}"
    expected = {field: counts.get(field, 0) for field in USAGE_COUNT_FIELDS}
    expected[TOTAL_FIELD] = sum(expected.values())
    return expected


NO_USAGE = usage_counts()
# One project and one marketplace item of each kind.
EVERY_KIND_ONCE = usage_counts(**{field: 1 for field in USAGE_COUNT_FIELDS})


def workflows_in_use_details(names: list[str]) -> str:
    """Details of the delete refused for a category only workflows use; names in name order."""
    return (
        f"Cannot delete category with {len(names)} assigned workflows "
        f"({', '.join(sorted(names))})"
    )


@dataclass(frozen=True)
class DuplicateCategoryCase:
    """A project item created with the same category id twice, and the count it adds to."""

    id: str
    seed: str
    field: str


# Assistants only: a workflow saved with the same category id twice stores it once.
DUPLICATE_CATEGORY_CASES = [
    DuplicateCategoryCase(
        "project_assistant", "project_assistant", "project_assistant_count"
    ),
]
