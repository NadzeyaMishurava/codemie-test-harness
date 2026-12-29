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

"""Read the personal spending page and the admin per-project spending table through the SDK."""

import logging
import time
from dataclasses import dataclass, field
from typing import Callable

from codemie_sdk.models.assistant import AssistantChatRequest

from hamcrest import assert_that, greater_than_or_equal_to

from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    cli_request_headers,
    INSIGHTS_LEDGER_TIMEOUT,
    INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES,
    INSIGHTS_MIN_VISIBLE_SPEND,
)
from codemie_test_harness.tests.test_data.budget_test_data import (
    BUDGET_WORKFLOW_STATE,
    CLI_CLIENT_HEADER,
    CLI_PROJECT_HEADER,
    MEMBER_OVERRIDE_CUSTOMER_ID_TEMPLATE,
    budget_chat_prompt_bigger,
)
from codemie_test_harness.tests.test_data.budget_usage_project_rows_test_data import (
    KEY_SPEND_SETTLE_TIMEOUT,
    MIN_VISIBLE_SPEND,
    MONEY_TOLERANCE,
    PERCENT_TOLERANCE,
    ROW_WAIT_INTERVAL,
    ROW_WAIT_TIMEOUT,
    SPEND_MAX_BATCHES,
    SPEND_PARITY_TOLERANCE,
    SPEND_POLL_INTERVAL,
    SPEND_POLL_TIMEOUT,
    SPEND_REQUEST_MAX_TOKENS,
    SPEND_REQUEST_TIMEOUT,
    SPEND_REQUESTS_PER_BATCH,
    SPEND_SETTLE_CHECKS,
    SPEND_STABLE_READS,
    STORED_ROW_POLL_INTERVAL,
    STORED_ROW_WAIT_TIMEOUT,
    USAGE_WAIT_TIMEOUT,
    VISIBLE_AT_TWO_DECIMALS,
)
from codemie_test_harness.tests.utils.analytics_utils import with_diagnostics
from codemie_test_harness.tests.utils.base_utils import BaseUtils, poll_until
from codemie_test_harness.tests.utils.project_budget_groups import ProjectBudget

logger = logging.getLogger(__name__)


@dataclass
class MemberProject:
    """A project owned by one user with one assigned member and, optionally, more members.

    ``budget`` is None for a project created without a budget group.
    """

    name: str
    member_id: str
    member_email: str
    budget: ProjectBudget | None = None
    owner_id: str | None = None
    extra_member_ids: list[str] = field(default_factory=list)

    @property
    def platform_budget_id(self) -> str:
        return self.budget.budget_ids["platform"]

    @property
    def user_ids(self) -> list[str]:
        """Owner, member and extra members: everybody who can hold an allocation."""
        owner = [self.owner_id] if self.owner_id else []
        return [*owner, self.member_id, *self.extra_member_ids]


def row_names(rows: list[dict]) -> list[str]:
    return [row["project_name"] for row in rows]


class BudgetUsageUtils(BaseUtils):
    """Reads of the calling client's budget usage and of the admin user-project-spending table."""

    def get_rows(self) -> list[dict]:
        return self.client.analytics.get_budget_usage().data.rows

    def get_column_ids(self) -> list[str]:
        return [
            column.id
            for column in self.client.analytics.get_budget_usage().data.columns
        ]

    def get_column_labels(self) -> dict[str, str]:
        """Label of each response column, by column id."""
        return {
            column.id: column.label
            for column in self.client.analytics.get_budget_usage().data.columns
        }

    def get_row_names(self) -> list[str]:
        return row_names(self.get_rows())

    def get_row_names_among(self, labels: list[str]) -> list[str]:
        """Names of the rows whose name is one of ``labels``, in response order."""
        return [name for name in self.get_row_names() if name in labels]

    def get_row_names_with_prefix(self, prefix: str) -> list[str]:
        """Names of the rows starting with ``prefix``, in response order."""
        return [name for name in self.get_row_names() if name.startswith(prefix)]

    def get_row_names_outside(self, labels: list[str]) -> list[str]:
        """Names of the rows whose name is none of ``labels``, in response order."""
        return [name for name in self.get_row_names() if name not in labels]

    def wait_for_row_names_among(
        self, labels: list[str], count: int, timeout: float = ROW_WAIT_TIMEOUT
    ) -> list[str]:
        """Poll until ``count`` rows named in ``labels`` exist; returns the last read."""
        return poll_until(
            lambda: self.get_row_names_among(labels),
            lambda names: len(names) >= count,
            timeout=timeout,
            interval=ROW_WAIT_INTERVAL,
        )

    def get_row(self, row_name: str) -> dict | None:
        return next(
            (row for row in self.get_rows() if row["project_name"] == row_name), None
        )

    def wait_for_row(self, row_name: str, timeout: float = ROW_WAIT_TIMEOUT):
        """Poll until the row exists; returns the last read, which is None if it never appeared."""
        return poll_until(
            lambda: self.get_row(row_name),
            lambda row: row is not None,
            timeout=timeout,
            interval=ROW_WAIT_INTERVAL,
        )

    def wait_for_row_where(
        self, row_name: str, predicate, timeout: float = USAGE_WAIT_TIMEOUT
    ):
        """Poll until ``predicate(row)`` holds for the row; returns the last read (None if absent)."""
        return poll_until(
            lambda: self.get_row(row_name),
            lambda row: row is not None and predicate(row),
            timeout=timeout,
            interval=ROW_WAIT_INTERVAL,
        )

    def wait_for_rows_where(self, predicate, timeout: float = ROW_WAIT_TIMEOUT):
        """Poll until ``predicate(rows)`` holds for the whole response; returns the last read."""
        return poll_until(
            self.get_rows,
            predicate,
            timeout=timeout,
            interval=ROW_WAIT_INTERVAL,
        )

    def wait_for_budget_limit(
        self,
        row_name: str,
        budget_limit: float,
        timeout: float = ROW_WAIT_TIMEOUT,
    ):
        """Poll until the row shows ``budget_limit`` within the money tolerance; returns the last read row."""
        return poll_until(
            lambda: self.get_row(row_name),
            lambda row: row is not None
            and row["budget_limit"] is not None
            and abs(row["budget_limit"] - budget_limit) <= MONEY_TOLERANCE,
            timeout=timeout,
            interval=ROW_WAIT_INTERVAL,
        )

    def wait_for_current_spending(
        self, row_name: str, timeout: float = ROW_WAIT_TIMEOUT
    ):
        """Poll until the row shows a non-zero current_spending; returns the last read row."""
        return poll_until(
            lambda: self.get_row(row_name),
            lambda row: row is not None and row["current_spending"] > 0,
            timeout=timeout,
            interval=ROW_WAIT_INTERVAL,
        )

    def wait_for_user_project_limit(
        self, email: str, project_name: str, timeout: float = ROW_WAIT_TIMEOUT
    ):
        """Poll until the admin row shows a platform limit; returns the last read row."""
        return poll_until(
            lambda: self.get_user_project_spending_row(email, project_name),
            lambda row: row is not None and row["platform_limit"] is not None,
            timeout=timeout,
            interval=ROW_WAIT_INTERVAL,
        )

    def wait_for_user_project_spend(
        self, email: str, project_name: str, timeout: float = ROW_WAIT_TIMEOUT * 2
    ):
        """Poll until the admin row shows platform spend that survives 2-decimal rounding."""
        return poll_until(
            lambda: self.get_user_project_spending_row(email, project_name),
            lambda row: row is not None and row["platform"] >= VISIBLE_AT_TWO_DECIMALS,
            timeout=timeout,
            interval=ROW_WAIT_INTERVAL,
        )

    def wait_for_user_project_spend_equal_to(
        self,
        email: str,
        project_name: str,
        spend: float,
        timeout: float = ROW_WAIT_TIMEOUT,
    ):
        """Poll until the admin row's platform spend equals ``spend`` at 2 decimals; returns the last read row."""
        return poll_until(
            lambda: self.get_user_project_spending_row(email, project_name),
            lambda row: row is not None
            and row["platform"] is not None
            and abs(round(row["platform"], 2) - spend) <= SPEND_PARITY_TOLERANCE,
            timeout=timeout,
            interval=ROW_WAIT_INTERVAL,
        )

    def get_user_project_spending_rows(self, email: str) -> list[dict]:
        return self.client.analytics.get_user_project_spending(email).data.rows

    def get_user_project_spending_row(self, email: str, project_name: str):
        return next(
            (
                row
                for row in self.get_user_project_spending_rows(email)
                if row["project_name"] == project_name
            ),
            None,
        )


def member_customer_spend(
    lite_llm_budget_utils, project_name: str, user_id: str, category: str = "platform"
) -> float:
    """Spend of the member's customer on the project category at the provider, read now."""
    return lite_llm_budget_utils.get_customer_spend(
        MEMBER_OVERRIDE_CUSTOMER_ID_TEMPLATE.format(
            project_name=project_name, category=category, user_id=user_id
        )
    )


def generate_member_spend(
    proxy_utils,
    lite_llm_budget_utils,
    model: str,
    project_name: str,
    user_id: str,
    category: str = "platform",
    target_spend: float = MIN_VISIBLE_SPEND,
) -> float:
    """Spend on a project budget category as one of its members, in bounded batches of long requests.

    The requests carry the CLI client and project headers. The backend routes them to the
    project's cli key when the project has a cli budget and to its platform key otherwise, so
    ``category`` must name the key that receives them.

    Returns the member's LiteLLM customer spend once it stopped changing; it is below
    ``target_spend`` when the stand did not record that much within the bounded batches.
    """
    customer_id = MEMBER_OVERRIDE_CUSTOMER_ID_TEMPLATE.format(
        project_name=project_name, category=category, user_id=user_id
    )
    headers = {**CLI_CLIENT_HEADER, CLI_PROJECT_HEADER: project_name}
    spend = _spend_until_customer_reaches(
        _proxy_request(proxy_utils, model, headers),
        lite_llm_budget_utils,
        customer_id,
        target_spend,
    )
    return _settle_customer_spend(lite_llm_budget_utils, customer_id, spend)


def generate_personal_spend(
    proxy_utils,
    lite_llm_budget_utils,
    model: str,
    customer_id: str,
    client_header: dict,
    target_spend: float = MIN_VISIBLE_SPEND,
) -> float:
    """Spend on one of the user's personal default budgets, in bounded batches of long requests.

    The requests go to /v1/messages with ``client_header`` and no project header, so the backend
    charges them to the user's own LiteLLM customer ``customer_id``: the e-mail with the cli or
    premium budget id appended.

    Returns the customer spend read after the last batch, not settled: generate every category
    first, then settle each with ``settle_customer_spend``. It is below ``target_spend`` when the
    stand did not record that much within the bounded batches.
    """
    return _spend_until_customer_reaches(
        _proxy_request(proxy_utils, model, dict(client_header)),
        lite_llm_budget_utils,
        customer_id,
        target_spend,
    )


def generate_personal_assistant_spend(
    assistant_utils,
    assistant,
    lite_llm_budget_utils,
    customer_id: str,
    target_spend: float = MIN_VISIBLE_SPEND,
    max_batches: int = SPEND_MAX_BATCHES,
) -> float:
    """Spend on the user's personal platform budget by chatting with its own assistant.

    ``assistant`` belongs to the user's personal project (the e-mail), so the chat is charged to
    the customer ``customer_id``, the e-mail. Asks in bounded batches of long prompts; returns
    the customer spend read after the last batch, not settled (see ``generate_personal_spend``).
    """
    return _spend_until_customer_reaches(
        _assistant_chat(assistant_utils, assistant),
        lite_llm_budget_utils,
        customer_id,
        target_spend,
        max_batches,
    )


def settle_customer_spend(lite_llm_budget_utils, customer_id: str) -> float:
    """The customer spend once it stopped changing; see ``generate_personal_spend``."""
    return _settle_customer_spend(
        lite_llm_budget_utils,
        customer_id,
        lite_llm_budget_utils.get_customer_spend(customer_id),
    )


def _assistant_chat(assistant_utils, assistant):
    """One long chat with ``assistant``, as a callable for the spend loop.

    Fails on the first chat the backend reports as unsuccessful, so a misconfigured model or an
    exhausted budget stops the loop with its own error rather than a spend precondition later.
    """

    def send():
        prompt = budget_chat_prompt_bigger()
        response = assistant_utils.send_chat_request(
            assistant,
            AssistantChatRequest(
                text=prompt, content_raw=f"<p>{prompt}</p>", stream=False
            ),
        )
        assert response.success, (
            f"Chat with assistant {assistant.id} failed while generating platform spend: "
            f"{response.agent_error or response.generated}"
        )

    return send


def _proxy_request(proxy_utils, model: str, headers: dict):
    """One long /v1/messages request with these headers, as a callable for the spend loop."""

    def send():
        proxy_utils.send_messages_request(
            model=model,
            messages=[{"role": "user", "content": budget_chat_prompt_bigger()}],
            max_tokens=SPEND_REQUEST_MAX_TOKENS,
            timeout=SPEND_REQUEST_TIMEOUT,
            extra_headers=headers,
        ).raise_for_status()

    return send


def _spend_until_customer_reaches(
    send_request,
    lite_llm_budget_utils,
    customer_id: str,
    target_spend: float,
    max_batches: int = SPEND_MAX_BATCHES,
) -> float:
    """Call ``send_request()`` in batches until the customer spend reaches ``target_spend``.

    At most ``max_batches`` batches of SPEND_REQUESTS_PER_BATCH calls; returns the last read
    customer spend.
    """
    spend = 0.0
    for batch in range(1, max_batches + 1):
        for _ in range(SPEND_REQUESTS_PER_BATCH):
            send_request()
        spend = poll_until(
            lambda: lite_llm_budget_utils.get_customer_spend(customer_id),
            lambda value: value >= target_spend,
            timeout=SPEND_POLL_TIMEOUT,
            interval=SPEND_POLL_INTERVAL,
        )
        calls = batch * SPEND_REQUESTS_PER_BATCH
        logger.info(
            f"Spend of {customer_id} after {calls} calls: {spend} "
            f"({spend / calls:.6f} per call, target {target_spend})"
        )
        if spend >= target_spend:
            break
    return spend


def _settle_customer_spend(
    lite_llm_budget_utils, customer_id: str, spend: float
) -> float:
    """Re-read the customer spend until it is unchanged over SPEND_STABLE_READS reads."""
    unchanged_reads = 0
    for _ in range(SPEND_SETTLE_CHECKS):
        time.sleep(SPEND_POLL_INTERVAL)
        current = lite_llm_budget_utils.get_customer_spend(customer_id)
        unchanged_reads = unchanged_reads + 1 if current == spend else 0
        spend = current
        if unchanged_reads >= SPEND_STABLE_READS - 1:
            break
    return spend


def generate_member_platform_spend(
    proxy_utils,
    lite_llm_budget_utils,
    model: str,
    project: MemberProject,
    target_spend: float = MIN_VISIBLE_SPEND,
) -> float:
    """Spend on the project's platform budget as its member; see ``generate_member_spend``."""
    return generate_member_spend(
        proxy_utils,
        lite_llm_budget_utils,
        model,
        project.name,
        project.member_id,
        target_spend=target_spend,
    )


def wait_for_settled_key_spend(
    lite_llm_budget_utils,
    alias: str,
    timeout: float = KEY_SPEND_SETTLE_TIMEOUT,
) -> float:
    """Spend of the project key once it is above zero and unchanged over several reads.

    This is the project total the personal page measures against the hard limit. Returns the
    last read when ``timeout`` elapses first, so a caller asserting on it fails with the value.
    """
    return wait_for_settled_spend(
        lambda: lite_llm_budget_utils.get_key_spend_by_alias(alias), timeout
    )


def wait_for_visible_spend(
    read_ledger: Callable[[], float],
    request: str,
    minimum: float = INSIGHTS_MIN_VISIBLE_SPEND,
    timeout: float = INSIGHTS_LEDGER_TIMEOUT,
) -> float:
    """The ledger figure of the one request just sent, once it is above zero and unchanged over
    several reads, asserted to be at least ``minimum``.

    One request is sent per step, and nothing more is sent when the figure is short: more
    requests would land after the settled read and make the expected figure disagree with the
    analytics. ``request`` says which request was sent, so a failure shows what to enlarge.
    For a request whose cost varies a lot, use ``generate_visible_spend``.
    """
    ledger = wait_for_settled_spend(read_ledger, timeout)
    assert_that(
        ledger,
        greater_than_or_equal_to(minimum),
        f"{request}: the settled ledger must reach {minimum} after the one request, "
        f"it reached {ledger}; a bigger prompt is needed",
    )
    return ledger


def generate_visible_spend(
    send: Callable[[], object],
    read_ledger: Callable[[], float],
    request: str,
    minimum: float = INSIGHTS_MIN_VISIBLE_SPEND,
    max_messages: int = INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES,
    timeout: float = INSIGHTS_LEDGER_TIMEOUT,
    diagnostics: Callable[[], str] | None = None,
) -> tuple[float, int]:
    """Send a message and, while the settled ledger is below ``minimum``, one more, at most
    ``max_messages`` in all. Returns the final settled ledger and how many messages were sent.

    For a request whose cost varies a lot with the same prompt (the complexity router sends
    some requests to cheaper models). The ledger is read only after it has settled. After a
    message after the first it is waited for until it is above the figure before that message,
    so the final figure includes every message sent: a settled read taken before a later
    message landed was the reason several requests disagreed with the analytics.

    When the ledger is still below ``minimum`` after ``max_messages``, or the last message
    never showed in it, the assertion fails with what was sent, how many messages and what
    the ledger reached; ``diagnostics`` is called only then, its text is appended under
    "Diagnostics:" and an error inside it is reported as text.

    Args:
        send: Sends one message
        read_ledger: Reads the ledger the messages are charged to
        request: What is sent, said in the failure
        minimum: The ledger the messages must reach together
        max_messages: Most messages sent, the first included (so it cannot loop)
        timeout: How long each wait for the ledger may take
        diagnostics: Extra text for a failure, called only on failure
    """
    if max_messages < 1:
        raise ValueError(f"max_messages must be at least 1, it is {max_messages}")
    sent = 0
    ledger = 0.0
    while sent < max_messages:
        before = ledger
        send()
        sent += 1
        # Zero until the new message shows in the ledger, so that the settle wait cannot
        # return the stable figure of the messages before it.
        ledger = wait_for_settled_spend(lambda: _above(read_ledger(), before), timeout)
        if ledger <= before:
            raise AssertionError(
                with_diagnostics(
                    f"{request}: message {sent} of at most {max_messages} did not show in "
                    f"the ledger within {timeout}s, it stayed at {before}",
                    diagnostics,
                )
            )
        if ledger >= minimum:
            return ledger, sent
    raise AssertionError(
        with_diagnostics(
            f"{request}: the settled ledger must reach {minimum}, it reached {ledger} after "
            f"{sent} messages (at most {max_messages}); a bigger prompt or another model "
            "is needed",
            diagnostics,
        )
    )


def _above(value: float, floor: float) -> float:
    """``value`` when it is above ``floor``, else 0.0 (not yet a figure of a new message)."""
    return value if value > floor else 0.0


def send_cli_request(
    proxy_utils,
    model: str,
    project: str | None = None,
    extra_headers: dict | None = None,
) -> None:
    """Send one CLI proxy request with the long prompt and both CLI headers (see cli_request_headers).

    ``extra_headers`` are added last, so they win over the defaults of the proxy helper."""
    proxy_utils.send_messages_request(
        model=model,
        messages=[{"role": "user", "content": budget_chat_prompt_bigger()}],
        max_tokens=SPEND_REQUEST_MAX_TOKENS,
        timeout=SPEND_REQUEST_TIMEOUT,
        extra_headers={**cli_request_headers(project), **(extra_headers or {})},
    ).raise_for_status()


def run_workflow(workflow_utils, workflow) -> None:
    """Run the single-state budget workflow once, with the long prompt."""
    workflow_utils.execute_workflow(
        workflow.id, BUDGET_WORKFLOW_STATE, user_input=budget_chat_prompt_bigger()
    )


def wait_for_settled_project_spend(
    project_utils,
    project_name: str,
    category: str = "platform",
    timeout: float = INSIGHTS_LEDGER_TIMEOUT,
) -> float:
    """The project's ledger spending of the budget category once it is above zero and unchanged
    over several reads. Returns the last read when ``timeout`` elapses first."""
    return wait_for_settled_spend(
        lambda: project_utils.get_project_budget_spending(project_name, category),
        timeout,
    )


def wait_for_settled_member_spend(
    project_utils,
    budget_id: str,
    category: str,
    user_id: str,
    timeout: float = INSIGHTS_LEDGER_TIMEOUT,
) -> float:
    """The user's ledger spending of a personal (default) budget and category once it is
    above zero and unchanged over several reads. A project budget is not among the user's
    budget assignments, so read it with ``BudgetUtils.get_member_project_spending``, as the
    tests do through ``wait_for_visible_spend`` or ``generate_visible_spend``. Returns the
    last read when ``timeout`` elapses first."""
    return wait_for_settled_spend(
        lambda: project_utils.get_member_budget_spending(budget_id, category, user_id),
        timeout,
    )


def wait_for_settled_spend(read, timeout: float = KEY_SPEND_SETTLE_TIMEOUT) -> float:
    """Value of ``read()`` once it is above zero and unchanged over several reads.

    Returns the last read when ``timeout`` elapses first.
    """
    state = {"previous": None, "stable": 0}

    def read_stable() -> float:
        current = read()
        state["stable"] = state["stable"] + 1 if current == state["previous"] else 0
        state["previous"] = current
        return current

    return poll_until(
        read_stable,
        lambda value: value > 0 and state["stable"] >= SPEND_STABLE_READS - 1,
        timeout=timeout,
        interval=SPEND_POLL_INTERVAL,
    )


def get_member_allocations(
    admin_project_budget_utils, budget_id: str
) -> dict[str, dict]:
    """The budget's member allocations by user id."""
    budget = admin_project_budget_utils.get_budget(budget_id)
    return {a["user_id"]: a for a in budget["member_allocations"]}


def wait_for_member_allocation(
    admin_project_budget_utils,
    budget_id: str,
    user_id: str,
    allocated_max_budget: float,
    timeout: float = ROW_WAIT_TIMEOUT,
) -> dict[str, dict]:
    """Poll until the member's allocated max budget equals ``allocated_max_budget``.

    Returns all allocations of the last read.
    """
    return poll_until(
        lambda: get_member_allocations(admin_project_budget_utils, budget_id),
        lambda allocations: user_id in allocations
        and allocations[user_id]["allocated_max_budget"] == allocated_max_budget,
        timeout=timeout,
        interval=ROW_WAIT_INTERVAL,
    )


def expected_total(numerator: float, limit: float) -> float:
    """The page's total: ``numerator`` as a percentage of ``limit``, 0.0 for no or a zero limit."""
    return round(numerator / limit * 100, 2) if limit and limit > 0 else 0.0


def expected_override_limit(
    override: float, own_spend: float, project_limit: float, project_total: float
) -> float:
    """Limit of a member with an override while enforcement is off.

    The override, capped by what the member already spent plus what is left of the project budget.
    """
    return min(override, own_spend + max(0.0, project_limit - project_total))


def wait_for_row_matching(
    usage: BudgetUsageUtils,
    row_name: str,
    measure,
    expected,
    timeout: float = STORED_ROW_WAIT_TIMEOUT,
):
    """Poll until the row shows the values expected from freshly measured provider spend.

    A row can lag the provider: the page serves the stored values until they are older than the
    backend staleness threshold, and the provider itself writes spend in batches. So both sides
    are read on every attempt, the row first and then ``measure()``, and the row has to match
    what was measured after it. ``expected(measured)`` returns ``(spend, limit, total)``; they
    are compared with the same tolerances the assertions use (``MONEY_TOLERANCE`` for spend and
    limit, ``PERCENT_TOLERANCE`` for total), none of them loosened.

    Returns ``(row, measured)`` of the last attempt. When ``timeout`` elapses first the last
    attempt is logged and returned unmatched, so the caller's assertions fail with the observed
    row and the measured values.
    """

    def attempt():
        return usage.get_row(row_name), measure()

    def matches(result) -> bool:
        row, measured = result
        if row is None:
            return False
        spend, limit, total = expected(measured)
        return (
            abs(row["current_spending"] - round(spend, 2)) <= MONEY_TOLERANCE
            and row["budget_limit"] is not None
            and abs(row["budget_limit"] - round(limit, 2)) <= MONEY_TOLERANCE
            and abs(row["total"] - total) <= PERCENT_TOLERANCE
        )

    started = time.monotonic()
    result = poll_until(
        attempt, matches, timeout=timeout, interval=STORED_ROW_POLL_INTERVAL
    )
    elapsed = time.monotonic() - started
    if matches(result):
        logger.info(
            "Row %r matched the measured spend after %.1fs (row=%s measured=%s)",
            row_name,
            elapsed,
            result[0],
            result[1],
        )
    else:
        logger.warning(
            "Row %r never matched the measured spend within %ss: row=%s measured=%s expected=%s",
            row_name,
            timeout,
            result[0],
            result[1],
            expected(result[1]),
        )
    return result
