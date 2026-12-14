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

"""UI test data for Run now on the Schedulers page.

Grounding (frontend): src/pages/schedulers/SchedulerRowActions.tsx:46-49 (menu item "Run now",
disabled with tooltip "Enable the scheduler to run it now" on a disabled scheduler);
SchedulerRunNowModal.tsx:36-48 (modal "Run scheduler now", confirm "Run now", toast "Scheduler
run started" then Run Details, toast "Failed to start scheduler run" for a failure without an HTTP
response); src/utils/api.ts:585 (an HTTP error is toasted with the server's error message);
SchedulerRunDetailsPage.tsx:51 (formatDuration), :80-83 (Triggered by: name, else id), :85-91
(result links).
"""

import math
from dataclasses import dataclass

from codemie_test_harness.tests.test_data.scheduler_run_now_test_data import (
    SCHEDULER_ALREADY_RUNNING,
    SCHEDULER_DISABLED,
    SCHEDULER_NOT_FOUND,
)

RUN_NOW_ITEM = "Run now"
RUN_NOW_MODAL_HEADER = "Run scheduler now"
RUN_NOW_DISABLED_TOOLTIP = "Enable the scheduler to run it now"
RUN_STARTED_TOAST = "Scheduler run started"
RUN_START_FAILED_TOAST = "Failed to start scheduler run"

# What each interference after the page loaded makes the server (or the browser) answer.
# The 404/409 toasts carry the server's message and more lines, so they are matched by substring.
RUN_NOW_FAILURE_TOASTS = {
    "already_running": SCHEDULER_ALREADY_RUNNING,
    "disabled_after_load": SCHEDULER_DISABLED,
    "deleted_after_load": SCHEDULER_NOT_FOUND,
    "network_failure": RUN_START_FAILED_TOAST,
}


@dataclass(frozen=True)
class ScheduledResource:
    """The assistant, workflow or datasource a scheduler of the test runs."""

    resource_type: str
    resource_id: str


def run_duration_text(duration_ms: int) -> str:
    """Duration as Run Details shows it (SchedulerRunDetailsPage.tsx:51, formatDuration).

    JavaScript Math.round rounds halves up, so it is floor(x + 0.5) here.
    """
    if duration_ms < 60_000:
        return f"{math.floor(duration_ms / 1000 + 0.5)}s"
    return (
        f"{duration_ms // 60_000}m {math.floor((duration_ms % 60_000) / 1000 + 0.5)}s"
    )


_RESULT_LINKS = {
    "assistant": lambda resource_id, run: f"/#/chats/{run.conversation_id}",
    "workflow": lambda resource_id, run: (
        f"/#/workflows/{resource_id}/workflow-executions/{run.workflow_execution_id}"
    ),
    "datasource": lambda resource_id, run: f"/#/data-sources/{resource_id}",
}


def result_link(resource: ScheduledResource, run) -> str:
    """The href of the Run Details result link (SchedulerRunDetailsPage.tsx:85-91)."""
    return _RESULT_LINKS[resource.resource_type](resource.resource_id, run)


def triggered_by_text(user) -> str:
    """Run Details 'Triggered by': the user's name, else the user's id."""
    return user.name or user.user_id
