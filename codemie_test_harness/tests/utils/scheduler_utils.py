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

from typing import Iterator, Optional

from codemie_sdk.models.scheduler import SchedulerListItem

from codemie_test_harness.tests.utils.base_utils import BaseUtils

# Largest page the scheduler list accepts.
SCHEDULER_PAGE_SIZE = 100


class SchedulerUtils(BaseUtils):
    def _iter_scheduler_items(
        self, owner_type: Optional[str] = None
    ) -> Iterator[SchedulerListItem]:
        """Yield every row of the caller's scheduler list, page by page.

        Reads ``GET /v1/schedulers`` until the last page, so callers see every row
        on a stand that holds more schedulers than one page. ``owner_type``
        (``"user"`` or ``"project"``) filters the listing; ``None`` is the API's
        default listing.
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
