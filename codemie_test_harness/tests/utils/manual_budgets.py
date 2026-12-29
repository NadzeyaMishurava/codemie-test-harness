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

"""Manual platform budgets a test creates, and their cleanup in CodeMie and LiteLLM."""

import contextlib

from requests import HTTPError

from codemie_test_harness.tests.utils.admin_budget_utils import AdminBudgetUtils
from codemie_test_harness.tests.utils.lite_llm_budget_utils import LiteLLMBudgetUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name

CATEGORY = "platform"


class ManualBudgets:
    """Creates manual platform budgets as the maintainer and assigns users to them, keeping
    track of both so `cleanup()` can undo everything.

    The `manual_budget`, `assign_budget_user` and `manual_budget_factory` fixtures share one
    instance per test, so their create and cleanup logic lives here only.
    """

    def __init__(
        self, budget_utils: AdminBudgetUtils, lite_llm_budget_utils: LiteLLMBudgetUtils
    ):
        self._budget_utils = budget_utils
        self._lite_llm_budget_utils = lite_llm_budget_utils
        self._budget_ids: list[str] = []
        self._assigned_user_ids: list[str] = []

    def create(self, *user_ids: str) -> dict:
        """Create one manual platform budget and assign the given users to it as their
        platform budget. Returns the created budget (`budget_id`, `name`, ...)."""
        budget = self._budget_utils.create_budget(get_random_name(), CATEGORY)
        self._budget_ids.append(budget["budget_id"])
        for user_id in user_ids:
            self.assign(budget["budget_id"], user_id)
        return budget

    def track(self, budget_id: str) -> str:
        """Register a budget created outside `create()` (its creator matters to the test) so
        `cleanup()` deletes it too. Returns the id."""
        self._budget_ids.append(budget_id)
        return budget_id

    def assign(self, budget_id: str, user_id: str) -> None:
        """Assign the user to the budget as their platform budget."""
        self._budget_utils.assign_user_budget(user_id, CATEGORY, budget_id)
        self._assigned_user_ids.append(user_id)

    def cleanup(self) -> None:
        """Unassign every assigned user, then delete every budget in CodeMie and remove any
        LiteLLM leftover.

        Each step runs even when an earlier one fails, so one failure does not leave the
        remaining budgets on the stand. A 404 or 409 from CodeMie is ignored: it is expected
        when the test has deleted the budget or the user itself. Any other failure (a 403 or
        5xx on delete, a LiteLLM error, a connection error) is raised once every step has run.
        """
        errors: list[Exception] = []
        steps = [
            lambda uid=user_id: self._unassign_in_codemie(uid)
            for user_id in dict.fromkeys(self._assigned_user_ids)
        ]
        for budget_id in reversed(self._budget_ids):
            steps.append(lambda bid=budget_id: self._delete_in_codemie(bid))
            steps.append(
                lambda bid=budget_id: self._lite_llm_budget_utils.delete_budget(bid)
            )
        for run_step in steps:
            try:
                run_step()
            except Exception as error:  # noqa: BLE001 - every step must still run
                errors.append(error)
        self._budget_ids.clear()
        self._assigned_user_ids.clear()
        if errors:
            raise RuntimeError(
                f"manual budget cleanup failed in {len(errors)} step(s): "
                + "; ".join(repr(error) for error in errors)
            ) from errors[0]

    def _unassign_in_codemie(self, user_id: str) -> None:
        with contextlib.suppress(HTTPError):
            self._budget_utils.unassign_user_budget(user_id, CATEGORY)

    def _delete_in_codemie(self, budget_id: str) -> None:
        self._budget_utils.delete_budget_quietly(budget_id)
