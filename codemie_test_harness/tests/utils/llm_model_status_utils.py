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

"""Model status utilities.

Thin wrapper over the admin model status and global default calls, plus the
helpers the status tests share: picking a dedicated test model, waiting until
the model catalog shows a new status, and putting everything back.

The status and the global default are platform-wide: every test that changes
one must restore it in a fixture teardown and carry
``xdist_group(name="model_status")`` so that such tests never overlap.
"""

import math
import time

from hamcrest import assert_that, empty, greater_than_or_equal_to

from codemie_sdk import CodeMieClient
from codemie_sdk.models.admin import (
    AdminLLMModel,
    AdminModelCost,
    GlobalDefaultLLMModel,
    LLMModelRetireResult,
    LLMModelStatusBulkItem,
    LLMModelStatusBulkResult,
    LLMModelStatusUpdate,
)
from codemie_sdk.models.llm import LLMModel, ModelStatus

from codemie_test_harness.tests.utils.base_utils import BaseUtils, poll_until
from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)

# Models the stand keeps for status tests carry this suffix in their label. Only
# they are ever disabled or deprecated, so other tests keep every regular model.
AUTOTEST_MODEL_LABEL_SUFFIX = "(Autotest)"

# Statuses are served from a per-instance cache with a short lifetime, so a read
# that lands on another instance can lag behind the write that preceded it.
CATALOG_PROPAGATION_TIMEOUT = 30.0

# One read that shows the status only proves that the instance serving it is
# up to date. The call under test may land on another instance, so the status
# must be shown by this many reads in a row.
CONSISTENT_CATALOG_READS = 4

# Each instance keeps its own model list and a reload refreshes only the instance that
# serves it, so a model added to or removed from the proxy is waited for by reloading
# and reading again, up to this many times, this many seconds apart.
MODEL_RELOAD_ATTEMPTS = 12
MODEL_RELOAD_INTERVAL = 3.0

# A price must reach every instance, not just most of them: CLI Analytics stores a
# session's cost with the model list of whichever instance refreshes it, and re-prices
# a stored cost only when the session's token counts change. A reload reaches only the
# instance that serves it, and a read shows only the price of the instance that serves
# it. So the wait reloads and reads until this many reads in a row show the price. With
# reads spread at random over N instances, one instance still at the old price goes
# unread that long with a chance of ((N-1)/N)^reads: about 1 in a million for 2 instances, 1 in 3,000 for 3
# and 1 in 300 for 4. Raise it on a stand with more instances.
ALL_INSTANCES_CONSISTENT_READS = 20
ALL_INSTANCES_RELOAD_ATTEMPTS = 60
ALL_INSTANCES_RELOAD_INTERVAL = 1.0

# Model types the SDK can list as a user sees them (`typed_catalog_of`). Any other
# type (audio_transcription) is only visible in the admin status list.
USER_CATALOG_TYPES = ("chat", "embedding")


def wait_for_consistent_reads(fetch, holds, wanted: str) -> None:
    """Poll `fetch` until `holds` is true for several reads in a row, or fail.

    Raises an AssertionError that names `wanted` and the last value read when
    the propagation timeout expires, so a test never carries on over a stale read.
    """
    streak = 0

    def in_a_row(value) -> bool:
        nonlocal streak
        streak = streak + 1 if holds(value) else 0
        return streak >= CONSISTENT_CATALOG_READS

    last = poll_until(fetch, in_a_row, timeout=CATALOG_PROPAGATION_TIMEOUT)
    assert_that(
        streak,
        greater_than_or_equal_to(CONSISTENT_CATALOG_READS),
        f"after {CATALOG_PROPAGATION_TIMEOUT:.0f}s still waiting for {wanted}; last read: {last}",
    )


class LlmModelStatusUtils(BaseUtils):
    """Reads and writes model statuses and the global default model."""

    # ── Admin API ─────────────────────────────────────────────────────────────

    def list_statuses(self) -> list[AdminLLMModel]:
        """Models the administrator can manage, with their persisted status."""
        return self.client.admin.list_llm_model_statuses()

    def status_of(
        self, base_name: str, model_type: str | None = None
    ) -> ModelStatus | None:
        """Persisted status of one model in the admin list, None when it is not listed.

        With `model_type`, only an entry of that type counts.
        """
        return next(
            (
                m.status
                for m in self.list_statuses()
                if m.base_name == base_name
                and (model_type is None or m.model_type == model_type)
            ),
            None,
        )

    def set_status(self, base_name: str, status: ModelStatus) -> LLMModelStatusUpdate:
        return self.client.admin.set_llm_model_status(base_name, status)

    def bulk_set_statuses(
        self, updates: list[tuple[str, ModelStatus]]
    ) -> LLMModelStatusBulkResult:
        return self.client.admin.bulk_set_llm_model_statuses(
            [
                LLMModelStatusBulkItem(base_name=base_name, status=status)
                for base_name, status in updates
            ]
        )

    def retire_model(self, base_name: str, target_model: str) -> LLMModelRetireResult:
        """Retire a Deprecated model, moving its assets to `target_model`. Irreversible."""
        return self.client.admin.retire_llm_model(base_name, target_model)

    def get_default(self) -> GlobalDefaultLLMModel:
        return self.client.admin.get_global_default_llm_model()

    def set_default(self, base_name: str) -> GlobalDefaultLLMModel:
        return self.client.admin.set_global_default_llm_model(base_name)

    def reset_default(self) -> GlobalDefaultLLMModel:
        return self.client.admin.reset_global_default_llm_model()

    def reload_models(self) -> str | None:
        """Make the instance serving the call reload its models from the proxy (admin only)."""
        return self.client.admin.reload_llm_models()

    def _wait_after_reloads(
        self,
        is_done,
        wanted: str,
        reads: int = CONSISTENT_CATALOG_READS,
        attempts: int = MODEL_RELOAD_ATTEMPTS,
        interval: float = MODEL_RELOAD_INTERVAL,
    ) -> None:
        """Reload and read until `is_done()` holds on `reads` reads in a row, or fail.

        A failed read breaks the row like a read that does not show `wanted`. Raises an
        AssertionError naming `wanted` when the `attempts` run out.
        """
        streak = 0
        for attempt in range(attempts):
            if attempt:
                time.sleep(interval)
            try:
                self.reload_models()
            except Exception as e:
                logger.warning(f"Model reload failed on attempt {attempt + 1}: {e}")
            try:
                done = is_done()
            except Exception as e:
                logger.warning(f"Model list read failed on attempt {attempt + 1}: {e}")
                done = False
            streak = streak + 1 if done else 0
            if streak >= reads:
                logger.info(f"After {attempt + 1} reloads: done waiting for {wanted}")
                return
        raise AssertionError(
            f"after {attempts} reloads still waiting for {wanted} "
            f"({reads} reads in a row)"
        )

    def _own_catalog_names(self, model_type: str) -> set[str] | None:
        """Base names in the admin's own catalog of `model_type`.

        Chat models come from GET /v1/llm_models, embedding models from
        GET /v1/embeddings_models. None for a type the SDK has no listing for
        (audio_transcription): then only the admin list is checked.
        """
        catalog = self.typed_catalog_of(self.client, model_type)
        return None if catalog is None else set(catalog)

    def _is_loaded(self, base_name: str, model_type: str) -> bool:
        listed = any(
            m.base_name == base_name and m.model_type == model_type
            for m in self.list_statuses()
        )
        catalog = self._own_catalog_names(model_type)
        return listed and (catalog is None or base_name in catalog)

    def wait_until_model_loaded(self, base_name: str, model_type: str = "chat") -> None:
        """Reload until the admin list (as `model_type`) and the admin's catalog of that type list a model new to the proxy."""
        self._wait_after_reloads(
            lambda: self._is_loaded(base_name, model_type),
            f"the admin list and the {model_type} catalog to list {base_name}",
        )

    def served_cost(
        self, base_name: str, model_type: str = "chat"
    ) -> AdminModelCost | None:
        """Input and output rates of a model as the instance serving the call holds them.

        The admin list is built from that instance's own model list, so the cost is the
        price that instance prices with. None when it does not list the model or has no
        price for it.
        """
        return next(
            (
                m.cost
                for m in self.list_statuses()
                if m.base_name == base_name and m.model_type == model_type
            ),
            None,
        )

    def wait_until_price_served(
        self,
        base_name: str,
        input_price: float,
        output_price: float,
        model_type: str = "chat",
        reads: int = ALL_INSTANCES_CONSISTENT_READS,
    ) -> None:
        """Reload until every instance serves the model at these input and output rates.

        For a price a test will make CodeMie price with (see
        `ALL_INSTANCES_CONSISTENT_READS`): `reads` reads in a row must show it.
        """

        def served() -> bool:
            cost = self.served_cost(base_name, model_type)
            return (
                cost is not None
                and math.isclose(cost.input, input_price, rel_tol=1e-9)
                and math.isclose(cost.output, output_price, rel_tol=1e-9)
            )

        self._wait_after_reloads(
            served,
            f"every instance to serve {base_name} at input {input_price} "
            f"and output {output_price} per token",
            reads=reads,
            attempts=max(ALL_INSTANCES_RELOAD_ATTEMPTS, 3 * reads),
            interval=ALL_INSTANCES_RELOAD_INTERVAL,
        )

    def wait_until_model_unloaded(
        self, base_name: str, model_type: str = "chat"
    ) -> None:
        """Reload until neither the admin list nor the admin's catalog of `model_type` lists a model removed from the proxy."""

        def gone() -> bool:
            in_admin_list = any(m.base_name == base_name for m in self.list_statuses())
            catalog = self._own_catalog_names(model_type) or set()
            return not in_admin_list and base_name not in catalog

        self._wait_after_reloads(
            gone, f"the admin list and the {model_type} catalog to drop {base_name}"
        )

    # ── Catalog as a user sees it ─────────────────────────────────────────────

    @staticmethod
    def catalog_of(client: CodeMieClient) -> dict[str, LLMModel]:
        """Models of GET /v1/llm_models for the user behind the client, by base name."""
        return {model.base_name: model for model in client.llms.list()}

    @staticmethod
    def typed_catalog_of(
        client: CodeMieClient, model_type: str
    ) -> dict[str, LLMModel] | None:
        """Catalog of `model_type` for the user behind the client, by base name.

        Chat models come from GET /v1/llm_models, embedding models from
        GET /v1/embeddings_models; both carry the persisted status and drop Disabled
        models (llm_service.py `_merge_persisted_status`, `_filter_models_by_visibility`).
        None for a type the SDK has no user listing for (audio_transcription).
        """
        listings = {
            "chat": client.llms.list,
            "embedding": client.llms.list_embeddings,
        }
        listing = listings.get(model_type)
        return None if listing is None else {m.base_name: m for m in listing()}

    @staticmethod
    def catalog_default_of(client: CodeMieClient) -> str | None:
        """Base name of the model GET /v1/llm_models flags `default`, None when none or several are."""
        defaults = [model.base_name for model in client.llms.list() if model.default]
        return defaults[0] if len(defaults) == 1 else None

    def wait_until_catalog_default(
        self, holds, wanted: str, *clients: CodeMieClient
    ) -> str:
        """Wait until the catalog default of the admin and of `clients` satisfies `holds`.

        `holds` gets the default base name (None when the catalog flags no single
        model). The value must hold on several reads in a row for each client.
        Returns the default the admin catalog flags. Raises when the time is up.
        """
        for client in (self.client, *clients):
            wait_for_consistent_reads(
                lambda c=client: self.catalog_default_of(c),
                holds,
                f"the catalog default to be {wanted}",
            )
        return self.catalog_default_of(self.client)

    def wait_until_status_listed(
        self, base_name: str, status: ModelStatus, model_type: str | None = None
    ) -> None:
        """Wait until the admin list shows the status of a model, then return.

        With `model_type`, only the admin list entry of that type counts. The status
        must show on several reads in a row, because the reads may be served by
        different instances. Raises when the time is up.
        """
        kind = "" if model_type is None else f" ({model_type})"
        wait_for_consistent_reads(
            lambda: self.status_of(base_name, model_type),
            lambda listed: listed == status,
            f"the admin list to show {base_name}{kind} as {status.value}",
        )

    def wait_until_catalog_shows(
        self,
        base_name: str,
        status: ModelStatus,
        *clients: CodeMieClient,
        model_type: str = "chat",
    ) -> None:
        """Wait until the catalog of `model_type` of each client reflects the status of a model.

        A Disabled model leaves the catalog; any other status keeps it listed with
        that status. The status must show on several reads in a row, because the
        reads may be served by different instances. Raises when the time is up.

        A type with no user catalog in the SDK (audio_transcription) is waited for
        on the admin list entry of that type instead, for the admin only.
        """
        if model_type not in USER_CATALOG_TYPES:
            self.wait_until_status_listed(base_name, status, model_type)
            return

        def reflects(catalog: dict[str, LLMModel]) -> bool:
            model = catalog.get(base_name)
            if status == ModelStatus.DISABLED:
                return model is None
            return model is not None and model.status == status

        for client in (self.client, *clients):
            wait_for_consistent_reads(
                lambda c=client: self.typed_catalog_of(c, model_type),
                reflects,
                f"the {model_type} catalog to show {base_name} as {status.value}",
            )

    def apply_status(
        self,
        base_name: str,
        status: ModelStatus,
        *clients: CodeMieClient,
        model_type: str = "chat",
    ) -> LLMModelStatusUpdate:
        """Set a status and wait until the `model_type` catalog of the admin and of `clients` shows it.

        Tests that assert on the admin list wait for it with `wait_until_status_listed`.
        """
        updated = self.set_status(base_name, status)
        self.wait_until_catalog_shows(
            base_name, status, *clients, model_type=model_type
        )
        return updated

    # ── Test model selection and restore ──────────────────────────────────────

    def pick_autotest_models(
        self, count: int, *clients: CodeMieClient
    ) -> list[AdminLLMModel]:
        """Dedicated test models whose status may be changed.

        Only models labelled "(Autotest)" qualify, so no regular model is ever
        disabled or deprecated. A model qualifies when it is Enabled, not a router,
        not the global default, listed in the catalog of the admin and of every
        client in `clients`, and its label is not part of any other model's label
        (so a row, picker option or badge can be found by label alone). Cheapest
        first, so a chat in a test costs as little as possible.

        May return fewer than `count` models when the stand has none left.
        """
        entries = self.list_statuses()
        labels = [entry.label.lower() for entry in entries]
        visible = [
            {
                model.base_name
                for model in user_client.llms.list()
                if model.enabled and not model.is_router and not model.default
            }
            for user_client in (self.client, *clients)
        ]
        shared = set.intersection(*visible)

        def label_is_unique(entry: AdminLLMModel) -> bool:
            label = entry.label.lower()
            return sum(1 for other in labels if label in other) == 1

        candidates = [
            entry
            for entry in entries
            if entry.label.endswith(AUTOTEST_MODEL_LABEL_SUFFIX)
            and entry.model_type == "chat"
            and entry.enabled
            and entry.status == ModelStatus.ENABLED
            and entry.router_type is None
            and entry.base_name in shared
            and label_is_unique(entry)
        ]
        candidates.sort(
            key=lambda e: (
                e.cost.output if e.cost else float("inf"),
                e.base_name,
            )
        )
        return candidates[:count]

    def models_of_type(self, model_type: str) -> list[AdminLLMModel]:
        """Entries of the admin list of one model type (chat, embedding, audio_transcription)."""
        return [m for m in self.list_statuses() if m.model_type == model_type]

    def restore_enabled(self, base_names: list[str]) -> None:
        """Set the models back to Enabled and wait until the admin catalog shows it.

        Every model is tried. A model that cannot be restored is logged as an error
        and makes the call raise at the end, because its status stays changed for
        every later test and for other users of the stand.
        """
        self.restore_statuses(
            [(base_name, ModelStatus.ENABLED) for base_name in base_names]
        )

    def restore_statuses(self, saved: list[tuple[str, ModelStatus]]) -> None:
        """Put each model back to the status it had before the test changed it.

        Every model is tried. A model that cannot be restored is logged as an error
        and makes the call raise at the end, because its status stays changed for
        every later test and for other users of the stand.
        """
        failed = []
        for base_name, status in saved:
            try:
                self.apply_status(base_name, status)
            except Exception as e:
                logger.error(f"Failed to restore status of model {base_name}: {e}")
                failed.append(base_name)
        assert_that(failed, empty(), "models left with a changed status on the stand")

    def restore_default(self, saved_base_name: str | None) -> None:
        """Put the saved global default back and wait until it is read back.

        A failure is logged as an error and raised: the default stays changed for
        every later test and for other users of the stand.
        """
        try:
            if saved_base_name:
                self.set_default(saved_base_name)
            else:
                self.reset_default()
            wait_for_consistent_reads(
                lambda: self.get_default().saved_base_name,
                lambda saved: saved == (saved_base_name or None),
                f"the saved global default to be {saved_base_name}",
            )
        except Exception as e:
            logger.error(f"Failed to restore the global default model: {e}")
            raise
