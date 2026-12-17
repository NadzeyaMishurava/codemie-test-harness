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

"""Test data for the Budget category filter of the Projects management list."""

from codemie_test_harness.tests.ui.test_data.project_budget_platform_test_data import (
    CLI_HARD,
    PLATFORM_HARD,
    PREMIUM_HARD,
)

PLATFORM_CATEGORY = "Platform"
CLI_CATEGORY = "CLI"
PREMIUM_CATEGORY = "Premium models"

TOTAL_ROW = "Total"

# Hard limit shown in the Budgets cell of the project from `project_with_distributed_budget`,
# per row label, in display order. The Total row is the sum of the category rows.
CATEGORY_HARD_LIMITS = {
    PLATFORM_CATEGORY: PLATFORM_HARD,
    CLI_CATEGORY: CLI_HARD,
    PREMIUM_CATEGORY: PREMIUM_HARD,
}
BUDGETS_CELL_HARD_LIMITS = {
    TOTAL_ROW: sum(CATEGORY_HARD_LIMITS.values()),
    **CATEGORY_HARD_LIMITS,
}
