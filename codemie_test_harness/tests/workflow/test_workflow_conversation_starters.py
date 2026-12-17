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

"""API tests for workflow conversation starters: save, read back, chat data and limits."""

import logging

import pytest
from codemie_sdk.models.workflow import WorkflowMode, WorkflowUpdateRequest
from hamcrest import assert_that, contains_string, equal_to
from requests import HTTPError

from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.test_data.workflow_conversation_starters_test_data import (
    CREATED_STARTERS,
    EDITED_STARTERS,
    INVALID_STARTERS_PARAMS,
    LIMIT_STARTERS_SENT,
    LIMIT_STARTERS_STORED,
    NON_WRITER_STARTERS,
    OWNER_STARTERS,
    STORED_STARTERS,
    ConversationStartersDataFactory,
    InvalidStartersCase,
)
from codemie_test_harness.tests.utils.conversation_utils import ConversationUtils
from codemie_test_harness.tests.utils.workflow_utils import WorkflowUtils
from codemie_test_harness.tests.utils.yaml_utils import (
    AssistantModel,
    StateModel,
    WorkflowYamlModel,
    prepare_yaml_content,
)

logger = logging.getLogger(__name__)

STATE_NAME = "starters_state"


@pytest.fixture
def workflow_yaml(default_llm):
    assistant = AssistantModel(
        id=STATE_NAME,
        model=default_llm.base_name,
        system_prompt="You are helpful assistant",
    )
    state = StateModel(id=STATE_NAME, assistant_id=STATE_NAME)
    return prepare_yaml_content(
        WorkflowYamlModel(assistants=[assistant], states=[state]).model_dump(
            exclude_none=True
        )
    )


@pytest.fixture
def starters_workflow(workflow_utils, workflow_yaml):
    """Factory creating a workflow and returning the create response's saved workflow.

    Every workflow is deleted in teardown, with the harness account's chats of it. A test
    that deletes a workflow itself calls ``forget(workflow_id)`` so teardown skips it.
    """
    created_ids = []

    def _create(data, conversation_starters=None, shared=False):
        response, _ = workflow_utils.send_create_workflow_request(
            workflow_yaml=workflow_yaml,
            workflow_type=WorkflowMode.SEQUENTIAL,
            description=data.description,
            workflow_name=data.name,
            shared=shared,
            start_hint=data.start_hint,
            conversation_starters=conversation_starters,
        )
        created_ids.append(response["id"])
        return response

    _create.forget = created_ids.remove
    yield _create

    for workflow_id in created_ids:
        try:
            workflow_utils.delete_workflow(workflow_utils.get_workflow(workflow_id))
        except Exception as e:
            logger.warning(f"Failed to delete workflow {workflow_id}: {e}")


@pytest.fixture
def open_workflow_chat(conversation_utils):
    """Factory creating a harness-account chat with a workflow; every chat is deleted after."""
    chat_ids = []

    def _open(workflow_id):
        chat = conversation_utils.create_conversation(
            initial_assistant_id=workflow_id, is_workflow_conversation=True
        )
        chat_ids.append(chat["id"])
        return chat

    yield _open

    for chat_id in chat_ids:
        try:
            conversation_utils.delete_conversation(chat_id)
        except Exception as e:
            logger.warning(f"Failed to delete conversation {chat_id}: {e}")


@pytest.fixture
def owner_starters_workflow(starters_workflow, workflow_utils):
    """A workflow of the harness account holding OWNER_STARTERS."""
    created = starters_workflow(
        ConversationStartersDataFactory.create(), conversation_starters=OWNER_STARTERS
    )
    return workflow_utils.get_workflow(created["id"])


# @case add-configurable-conversation-starters-to_TC_001
@pytest.mark.workflow
@pytest.mark.prod_regression
@pytest.mark.api
def test_workflow_conversation_starters_saved_and_carried_in_chat_data(
    starters_workflow, open_workflow_chat, workflow_utils, conversation_utils
):
    data = ConversationStartersDataFactory.create()

    created = starters_workflow(data, conversation_starters=CREATED_STARTERS)

    assert_that(
        created["conversation_starters"],
        equal_to(STORED_STARTERS),
        "Create response must return the starters trimmed, in the order sent.",
    )
    workflow = workflow_utils.get_workflow(created["id"])
    assert_that(
        workflow.conversation_starters,
        equal_to(STORED_STARTERS),
        "GET by id must return the stored starters in order.",
    )
    assert_that(
        workflow.start_hint,
        equal_to(data.start_hint),
        "The start hint must be stored next to the starters unchanged.",
    )
    listed = workflow_utils.find_workflows_by_name(data.name)
    assert_that(
        [entry.conversation_starters for entry in listed],
        equal_to([STORED_STARTERS]),
        "The workflow list must return the same starters in order.",
    )

    first_chat = open_workflow_chat(workflow.id)
    assert_that(
        first_chat["assistant_data"][0]["conversation_starters"],
        equal_to(STORED_STARTERS),
        "A new workflow chat must carry the stored starters in its chat data.",
    )

    workflow_utils.update_workflow(
        workflow, start_hint=data.start_hint, conversation_starters=EDITED_STARTERS
    )
    assert_that(
        workflow_utils.get_workflow(workflow.id).conversation_starters,
        equal_to(EDITED_STARTERS),
        "GET must return the edited starters after the update.",
    )
    reloaded_chat = conversation_utils.get_conversation_by_id(first_chat["id"])
    assert_that(
        reloaded_chat.assistant_data[0].conversation_starters,
        equal_to(EDITED_STARTERS),
        "An existing chat loaded after the edit must carry the current starters.",
    )

    workflow_utils.update_workflow(workflow, start_hint=data.start_hint)
    kept = workflow_utils.get_workflow(workflow.id)
    assert_that(
        kept.conversation_starters,
        equal_to(EDITED_STARTERS),
        "An update without conversation_starters must keep the stored starters.",
    )
    assert_that(
        kept.start_hint,
        equal_to(data.start_hint),
        "The start hint must stay unchanged across starter updates.",
    )

    workflow_utils.update_workflow(
        workflow, start_hint=data.start_hint, conversation_starters=[]
    )
    assert_that(
        workflow_utils.get_workflow(workflow.id).conversation_starters,
        equal_to([]),
        "An update with an empty list must clear the starters.",
    )
    new_chat = open_workflow_chat(workflow.id)
    assert_that(
        new_chat["assistant_data"][0]["conversation_starters"],
        equal_to([]),
        "A new chat after clearing must carry no starters.",
    )


# @case add-configurable-conversation-starters-to_TC_002
@pytest.mark.workflow
@pytest.mark.prod_regression
@pytest.mark.api
@pytest.mark.parametrize("invalid_case", INVALID_STARTERS_PARAMS)
def test_update_workflow_rejects_invalid_conversation_starters(
    owner_starters_workflow, workflow_utils, invalid_case: InvalidStartersCase
):
    with pytest.raises(HTTPError) as exc_info:
        workflow_utils.update_workflow(
            owner_starters_workflow,
            conversation_starters=invalid_case.starters,
            wait=False,
        )

    response = exc_info.value.response
    assert_that(
        response.status_code,
        equal_to(422),
        "Invalid starters must be rejected by request validation.",
    )
    assert_that(
        response.text,
        contains_string(invalid_case.expected_message),
        "The rejection must name the starter rule that was broken.",
    )
    assert_that(
        workflow_utils.get_workflow(owner_starters_workflow.id).conversation_starters,
        equal_to(OWNER_STARTERS),
        "A rejected update must leave the stored starters unchanged.",
    )


# @case add-configurable-conversation-starters-to_TC_002
@pytest.mark.workflow
@pytest.mark.prod_regression
@pytest.mark.api
def test_update_workflow_accepts_conversation_starters_at_the_limits(
    owner_starters_workflow, workflow_utils
):
    workflow_utils.update_workflow(
        owner_starters_workflow, conversation_starters=LIMIT_STARTERS_SENT
    )

    assert_that(
        workflow_utils.get_workflow(owner_starters_workflow.id).conversation_starters,
        equal_to(LIMIT_STARTERS_STORED),
        "Four starters, one of 200 characters after trimming, must be stored trimmed.",
    )


# @case add-configurable-conversation-starters-to_TC_003
@pytest.mark.workflow
@pytest.mark.api
def test_user_without_write_access_cannot_change_conversation_starters(
    starters_workflow, workflow_utils, platform_user, user_utils
):
    created = starters_workflow(
        ConversationStartersDataFactory.create(),
        conversation_starters=OWNER_STARTERS,
        shared=True,
    )
    workflow = workflow_utils.get_workflow(created["id"])
    user_utils.assign_user_to_project(platform_user.user_id, PROJECT)
    member_workflow_utils = WorkflowUtils(platform_user.client)
    request = WorkflowUpdateRequest(
        name=workflow.name,
        project=workflow.project,
        description=workflow.description,
        yaml_config=workflow.yaml_config,
        mode=workflow.mode,
        shared=workflow.shared,
        conversation_starters=NON_WRITER_STARTERS,
    )

    with pytest.raises(HTTPError) as exc_info:
        member_workflow_utils.send_update_workflow_request(workflow.id, request=request)

    response = exc_info.value.response
    assert_that(
        response.status_code,
        equal_to(401),
        "A starters update by a user without WRITE access must be denied.",
    )
    assert_that(
        response.json()["error"]["message"],
        equal_to("Access denied"),
        "A starters update by a user without WRITE access must report access denied.",
    )
    assert_that(
        workflow_utils.get_workflow(workflow.id).conversation_starters,
        equal_to(OWNER_STARTERS),
        "A denied update must leave the owner's starters unchanged.",
    )
    member_chat = ConversationUtils(platform_user.client).create_conversation(
        initial_assistant_id=workflow.id, is_workflow_conversation=True
    )
    assert_that(
        member_chat["assistant_data"][0]["conversation_starters"],
        equal_to(OWNER_STARTERS),
        "A user without WRITE access must still receive the starters in chat data.",
    )


# @case add-configurable-conversation-starters-to_TC_004
@pytest.mark.workflow
@pytest.mark.api
def test_workflow_without_conversation_starters_has_empty_list_in_chat_data(
    starters_workflow, open_workflow_chat, workflow_utils, conversation_utils
):
    plain_data = ConversationStartersDataFactory.create()
    plain = starters_workflow(plain_data)

    assert_that(
        workflow_utils.get_workflow(plain["id"]).conversation_starters,
        equal_to([]),
        "A workflow created without starters must return an empty list.",
    )
    plain_chat_assistant = open_workflow_chat(plain["id"])["assistant_data"][0]
    assert_that(
        plain_chat_assistant["conversation_starters"],
        equal_to([]),
        "A chat with a workflow without starters must carry an empty list.",
    )
    assert_that(
        (plain_chat_assistant["assistant_id"], plain_chat_assistant["assistant_name"]),
        equal_to((plain["id"], plain_data.name)),
        "The chat data must still name the workflow as for any workflow chat.",
    )

    deleted = starters_workflow(
        ConversationStartersDataFactory.create(), conversation_starters=OWNER_STARTERS
    )
    deleted_chat = open_workflow_chat(deleted["id"])
    assert_that(
        deleted_chat["assistant_data"][0]["conversation_starters"],
        equal_to(OWNER_STARTERS),
        "Before the workflow is deleted its chat must carry its starters.",
    )
    workflow_utils.delete_workflow_keeping_conversations(deleted["id"])
    starters_workflow.forget(deleted["id"])

    reloaded_chat = conversation_utils.get_conversation_by_id(deleted_chat["id"])
    assert_that(
        reloaded_chat.id,
        equal_to(deleted_chat["id"]),
        "A chat whose workflow was deleted must still load.",
    )
    assert_that(
        reloaded_chat.assistant_data[0].conversation_starters,
        equal_to([]),
        "A chat whose workflow was deleted must carry an empty starters list.",
    )
