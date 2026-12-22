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

"""Users and budgets of an Assign Budgets test: created through the API, read back through the
admin users list, and removed after the test."""

import secrets
from contextlib import ExitStack
from typing import NamedTuple

from codemie_test_harness.tests.utils.admin_budget_utils import AdminBudgetUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.user_lifecycle_utils import new_logged_in_user
from codemie_test_harness.tests.utils.logger_util import setup_logger
from codemie_test_harness.tests.utils.user_utils import UserUtils

logger = setup_logger(__name__)


class SaveScenario(NamedTuple):
    """Two users on Platform budget A and CLI budget A, with the unused Platform budget B."""

    search_token: str
    emails: list[str]
    platform_a: dict
    platform_b: dict
    cli_a: dict


CATEGORIES = ("platform", "cli", "premium_models")


class AssignBudgetsScene:
    """Disposable users and budgets for the Assign Budgets dialog.

    Budgets are created and deleted as the maintainer (only a maintainer manages budgets).
    `cleanup()` first clears every category of every user the scene touched, so no budget is
    still in use when it is deleted, then removes the users and the budgets. A LiteLLM leftover
    of a budget is removed best effort (a stand without LiteLLM only logs).
    """

    def __init__(
        self,
        keycloak_utils,
        user_utils: UserUtils,
        maintainer_client,
        lite_llm_budget_utils,
    ):
        self._keycloak_utils = keycloak_utils
        self._user_utils = user_utils
        self._budget_utils = AdminBudgetUtils(maintainer_client)
        self._lite_llm_budget_utils = lite_llm_budget_utils
        self._budget_ids: list[str] = []
        self._users = ExitStack()
        self._user_ids: list[str] = []
        self.token = secrets.token_hex(4)

    def create_budget(self, category: str, label: str = "a") -> dict:
        """One budget of the category; returns it (`budget_id`, `name`, ...)."""
        budget_id = get_random_name()
        budget = self._budget_utils.create_budget(budget_id, category)
        self._budget_ids.append(budget["budget_id"])
        return budget

    def create_user(self, label: str) -> tuple[str, str]:
        """A plain user whose e-mail carries the scene's token; returns (email, user_id)."""
        email = f"autotest_abl_{self.token}_{label}@email.com"
        user = self._users.enter_context(
            new_logged_in_user(
                self._keycloak_utils,
                email,
                admin=False,
                admin_users=self._user_utils,
                test_budgets=False,
            )
        )
        self._user_ids.append(user.user_id)
        return user.email, user.user_id

    def create_save_scenario(self) -> SaveScenario:
        """Two users, each on Platform budget A and CLI budget A, and the unused Platform B."""
        platform_a = self.create_budget("platform", "a")
        platform_b = self.create_budget("platform", "b")
        cli_a = self.create_budget("cli", "a")
        users = [self.create_user(label) for label in ("save1", "save2")]
        for _, user_id in users:
            self.assign(user_id, "platform", platform_a["budget_id"])
            self.assign(user_id, "cli", cli_a["budget_id"])
        return SaveScenario(
            self.token, [email for email, _ in users], platform_a, platform_b, cli_a
        )

    def assign(self, user_id: str, category: str, budget_id: str) -> None:
        """Set the user's budget in one category through the API."""
        self._budget_utils.assign_user_budget(user_id, category, budget_id)

    def stored_categories(self, budgets: list[dict]) -> dict[str, str]:
        """The category the admin budgets API stores per budget id, for the created budgets."""
        return {
            b["budget_id"]: self._budget_utils.get_budget(b["budget_id"])[
                "budget_category"
            ]
            for b in budgets
        }

    def budget_name(self, budget_id: str) -> str:
        """The name the admin budgets API stores for any budget (a created or a default one)."""
        return self._budget_utils.get_budget(budget_id)["name"]

    def stored_budget_ids(self, email: str) -> dict[str, str]:
        """The budget id the admin users list stores per category for the user."""
        for item in self._user_utils.list_admin_users(search=email).data:
            if item.email == email:
                return {a.category: a.budget_id for a in item.budget_assignments}
        raise AssertionError(f"User {email} is not in the admin users list")

    def stored_budget_name(self, email: str, category: str) -> str | None:
        """The name of the budget the admin users list stores for the user in the category
        (None when no budget is stored)."""
        budget_id = self.stored_budget_ids(email).get(category)
        return self.budget_name(budget_id) if budget_id else None

    def cleanup(self) -> None:
        """Clear every category of every user, remove the users, then delete the budgets."""
        for user_id in self._user_ids:
            for category in CATEGORIES:
                try:
                    self._budget_utils.unassign_user_budget(user_id, category)
                except Exception as e:  # noqa: BLE001 - cleanup goes on for the rest
                    logger.warning(f"Failed to clear {category} of {user_id}: {e}")
        self._users.close()
        for budget_id in reversed(self._budget_ids):
            try:
                self._budget_utils.delete_budget_quietly(budget_id)
            except Exception as e:  # noqa: BLE001 - delete the other budgets too
                logger.warning(f"Failed to delete budget {budget_id}: {e}")
            try:
                self._lite_llm_budget_utils.delete_budget(budget_id)
            except Exception as e:  # noqa: BLE001 - LiteLLM may not be configured
                logger.warning(f"LiteLLM budget {budget_id} not removed: {e}")
        self._budget_ids.clear()

    def adopt_budget(self, budget_id: str) -> None:
        """Remove a budget created outside the scene (through the UI) at cleanup."""
        self._budget_ids.append(budget_id)
