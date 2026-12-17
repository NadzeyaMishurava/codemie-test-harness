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

"""Create projects with budgets that are linked to a cost center, and tear them down."""

import logging
import secrets

import requests
from hamcrest import assert_that, greater_than, not_none

from codemie_test_harness.tests.test_data.budget_test_data import (
    BUDGET_CACHE_DELAY,
    PROJECT_BUDGET_TRACKING_DELAY,
    project_key_alias,
)
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.utils.budget_usage_utils import generate_visible_spend
from codemie_test_harness.tests.utils.project_budget_groups import (
    ProjectBudget,
    ProjectBudgetGroups,
)
from codemie_test_harness.tests.utils.project_utils import ProjectUtils

logger = logging.getLogger(__name__)

_BUDGET_CATEGORIES = ("platform", "cli", "premium_models")
_POLL_INTERVAL = 5.0
# Upper bounds only: the waits end as soon as the backend is ready.
_GROUP_ACCEPTED_TIMEOUT = 2 * PROJECT_BUDGET_TRACKING_DELAY
_BUDGETS_USABLE_TIMEOUT = 2 * BUDGET_CACHE_DELAY
_INACTIVE_SYNC_STATUSES = ("pending", "failed")

# Upper bound for the projects API to show spend the LiteLLM key already holds.
SPENDING_PROPAGATION_WAIT = 600

# How far apart the spend of two projects of one test must be: more than twice the tolerance
# of an amount (0.0051) and of one cent step on a page, so a figure swapped between the two
# projects fails every check that compares a figure with its own project's spend.
MIN_PROJECT_SPEND_GAP = 0.03
# Extra the second project aims at, so the gap still holds when the projects API reads a
# hair below the key spend.
_SPEND_GAP_HEADROOM = 0.001


def spend_target_clearly_above(first_spend: float) -> float:
    """The key spend the second project must reach so that it is ``MIN_PROJECT_SPEND_GAP``
    above ``first_spend``, the settled spend of the first project.

    The spend per message varies (0.04 to 0.07 observed on preview), so the second project
    may need up to five messages, the most the helper sends; when the target is not reached
    the helper fails with its diagnostic.
    """
    return first_spend + MIN_PROJECT_SPEND_GAP + _SPEND_GAP_HEADROOM


class CostCenterBudgetProjects:
    """Creates projects with a budget group, linked to a cost center.

    A project is created by ``creator_utils`` (the admin by default) and linked to the cost
    center by the admin. Pass a user's ``ProjectUtils`` to make that user the project's only
    member, which a test needs when the user spends through the project.
    Teardown deletes the LiteLLM keys and cascades the project away, which also removes its
    budget groups; the ``project_budget_groups`` fixture then removes what is left.
    """

    def __init__(
        self,
        admin_project_utils: ProjectUtils,
        project_budget_groups: ProjectBudgetGroups,
        lite_llm_budget_utils,
    ):
        self._admin = admin_project_utils
        self._groups = project_budget_groups
        self._lite_llm = lite_llm_budget_utils
        self._project_names: list[str] = []

    def create(
        self,
        cost_center_id,
        categories: dict,
        budget_duration: str = "30d",
        creator_utils: ProjectUtils | None = None,
        track_members: bool = False,
    ) -> ProjectBudget:
        """Create a project linked to the cost center and give it a budget group.

        Args:
            cost_center_id: Cost center the project is linked to.
            categories: Category name to ``{"max_budget", "soft_budget"}``.
            budget_duration: Reset window of the budget group, e.g. ``"30d"``.
            creator_utils: ``ProjectUtils`` of the user that creates the project; the admin
                when omitted.
            track_members: Enable per-member budget tracking before the group is created, so
                members spend against the project budget.
        """
        project_name = self._create_linked_project(cost_center_id, creator_utils)
        if track_members:
            self._admin.enable_member_budget_tracking(project_name)
            return self._create_group_when_accepted(
                project_name, categories, budget_duration
            )
        return self._create_group(project_name, categories, budget_duration)

    def create_without_budget(self, cost_center_id) -> str:
        """Create a project linked to the cost center that has no budget group.

        Returns:
            The project name.
        """
        return self._create_linked_project(cost_center_id)

    def _create_linked_project(
        self, cost_center_id, creator_utils: ProjectUtils | None = None
    ) -> str:
        """Create a project, track it for teardown and link it to the cost center."""
        project_name = f"autotest-project-{secrets.token_hex(4)}"
        (creator_utils or self._admin).create_project(
            name=project_name, description="Autotest cost center rollup project"
        )
        self._project_names.append(project_name)
        self._admin.update_project(project_name, cost_center_id=cost_center_id)
        return project_name

    def _create_group(
        self, project_name: str, categories: dict, budget_duration: str
    ) -> ProjectBudget:
        return self._groups.create(
            project_name,
            categories,
            name_prefix="autotest-ccroll",
            budget_duration=budget_duration,
        )

    def _create_group_when_accepted(
        self, project_name: str, categories: dict, budget_duration: str
    ) -> ProjectBudget:
        """Create the group, retrying while the budget group API refuses it.

        Member budget tracking takes a moment to settle after it is enabled, and a group
        created before that is refused. Only a refusal from the budget group API is retried;
        any other failure surfaces at once.
        """

        def attempt():
            try:
                return self._create_group(
                    project_name, categories, budget_duration
                ), None
            except requests.HTTPError as error:
                url = getattr(error.request, "url", "") or ""
                if "/project-budget-groups" not in url:
                    raise
                return None, error

        budget, error = poll_until(
            attempt,
            lambda result: result[0] is not None,
            timeout=_GROUP_ACCEPTED_TIMEOUT,
            interval=_POLL_INTERVAL,
        )
        if budget is None:
            raise TimeoutError(
                f"Budget group for project {project_name} was still refused after "
                f"{_GROUP_ACCEPTED_TIMEOUT:.0f}s of member budget tracking: {error}"
            ) from error
        return budget

    def wait_until_budgets_usable(self, *budgets: ProjectBudget) -> None:
        """Wait until every project's budget is readable through the projects API with its
        members allocated and its provider sync done, so members can spend against it."""

        def usable() -> dict[str, bool]:
            return {b.project_name: self._platform_budget_usable(b) for b in budgets}

        state = poll_until(
            usable,
            lambda by_project: all(by_project.values()),
            timeout=_BUDGETS_USABLE_TIMEOUT,
            interval=_POLL_INTERVAL,
        )
        not_ready = [name for name, ready in state.items() if not ready]
        if not_ready:
            raise TimeoutError(
                f"Budgets of projects {not_ready} were not usable after "
                f"{_BUDGETS_USABLE_TIMEOUT:.0f}s: no platform budget with allocated "
                f"members and finished provider sync in the projects API."
            )

    def _platform_budget_usable(self, budget: ProjectBudget) -> bool:
        projects = self._admin.list_projects(
            include_budgets=True, search=budget.project_name, per_page=10
        )
        item = next(
            (
                b
                for p in projects.data
                if p.name == budget.project_name
                for b in (p.budgets or [])
                if b.budget_category == "platform"
            ),
            None,
        )
        return (
            item is not None
            and item.member_count >= 1
            and (item.provider_sync_status or "").lower() not in _INACTIVE_SYNC_STATUSES
        )

    def cleanup(self) -> None:
        for project_name in reversed(self._project_names):
            for category in _BUDGET_CATEGORIES:
                try:
                    self._lite_llm.delete_key_by_alias(
                        project_key_alias(project_name, category)
                    )
                except Exception as e:
                    logger.warning(
                        f"Failed to delete LiteLLM key for project {project_name} "
                        f"category {category}: {e}"
                    )
            try:
                self._admin.delete_project_cascade(project_name)
            except Exception as e:
                logger.warning(f"Failed to delete project {project_name}: {e}")


def collect_platform_budget_items(admin_project_utils, lite_llm_budget_utils, *budgets):
    """Wait for each project's platform key spend, collect it, and return the projects' own
    platform budget items (in the order of ``budgets``) as the projects API reports them."""
    key_spends = []
    for budget in budgets:
        logger.info(
            "Waiting for platform key spend (alias=%s)", budget.alias("platform")
        )
        key_info = lite_llm_budget_utils.wait_for_key_alias_spending(
            budget.alias("platform")
        )
        assert_that(
            key_info,
            not_none(),
            f"LiteLLM platform key spend not recorded for {budget.project_name}.",
        )
        assert_that(float(key_info["spend"]), greater_than(0))
        key_spends.append(float(key_info["spend"]))

    items = []
    for budget, key_spend in zip(budgets, key_spends):
        item = admin_project_utils.wait_for_project_budget_spending_above(
            budget.project_name,
            "platform",
            key_spend - 0.0001,
            timeout=SPENDING_PROPAGATION_WAIT,
        )
        assert_that(
            item,
            not_none(),
            f"Platform spend of {budget.project_name} did not reach the projects API.",
        )
        assert_that(float(item.current_spending), greater_than(0))
        items.append(item)
    return items


def generate_platform_spend(
    ask, lite_llm_budget_utils, budget, minimum: float | None = None
) -> float:
    """Chat until the project's platform key holds spend big enough to show in dollars and
    cents, and return the settled key spend.

    ``ask`` sends one message to an assistant of the project and returns its reply (see
    ``generate_visible_spend``: it sends more only while the settled spend is below
    ``minimum``, at most five). ``minimum`` is the visible minimum of
    ``generate_visible_spend`` when omitted; pass ``spend_target_clearly_above(...)`` to make
    the spend of this project clearly higher than another's. The spend is read from the project's LiteLLM platform
    key, which does not lag. The key must exist before the first message, and a failure
    says what the key holds and what the assistant answered last.
    """
    alias = budget.alias("platform")
    key = lite_llm_budget_utils.wait_for_key_alias(alias)
    assert_that(
        key,
        not_none(),
        f"LiteLLM platform key {alias} of project {budget.project_name} does not exist, "
        "so a chat in the project cannot be charged to it.",
    )
    last_reply = {"messages": 0, "text": None}

    def send():
        reply = ask()
        last_reply["messages"] += 1
        last_reply["text"] = reply
        logger.info(
            "Reply %s in project %s: %s",
            last_reply["messages"],
            budget.project_name,
            _reply_excerpt(reply),
        )
        return reply

    def diagnostics() -> str:
        info = lite_llm_budget_utils.get_key_info_by_alias(alias)
        if info is None:
            key_line = f"LiteLLM key {alias}: does not exist"
        else:
            key_line = (
                f"LiteLLM key {alias}: exists, spend={info.get('spend')}, "
                f"max_budget={info.get('max_budget')}, "
                f"model_max_budget={info.get('model_max_budget')}"
            )
        return "\n".join(
            [
                f"project {budget.project_name}",
                key_line,
                f"messages sent: {last_reply['messages']}",
                f"last assistant reply: {_reply_excerpt(last_reply['text'])}",
            ]
        )

    options = {} if minimum is None else {"minimum": minimum}
    ledger, sent = generate_visible_spend(
        send,
        lambda: lite_llm_budget_utils.get_key_spend_by_alias(alias),
        f"Chat in project {budget.project_name}",
        diagnostics=diagnostics,
        **options,
    )
    logger.info(
        "Platform spend of project %s settled at %s after %s messages",
        budget.project_name,
        ledger,
        sent,
    )
    return ledger


def _reply_excerpt(reply, limit: int = 300) -> str:
    """What an assistant reply says, cut to ``limit`` characters; says so when it is empty
    or reads like an error (a reply that is not a model answer is charged to no key)."""
    text = "" if reply is None else str(reply).strip()
    if not text:
        return "EMPTY (no text came back, so no model call was made or it failed)"
    excerpt = text[:limit] + ("..." if len(text) > limit else "")
    if any(word in text[:100].lower() for word in ("error", "exceeded", "failed")):
        return f"OPENS LIKE AN ERROR: {excerpt}"
    return excerpt
