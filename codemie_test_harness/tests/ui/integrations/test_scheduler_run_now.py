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

"""UI tests for Run now on the Schedulers page. Runs as the harness account (default login).

Each scheduler is a USER scheduler of the harness account created through the API, so it shows
in the list the page opens on (scope All holds the caller's own User schedulers); the page is
filtered by its name. Run Details reads the run
once when it opens, so it is reloaded after the run finished (polled through the API).
"""

import pytest
from hamcrest import assert_that, equal_to

from codemie_test_harness.tests.test_data.scheduler_run_now_test_data import (
    MANUAL_TRIGGER,
    RUN_FINISH_TIMEOUT,
    RUN_LOGS_OF_A_COMPLETED_RUN,
    RUN_STATUS_COMPLETED,
    scheduler_prompt,
)
from codemie_test_harness.tests.ui.pageobject.integrations.scheduler_runs_page import (
    SchedulerRunDetailsPage,
    SchedulerRunHistoryPage,
)
from codemie_test_harness.tests.ui.pageobject.integrations.schedulers_page import (
    SchedulersPage,
)
from codemie_test_harness.tests.ui.test_data.scheduler_run_now_test_data import (
    RUN_NOW_DISABLED_TOOLTIP,
    RUN_NOW_FAILURE_TOASTS,
    RUN_NOW_ITEM,
    RUN_NOW_MODAL_HEADER,
    RUN_STARTED_TOAST,
    ScheduledResource,
    result_link,
    run_duration_text,
    triggered_by_text,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver

RESULT_LINK_LABELS = {
    "assistant": "View Chat",
    "workflow": "View Workflow",
    "datasource": "View Datasource",
}


@pytest.fixture
def scheduled_assistant(assistant_factory):
    return ScheduledResource("assistant", assistant_factory.create().id)


@pytest.fixture
def scheduled_workflow(workflow_with_virtual_assistant):
    return ScheduledResource(
        "workflow", workflow_with_virtual_assistant(get_random_name()).id
    )


@pytest.fixture
def scheduled_datasource(jira_datasource):
    return ScheduledResource("datasource", jira_datasource.id)


@pytest.fixture
def enabled_scheduler(scheduled_assistant, personal_scheduler):
    """An enabled USER scheduler of the harness account on an assistant."""
    return personal_scheduler(
        scheduled_assistant.resource_type,
        scheduled_assistant.resource_id,
        scheduler_prompt(),
    )


@pytest.fixture
def start_run_through_api(enabled_scheduler, scheduler_utils):
    """Start a run of the scheduler through the API, so the page's Run now finds one running."""
    return lambda: scheduler_utils.run_scheduler(enabled_scheduler.id)


@pytest.fixture
def disable_through_api(enabled_scheduler, client):
    """Disable the scheduler through the API after the page loaded it as enabled."""
    return lambda: client.schedulers.update(enabled_scheduler.id, is_enabled=False)


@pytest.fixture
def delete_through_api(enabled_scheduler, integration_utils):
    """Delete the scheduler through the API after the page loaded it."""
    return lambda: integration_utils.delete_integration(enabled_scheduler)


@pytest.fixture
def abort_run_request(page):
    """Make the page's Run now request fail in the browser, with no HTTP response."""
    return SchedulersPage(page).abort_run_now_requests


@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.ui
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
@pytest.mark.parametrize(
    "resource_fixture",
    [
        pytest.param(
            "scheduled_assistant", id="assistant", marks=pytest.mark.prod_regression
        ),
        pytest.param(
            "scheduled_workflow", id="workflow", marks=pytest.mark.prod_regression
        ),
        pytest.param(
            "scheduled_datasource",
            id="datasource",
            marks=[
                pytest.mark.requires_setting("jira"),
                pytest.mark.requires_capability("retrieval"),
            ],
        ),
    ],
)
def test_run_now_starts_a_manual_run_shown_in_run_details_and_history(
    page, request, resource_fixture, personal_scheduler, scheduler_utils, client
):
    # @case add-an-on-demand-run-now_TC_001
    resource = request.getfixturevalue(resource_fixture)
    scheduler = personal_scheduler(
        resource.resource_type, resource.resource_id, scheduler_prompt()
    )
    signed_in_user = client.users.about_me()

    schedulers_page = SchedulersPage(page)
    schedulers_page.navigate_to(search=scheduler.alias)
    schedulers_page.open_row_actions(scheduler.alias)
    schedulers_page.row_menu.should_have_item_enabled(RUN_NOW_ITEM)
    schedulers_page.choose_run_now()
    schedulers_page.should_show_run_now_dialog(RUN_NOW_MODAL_HEADER)
    schedulers_page.confirm_run_now()
    schedulers_page.toast.should_show(RUN_STARTED_TOAST)

    run_details = SchedulerRunDetailsPage(page)
    run_details.should_be_open_for(scheduler.id)
    run_details.should_show_property("Trigger", MANUAL_TRIGGER)
    run_details.should_show_property("Triggered by", triggered_by_text(signed_in_user))

    run = scheduler_utils.wait_for_run_to_finish(run_details.run_id, RUN_FINISH_TIMEOUT)
    assert_that(
        run.status,
        equal_to(RUN_STATUS_COMPLETED),
        "The manual run started from the page must complete.",
    )

    run_details.reload()
    run_details.should_show_property("Duration", run_duration_text(run.duration_ms))
    run_details.should_show_logs_in_order(RUN_LOGS_OF_A_COMPLETED_RUN)
    run_details.should_link_result_to(
        RESULT_LINK_LABELS[resource.resource_type], result_link(resource, run)
    )

    run_history = SchedulerRunHistoryPage(page)
    run_history.navigate_to(scheduler.id)
    run_history.should_show_run_with_trigger(MANUAL_TRIGGER)


@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
def test_run_now_is_disabled_for_a_disabled_scheduler(
    page, scheduled_assistant, personal_scheduler
):
    # @case add-an-on-demand-run-now_TC_008
    scheduler = personal_scheduler(
        scheduled_assistant.resource_type,
        scheduled_assistant.resource_id,
        scheduler_prompt(),
        is_enabled=False,
    )

    schedulers_page = SchedulersPage(page)
    schedulers_page.navigate_to(search=scheduler.alias)
    schedulers_page.open_row_actions(scheduler.alias)

    schedulers_page.should_show_run_now_disabled_with_tooltip(RUN_NOW_DISABLED_TOOLTIP)


@pytest.mark.integration
@pytest.mark.scheduler
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
@pytest.mark.parametrize(
    "interference_fixture, failure",
    [
        ("start_run_through_api", "already_running"),
        ("disable_through_api", "disabled_after_load"),
        ("delete_through_api", "deleted_after_load"),
        ("abort_run_request", "network_failure"),
    ],
    ids=[
        "already_running",
        "disabled_after_load",
        "deleted_after_load",
        "network_failure",
    ],
)
def test_run_now_shows_why_a_run_could_not_start(
    page, request, enabled_scheduler, interference_fixture, failure
):
    # @case add-an-on-demand-run-now_TC_009
    interfere = request.getfixturevalue(interference_fixture)

    schedulers_page = SchedulersPage(page)
    schedulers_page.navigate_to(search=enabled_scheduler.alias)
    schedulers_page.open_row_actions(enabled_scheduler.alias)
    schedulers_page.choose_run_now()
    schedulers_page.should_show_run_now_dialog(RUN_NOW_MODAL_HEADER)

    interfere()
    schedulers_page.confirm_run_now()

    schedulers_page.toast.should_show_error_text(RUN_NOW_FAILURE_TOASTS[failure])
    schedulers_page.should_stay_on_the_list()
