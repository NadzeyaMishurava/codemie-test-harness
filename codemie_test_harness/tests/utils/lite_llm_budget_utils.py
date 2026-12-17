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

import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import requests

from codemie_test_harness.tests import VERIFY_SSL
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager

_SPENDING_POLL_INTERVAL = 5
_SPENDING_POLL_TIMEOUT = 120
_BUDGET_ID_POLL_TIMEOUT = 10
# LiteLLM writes spend in batches (keys and customers may land in different batches),
# so waiting for a charge needs a longer window than the usual 120s spend polls.
_CHARGE_POLL_TIMEOUT = 240
_CHARGE_GRACE = 30
# (connect, read) seconds for the route price read: it runs in module-fixture setup,
# which the pytest timeout (timeout_func_only) does not cover.
_ROUTE_PRICES_TIMEOUT = (10, 30)

# A token figure counts as settled once this many reads in a row returned the same value.
_TOKEN_STABLE_READS = 3
# Rows asked for in one page of the LiteLLM spend logs.
_SPEND_LOGS_PAGE_SIZE = 100


@dataclass(frozen=True)
class LiteLLMTokenUsage:
    """Requests and tokens of one customer, summed from the LiteLLM request logs."""

    request_count: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_creation_tokens: int

    @property
    def total_tokens(self) -> int:
        """Input, output, cache read and cache creation tokens together, as the Total Tokens card adds them."""
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_read_tokens
            + self.cache_creation_tokens
        )

    @classmethod
    def from_log_rows(cls, rows: list[dict]) -> "LiteLLMTokenUsage":
        """Sum the rows of ``GET /spend/logs/v2``.

        The cache counts come from the provider usage object LiteLLM keeps in the row
        metadata: ``cache_read_input_tokens`` and ``cache_creation_input_tokens``, or the
        OpenAI form ``prompt_tokens_details.cached_tokens``. A row without them has none.

        NOT VERIFIED: the input tokens are taken as ``prompt - cache_read - cache_creation``,
        which assumes the cache tokens are a subset of ``prompt_tokens``. That has not been
        observed on a row with real cache tokens: every row sampled on the stand has
        ``cached_tokens`` 0 and no ``cache_creation_input_tokens`` key. Until one is seen,
        the input and cache figures only prove themselves when the cache counts are 0.
        """
        cache_read = 0
        cache_creation = 0
        prompt = 0
        completion = 0
        for row in rows:
            usage = (row.get("metadata") or {}).get("usage_object") or {}
            details = usage.get("prompt_tokens_details") or {}
            cache_read += (
                usage.get("cache_read_input_tokens")
                or details.get("cached_tokens")
                or 0
            )
            cache_creation += usage.get("cache_creation_input_tokens") or 0
            prompt += row.get("prompt_tokens") or 0
            completion += row.get("completion_tokens") or 0
        return cls(
            request_count=len(rows),
            input_tokens=prompt - cache_read - cache_creation,
            output_tokens=completion,
            cache_read_tokens=cache_read,
            cache_creation_tokens=cache_creation,
        )


def _parse_log_time(value: str) -> datetime:
    """The start time of a LiteLLM log row as an aware datetime."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class LiteLLMBudgetUtils:
    def __init__(self):
        self._url = CredentialsManager.get_parameter("LITE_LLM_URL")
        self._api_key = CredentialsManager.get_parameter("LITE_LLM_KEY")

    def get_route_prices(self) -> dict[str, tuple[float, float]]:
        """Price per token (input, output) of every route LiteLLM serves: the exact
        ``litellm_params.model`` of its deployments, as the proxy reports it in
        ``x-litellm-model-name``. A route is left out when its deployments are not all
        priced alike (no price counts as different) or it is priced at zero, as no
        single price is the one a request on it is charged."""
        resp = requests.get(
            f"{self._url}/model/info",
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
            timeout=_ROUTE_PRICES_TIMEOUT,
        )
        resp.raise_for_status()
        prices: dict[str, set[tuple[float | None, float | None]]] = {}
        for deployment in resp.json()["data"]:
            route = (deployment.get("litellm_params") or {}).get("model")
            info = deployment.get("model_info") or {}
            if isinstance(route, str) and route:
                prices.setdefault(route, set()).add(
                    (
                        info.get("input_cost_per_token"),
                        info.get("output_cost_per_token"),
                    )
                )
        return {
            route: next(iter(route_prices))
            for route, route_prices in prices.items()
            if len(route_prices) == 1
            and all(price for price in next(iter(route_prices)))
        }

    def get_customer_info(self, email: str) -> dict | None:
        resp = requests.get(
            f"{self._url}/customer/info",
            params={"end_user_id": email},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()

    def get_customer_spend(self, customer_id: str) -> float:
        """Spend of the customer; 0.0 both when it is absent and when it exists uncharged."""
        customer = self.get_customer_info(customer_id)
        return float(customer.get("spend") or 0) if customer else 0.0

    def create_key(self) -> str:
        resp = requests.post(
            f"{self._url}/key/generate",
            json={},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        resp.raise_for_status()
        return resp.json()["key"]

    def delete_key(self, key: str) -> None:
        resp = requests.post(
            f"{self._url}/key/delete",
            json={"keys": [key]},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        if resp.status_code == 404:
            return
        resp.raise_for_status()

    def get_key_info(self, key: str) -> dict | None:
        resp = requests.get(
            f"{self._url}/key/info",
            params={"key": key},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()["info"]

    def wait_for_key_spending(self, key: str) -> dict | None:
        deadline = time.monotonic() + _SPENDING_POLL_TIMEOUT
        while time.monotonic() < deadline:
            info = self.get_key_info(key)
            if info and float(info.get("spend", 0)) > 0:
                return info
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_key_info(key)

    def delete_budget(self, budget_id: str) -> None:
        resp = requests.post(
            f"{self._url}/budget/delete",
            json={"id": budget_id},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        if resp.status_code == 404:
            return
        resp.raise_for_status()

    def delete_customer(self, email: str) -> None:
        resp = requests.post(
            f"{self._url}/customer/delete",
            json={"user_ids": [email]},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        if resp.status_code == 404:
            return
        resp.raise_for_status()

    def wait_for_customer_budget_id(
        self, customer_id: str, expected_budget_id: str | None
    ) -> dict | None:
        deadline = time.monotonic() + _BUDGET_ID_POLL_TIMEOUT
        while time.monotonic() < deadline:
            customer = self.get_customer_info(customer_id)
            if customer is not None:
                table = customer.get("litellm_budget_table")
                actual = table["budget_id"] if table else None
                if actual == expected_budget_id:
                    return customer
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_customer_info(customer_id)

    def wait_for_spending(self, email: str) -> dict | None:
        deadline = time.monotonic() + _SPENDING_POLL_TIMEOUT
        while time.monotonic() < deadline:
            customer = self.get_customer_info(email)
            if customer and float(customer.get("spend", 0)) > 0:
                return customer
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_customer_info(email)

    def wait_for_spending_above(self, email: str, threshold: float) -> dict | None:
        deadline = time.monotonic() + _SPENDING_POLL_TIMEOUT
        while time.monotonic() < deadline:
            customer = self.get_customer_info(email)
            if customer and float(customer.get("spend", 0)) > threshold:
                return customer
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_customer_info(email)

    def _find_key_token_by_alias(self, alias: str) -> str | None:
        resp = requests.get(
            f"{self._url}/key/list",
            params={"key_alias": alias, "size": 1, "return_full_object": "false"},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        keys = resp.json().get("keys", [])
        if not keys:
            return None
        return keys[0]

    def get_key_info_by_alias(self, alias: str) -> dict | None:
        token = self._find_key_token_by_alias(alias)
        if token is None:
            return None
        return self.get_key_info(token)

    def get_key_spend_by_alias(self, alias: str) -> float:
        """Spend of the key with this alias; 0.0 when no such key exists."""
        info = self.get_key_info_by_alias(alias)
        return float(info.get("spend", 0)) if info else 0.0

    def delete_key_by_alias(self, alias: str) -> None:
        token = self._find_key_token_by_alias(alias)
        if token is None:
            return
        self.delete_key(token)

    def wait_for_key_alias(self, alias: str) -> dict | None:
        deadline = time.monotonic() + _SPENDING_POLL_TIMEOUT
        while time.monotonic() < deadline:
            info = self.get_key_info_by_alias(alias)
            if info is not None:
                return info
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_key_info_by_alias(alias)

    def wait_for_key_alias_spending(self, alias: str) -> dict | None:
        deadline = time.monotonic() + _SPENDING_POLL_TIMEOUT
        while time.monotonic() < deadline:
            info = self.get_key_info_by_alias(alias)
            if info and float(info.get("spend", 0)) > 0:
                return info
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_key_info_by_alias(alias)

    def wait_for_key_alias_max_budget(
        self,
        alias: str,
        expected_max_budget: float,
        timeout: int = _SPENDING_POLL_TIMEOUT,
    ) -> dict | None:
        """Poll until the project key's max_budget equals expected_max_budget."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            info = self.get_key_info_by_alias(alias)
            if info is not None:
                actual = info.get("max_budget")
                if actual is not None and float(actual) == expected_max_budget:
                    return info
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_key_info_by_alias(alias)

    def get_budget_info(self, budget_id: str) -> dict | None:
        resp = requests.post(
            f"{self._url}/budget/info",
            json={"budgets": [budget_id]},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        items = resp.json()
        if isinstance(items, list):
            return items[0] if items else None
        return items

    def wait_for_budget_max_budget(
        self,
        budget_id: str,
        expected_max_budget: float,
        timeout: int = _SPENDING_POLL_TIMEOUT,
    ) -> dict | None:
        """Poll until the LiteLLM budget object's max_budget equals expected_max_budget."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            info = self.get_budget_info(budget_id)
            if info is not None:
                actual = info.get("max_budget")
                if actual is not None and float(actual) == expected_max_budget:
                    return info
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_budget_info(budget_id)

    def wait_for_key_alias_spending_above(
        self, alias: str, threshold: float
    ) -> dict | None:
        deadline = time.monotonic() + _SPENDING_POLL_TIMEOUT
        while time.monotonic() < deadline:
            info = self.get_key_info_by_alias(alias)
            if info and float(info.get("spend", 0)) > threshold:
                return info
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_key_info_by_alias(alias)

    def wait_for_customer_max_budget(
        self,
        customer_id: str,
        expected_max_budget: float,
        timeout: int = _SPENDING_POLL_TIMEOUT,
    ) -> dict | None:
        """Poll until the customer's litellm_budget_table.max_budget equals expected_max_budget."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            customer = self.get_customer_info(customer_id)
            if customer is not None:
                table = customer.get("litellm_budget_table") or {}
                if table.get("max_budget") == expected_max_budget:
                    return customer
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_customer_info(customer_id)

    def wait_for_customer(self, customer_id: str) -> dict | None:
        deadline = time.monotonic() + _SPENDING_POLL_TIMEOUT
        while time.monotonic() < deadline:
            customer = self.get_customer_info(customer_id)
            if customer is not None:
                return customer
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_customer_info(customer_id)

    def delete_project_budget_objects(
        self, budget_id: str, user_id: str | None = None
    ) -> None:
        self.delete_budget(f"{budget_id}:shared")
        if user_id:
            self.delete_budget(f"{budget_id}:user:{user_id}")

    def update_budget_reset_at(self, budget_id: str, reset_at: str) -> None:
        resp = requests.post(
            f"{self._url}/budget/update",
            json={"budget_id": budget_id, "budget_reset_at": reset_at},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        resp.raise_for_status()

    def update_key_reset_at_by_alias(self, alias: str, reset_at: str) -> None:
        token = self._find_key_token_by_alias(alias)
        if token is None:
            raise ValueError(f"Key with alias {alias!r} not found")
        resp = requests.post(
            f"{self._url}/key/update",
            json={"key": token, "budget_reset_at": reset_at},
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
        )
        resp.raise_for_status()

    def wait_for_customer_budget_period_reset(
        self,
        customer_id: str,
        old_reset_at: str,
        timeout: int = _SPENDING_POLL_TIMEOUT,
    ) -> dict | None:
        """Poll until customer's litellm_budget_table.budget_reset_at is no longer old_reset_at."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            customer = self.get_customer_info(customer_id)
            if customer:
                table = customer.get("litellm_budget_table") or {}
                if table.get("budget_reset_at") != old_reset_at:
                    return customer
            time.sleep(_SPENDING_POLL_INTERVAL)
        return self.get_customer_info(customer_id)

    def delete_override_customers_for_project(
        self,
        project_name: str,
        user_id: str,
        categories: tuple[str, ...] = ("platform", "cli", "premium_models"),
    ) -> None:
        for category in categories:
            self.delete_customer(
                f"codemie:project:{project_name}:category:{category}:user:{user_id}"
            )

    def get_end_user_token_usage(
        self, end_user_id: str, since: datetime
    ) -> LiteLLMTokenUsage:
        """Requests and tokens LiteLLM logged for the customer since ``since``.

        Reads ``GET /spend/logs/v2`` filtered to the customer (``end_user``) on the server,
        for the days from ``since`` to tomorrow, page by page, and keeps the rows that
        started at or after ``since``. Embedding calls (``call_type`` such as
        ``aembedding``) are left out, as the backend leaves them out of the token cards.

        Raises:
            AssertionError: LiteLLM reports the result as capped, so the rows are incomplete.
        """
        start_date = since.astimezone(timezone.utc).date().isoformat()
        end_date = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
        rows = []
        page = 1
        while True:
            resp = requests.get(
                f"{self._url}/spend/logs/v2",
                params={
                    "start_date": start_date,
                    "end_date": end_date,
                    "page": page,
                    "page_size": _SPEND_LOGS_PAGE_SIZE,
                    "end_user": end_user_id,
                    "sort_by": "startTime",
                    "sort_order": "desc",
                    "exclude_internal_health_checks": "false",
                    "group_by_session": "false",
                },
                headers={"Authorization": f"Bearer {self._api_key}"},
                verify=VERIFY_SSL,
            )
            resp.raise_for_status()
            body = resp.json()
            assert not body.get("total_is_capped"), (
                f"LiteLLM capped the spend logs of {end_user_id} "
                f"(total={body.get('total')}); the token sums would be incomplete"
            )
            rows.extend(body["data"])
            if page >= body["total_pages"]:
                break
            page += 1
        return LiteLLMTokenUsage.from_log_rows(
            [
                row
                for row in rows
                if _parse_log_time(row["startTime"]) >= since
                and "embedding" not in (row.get("call_type") or "")
            ]
        )

    def wait_for_end_user_token_usage(
        self,
        end_user_id: str,
        since: datetime,
        timeout: float = _CHARGE_POLL_TIMEOUT,
    ) -> LiteLLMTokenUsage:
        """Token usage of the customer once LiteLLM logged a request and the figure stayed
        the same over several reads (LiteLLM writes its logs in batches).

        Returns the last read when ``timeout`` elapses first, so a caller asserting on it
        fails with the figure it saw.
        """
        deadline = time.monotonic() + timeout
        usage = self.get_end_user_token_usage(end_user_id, since)
        unchanged_reads = 0
        while time.monotonic() < deadline:
            time.sleep(_SPENDING_POLL_INTERVAL)
            latest = self.get_end_user_token_usage(end_user_id, since)
            unchanged_reads = unchanged_reads + 1 if latest == usage else 0
            usage = latest
            if usage.request_count > 0 and unchanged_reads >= _TOKEN_STABLE_READS:
                break
        return usage

    def get_spends(
        self, key_aliases: dict[str, str], customers: dict[str, str]
    ) -> dict[str, float]:
        """Current spend per label: LiteLLM keys looked up by alias, customers by id."""
        spends = {}
        for label, alias in key_aliases.items():
            info = self.get_key_info_by_alias(alias)
            spends[label] = float(info.get("spend", 0)) if info else 0.0
        for label, customer_id in customers.items():
            spends[label] = self.get_customer_spend(customer_id)
        return spends

    def wait_for_charged_sources(
        self,
        before: dict[str, float],
        key_aliases: dict[str, str],
        customers: dict[str, str],
        timeout: float = _CHARGE_POLL_TIMEOUT,
    ) -> set[str]:
        """Labels whose spend grew since ``before``.

        Waits for the first growth, then a grace period so that a request wrongly charged
        to a second source is still noticed. Raises TimeoutError if nothing grew within
        ``timeout`` seconds, so a timeout is never mistaken for "nothing was charged".
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._grown(before, self.get_spends(key_aliases, customers)):
                time.sleep(_CHARGE_GRACE)
                return self._grown(before, self.get_spends(key_aliases, customers))
            time.sleep(_SPENDING_POLL_INTERVAL)
        raise TimeoutError(
            f"No spend growth within {timeout}s for "
            f"{sorted({*key_aliases, *customers})}"
        )

    def wait_for_no_charge(
        self,
        before: dict[str, float],
        key_aliases: dict[str, str],
        customers: dict[str, str],
    ) -> None:
        """Fail as soon as the spend of any label grew since ``before``.

        LiteLLM writes spend in batches, so a read right after a request proves nothing:
        this polls for the grace window ``wait_for_charged_sources`` waits after the first
        growth, plus one poll interval, and returns when nothing grew in that time.
        """
        deadline = time.monotonic() + _CHARGE_GRACE + _SPENDING_POLL_INTERVAL
        while True:
            grown = self._grown(before, self.get_spends(key_aliases, customers))
            if grown:
                raise AssertionError(
                    f"Unexpected spend growth on {sorted(grown)} since {before}"
                )
            if time.monotonic() >= deadline:
                return
            time.sleep(_SPENDING_POLL_INTERVAL)

    @staticmethod
    def _grown(before: dict[str, float], now: dict[str, float]) -> set[str]:
        return {
            label
            for label, value in now.items()
            if value > before.get(label, 0.0) + 1e-9
        }
