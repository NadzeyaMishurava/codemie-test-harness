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

"""CLI Analytics cost is stored when a session is priced: a later change of the model
catalog moves the cost of new sessions only. That holds for the total and for its
cache-read part, on a session's own page, in the session list and on the Overview."""

import pytest
from hamcrest import anything, assert_that, close_to, equal_to, has_entries

from codemie_test_harness.tests.test_data.cli_analytics_test_data import (
    COST_TOLERANCE,
    FROZEN_COST_NEW_PRICES as NEW_PRICES,
    FROZEN_COST_OLD_PRICES as OLD_PRICES,
    CliSessionSeed,
    day_window,
    frozen_cost_seed,
    session_catalog_cost,
)
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.utils.lite_llm_model_utils import (
    DisposableModel,
    ModelPrices,
    add_disposable_model,
    change_disposable_model_price,
    new_disposable_model_names,
    remove_disposable_model,
)

# Any instance may answer a read, so each cost is read this many times.
COST_READS = 5

# CodeMie looks a model its catalog lacks up in LiteLLM at most once a minute, after the
# refresh that stored the session. A name that lookup does not find is not looked up again
# for 15 minutes, so the fixture waits until LiteLLM lists the model.
UNLISTED_MODEL_PRICED_TIMEOUT = 300

# The Overview may lag behind the session list, so it is polled this long.
OVERVIEW_TIMEOUT = 120


class PricedModel:
    """A disposable LiteLLM model whose price the test changes or which it removes."""

    def __init__(self, lite_llm, status_utils, model: DisposableModel):
        self._lite_llm, self._status_utils = lite_llm, status_utils
        self.current = model
        self._deleted = False

    def change_price(self, prices: ModelPrices) -> None:
        self.current = change_disposable_model_price(
            self._lite_llm, self._status_utils, self.current, prices
        )

    def delete(self) -> None:
        """Delete the model from LiteLLM and wait until CodeMie lists it no more."""
        self._lite_llm.delete_model(self.current.model_id)
        self._deleted = True
        self._status_utils.wait_until_model_unloaded(self.current.base_name)

    def clean_up(self) -> None:
        if not self._deleted:
            remove_disposable_model(self._lite_llm, self._status_utils, self.current)


@pytest.fixture
def priced_model_under_test(
    cli_analytics_enabled, lite_llm_model_utils, llm_model_status_utils
):
    """A disposable model every instance serves at OLD_PRICES, deleted on teardown."""
    model = PricedModel(
        lite_llm_model_utils,
        llm_model_status_utils,
        add_disposable_model(
            lite_llm_model_utils, llm_model_status_utils, prices=OLD_PRICES
        ),
    )
    yield model
    model.clean_up()


@pytest.fixture
def unlisted_model_under_test(
    cli_analytics_enabled, lite_llm_model_utils, llm_model_status_utils
):
    """A disposable model at OLD_PRICES that is in LiteLLM only: CodeMie is not told to
    reload its models, so no instance has it in its catalog. Deleted on teardown."""
    name, label = new_disposable_model_names()
    model_id = lite_llm_model_utils.add_model(name, label, prices=OLD_PRICES)
    model = PricedModel(
        lite_llm_model_utils,
        llm_model_status_utils,
        DisposableModel(name, label, model_id, prices=OLD_PRICES),
    )
    try:
        lite_llm_model_utils.wait_until_listed(name)
        yield model
    finally:
        model.clean_up()


def _money(seed: CliSessionSeed, prices: ModelPrices) -> tuple[float, float]:
    """Total cost of a session and its cache-read part at these prices."""
    return (
        session_catalog_cost(seed, prices),
        seed.cache_read_tokens * prices.cache_read,
    )


def _assert_session_costs(
    analytics_utils, project: str, expected: dict[str, tuple[float, float]]
):
    """The project's list and each session's own page show these (total, cache-read)
    costs on every read. A rerun of the test finds the sessions of the attempt before it
    in the project too."""
    for read in range(1, COST_READS + 1):
        sessions = analytics_utils.get_cli_analytics_sessions(
            projects=project, **day_window().params()
        ).data.sessions
        listed = {session.trace_id: session.cost_usd for session in sessions}
        assert_that(listed, has_entries({key: anything() for key in expected}))
        for session_id, (cost, cache_read_cost) in expected.items():
            assert_that(
                listed[session_id],
                close_to(cost, COST_TOLERANCE),
                f"Read {read}: listed cost of session {session_id}",
            )
            assert_that(
                analytics_utils.get_cli_session_detail(session_id)["data"],
                has_entries(
                    cost_usd=close_to(cost, COST_TOLERANCE),
                    cache_read_cost_usd=close_to(cache_read_cost, COST_TOLERANCE),
                    cost_available=equal_to(True),
                ),
                f"Read {read}: page of session {session_id}",
            )


def _overview_money(analytics_utils, project: str) -> tuple[float, float]:
    """Total cost of the project and its cache-read part on the Overview."""
    kpis = analytics_utils.get_cli_overview(project)["kpis"]
    return kpis["total_cost_usd"], kpis["cache_read_cost_usd"]


def _assert_overview_grew_by(
    analytics_utils,
    project: str,
    before: tuple[float, float],
    added: list[tuple[float, float]],
):
    """The Overview comes to show the money it had ``before`` plus these sessions'."""
    cost, cache_read_cost = (sum(part) for part in zip(before, *added))

    def _shown(money: tuple[float, float]) -> bool:
        return (
            abs(money[0] - cost) <= COST_TOLERANCE
            and abs(money[1] - cache_read_cost) <= COST_TOLERANCE
        )

    shown_cost, shown_cache_read_cost = poll_until(
        lambda: _overview_money(analytics_utils, project),
        _shown,
        timeout=OVERVIEW_TIMEOUT,
        interval=5,
    )
    assert_that(shown_cost, close_to(cost, COST_TOLERANCE), "Overview total cost")
    assert_that(
        shown_cache_read_cost,
        close_to(cache_read_cost, COST_TOLERANCE),
        "Overview cache-read cost",
    )


@pytest.mark.cli_analytics
@pytest.mark.api
@pytest.mark.requires_setting("LITE_LLM_URL")
@pytest.mark.requires_setting("LITE_LLM_KEY")
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.timeout(900)
def test_catalog_price_change_moves_only_new_sessions(
    analytics_utils, cli_analytics_project, seed_cli_sessions, priced_model_under_test
):
    """A session priced before a catalog price change keeps its total and its cache-read
    cost; a session sent after it costs the new prices.

    The first session gets no event after the change: new tokens would re-price the
    whole day of the session at the new price.
    """
    model = priced_model_under_test
    overview_before = _overview_money(analytics_utils, cli_analytics_project)
    before = frozen_cost_seed("before_change", 10, model.current.base_name)
    seed_cli_sessions([before])
    old_money = _money(before, OLD_PRICES)
    _assert_session_costs(
        analytics_utils, cli_analytics_project, {before.session_id: old_money}
    )

    model.change_price(NEW_PRICES)
    after = frozen_cost_seed("after_change", 11, model.current.base_name)
    seed_cli_sessions([after])
    new_money = _money(after, NEW_PRICES)

    _assert_session_costs(
        analytics_utils,
        cli_analytics_project,
        {before.session_id: old_money, after.session_id: new_money},
    )
    _assert_overview_grew_by(
        analytics_utils, cli_analytics_project, overview_before, [old_money, new_money]
    )


@pytest.mark.cli_analytics
@pytest.mark.api
@pytest.mark.requires_setting("LITE_LLM_URL")
@pytest.mark.requires_setting("LITE_LLM_KEY")
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.timeout(900)
def test_session_keeps_its_cost_after_its_unlisted_model_is_removed(
    analytics_utils,
    cli_analytics_project,
    seed_cli_sessions,
    unlisted_model_under_test,
):
    """A session on a model LiteLLM has and CodeMie's catalog lacks gets its cost, and
    keeps it once the model is gone.

    No instance can price the session from its own catalog, so a cost on its page is the
    stored one: that is the moment the model can be removed. The tests that make CodeMie
    reload its models share this test's xdist group, so none of them runs meanwhile.
    """
    model = unlisted_model_under_test
    overview_before = _overview_money(analytics_utils, cli_analytics_project)
    session = frozen_cost_seed("unlisted_model", 12, model.current.base_name)
    seed_cli_sessions([session])
    money = _money(session, OLD_PRICES)
    analytics_utils.wait_for_cli_session_cost(
        session.session_id,
        money[0],
        COST_TOLERANCE,
        timeout=UNLISTED_MODEL_PRICED_TIMEOUT,
    )
    _assert_session_costs(
        analytics_utils, cli_analytics_project, {session.session_id: money}
    )

    model.delete()

    _assert_session_costs(
        analytics_utils, cli_analytics_project, {session.session_id: money}
    )
    _assert_overview_grew_by(
        analytics_utils, cli_analytics_project, overview_before, [money]
    )
