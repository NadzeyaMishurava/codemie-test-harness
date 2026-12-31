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

"""Helpers for reading CodeMie schedulers through the SDK."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterator, Optional

from codemie_sdk import CodeMieClient
from codemie_sdk.models.scheduler import SchedulerListItem
import requests
from requests import HTTPError

from codemie_test_harness.tests import API_DOMAIN, VERIFY_SSL
from codemie_test_harness.tests.utils.base_utils import BaseUtils, poll_until
from codemie_test_harness.tests.utils.http_utils import RequestHandler

if TYPE_CHECKING:
    from codemie_sdk.models.scheduler import SchedulerRunDetail, SchedulerRunListItem

# Largest page the scheduler list accepts.
SCHEDULER_PAGE_SIZE = 100

# Largest page the scheduler run history accepts (GET /v1/scheduler-runs, pageSize le=100).
SCHEDULER_RUN_PAGE_SIZE = 100

# Status a run keeps until it finishes; a queued manual run is stored with it too
# (backend scheduler_run_service.py:78).
RUN_STATUS_RUNNING = "running"


@dataclass
class OwnedScheduler:
    """A scheduler row and a client that can read it back."""

    id: str
    owner_client: CodeMieClient
    resource_id: Optional[str] = None


@dataclass(frozen=True)
class RunNowOutcome:
    """What one Run now call returned: the started run's id, or the HTTP error."""

    run_id: Optional[str] = None
    status_code: Optional[int] = None
    error_message: Optional[str] = None

    @property
    def accepted(self) -> bool:
        return self.run_id is not None


class SchedulerUtils(BaseUtils):
    def _iter_scheduler_items(
        self, owner_type: Optional[str] = None
    ) -> Iterator[SchedulerListItem]:
        """Yield every row of the caller's scheduler list, page by page.

        Reads ``GET /v1/schedulers`` until the last page, so callers see every row
        on a stand that holds more schedulers than one page. ``owner_type``
        (``"all"``, ``"user"`` or ``"project"``) filters the listing; ``None`` is the
        API's default listing.
        """
        page = 0
        while True:
            listed = self.client.schedulers.list(
                page=page, per_page=SCHEDULER_PAGE_SIZE, owner_type=owner_type
            )
            yield from listed.items
            if page + 1 >= listed.pagination.pages:
                return
            page += 1

    def list_all_schedulers(
        self, owner_type: Optional[str] = None
    ) -> list[SchedulerListItem]:
        """Return every row of the caller's list for the scope view ``owner_type``.

        ``owner_type`` (``"all"``, ``"user"`` or ``"project"``, any case) is sent as the
        listing's ``ownerType``; ``None`` is the API's default listing. Every page is read.
        """
        return list(self._iter_scheduler_items(owner_type))

    def find_scheduler(self, scheduler_id: str) -> Optional[SchedulerListItem]:
        """Return the row with this id from the caller's scheduler list, or None."""
        return next(
            (item for item in self._iter_scheduler_items() if item.id == scheduler_id),
            None,
        )

    def list_schedulers_for_resource(
        self, resource_id: str, owner_type: Optional[str] = None
    ) -> list[SchedulerListItem]:
        """Return every row of the caller's scheduler list that runs this resource.

        Keeps the rows whose ``resource.id`` is ``resource_id`` (an assistant,
        workflow or datasource id). ``owner_type`` is passed to the listing as is.
        """
        return [
            item
            for item in self._iter_scheduler_items(owner_type)
            if item.resource.id == resource_id
        ]

    def run_scheduler(self, scheduler_id: str):
        """Start a manual run of the scheduler (``POST /v1/schedulers/{id}/run``).

        The SDK raises ``HTTPError`` on a non-2xx status, so a returned body is the
        accepted (202) response: the run id, status, trigger and start time.
        """
        return self.client.schedulers.run(scheduler_id)

    def run_scheduler_response(self, scheduler_id: str) -> requests.Response:
        """Start a manual run and return the raw HTTP response, status code included.

        ``client.schedulers.run`` returns only the parsed body and raises on any non-2xx
        status, so it cannot show that the route answers 202 Accepted (backend
        routers/schedulers.py:89). This posts the same request with the caller's token, the
        way ``WorkflowUtils.start_execution_with_disable_cache`` does, and does not raise.
        """
        return RequestHandler(API_DOMAIN, self.client.token, VERIFY_SSL).post(
            f"/v1/schedulers/{scheduler_id}/run", stream=True
        )

    def try_run_scheduler(self, scheduler_id: str) -> RunNowOutcome:
        """Start a manual run and report the outcome instead of raising on an HTTP error."""
        try:
            return RunNowOutcome(run_id=self.run_scheduler(scheduler_id).id)
        except HTTPError as error:
            return RunNowOutcome(
                status_code=error.response.status_code,
                error_message=error_message_of(error),
            )

    def run_scheduler_concurrently(
        self, scheduler_id: str, calls: int
    ) -> list[RunNowOutcome]:
        """Send ``calls`` Run now requests for one scheduler at the same moment.

        Every thread waits on a barrier first, so the requests leave together and race
        for the per-scheduler lock (backend scheduler_run_repository.py:270).
        """
        barrier = threading.Barrier(calls)

        def _call(_):
            barrier.wait()
            return self.try_run_scheduler(scheduler_id)

        with ThreadPoolExecutor(max_workers=calls) as pool:
            return list(pool.map(_call, range(calls)))

    def list_runs(self, scheduler_id: str) -> list[SchedulerRunListItem]:
        """Every run of the scheduler, newest first (``GET /v1/scheduler-runs``)."""
        page = 0
        runs: list[SchedulerRunListItem] = []
        while True:
            listed = self.client.schedulers.list_runs(
                scheduler_id=scheduler_id, page=page, per_page=SCHEDULER_RUN_PAGE_SIZE
            )
            runs.extend(listed.items)
            if page + 1 >= listed.pagination.pages:
                return runs
            page += 1

    def get_run(self, run_id: str) -> SchedulerRunDetail:
        """One run with its input, result and logs (``GET /v1/scheduler-runs/{run_id}``)."""
        return self.client.schedulers.get_run(run_id)

    def wait_for_run_to_finish(self, run_id: str, timeout: float) -> SchedulerRunDetail:
        """Poll the run until it leaves ``running``; returns its last read.

        The caller asserts the status: the run that comes back may still be running when
        the timeout passed.
        """
        return poll_until(
            lambda: self.get_run(run_id),
            lambda run: run.status != RUN_STATUS_RUNNING,
            timeout=timeout,
            interval=3,
        )

    def wait_for_run_with_trigger(
        self, scheduler_id: str, trigger: str, timeout: float
    ) -> list[SchedulerRunListItem]:
        """Poll the scheduler's runs until one has this trigger; returns the last list read."""
        return poll_until(
            lambda: self.list_runs(scheduler_id),
            lambda runs: any(run.trigger == trigger for run in runs),
            timeout=timeout,
            interval=10,
        )


def error_message_of(error: HTTPError) -> Optional[str]:
    """The ``error.message`` of a CodeMie error body, or None when the body has none."""
    try:
        return error.response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return None
