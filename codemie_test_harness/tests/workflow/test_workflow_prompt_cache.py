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

"""``disable_cache`` on workflow execution and resume, for Claude prompt caching on Bedrock.

The execution's ``tokens_usage`` reports what the provider did: ``cache_creation_tokens``
is above 0 only when the agent's request carried a cache checkpoint. Every workflow gets a
run-unique system prompt over the provider's minimum cacheable length, so no earlier run's
cache or the platform's response cache can answer the request. Every run sends a unique
user input, so the platform's response cache never answers a repeated run of one workflow.

A ``disable_cache=true`` run is checked against a warm cache: enabled runs of the same
workflow go first until one reads its prefix from the cache, and each of several disabled runs
must then neither read nor write. A cold ``disable_cache=false`` run must write the cache.
"""

import uuid

import pytest
from codemie_sdk.models.workflow import ExecutionStatus
from hamcrest import assert_that, equal_to, greater_than, has_entries, only_contains

from codemie_test_harness.tests.test_data.llm_test_data import AWS_ENVS
from codemie_test_harness.tests.test_data.prompt_cache_test_data import (
    claude_agent_workflow,
    prompt_cache_test_data,
)
from codemie_test_harness.tests.utils.base_utils import call_until
from codemie_test_harness.tests.utils.env_resolver import get_environment

_SKIP_REASON = "Needs a Bedrock environment (AWS_ENVS in llm_test_data.py)"


# input_tokens > 0 shows the agent reached the provider rather than a response cache.
_NOT_CACHED = has_entries(
    input_tokens=greater_than(0), cache_creation_tokens=0, cached_tokens=0
)
_CACHED = has_entries(
    input_tokens=greater_than(0), cache_creation_tokens=greater_than(0)
)

# Bedrock keeps prompt caches per region and the model is served across regions, so an
# enabled run may miss a warm entry; warm-up runs repeat until one reads it.
_MAX_WARM_UP_RUNS = 4

# The region a run's agent lands in is not visible, so one disabled run can show 0 reads only
# because it reached a cold region. Every one of several disabled runs must show 0 reads: with
# about 4 in 10 requests landing cold, a flag that still allowed reads would pass all three
# about 6% of the time instead of 40%.
_DISABLED_RUNS = 3


def _start(workflow_utils, workflow, disable_cache: bool) -> str:
    return workflow_utils.start_execution_with_disable_cache(
        workflow.id, f"Request {uuid.uuid4()}", disable_cache=disable_cache
    )


def _wait_until_finished(workflow_utils, workflow, execution_id: str) -> dict:
    """Wait for the run to succeed; return its tokens_usage."""
    execution = workflow_utils.wait_for_execution_to_stop(
        workflow.id,
        execution_id,
        stop_statuses=workflow_utils.FINISHED_EXECUTION_STATUSES,
    )
    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    return workflow_utils.get_execution_tokens_usage(workflow.id, execution_id)


def _run(workflow_utils, workflow, disable_cache: bool) -> dict:
    """Run the workflow to the end with the execution's ``disable_cache``; return tokens_usage."""
    return _wait_until_finished(
        workflow_utils, workflow, _start(workflow_utils, workflow, disable_cache)
    )


def _run_with_resume(
    workflow_utils, workflow, start_disable_cache: bool, resume_disable_cache: bool
) -> dict:
    """Start a run that pauses before its agent, resume it, wait for the end; return tokens_usage."""
    execution_id = _start(workflow_utils, workflow, start_disable_cache)
    paused = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)
    assert_that(paused.status, equal_to(ExecutionStatus.INTERRUPTED))
    workflow_utils.resume_execution_with_disable_cache(
        workflow.id, execution_id, disable_cache=resume_disable_cache
    )
    return _wait_until_finished(workflow_utils, workflow, execution_id)


def _warm_up(run) -> None:
    """Repeat ``run()`` (an enabled run) until one reads the prefix from the cache."""
    usage = call_until(
        run, lambda tokens: bool(tokens.get("cached_tokens")), _MAX_WARM_UP_RUNS
    )
    assert_that(
        usage.get("cached_tokens", 0),
        greater_than(0),
        "control: with caching on, a run of the workflow must read its prefix from the cache",
    )


def _disabled_runs(run) -> list:
    """Call ``run()`` (a disabled run) ``_DISABLED_RUNS`` times; return each tokens_usage."""
    return [run() for _ in range(_DISABLED_RUNS)]


@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
@pytest.mark.workflow
@pytest.mark.llm
@pytest.mark.api
def test_workflow_execution_with_disable_cache_true_ignores_a_warm_cache(
    workflow_utils, yaml_workflow
):
    """An execution started with ``disable_cache=true`` neither reads a warm cache entry of
    its agent's prefix nor writes one (AC-6, workflow execution).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_009
    """
    workflow = yaml_workflow(claude_agent_workflow(prompt_cache_test_data()))
    _warm_up(lambda: _run(workflow_utils, workflow, disable_cache=False))

    assert_that(
        _disabled_runs(lambda: _run(workflow_utils, workflow, disable_cache=True)),
        only_contains(_NOT_CACHED),
        "executions started with disable_cache=true",
    )


@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
@pytest.mark.workflow
@pytest.mark.llm
@pytest.mark.api
def test_workflow_execution_with_disable_cache_false_writes_the_cache(
    workflow_utils, yaml_workflow
):
    """An execution started with ``disable_cache=false`` caches its agent's prefix
    (AC-6, workflow execution).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_009
    """
    workflow = yaml_workflow(claude_agent_workflow(prompt_cache_test_data()))

    assert_that(
        _run(workflow_utils, workflow, disable_cache=False),
        _CACHED,
        "an execution started with disable_cache=false",
    )


@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
@pytest.mark.workflow
@pytest.mark.llm
@pytest.mark.api
def test_resume_with_disable_cache_true_ignores_a_warm_cache_of_an_enabled_run(
    workflow_utils, yaml_workflow
):
    """Resuming with ``disable_cache=true`` a run started with caching on neither reads a
    warm cache entry nor writes one: the resume flag wins (AC-6, resume).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_005
    """
    workflow = yaml_workflow(
        claude_agent_workflow(prompt_cache_test_data(), interrupt_before=True)
    )
    _warm_up(
        lambda: _run_with_resume(
            workflow_utils,
            workflow,
            start_disable_cache=False,
            resume_disable_cache=False,
        )
    )

    assert_that(
        _disabled_runs(
            lambda: _run_with_resume(
                workflow_utils,
                workflow,
                start_disable_cache=False,
                resume_disable_cache=True,
            )
        ),
        only_contains(_NOT_CACHED),
        "runs started with disable_cache=false and resumed with disable_cache=true",
    )


@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
@pytest.mark.workflow
@pytest.mark.llm
@pytest.mark.api
def test_resume_with_disable_cache_false_writes_the_cache_of_a_disabled_run(
    workflow_utils, yaml_workflow
):
    """Resuming with ``disable_cache=false`` a run started with caching off caches the
    agent's prefix: the resume flag wins (AC-6, resume).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_005
    """
    workflow = yaml_workflow(
        claude_agent_workflow(prompt_cache_test_data(), interrupt_before=True)
    )

    assert_that(
        _run_with_resume(
            workflow_utils,
            workflow,
            start_disable_cache=True,
            resume_disable_cache=False,
        ),
        _CACHED,
        "a run started with disable_cache=true and resumed with disable_cache=false",
    )
