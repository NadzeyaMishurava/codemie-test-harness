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

"""Create budgeted projects and read the project list with a budget category filter.

The list is read through the SDK (``ProjectUtils.list_projects``), which sends the
``budget_category`` parameter.
"""

import logging

from codemie_sdk.models.project import PaginatedProjectListResponse, ProjectListItem

from codemie_test_harness.tests.test_data.budget_test_data import project_key_alias
from codemie_test_harness.tests.utils.base_utils import BaseUtils, get_random_name
from codemie_test_harness.tests.utils.project_budget_groups import ProjectBudgetGroups
from codemie_test_harness.tests.utils.project_utils import ProjectUtils

logger = logging.getLogger(__name__)

_CATEGORIES = ("platform", "cli", "premium_models")
_PAGE_SIZE = 100  # one page holds every project of the test
_AMOUNT_PLACES = 6


class ProjectBudgetCategoryFilterUtils(BaseUtils):
    """Creates projects with chosen budget categories and lists them with a category filter.

    All projects get one run-unique name prefix, so a listing narrowed with it holds only the
    projects of this test even on a stand that has many projects. The prefix carries the session
    prefix, so the session cleanup finds a project or budget that the fixture could not delete.
    """

    def __init__(
        self,
        client,
        project_utils: ProjectUtils,
        project_budget_groups: ProjectBudgetGroups,
        lite_llm_budget_utils,
    ):
        super().__init__(client)
        self._projects = project_utils
        self._groups = project_budget_groups
        self._lite_llm = lite_llm_budget_utils
        self.prefix = get_random_name()
        self._created: list[str] = []

    def create_project(self, label: str, categories: dict | None = None) -> str:
        """Create a project named after ``label``; give it a budget group when ``categories`` is set."""
        name = f"{self.prefix}-{label.replace('_', '-')}"
        self._projects.create_project(
            name=name, description="Autotest budget category filter project"
        )
        self._created.append(name)
        if categories:
            self._groups.create(name, categories, name_prefix=self.prefix)
        return name

    def list_projects(
        self, budget_category: str | None = None
    ) -> PaginatedProjectListResponse:
        """The test's projects as listed with budgets, on one page."""
        return self._projects.list_projects(
            search=self.prefix,
            per_page=_PAGE_SIZE,
            include_budgets=True,
            budget_category=budget_category,
        )

    def listed_budget_rows(
        self, name: str, budget_category: str | None = None
    ) -> list[tuple[str, float, float | None]]:
        """The budget rows of project ``name`` in the list; fails unless it is listed once."""
        listed = [p for p in self.list_projects(budget_category).data if p.name == name]
        assert len(listed) == 1, (
            f"{name} is listed {len(listed)} times under budget_category={budget_category}"
        )
        return self.budget_rows(listed[0])

    @staticmethod
    def budget_rows(
        project: ProjectListItem,
    ) -> list[tuple[str, float, float | None]]:
        """Every budget row of a listed project as ``(category, hard limit, spend)``, sorted.

        Rows are kept as a list, so a category returned twice shows up twice. Amounts are rounded
        to 6 places because the stand stores limits with float noise (19.999999999999996 for 20).
        A spend the backend left out stays ``None``: it does not mean that nothing was spent.
        """
        rows = [
            (
                b.budget_category,
                round(b.max_budget, _AMOUNT_PLACES),
                None
                if b.current_spending is None
                else round(b.current_spending, _AMOUNT_PLACES),
            )
            for b in project.budgets or []
        ]
        return sorted(rows, key=lambda row: row[:2])

    def cleanup(self) -> None:
        for name in reversed(self._created):
            for category in _CATEGORIES:
                try:
                    self._lite_llm.delete_key_by_alias(
                        project_key_alias(name, category)
                    )
                except Exception as e:
                    logger.warning(
                        f"Failed to delete LiteLLM key for {name}/{category}: {e}"
                    )
            try:
                self._projects.delete_project_cascade(name)
            except Exception as e:
                logger.warning(f"Failed to delete project {name}: {e}")
        self._created.clear()
