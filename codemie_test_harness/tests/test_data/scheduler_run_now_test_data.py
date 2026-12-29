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

"""Test data for the scheduler Run now tests (POST /v1/schedulers/{scheduler_id}/run).

Grounding (backend): routers/schedulers.py:89-92 (202, RunNowResponse id/status/trigger/
startedAt); service/scheduler_run_service.py:67-84 (404 "Scheduler not found" for a missing,
wrong-type or not-runnable scheduler, 409 "Scheduler is disabled", run stored as status
"running" with trigger "manual" and input.triggeredBy {id, name}); repository/
scheduler_run_repository.py:52 (409 "Scheduler is already running"); scheduler_run_service.py:118
(409 "Datasource is being indexed"); triggers/bindings/run_tracking.py:128 (logs "Run started",
then "Run <status>").
"""

import uuid
from typing import Optional

from codemie_sdk.models.integration import CredentialValues

from codemie_test_harness.tests.test_data.scheduler_list_test_data import (
    DAILY_SCHEDULE,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager

MANUAL_TRIGGER = "manual"
SCHEDULED_TRIGGER = "scheduled"
RUN_STATUS_RUNNING = "running"
RUN_STATUS_COMPLETED = "completed"
RUN_LOGS_OF_A_COMPLETED_RUN = ["Run started", "Run completed"]

SCHEDULER_NOT_FOUND = "Scheduler not found"
SCHEDULER_DISABLED = "Scheduler is disabled"
SCHEDULER_ALREADY_RUNNING = "Scheduler is already running"
DATASOURCE_BEING_INDEXED = "Datasource is being indexed"

# Upper bound for a manual run to be claimed by the trigger engine and finish. The watcher
# claims queued manual runs every 10 s (backend cron.py:537) and an assistant run of a short
# prompt took about 2 s on the stand; the bound stays far below the 900 s queued timeout
# (scheduler_run_repository.py:338), after which an unclaimed run is failed.
RUN_FINISH_TIMEOUT = 180

# Run now calls sent at the same moment for one scheduler: one may start a run, every
# other one must be rejected by the per-scheduler lock (scheduler_run_repository.py:270).
CONCURRENT_RUN_NOW_CALLS = 5

# Upper bound, from the cron minute, for the scheduled fire to show in the run history.
SCHEDULED_FIRE_TIMEOUT = 300

# pytest-timeout of the test that waits for a cron fire after a manual run: cron lead
# (3 min) plus the manual run and the fire wait, above the global 300 s limit.
CRON_AFTER_RUN_NOW_TEST_TIMEOUT = 720

# Placeholder the scheduler id is replaced with before two 404 bodies are compared: the
# body's details carry the requested id ("The Scheduler with ID [<id>] could not be found").
SCHEDULER_ID_PLACEHOLDER = "<scheduler-id>"


def scheduler_prompt() -> str:
    """A prompt unique to one test, so its conversation or execution can be told apart."""
    return f"Run now check {get_random_name()}"


def scheduler_credential_values(
    resource_type: str,
    resource_id: str,
    prompt: Optional[str],
    is_enabled: bool = True,
    schedule: str = DAILY_SCHEDULE,
    timezone: Optional[str] = None,
) -> list[CredentialValues]:
    """Credentials of a scheduler that runs the resource on the schedule.

    The daily-midnight default does not fire during the minutes a test holds the row,
    so every run the test sees is one it started.
    """
    values = [
        CredentialValues(key="url", value=CredentialsManager.AUTO_GENERATED),
        CredentialValues(key="is_enabled", value=is_enabled),
        CredentialValues(key="schedule", value=schedule),
        CredentialValues(key="resource_type", value=resource_type),
        CredentialValues(key="resource_id", value=resource_id),
        CredentialValues(key="prompt", value=prompt),
    ]
    if timezone is not None:
        values.append(CredentialValues(key="timezone", value=timezone))
    return values


def unknown_scheduler_id() -> str:
    """An id no Settings row has."""
    return str(uuid.uuid4())


def not_found_body_without_id(body: str, scheduler_id: str) -> str:
    """The 404 body with the requested id replaced, so bodies of two ids can be compared."""
    return body.replace(scheduler_id, SCHEDULER_ID_PLACEHOLDER)
