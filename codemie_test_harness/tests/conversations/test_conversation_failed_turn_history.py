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

"""API tests for how a failed chat turn is stored in a conversation.

A turn that ends as an error is kept in the conversation and returned by the conversation
API, but both of its messages are marked so that a later model request leaves them out.
The failure is produced without calling the model: the assistant's system prompt is broken
for one request, so the request fails while the prompt template is built, and the prompt is
restored afterwards.
"""

import uuid

import pytest
from hamcrest import (
    assert_that,
    contains_exactly,
    equal_to,
    has_length,
    is_not,
    none,
)
from requests import HTTPError

from codemie_sdk.models.assistant import AssistantChatRequest
from codemie_test_harness.tests.utils.base_utils import get_random_name

VALID_SYSTEM_PROMPT = "You are a test assistant."
# An unclosed Jinja block: the prompt template cannot be built, so the turn fails before
# any model call.
BROKEN_SYSTEM_PROMPT = "You are a test assistant. {% if %}"


@pytest.fixture
def assistant_with_conversation(assistant, assistant_utils, conversation_utils):
    """An assistant with a valid prompt, a fresh conversation id and the helpers to drive turns.

    The conversation is deleted on teardown; the ``assistant`` fixture deletes the assistant.
    """
    created = assistant(system_prompt=VALID_SYSTEM_PROMPT)
    conversation_id = str(uuid.uuid4())

    def ask(text: str):
        assistant_utils.send_chat_request(
            created,
            AssistantChatRequest(
                conversation_id=conversation_id, text=text, stream=True
            ),
        )

    def ask_with_failure(text: str):
        """Send one request while the prompt is broken; the prompt is restored afterwards."""
        stored = assistant_utils.get_assistant_by_id(created.id)
        assistant_utils.resave_assistant(stored, system_prompt=BROKEN_SYSTEM_PROMPT)
        try:
            with pytest.raises(HTTPError) as failure:
                ask(text)
            assert_that(failure.value.response.status_code, equal_to(500))
        finally:
            assistant_utils.resave_assistant(
                assistant_utils.get_assistant_by_id(created.id),
                system_prompt=VALID_SYSTEM_PROMPT,
            )

    yield ask, ask_with_failure, conversation_id

    try:
        conversation_utils.delete_conversation(conversation_id)
    except Exception:
        # The conversation does not exist when the test failed before the first turn.
        pass


def _turns(conversation: dict) -> dict:
    """The stored messages grouped by turn: {history_index: {role: message}}."""
    turns = {}
    for message in conversation["history"]:
        turns.setdefault(message["historyIndex"], {})[message["role"]] = message
    return turns


@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_failed_turn_marks_both_messages_and_stays_readable(
    assistant_with_conversation, conversation_utils
):
    """A turn stored as an error carries the exclusion marks on both messages and is still returned."""
    _, ask_with_failure, conversation_id = assistant_with_conversation
    question = f"failing question {get_random_name()}"

    ask_with_failure(question)

    turns = _turns(conversation_utils.get_conversation_json(conversation_id))
    assert_that(list(turns), contains_exactly(0))
    user_message, assistant_message = turns[0]["User"], turns[0]["Assistant"]
    assert_that(assistant_message["status"], equal_to("error"))
    assert_that(user_message["message"], equal_to(question))
    for message in (user_message, assistant_message):
        assert_that(message["excludeFromLlmHistory"], equal_to(True))
        assert_that(message["llmHistoryExclusionReason"], is_not(none()))
    assert_that(
        user_message["llmHistoryExclusionReason"],
        equal_to(assistant_message["llmHistoryExclusionReason"]),
    )


@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_successful_turn_is_not_marked_for_exclusion(
    assistant_with_conversation, conversation_utils
):
    """A turn that ends normally keeps both messages unmarked and without a reason."""
    ask, _, conversation_id = assistant_with_conversation

    ask(f"working question {get_random_name()}")

    turns = _turns(conversation_utils.get_conversation_json(conversation_id))
    assert_that(list(turns), contains_exactly(0))
    assert_that(turns[0]["Assistant"]["status"], equal_to("success"))
    for message in turns[0].values():
        assert_that(message["excludeFromLlmHistory"], equal_to(False))
        assert_that(message.get("llmHistoryExclusionReason"), none())


@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_only_the_failed_turn_is_marked_when_turns_before_and_after_succeed(
    assistant_with_conversation, conversation_utils
):
    """With a successful turn on each side, the failed turn is the only one marked and all are kept."""
    ask, ask_with_failure, conversation_id = assistant_with_conversation

    ask(f"first question {get_random_name()}")
    ask_with_failure(f"failing question {get_random_name()}")
    ask(f"follow-up question {get_random_name()}")

    conversation = conversation_utils.get_conversation_json(conversation_id)
    assert_that(conversation["history"], has_length(6))
    turns = _turns(conversation)
    assert_that(list(turns), contains_exactly(0, 1, 2))
    marked = {
        index: [message["excludeFromLlmHistory"] for message in turn.values()]
        for index, turn in turns.items()
    }
    assert_that(
        marked, equal_to({0: [False, False], 1: [True, True], 2: [False, False]})
    )
    assert_that(turns[1]["Assistant"]["status"], equal_to("error"))
    assert_that(turns[2]["Assistant"]["status"], equal_to("success"))
