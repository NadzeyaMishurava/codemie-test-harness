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

import json

import pytest
from codemie_sdk.models.workflow import ExecutionStatus
from codemie_sdk.models.workflow_state import WorkflowExecutionStatusEnum
from hamcrest import (
    assert_that,
    contains_string,
    empty,
    equal_to,
    greater_than,
    has_entry,
    has_length,
    is_not,
    matches_regexp,
)

from codemie_test_harness.tests.enums.environment import Environment
from codemie_test_harness.tests.enums.tools import FileManagementTool, ResearchToolName
from codemie_test_harness.tests.test_data.code_executor_security_test_data import (
    SECURITY_VALIDATION_ERROR,
    TOJSON_SCRIPT,
    injected_data,
    located_violation_pattern,
)
from codemie_test_harness.tests.test_data.workflow_user_input_test_data import (
    CLASSIFY_SCRIPT,
    CLASSIFY_STATE,
    CODE_EXECUTOR_RUN_TIMEOUT,
    DERIVED_OUTPUT,
    JSON_FIELD,
    JSON_FIELD_VALUE,
    LENGTH_FIELD,
    LONG_BRANCH_SCRIPT,
    LONG_BRANCH_STATE,
    LONG_OUTPUT,
    LONG_PROMPT,
    OVERSIZED_INPUT_ERROR,
    READ_JSON_SCRIPT,
    REPORT_USER_INPUT_SCRIPT,
    SHORT_BRANCH_SCRIPT,
    SHORT_BRANCH_STATE,
    SHORT_OUTPUT,
    SHORT_PROMPT,
    UNSUPPORTED_TOOL_ERROR,
    USER_INPUT_MAX_BYTES,
    USER_INPUT_UNSET_OUTPUT,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.utils.yaml_utils import (
    StateModel,
    ToolModel,
    WorkflowYamlModel,
)

# These tests create workflows and start runs, so they are allowed only on the
# approved preview stand. Any other stand (including OSS preview and unrecognized
# domains) is treated as unsafe.
WRITE_TESTS_ONLY_ON_PREVIEW = pytest.mark.skipif(
    EnvironmentResolver.get_environment() != Environment.PREVIEW,
    reason="Write tests run only on the approved preview environment",
)


@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.code_executor
@pytest.mark.api
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Skipping this tests on sandbox environments",
)
def test_workflow_with_code_executor_tool_node(workflow_with_tool, workflow_utils):
    """A bare Code Executor tool node (no assistant) runs hardcoded code and returns its stdout."""
    tool_and_state_name = get_random_name()
    test_workflow = workflow_with_tool(
        tool_and_state_name,
        FileManagementTool.CODE_EXECUTOR,
        tool_args={"code": "print(21 * 2)"},
    )
    response = workflow_utils.execute_workflow_without_prompt_modification(
        test_workflow.id, tool_and_state_name, user_input=json.dumps({})
    )
    assert_that(response, contains_string("42"))


# @case tokenless-code-executor-workflow-state_TC_001
@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.code_executor
@pytest.mark.api
@WRITE_TESTS_ONLY_ON_PREVIEW
def test_workflow_code_executor_tool_node_reads_json_prompt_from_user_input(
    workflow_with_tool, workflow_utils
):
    """A tokenless Code Executor state (no assistant) reads the JSON prompt from USER_INPUT."""
    tool_and_state_name = get_random_name()
    test_workflow = workflow_with_tool(
        tool_and_state_name,
        FileManagementTool.CODE_EXECUTOR,
        tool_args={"code": READ_JSON_SCRIPT},
        pass_user_input=True,
    )
    response = workflow_utils.execute_workflow_without_prompt_modification(
        test_workflow.id,
        tool_and_state_name,
        user_input=json.dumps({JSON_FIELD: JSON_FIELD_VALUE}),
    )
    assert_that(
        response,
        contains_string(DERIVED_OUTPUT),
        "The state output is the value the script derived from the JSON prompt",
    )


def _classify_workflow() -> WorkflowYamlModel:
    """Tool states only: classify the prompt, then run the branch its output selects."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        tools=[
            ToolModel(
                id=CLASSIFY_STATE,
                tool=FileManagementTool.CODE_EXECUTOR.value,
                tool_args={"code": CLASSIFY_SCRIPT},
                pass_user_input=True,
            ),
            ToolModel(
                id=LONG_BRANCH_STATE,
                tool=FileManagementTool.CODE_EXECUTOR.value,
                tool_args={"code": LONG_BRANCH_SCRIPT},
            ),
            ToolModel(
                id=SHORT_BRANCH_STATE,
                tool=FileManagementTool.CODE_EXECUTOR.value,
                tool_args={"code": SHORT_BRANCH_SCRIPT},
            ),
        ],
        states=[
            StateModel(
                id=CLASSIFY_STATE,
                tool_id=CLASSIFY_STATE,
                next={
                    "condition": {
                        "expression": f"output == '{LONG_OUTPUT}'",
                        "then": LONG_BRANCH_STATE,
                        "otherwise": SHORT_BRANCH_STATE,
                    }
                },
            ),
            StateModel(
                id=LONG_BRANCH_STATE,
                tool_id=LONG_BRANCH_STATE,
                next={"state_id": "end"},
            ),
            StateModel(
                id=SHORT_BRANCH_STATE,
                tool_id=SHORT_BRANCH_STATE,
                next={"state_id": "end"},
            ),
        ],
    )


# @case tokenless-code-executor-workflow-state_TC_002
@pytest.mark.parametrize(
    "prompt, expected_output, taken_branch, skipped_branch",
    [
        pytest.param(
            LONG_PROMPT,
            LONG_OUTPUT,
            LONG_BRANCH_STATE,
            SHORT_BRANCH_STATE,
            id="long_prompt",
        ),
        pytest.param(
            SHORT_PROMPT,
            SHORT_OUTPUT,
            SHORT_BRANCH_STATE,
            LONG_BRANCH_STATE,
            id="short_prompt",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.code_executor
@pytest.mark.api
@WRITE_TESTS_ONLY_ON_PREVIEW
def test_workflow_code_executor_output_routes_by_condition(
    workflow_utils,
    yaml_workflow,
    prompt,
    expected_output,
    taken_branch,
    skipped_branch,
):
    """The tokenless step's output drives the condition: only the matching branch state runs."""
    workflow = yaml_workflow(_classify_workflow())

    execution_id = workflow_utils.start_execution(workflow.id, prompt)
    execution = workflow_utils.wait_for_execution_to_stop(
        workflow.id, execution_id, timeout=CODE_EXECUTOR_RUN_TIMEOUT
    )

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    classify_rows = workflow_utils.get_state_rows(
        workflow.id, execution_id, CLASSIFY_STATE
    )
    assert_that(classify_rows, has_length(1))
    assert_that(
        workflow_utils.get_state_row_output(
            workflow.id, execution_id, classify_rows[0].id
        ),
        contains_string(expected_output),
        f"The first state classifies a {len(prompt)}-character prompt",
    )
    assert_that(
        workflow_utils.get_state_row_output_as_dict(
            workflow.id, execution_id, classify_rows[0].id
        ),
        has_entry(LENGTH_FIELD, len(prompt)),
        "The script received the whole submitted prompt",
    )
    assert_that(
        workflow_utils.get_state_rows(workflow.id, execution_id, taken_branch),
        has_length(1),
        f"The condition routes to '{taken_branch}'",
    )
    assert_that(
        workflow_utils.get_state_rows(workflow.id, execution_id, skipped_branch),
        empty(),
        f"The other branch '{skipped_branch}' never starts",
    )


# @case tokenless-code-executor-workflow-state_TC_003
@pytest.mark.parametrize(
    "pass_user_input",
    [
        pytest.param(None, id="flag_omitted"),
        pytest.param(False, id="flag_false"),
    ],
)
@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.code_executor
@pytest.mark.api
@WRITE_TESTS_ONLY_ON_PREVIEW
def test_workflow_code_executor_tool_node_without_pass_user_input_has_no_user_input(
    workflow_with_tool, workflow_utils, pass_user_input
):
    """Without pass_user_input the prompt is not injected: the script sees no USER_INPUT."""
    tool_and_state_name = get_random_name()
    test_workflow = workflow_with_tool(
        tool_and_state_name,
        FileManagementTool.CODE_EXECUTOR,
        tool_args={"code": REPORT_USER_INPUT_SCRIPT},
        pass_user_input=pass_user_input,
    )
    response = workflow_utils.execute_workflow_without_prompt_modification(
        test_workflow.id,
        tool_and_state_name,
        user_input=json.dumps({JSON_FIELD: JSON_FIELD_VALUE}),
        timeout=CODE_EXECUTOR_RUN_TIMEOUT,
    )
    assert_that(
        response,
        contains_string(USER_INPUT_UNSET_OUTPUT),
        "The script reports USER_INPUT as not set",
    )


def _single_tool_state_workflow(tool_name, tool_args, retry_policy=None):
    """``(workflow yaml, state id)`` of one tool state that asks for the run's user input.

    ``retry_policy`` is the state's own retry policy; unset keeps the workflow default.
    """
    state_id = get_random_name()
    workflow_yaml = WorkflowYamlModel(
        enable_summarization_node=False,
        tools=[
            ToolModel(
                id=state_id,
                tool=tool_name,
                tool_args=tool_args,
                pass_user_input=True,
            )
        ],
        states=[
            StateModel(
                id=state_id,
                tool_id=state_id,
                next={"state_id": "end"},
                retry_policy=retry_policy,
            )
        ],
    )
    return workflow_yaml, state_id


# @case tokenless-code-executor-workflow-state_TC_005
@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.code_executor
@pytest.mark.api
@WRITE_TESTS_ONLY_ON_PREVIEW
def test_workflow_code_executor_rejects_prompt_over_size_limit_without_echoing_it(
    workflow_utils, yaml_workflow
):
    """A prompt over 32768 bytes fails the step; the error names the limit, never the prompt."""
    marker = get_random_name()
    prompt = f"{marker} " * (USER_INPUT_MAX_BYTES // (len(marker) + 1) + 2)
    assert_that(
        len(prompt.encode("utf-8")),
        greater_than(USER_INPUT_MAX_BYTES),
        "The prompt is over the limit",
    )
    workflow_yaml, state_id = _single_tool_state_workflow(
        FileManagementTool.CODE_EXECUTOR.value,
        {"code": REPORT_USER_INPUT_SCRIPT},
        # A deterministic validation error should not be retried: one attempt fails the run at once.
        retry_policy={"max_attempts": 1},
    )
    workflow = yaml_workflow(workflow_yaml)

    execution_id = workflow_utils.start_execution(workflow.id, prompt)
    # A timeout reports the last execution status and each state's output (cut short).
    execution = workflow_utils.wait_for_execution_to_stop_or_describe(
        workflow.id, execution_id
    )

    assert_that(execution.status, equal_to(ExecutionStatus.FAILED))
    rows = workflow_utils.get_state_rows(workflow.id, execution_id, state_id)
    assert_that(rows, has_length(1))
    assert_that(rows[0].status, equal_to(WorkflowExecutionStatusEnum.FAILED))
    error = workflow_utils.get_state_row_output(workflow.id, execution_id, rows[0].id)
    assert_that(
        error,
        contains_string(OVERSIZED_INPUT_ERROR),
        "The failure names the byte limit",
    )
    assert_that(error, is_not(contains_string(marker)), "The prompt is never echoed")


# @case tokenless-code-executor-workflow-state_TC_006
@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.research
@pytest.mark.api
@WRITE_TESTS_ONLY_ON_PREVIEW
def test_workflow_tool_without_user_input_field_fails_on_pass_user_input(
    workflow_utils, yaml_workflow
):
    """pass_user_input on a tool that has no user_input field fails the state and never echoes the prompt."""
    marker = get_random_name()
    workflow_yaml, state_id = _single_tool_state_workflow(
        ResearchToolName.GOOGLE_SEARCH.value,
        {"query": "AI trends 2024"},
        # A deterministic validation error should not be retried: one attempt fails the run at once.
        retry_policy={"max_attempts": 1},
    )
    workflow = yaml_workflow(workflow_yaml)

    execution_id = workflow_utils.start_execution(workflow.id, marker)
    execution = workflow_utils.wait_for_execution_to_stop(workflow.id, execution_id)

    assert_that(execution.status, equal_to(ExecutionStatus.FAILED))
    rows = workflow_utils.get_state_rows(workflow.id, execution_id, state_id)
    assert_that(rows, has_length(1))
    assert_that(rows[0].status, equal_to(WorkflowExecutionStatusEnum.FAILED))
    error = workflow_utils.get_state_row_output(workflow.id, execution_id, rows[0].id)
    assert_that(
        error,
        contains_string(
            f"Tool '{ResearchToolName.GOOGLE_SEARCH.value}' {UNSUPPORTED_TOOL_ERROR}"
        ),
        "The failure says the tool does not support pass_user_input",
    )
    assert_that(error, is_not(contains_string(marker)), "The prompt is never echoed")


# @case code-executor-security-validation-scans_TC_001
@pytest.mark.parametrize(
    "payload, author_code",
    [
        pytest.param('subprocess.run("ls")', "", id="injected-subprocess-run"),
        pytest.param("eval(", "", id="injected-eval"),
        pytest.param("exec(", "", id="injected-exec"),
        pytest.param("os.environ[", "", id="injected-os-environ"),
        pytest.param("requests.get", "", id="injected-requests-get"),
        pytest.param("__builtins__", "", id="injected-builtins"),
        # A double-quoted docstring is not stripped like a ''' block or a # comment, so
        # its text reached the regexes and blocked the run before string content was masked.
        pytest.param(
            "",
            '"""subprocess.run(["ls"])"""\n',
            id="author-docstring-restricted-text",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.code_executor
@pytest.mark.api
def test_workflow_code_executor_runs_restricted_text_injected_through_tojson(
    workflow_utils, yaml_workflow, payload, author_code
):
    """Restricted-policy text inside a string literal or a docstring is not a violation: the state runs."""
    data = injected_data(payload)
    workflow_yaml, state_id = _single_tool_state_workflow(
        FileManagementTool.CODE_EXECUTOR.value,
        {"code": TOJSON_SCRIPT + author_code},
        retry_policy={"max_attempts": 1},
    )
    workflow = yaml_workflow(workflow_yaml)

    execution_id = workflow_utils.start_execution(workflow.id, data.prompt)
    execution = workflow_utils.wait_for_execution_to_stop(
        workflow.id, execution_id, timeout=CODE_EXECUTOR_RUN_TIMEOUT
    )

    assert_that(execution.status, equal_to(ExecutionStatus.SUCCEEDED))
    rows = workflow_utils.get_state_rows(workflow.id, execution_id, state_id)
    assert_that(rows, has_length(1))
    assert_that(rows[0].status, equal_to(WorkflowExecutionStatusEnum.SUCCEEDED))
    assert_that(
        workflow_utils.get_state_row_output(workflow.id, execution_id, rows[0].id),
        contains_string(data.text),
        "The script printed the injected text it parsed from the rendered literal",
    )


# @case code-executor-security-validation-scans_TC_001
@pytest.mark.parametrize(
    "author_code, fragment_pattern",
    [
        pytest.param(
            'subprocess.run(["ls"])\n',
            r"subprocess\.run",
            id="real-subprocess-run-blocked",
        ),
        pytest.param('exec("1")\n', r"exec\(", id="real-exec-blocked"),
        pytest.param(
            "import pickle\n", r"import pickle", id="real-import-pickle-blocked"
        ),
        pytest.param(
            'x = "#"; os.system("ls")\n',
            r"os\.system\(",
            id="hash-in-string-hides-call",
        ),
    ],
)
@pytest.mark.workflow
@pytest.mark.direct_tool
@pytest.mark.code_executor
@pytest.mark.api
def test_workflow_code_executor_blocks_real_call_after_tojson_literal(
    workflow_utils, yaml_workflow, author_code, fragment_pattern
):
    """A real restricted call after the injected literal fails the state with a located violation."""
    data = injected_data()
    workflow_yaml, state_id = _single_tool_state_workflow(
        FileManagementTool.CODE_EXECUTOR.value,
        {"code": TOJSON_SCRIPT + author_code},
        # A deterministic policy denial should not be retried: one attempt fails the run at once.
        retry_policy={"max_attempts": 1},
    )
    workflow = yaml_workflow(workflow_yaml)

    execution_id = workflow_utils.start_execution(workflow.id, data.prompt)
    execution = workflow_utils.wait_for_execution_to_stop_or_describe(
        workflow.id, execution_id
    )

    assert_that(execution.status, equal_to(ExecutionStatus.FAILED))
    rows = workflow_utils.get_state_rows(workflow.id, execution_id, state_id)
    assert_that(rows, has_length(1))
    assert_that(rows[0].status, equal_to(WorkflowExecutionStatusEnum.FAILED))
    error = workflow_utils.get_state_row_output(workflow.id, execution_id, rows[0].id)
    assert_that(
        error,
        contains_string(SECURITY_VALIDATION_ERROR),
        "The failure is a security policy denial",
    )
    assert_that(
        error,
        matches_regexp(located_violation_pattern(fragment_pattern)),
        "The violation names the line, column and fragment of the author's call",
    )
    assert_that(
        error,
        is_not(contains_string(data.text)),
        "The script never ran, so the injected text was never printed",
    )
