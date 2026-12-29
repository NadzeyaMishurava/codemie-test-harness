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

"""Run now on a scheduler: POST /v1/schedulers/{scheduler_id}/run.

The call records a manual run (status "running", trigger "manual") and answers 202; the
trigger engine claims it on its next watch tick and executes the scheduler's own job, so
the run completes like a scheduled one and the cron schedule is left as it was. A missing
id, a Settings row of another kind and a scheduler the caller may not run all get the same
404; a disabled scheduler, a scheduler with a run in progress and a datasource that is
still indexing get 409 and no run.

Grounding (backend): rest_api/routers/schedulers.py:89-92 (202, RunNowResponse), :167
(GET /v1/scheduler-runs?schedulerId=), :240 (GET /v1/scheduler-runs/{run_id});
service/scheduler_run_service.py:67-84 (404 / 409 disabled / guarded insert, input.triggeredBy),
:118 (409 datasource being indexed); service/settings/scheduler_settings_service.py:605-611
(who may run: a USER scheduler only its owner, admins included; a PROJECT scheduler a platform
admin or a user the project setting is shared with); repository/scheduler_run_repository.py:52,
:270 (409 already running under a per-scheduler lock); triggers/bindings/manual_runs.py:74,
:102 (manual pickup never touches the cron job and runs its func); triggers/bindings/
run_tracking.py:128 (logs); triggers/actors/assistant.py (conversation "Scheduler: <id>" whose
user message is the scheduler prompt). The SDK raises HTTPError on a non-2xx status and
returns only the body, so the tests that pin 202 Accepted send Run now through
SchedulerUtils.run_scheduler_response and parse its body with the SDK model.
"""

import pytest
from codemie_sdk.models.datasource import DataSourceStatus
from codemie_sdk.models.integration import CredentialTypes, IntegrationType
from codemie_sdk.models.scheduler import SchedulerRunNowResponse
from hamcrest import (
    assert_that,
    empty,
    equal_to,
    greater_than_or_equal_to,
    has_item,
    has_length,
    has_properties,
    is_,
    is_in,
    not_,
    not_none,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.project_change_trigger_test_data import (
    assert_cron_minute_still_ahead,
    shared_cron_schedule,
)
from codemie_test_harness.tests.test_data.scheduler_patch_test_data import (
    enabled_scheduler_credential_values,
)
from codemie_test_harness.tests.test_data.scheduler_run_now_test_data import (
    CONCURRENT_RUN_NOW_CALLS,
    CRON_AFTER_RUN_NOW_TEST_TIMEOUT,
    DATASOURCE_BEING_INDEXED,
    MANUAL_TRIGGER,
    RUN_FINISH_TIMEOUT,
    RUN_LOGS_OF_A_COMPLETED_RUN,
    RUN_STATUS_COMPLETED,
    RUN_STATUS_RUNNING,
    SCHEDULED_FIRE_TIMEOUT,
    SCHEDULED_TRIGGER,
    SCHEDULER_ALREADY_RUNNING,
    SCHEDULER_DISABLED,
    SCHEDULER_NOT_FOUND,
    not_found_body_without_id,
    scheduler_prompt,
    unknown_scheduler_id,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.utils.integration_utils import IntegrationUtils
from codemie_test_harness.tests.utils.scheduler_utils import (
    OwnedScheduler,
    SchedulerUtils,
    error_message_of,
)


@pytest.fixture
def unknown_scheduler(platform_user):
    """An id no Settings row has; platform_user reads its (empty) run history."""
    return OwnedScheduler(unknown_scheduler_id(), platform_user.client)


@pytest.fixture
def jira_integration_of_platform_user(platform_user, personal_jira_integration):
    """platform_user's own JIRA integration, addressed as if it were a scheduler."""
    return OwnedScheduler(personal_jira_integration.id, platform_user.client)


@pytest.fixture
def non_member_project_scheduler(
    client, project, assistant_factory, scoped_integrations
):
    """An enabled PROJECT scheduler of a fresh project platform_user is not a member of."""
    unshared = project()
    assistant = assistant_factory.create(project_name=unshared.name)
    scheduler = scoped_integrations.create(
        IntegrationUtils(client),
        IntegrationType.PROJECT,
        unshared.name,
        get_random_name(),
        credential_type=CredentialTypes.SCHEDULER,
        credential_values=enabled_scheduler_credential_values(
            assistant.id, "Project scheduler of a project the caller is not in"
        ),
    )
    return OwnedScheduler(scheduler.id, client)


@pytest.fixture
def indexing_git_faq_datasource(
    datasource_utils, gitlab_integration, created_datasources
):
    """A git FAQ datasource returned as soon as it is listed, while its index still builds."""
    datasource = (
        datasource_utils.create_git_faq_datasource_without_waiting_for_indexing(
            link=CredentialsManager.get_parameter("GITLAB_PROJECT"),
            branch="main",
            setting_id=gitlab_integration.id,
        )
    )
    created_datasources.append(datasource)
    return datasource


@pytest.mark.scheduler
@pytest.mark.prod_regression
@pytest.mark.api
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
def test_run_now_runs_an_assistant_scheduler_as_a_manual_run(
    client, assistant_factory, personal_scheduler, scheduler_utils
):
    # @case add-an-on-demand-run-now_TC_002
    assistant = assistant_factory.create()
    prompt = scheduler_prompt()
    scheduler = personal_scheduler("assistant", assistant.id, prompt)
    caller_id = client.users.about_me().user_id

    response = scheduler_utils.run_scheduler_response(scheduler.id)

    assert_that(
        response.status_code,
        equal_to(202),
        f"Run now must be accepted with 202 Accepted: {response.text}",
    )
    started = SchedulerRunNowResponse.model_validate(response.json())
    assert_that(
        started,
        has_properties(status=RUN_STATUS_RUNNING, trigger=MANUAL_TRIGGER),
        "Run now must answer with a running manual run.",
    )
    assert_that(started.started_at, not_(empty()), "The run must carry startedAt.")
    assert_that(
        [run.id for run in scheduler_utils.list_runs(scheduler.id)],
        has_item(started.id),
        "The manual run must be listed in the scheduler's run history.",
    )

    run = scheduler_utils.wait_for_run_to_finish(started.id, RUN_FINISH_TIMEOUT)

    assert_that(
        run,
        has_properties(status=RUN_STATUS_COMPLETED, trigger=MANUAL_TRIGGER),
        "The manual run must be executed by the trigger engine and complete.",
    )
    assert_that(run.finished_at, is_(not_none()), "A finished run has finishedAt.")
    assert_that(
        run.duration_ms, greater_than_or_equal_to(0), "A finished run has durationMs."
    )
    assert_that(
        [entry.message for entry in run.logs],
        equal_to(RUN_LOGS_OF_A_COMPLETED_RUN),
        "The run logs must read 'Run started' then 'Run completed'.",
    )
    assert_that(
        run.input["triggeredBy"]["id"],
        equal_to(caller_id),
        "The run must record the caller as the user who triggered it.",
    )
    conversation = client.conversations.get_conversation(run.conversation_id)
    assert_that(
        conversation.conversation_name,
        equal_to(f"Scheduler: {assistant.id}"),
        "The run must open the same scheduler conversation a cron fire opens.",
    )
    assert_that(conversation.assistant_ids, has_item(assistant.id))
    assert_that(
        [item.message for item in conversation.history],
        has_item(prompt),
        "The conversation must carry the scheduler prompt.",
    )


@pytest.mark.scheduler
@pytest.mark.prod_regression
@pytest.mark.api
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
def test_run_now_runs_a_workflow_scheduler_as_a_manual_run(
    client,
    workflow_with_virtual_assistant,
    personal_scheduler,
    scheduler_utils,
    workflow_utils,
):
    # @case add-an-on-demand-run-now_TC_002
    workflow = workflow_with_virtual_assistant(get_random_name())
    prompt = scheduler_prompt()
    scheduler = personal_scheduler("workflow", workflow.id, prompt)
    caller_id = client.users.about_me().user_id

    response = scheduler_utils.run_scheduler_response(scheduler.id)

    assert_that(
        response.status_code,
        equal_to(202),
        f"Run now must be accepted with 202 Accepted: {response.text}",
    )
    started = SchedulerRunNowResponse.model_validate(response.json())
    assert_that(
        started,
        has_properties(status=RUN_STATUS_RUNNING, trigger=MANUAL_TRIGGER),
        "Run now must answer with a running manual run.",
    )
    assert_that(started.started_at, not_(empty()), "The run must carry startedAt.")
    assert_that(
        [run.id for run in scheduler_utils.list_runs(scheduler.id)],
        has_item(started.id),
        "The manual run must be listed in the scheduler's run history.",
    )

    run = scheduler_utils.wait_for_run_to_finish(started.id, RUN_FINISH_TIMEOUT)

    assert_that(
        run,
        has_properties(status=RUN_STATUS_COMPLETED, trigger=MANUAL_TRIGGER),
        "The manual run must be executed by the trigger engine and complete.",
    )
    assert_that(run.finished_at, is_(not_none()), "A finished run has finishedAt.")
    assert_that(
        run.duration_ms, greater_than_or_equal_to(0), "A finished run has durationMs."
    )
    assert_that(
        [entry.message for entry in run.logs],
        equal_to(RUN_LOGS_OF_A_COMPLETED_RUN),
        "The run logs must read 'Run started' then 'Run completed'.",
    )
    assert_that(
        run.input["triggeredBy"]["id"],
        equal_to(caller_id),
        "The run must record the caller as the user who triggered it.",
    )
    # The workflow execution id is served as workflowExecutionId (scheduler_run_service.py:300).
    execution = workflow_utils.get_workflow_execution(
        workflow.id, run.workflow_execution_id
    )
    assert_that(execution.workflow_id, equal_to(workflow.id))
    assert_that(
        execution.prompt.strip('"'),
        equal_to(prompt),
        "The workflow execution must carry the scheduler prompt, as a cron fire does.",
    )


@pytest.mark.scheduler
@pytest.mark.api
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
@pytest.mark.parametrize(
    "target_fixture, caller_fixture",
    [
        pytest.param(
            "unknown_scheduler",
            "platform_user_client",
            id="unknown_id",
            marks=pytest.mark.prod_regression,
        ),
        pytest.param(
            "jira_integration_of_platform_user",
            "platform_user_client",
            id="non_scheduler_setting",
            marks=pytest.mark.prod_regression,
        ),
        pytest.param(
            "other_member_user_scheduler",
            "platform_user_client",
            id="other_members_personal_scheduler",
            marks=pytest.mark.prod_regression,
        ),
        pytest.param(
            "non_member_project_scheduler",
            "platform_user_client",
            id="project_scheduler_of_a_project_the_caller_is_not_in",
            marks=pytest.mark.prod_regression,
        ),
        pytest.param(
            "own_user_scheduler",
            "admin_client",
            id="other_users_personal_scheduler_as_platform_admin",
        ),
    ],
)
def test_run_now_on_a_scheduler_the_caller_cannot_run_is_not_found(
    request, target_fixture, caller_fixture
):
    # @case add-an-on-demand-run-now_TC_003
    target = request.getfixturevalue(target_fixture)
    caller = request.getfixturevalue(caller_fixture)
    reference_id = unknown_scheduler_id()

    with pytest.raises(HTTPError) as reference_error:
        caller.schedulers.run(reference_id)
    with pytest.raises(HTTPError) as error:
        caller.schedulers.run(target.id)

    reference = reference_error.value.response
    assert_that(reference.status_code, equal_to(404))
    assert_that(error_message_of(reference_error.value), equal_to(SCHEDULER_NOT_FOUND))
    assert_that(
        error.value.response.status_code,
        equal_to(404),
        "A scheduler the caller cannot run must be reported as not found.",
    )
    assert_that(
        not_found_body_without_id(error.value.response.text, target.id),
        equal_to(not_found_body_without_id(reference.text, reference_id)),
        "The 404 must not tell a hidden or wrong-type scheduler from a missing id.",
    )
    assert_that(
        SchedulerUtils(target.owner_client).list_runs(target.id),
        empty(),
        "A rejected Run now must create no run.",
    )


@pytest.mark.scheduler
@pytest.mark.api
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
@pytest.mark.parametrize(
    "caller_fixture",
    ["platform_user_client", "admin_client"],
    ids=["plain_project_member", "platform_admin"],
)
def test_run_now_on_a_project_scheduler_by_a_member_or_platform_admin(
    request, shared_project_scheduler, caller_fixture
):
    # @case add-an-on-demand-run-now_TC_004
    caller = request.getfixturevalue(caller_fixture)

    response = SchedulerUtils(caller).run_scheduler_response(
        shared_project_scheduler.id
    )

    assert_that(
        response.status_code,
        equal_to(202),
        f"Run now must be accepted with 202 Accepted: {response.text}",
    )
    started = SchedulerRunNowResponse.model_validate(response.json())
    assert_that(
        started,
        has_properties(status=RUN_STATUS_RUNNING, trigger=MANUAL_TRIGGER),
        "A project member or platform admin who did not create the scheduler must be "
        "able to run it now.",
    )
    assert_that(
        [
            run.id
            for run in SchedulerUtils(shared_project_scheduler.owner_client).list_runs(
                shared_project_scheduler.id
            )
        ],
        has_item(started.id),
        "The run must be recorded for the project scheduler.",
    )


@pytest.mark.scheduler
@pytest.mark.prod_regression
@pytest.mark.api
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
def test_run_now_on_a_disabled_scheduler_is_rejected(
    assistant_factory, personal_scheduler, scheduler_utils
):
    # @case add-an-on-demand-run-now_TC_005
    assistant = assistant_factory.create()
    scheduler = personal_scheduler(
        "assistant", assistant.id, scheduler_prompt(), is_enabled=False
    )

    outcome = scheduler_utils.try_run_scheduler(scheduler.id)

    assert_that(
        outcome,
        has_properties(status_code=409, error_message=SCHEDULER_DISABLED),
        "Run now on a disabled scheduler must be rejected with 409.",
    )
    assert_that(
        scheduler_utils.list_runs(scheduler.id),
        empty(),
        "A disabled scheduler must get no run.",
    )


@pytest.mark.scheduler
@pytest.mark.prod_regression
@pytest.mark.api
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
def test_concurrent_run_now_calls_start_exactly_one_run(
    assistant_factory, personal_scheduler, scheduler_utils
):
    # @case add-an-on-demand-run-now_TC_006
    assistant = assistant_factory.create()
    scheduler = personal_scheduler("assistant", assistant.id, scheduler_prompt())

    outcomes = scheduler_utils.run_scheduler_concurrently(
        scheduler.id, CONCURRENT_RUN_NOW_CALLS
    )

    started = [outcome.run_id for outcome in outcomes if outcome.accepted]
    rejected = [
        (outcome.status_code, outcome.error_message)
        for outcome in outcomes
        if not outcome.accepted
    ]
    assert_that(
        started, has_length(1), "Exactly one concurrent Run now may start a run."
    )
    assert_that(
        rejected,
        equal_to([(409, SCHEDULER_ALREADY_RUNNING)] * (CONCURRENT_RUN_NOW_CALLS - 1)),
        "Every other concurrent Run now must get 409 'Scheduler is already running'.",
    )

    run = scheduler_utils.wait_for_run_to_finish(started[0], RUN_FINISH_TIMEOUT)

    assert_that(run.status, equal_to(RUN_STATUS_COMPLETED))
    assert_that(
        [
            (listed.id, listed.trigger)
            for listed in scheduler_utils.list_runs(scheduler.id)
        ],
        equal_to([(started[0], MANUAL_TRIGGER)]),
        "The concurrent burst must leave exactly one manual run in the history.",
    )

    again = scheduler_utils.run_scheduler(scheduler.id)

    assert_that(
        again,
        has_properties(status=RUN_STATUS_RUNNING, trigger=MANUAL_TRIGGER),
        "Once the run has finished the scheduler must accept Run now again.",
    )
    assert_that(again.id, not_(equal_to(started[0])), "A new run must be started.")


@pytest.mark.scheduler
@pytest.mark.slow
@pytest.mark.api
@pytest.mark.timeout(CRON_AFTER_RUN_NOW_TEST_TIMEOUT)
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
def test_run_now_keeps_the_cron_schedule_and_the_next_fire(
    assistant_factory, personal_scheduler, scheduler_utils
):
    # @case add-an-on-demand-run-now_TC_007
    assistant = assistant_factory.create()
    cron = shared_cron_schedule()
    scheduler = personal_scheduler(
        "assistant",
        assistant.id,
        scheduler_prompt(),
        schedule=cron.expression,
        timezone=cron.timezone,
    )
    before = scheduler_utils.find_scheduler(scheduler.id)
    assert_that(before, is_(not_none()), "The scheduler must be in its owner's list.")

    started = scheduler_utils.run_scheduler(scheduler.id)
    run = scheduler_utils.wait_for_run_to_finish(started.id, RUN_FINISH_TIMEOUT)

    assert_that(run.status, equal_to(RUN_STATUS_COMPLETED))
    after = scheduler_utils.find_scheduler(scheduler.id)
    assert_that(
        (after.schedule.cron, after.schedule.next_run_at),
        equal_to((before.schedule.cron, before.schedule.next_run_at)),
        "A manual run must leave the cron expression and the next run time as they were.",
    )
    # The manual run must be over before the cron minute, or the fire is recorded as skipped.
    assert_cron_minute_still_ahead(cron)

    runs = scheduler_utils.wait_for_run_with_trigger(
        scheduler.id,
        SCHEDULED_TRIGGER,
        timeout=cron.seconds_until_fire() + SCHEDULED_FIRE_TIMEOUT,
    )

    assert_that(
        [listed.trigger for listed in runs],
        has_item(SCHEDULED_TRIGGER),
        "The cron schedule must still fire after a manual run.",
    )


@pytest.mark.scheduler
@pytest.mark.api
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Scheduler is disabled on sandbox environments",
)
@pytest.mark.requires_setting("gitlab")
@pytest.mark.requires_capability("retrieval")
def test_run_now_on_a_datasource_scheduler_during_indexing_is_rejected(
    indexing_git_faq_datasource, personal_scheduler, scheduler_utils, datasource_utils
):
    # @case add-an-on-demand-run-now_TC_010
    scheduler = personal_scheduler("datasource", indexing_git_faq_datasource.id)

    assert_that(
        datasource_utils.get_datasource(indexing_git_faq_datasource.id).status,
        is_in([DataSourceStatus.IN_PROGRESS, DataSourceStatus.FETCHING]),
        "The datasource index must still be building when Run now is sent.",
    )

    outcome = scheduler_utils.try_run_scheduler(scheduler.id)

    assert_that(
        outcome,
        has_properties(status_code=409, error_message=DATASOURCE_BEING_INDEXED),
        "Run now on a datasource that is still indexing must be rejected with 409.",
    )
    assert_that(
        scheduler_utils.list_runs(scheduler.id),
        empty(),
        "A rejected Run now must create no run.",
    )
