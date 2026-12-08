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

"""Routing summary (/v1/analytics/routing/summary) with a start date and no end date.

The Project Management overview asks for the routing figures of a project from the 1st of
the current month, without an end date, so the period runs up to now.
"""

from datetime import datetime, timezone

import pytest
from hamcrest import (
    assert_that,
    contains_inanyorder,
    equal_to,
    greater_than_or_equal_to,
    is_not,
    none,
)

ROUTING_SUMMARY_METRIC_IDS = [
    "total_original_cost",
    "total_classifier_cost",
    "total_estimated_max_cost",
    "total_potential_savings",
    "request_count",
    "session_count",
    "llm_classifier_count",
    "heuristic_count",
]


def _month_start() -> datetime:
    """The 1st of the current month at 00:00 UTC."""
    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")


@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.requires_capability("features:routingAnalytics")
def test_routing_summary_accepts_start_date_without_end_date(analytics_utils, project):
    created = project()
    month_start = _month_start()

    response = analytics_utils.get_routing_summary(
        projects=created.name, start_date=_iso(month_start)
    )

    applied = response.metadata.filters_applied
    assert_that(
        [metric.id for metric in response.data.metrics],
        contains_inanyorder(*ROUTING_SUMMARY_METRIC_IDS),
        "the routing summary returns its metrics for a start-only period",
    )
    assert_that(
        datetime.fromisoformat(applied["start_date"]),
        equal_to(month_start),
        "the start date of the request is applied unchanged",
    )
    assert_that(
        applied["end_date"], is_not(none()), "the period runs up to now, not unbounded"
    )
    assert_that(
        datetime.fromisoformat(applied["end_date"]),
        greater_than_or_equal_to(month_start),
        "the period end is not before its start",
    )
    end_date = datetime.fromisoformat(applied["end_date"])
    now = datetime.now(timezone.utc)

    assert abs((now - end_date).total_seconds()) <= 60, (
        f"Expected end date close to now ({now}), got {end_date}"
    )


@pytest.mark.analytics
@pytest.mark.api
@pytest.mark.requires_capability("features:routingAnalytics")
def test_routing_summary_of_a_project_without_routing_calls_counts_no_requests(
    analytics_utils, project
):
    created = project()

    response = analytics_utils.get_routing_summary(
        projects=created.name, start_date=_iso(_month_start())
    )

    request_count = next(
        metric for metric in response.data.metrics if metric.id == "request_count"
    )
    assert_that(
        request_count.value, equal_to(0), "a new project has no routing requests"
    )
