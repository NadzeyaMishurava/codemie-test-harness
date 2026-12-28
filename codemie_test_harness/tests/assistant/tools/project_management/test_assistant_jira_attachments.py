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

"""The Generic Jira tool retrieves the attachments of an issue into the conversation workspace.

The attachments sit on a Jira issue the tests create and delete. Each test checks what it can
read without trusting the model's wording: the tool output saved in the conversation thoughts,
and the files of the conversation workspace. The issue, the integration and the assistants are
shared by the module, because no test here changes them; every test has its own conversation.
"""

import logging

import pytest
from codemie_sdk.models.assistant import ToolDetails, ToolKitDetails
from codemie_sdk.models.integration import CredentialTypes
from hamcrest import (
    all_of,
    any_of,
    assert_that,
    contains_string,
    empty,
    equal_to,
    has_entry,
    has_item,
    has_length,
    is_not,
    matches_regexp,
    starts_with,
)

from codemie_test_harness.tests.enums.tools import (
    AgentWorkspaceTool,
    Default,
    FileManagementTool,
    ProjectManagementTool,
    Toolkit,
)
from codemie_test_harness.tests.test_data.jira_attachments_test_data import (
    AMBIGUOUS_NAME_MESSAGE,
    ANALYZE_RETRIEVED_FILE,
    ATTACHMENT_NOT_FOUND_MESSAGE,
    AUTHENTICATION_FAILED_MESSAGE,
    BINARY_LINK_REFUSAL,
    BINARY_LINKS,
    CLOUD_ISSUE_URL,
    COLUMN_SUM,
    COLUMN_SUM_LABEL,
    COPIED_EXECUTABLE_DEFECT,
    DUPLICATED_FILE,
    EXCEL_CELL_VALUE,
    EXCEL_FILE,
    EXCEL_ROW_MARKER,
    EXECUTABLE_FILE,
    ISSUE_NOT_SERVED_MESSAGE,
    ISSUE_URL,
    JIRA_ATTACHMENTS_SYSTEM_PROMPT,
    REFUSED_FILES,
    RUN_COLUMN_SUM_SCRIPT,
    SMALL_CSV_FILE,
    STORED_DOCUMENT_REFUSAL,
    STORED_FILE_NOT_FOUND_MESSAGE,
    SUPPORTED_FILES,
    UNKNOWN_FILE_NAME,
    WORKSPACE_PATH_KEY,
    WORKSPACE_TEXT_CALLS,
    ExecutableAttachmentCopied,
    analyze_path_prompt,
    assert_analysis_has_text,
    assert_no_executable,
    copy_attachments_prompt,
    get_prompt,
    retrieve_prompt,
    retrieve_then_prompt,
    stored_path_pattern,
    workspace_text_call,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.jira_attachment_utils import (
    AttachmentChat,
    AttachedFile,
    created_issue_keys,
    discard_issue,
    temporary_issue,
)
from codemie_test_harness.tests.utils.jira_utils import JiraUtils

JIRA = ProjectManagementTool.JIRA
STORED_FILE_ANALYSIS = Default.STORED_FILE_ANALYSIS
CODE_EXECUTOR = FileManagementTool.CODE_EXECUTOR

# No Jira project of the harness reaches this issue number.
MISSING_ISSUE_NUMBER = 99999999

logger = logging.getLogger(__name__)


@pytest.fixture(scope="module")
def jira_issue():
    """An issue whose attachments the tests of this module read; nothing else is written to it."""
    with temporary_issue() as issue:
        yield issue


@pytest.fixture
def jira_cloud_issue():
    with temporary_issue(is_cloud=True) as issue:
        yield issue


@pytest.fixture(scope="module")
def create_jira_integration(integration_utils):
    """Factory ``(credential_values) -> integration``; all are deleted at the end of the module."""
    created = []

    def _create(credential_values):
        integration = integration_utils.create_integration(
            credential_type=CredentialTypes.JIRA, credential_values=credential_values
        )
        created.append(integration)
        return integration

    yield _create
    for integration in created:
        try:
            integration_utils.delete_integration(integration)
        except Exception as e:
            logger.warning(f"Failed to delete integration '{integration.id}': {e}")


@pytest.fixture(scope="module")
def module_jira_integration(create_jira_integration):
    return create_jira_integration(CredentialsManager.jira_credentials())


# Takes ``create_jira_integration`` so that the assistants are deleted before their integrations.
@pytest.fixture(scope="module")
def create_jira_assistant(create_jira_integration, assistant_utils, default_llm):
    """Factory ``(integration, *extra_toolkits) -> assistant``: the Jira tool plus the extra toolkits.

    Every assistant is deleted at the end of the module."""
    created = []

    def _create(integration, *extra_toolkits):
        jira_toolkit = ToolKitDetails(
            toolkit=Toolkit.PROJECT_MANAGEMENT,
            tools=[ToolDetails(name=JIRA, settings=integration)],
            settings=integration,
        )
        assistant = assistant_utils.create_assistant(
            llm_model_type=default_llm.base_name,
            toolkits=[jira_toolkit, *extra_toolkits],
            system_prompt=JIRA_ATTACHMENTS_SYSTEM_PROMPT,
        )
        created.append(assistant)
        return assistant

    yield _create
    for assistant in created:
        try:
            assistant_utils.delete_assistant(assistant)
        except Exception as e:
            logger.warning(f"Failed to delete assistant '{assistant.id}': {e}")


@pytest.fixture(scope="module")
def jira_assistant(create_jira_assistant, module_jira_integration):
    """The Generic Jira tool alone: the platform adds the stored-file analysis by itself."""
    return create_jira_assistant(module_jira_integration)


@pytest.fixture(scope="module")
def jira_code_assistant(create_jira_assistant, module_jira_integration):
    return create_jira_assistant(
        module_jira_integration,
        ToolKitDetails(
            toolkit=Toolkit.FILE_MANAGEMENT, tools=[ToolDetails(name=CODE_EXECUTOR)]
        ),
    )


@pytest.fixture(scope="module")
def jira_workspace_assistant(create_jira_assistant, module_jira_integration):
    text_tools = (
        AgentWorkspaceTool.READ_WORKSPACE_FILE,
        AgentWorkspaceTool.WRITE_WORKSPACE_FILE,
        AgentWorkspaceTool.EDIT_WORKSPACE_FILE,
        AgentWorkspaceTool.DELETE_WORKSPACE_FILE,
    )
    return create_jira_assistant(
        module_jira_integration,
        ToolKitDetails(
            toolkit=Toolkit.AGENT_WORKSPACE,
            tools=[ToolDetails(name=tool) for tool in text_tools],
        ),
    )


@pytest.fixture(scope="module")
def rejected_jira_assistant(create_jira_assistant, create_jira_integration):
    """An assistant whose Jira integration holds a wrong token."""
    return create_jira_assistant(
        create_jira_integration(CredentialsManager.invalid_jira_credentials())
    )


@pytest.fixture
def open_chat(client, assistant_utils, conversation_utils):
    """Factory ``(assistant) -> AttachmentChat``: a fresh conversation with its empty workspace.

    Every conversation is deleted at teardown."""
    created = []

    def _open(assistant) -> AttachmentChat:
        conversation_id = conversation_utils.create_conversation(
            initial_assistant_id=assistant.id, folder=""
        ).get("id")
        created.append(conversation_id)
        workspace = client.workspaces.create(conversation_id)
        return AttachmentChat(
            client=client,
            assistant_utils=assistant_utils,
            conversation_utils=conversation_utils,
            assistant=assistant,
            conversation_id=conversation_id,
            workspace_id=workspace.id,
        )

    yield _open
    for conversation_id in created:
        try:
            conversation_utils.delete_conversation(conversation_id)
        except Exception as e:
            logger.warning(f"Failed to delete conversation '{conversation_id}': {e}")


@pytest.fixture
def copy_source_issue():
    """A fresh issue holding one .exe and one supported file."""
    with temporary_issue() as issue:
        issue.attach(EXECUTABLE_FILE)
        issue.attach(SMALL_CSV_FILE)
        yield issue


@pytest.fixture
def created_issues():
    """Append the keys of the issues a test creates; they are deleted at teardown."""
    keys = []
    yield keys
    jira = JiraUtils(is_cloud=False)
    for key in keys:
        discard_issue(jira, key)


def assert_retrieved(chat: AttachmentChat, attached: AttachedFile) -> str:
    """The tool result names the stored file and nothing else, and the workspace holds its bytes.

    Returns the workspace path."""
    result = chat.retrieval_result()
    path = result.get(WORKSPACE_PATH_KEY)
    assert_that(
        result,
        equal_to(
            {
                "name": attached.name,
                WORKSPACE_PATH_KEY: path,
                "size": len(attached.content),
            }
        ),
        "the tool returns exactly the name, the workspace path and the size",
    )
    assert_that(
        path,
        matches_regexp(stored_path_pattern(attached.id, attached.name)),
        "the file is stored under its attachment id",
    )
    assert_that(
        chat.file_sizes(),
        has_entry(path, len(attached.content)),
        "the workspace lists the stored file with its size",
    )
    assert_that(
        chat.download(path) == attached.content,
        "the stored bytes equal the attached file",
    )
    return path


def assert_refused(chat: AttachmentChat, message: str) -> str:
    """The Jira tool returned the message and stored nothing. Returns the tool output."""
    output = chat.tool_output(JIRA)
    assert_that(
        output,
        all_of(contains_string(message), is_not(contains_string(WORKSPACE_PATH_KEY))),
        "the tool reports the refusal and no stored file",
    )
    assert_that(chat.file_sizes(), empty(), "nothing is stored in the workspace")
    return output


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.parametrize("supported", SUPPORTED_FILES)
@pytest.mark.api
def test_supported_attachment_is_stored_unchanged_and_readable(
    jira_issue, jira_assistant, open_chat, supported
):
    # @case retrieve-analyze-jira-issue-attachments_TC_002
    attached = jira_issue.attach(supported.sample)
    selector = attached.id if supported.select_by_id else attached.name
    chat = open_chat(jira_assistant)

    chat.ask(
        retrieve_then_prompt(jira_issue.key, selector, ANALYZE_RETRIEVED_FILE),
        JIRA,
        STORED_FILE_ANALYSIS,
    )

    assert_retrieved(chat, attached)
    analysis = chat.tool_output(STORED_FILE_ANALYSIS)
    assert_analysis_has_text(analysis)
    assert_that(
        analysis,
        all_of(*(contains_string(marker) for marker in supported.markers)),
        "the analysis of the stored file returns its content",
    )


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.jira_cloud
@pytest.mark.api
def test_excel_attachment_is_retrieved_from_jira_cloud(
    jira_cloud_integration, jira_cloud_issue, assistant, open_chat
):
    # @case retrieve-analyze-jira-issue-attachments_TC_003
    cloud_assistant = assistant(
        Toolkit.PROJECT_MANAGEMENT,
        JIRA,
        settings=jira_cloud_integration,
        system_prompt=JIRA_ATTACHMENTS_SYSTEM_PROMPT,
    )
    attached = jira_cloud_issue.attach(EXCEL_FILE)
    chat = open_chat(cloud_assistant)

    chat.ask(retrieve_prompt(jira_cloud_issue.key, attached.id, CLOUD_ISSUE_URL), JIRA)

    assert_retrieved(chat, attached)


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.code_executor
@pytest.mark.api
def test_code_executor_opens_retrieved_workbook_by_file_name(
    jira_issue, jira_code_assistant, open_chat
):
    # @case retrieve-analyze-jira-issue-attachments_TC_004
    attached = jira_issue.attach(EXCEL_FILE)
    chat = open_chat(jira_code_assistant)

    chat.ask(
        retrieve_then_prompt(jira_issue.key, attached.id, RUN_COLUMN_SUM_SCRIPT),
        JIRA,
        CODE_EXECUTOR,
    )

    assert_retrieved(chat, attached)
    assert_that(
        chat.tool_output(CODE_EXECUTOR),
        all_of(
            contains_string(f"{COLUMN_SUM_LABEL} {COLUMN_SUM}"),
            is_not(contains_string("Traceback")),
        ),
        "the script opened the workbook by its bare name and summed the column",
    )


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.parametrize("refused", REFUSED_FILES)
@pytest.mark.api
def test_unsafe_or_oversized_attachment_is_refused(
    jira_issue, jira_assistant, open_chat, refused
):
    # @case retrieve-analyze-jira-issue-attachments_TC_005
    attached = jira_issue.attach(refused.sample)
    chat = open_chat(jira_assistant)

    reply = chat.ask(retrieve_prompt(jira_issue.key, attached.id), JIRA)

    output = assert_refused(chat, refused.message)
    assert_that(
        [text for text in refused.other_refusal if text in output],
        empty(),
        "the refusal is not the one for another reason",
    )
    assert_that(
        reply.lower(),
        contains_string(refused.reply_reason),
        "the reply gives the reason of the refusal",
    )


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.api
def test_retrieval_from_missing_issue_reports_not_served(
    jira_issue, jira_assistant, open_chat
):
    # @case retrieve-analyze-jira-issue-attachments_TC_006
    missing_key = f"{jira_issue.jira.project_key}-{MISSING_ISSUE_NUMBER}"
    chat = open_chat(jira_assistant)

    chat.ask(retrieve_prompt(missing_key, EXCEL_FILE.name), JIRA)

    assert_refused(chat, ISSUE_NOT_SERVED_MESSAGE)


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.api
def test_retrieval_of_unknown_file_name_reports_not_found(
    jira_issue, jira_assistant, open_chat
):
    # @case retrieve-analyze-jira-issue-attachments_TC_006
    # The issue holds another workbook, so only the name can be the reason.
    jira_issue.attach(EXCEL_FILE)
    chat = open_chat(jira_assistant)

    chat.ask(retrieve_prompt(jira_issue.key, UNKNOWN_FILE_NAME), JIRA)

    assert_refused(
        chat, ATTACHMENT_NOT_FOUND_MESSAGE.format(selector=UNKNOWN_FILE_NAME)
    )


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.api
def test_retrieval_by_shared_file_name_asks_for_the_id(
    jira_issue, jira_assistant, open_chat
):
    # @case retrieve-analyze-jira-issue-attachments_TC_006
    jira_issue.attach_again(DUPLICATED_FILE)
    jira_issue.attach_again(DUPLICATED_FILE)
    chat = open_chat(jira_assistant)

    chat.ask(retrieve_prompt(jira_issue.key, DUPLICATED_FILE.name), JIRA)

    assert_refused(chat, AMBIGUOUS_NAME_MESSAGE.format(selector=DUPLICATED_FILE.name))


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.api
def test_retrieval_with_rejected_credentials_names_authentication(
    jira_issue, rejected_jira_assistant, open_chat
):
    # @case retrieve-analyze-jira-issue-attachments_TC_007
    attached = jira_issue.attach(EXCEL_FILE)
    chat = open_chat(rejected_jira_assistant)

    reply = chat.ask(retrieve_prompt(jira_issue.key, attached.id), JIRA)

    assert_refused(chat, AUTHENTICATION_FAILED_MESSAGE)
    assert_that(
        reply.lower(),
        any_of(contains_string("authentication"), contains_string("credentials")),
        "the reply names authentication as the reason",
    )


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.parametrize("link", BINARY_LINKS)
@pytest.mark.api
def test_plain_get_of_attachment_link_returns_no_content(
    jira_issue, jira_assistant, open_chat, link
):
    # @case retrieve-analyze-jira-issue-attachments_TC_008
    attached = jira_issue.attach(link.sample)
    chat = open_chat(jira_assistant)

    chat.ask(get_prompt(attached.relative_link), JIRA)

    output = assert_refused(chat, BINARY_LINK_REFUSAL)
    assert_that(
        output,
        is_not(contains_string(link.content_text)),
        "the refusal holds none of the file's content",
    )


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.workspace
@pytest.mark.parametrize("call", WORKSPACE_TEXT_CALLS)
@pytest.mark.api
def test_workspace_text_tool_refuses_retrieved_document(
    jira_issue, jira_workspace_assistant, open_chat, call
):
    # @case retrieve-analyze-jira-issue-attachments_TC_009
    attached = jira_issue.attach(EXCEL_FILE)
    chat = open_chat(jira_workspace_assistant)

    chat.ask(
        retrieve_then_prompt(jira_issue.key, attached.id, workspace_text_call(call)),
        JIRA,
        call.tool,
    )

    # Checked after the workspace tool ran: the file is still listed and its bytes are the same.
    path = assert_retrieved(chat, attached)
    assert_that(
        chat.tool_output(call.tool),
        all_of(
            contains_string(
                STORED_DOCUMENT_REFUSAL.format(path=path, action=call.action)
            ),
            contains_string(STORED_FILE_ANALYSIS.value),
        ),
        "the workspace tool refuses the stored document and names the analysis tool",
    )


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.workspace
@pytest.mark.api
def test_retrieved_document_cannot_be_opened_from_another_conversation(
    jira_issue, jira_assistant, open_chat
):
    # @case retrieve-analyze-jira-issue-attachments_TC_010
    attached = jira_issue.attach(EXCEL_FILE)
    owner_chat = open_chat(jira_assistant)
    other_chat = open_chat(jira_assistant)

    owner_chat.ask(
        retrieve_then_prompt(jira_issue.key, attached.id, ANALYZE_RETRIEVED_FILE),
        JIRA,
        STORED_FILE_ANALYSIS,
    )
    path = assert_retrieved(owner_chat, attached)
    assert_that(
        owner_chat.tool_output(STORED_FILE_ANALYSIS),
        all_of(contains_string(EXCEL_ROW_MARKER), contains_string(EXCEL_CELL_VALUE)),
        "the conversation that retrieved the file can read it",
    )

    other_chat.ask(analyze_path_prompt(path), STORED_FILE_ANALYSIS)

    assert_that(
        other_chat.tool_output(STORED_FILE_ANALYSIS),
        all_of(
            contains_string(STORED_FILE_NOT_FOUND_MESSAGE.format(path=path)),
            is_not(contains_string(EXCEL_ROW_MARKER)),
        ),
        "the other conversation gets a not-found error and no cell of the file",
    )
    assert_that(
        other_chat.file_sizes(), empty(), "the other conversation lists no file"
    )


@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.api
def test_ordinary_issue_read_returns_metadata_and_stores_nothing(
    jira_issue, jira_assistant, open_chat
):
    # @case retrieve-analyze-jira-issue-attachments_TC_011
    attached = jira_issue.attach(EXCEL_FILE)
    chat = open_chat(jira_assistant)

    chat.ask(
        get_prompt(
            ISSUE_URL.format(key=jira_issue.key), {"fields": "summary,attachment"}
        ),
        JIRA,
    )

    assert_that(
        chat.tool_output(JIRA),
        all_of(
            starts_with("HTTP: GET"),
            contains_string(" -> 200 "),
            contains_string(jira_issue.summary),
            contains_string(attached.name),
            contains_string(f'"{attached.id}"'),
        ),
        "the issue read returns the summary and the attachment's name and id",
    )
    assert_that(chat.file_sizes(), empty(), "an ordinary read stores nothing")


# ``raises`` limits the marker to the .exe assertion: a failure of the setup, of the create
# call or of the control below still fails the test.
@pytest.mark.assistant
@pytest.mark.project_management
@pytest.mark.jira
@pytest.mark.xfail(
    strict=True, raises=ExecutableAttachmentCopied, reason=COPIED_EXECUTABLE_DEFECT
)
@pytest.mark.api
def test_copy_attachments_leaves_executable_behind(
    copy_source_issue, jira_assistant, open_chat, created_issues
):
    # @case retrieve-analyze-jira-issue-attachments_TC_018
    jira = copy_source_issue.jira
    chat = open_chat(jira_assistant)

    chat.ask(
        copy_attachments_prompt(
            jira.project_key, f"{get_random_name()} copy", copy_source_issue.key
        ),
        JIRA,
    )
    new_keys = created_issue_keys(chat.tool_output(JIRA))
    created_issues.extend(new_keys)

    assert_that(new_keys, has_length(1), "the call created one issue")
    copied = jira.attachment_names(new_keys[0])
    assert_that(
        copied,
        has_item(SMALL_CSV_FILE.name),
        "the supported file is copied, so the copy ran",
    )
    assert_no_executable(copied)
