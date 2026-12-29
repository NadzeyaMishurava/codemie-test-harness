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

"""UI tests: a failed assistant turn shows an error and a Retry button instead of a blank reply.

Covers:
  TC_008  A stored failed turn shows the backend error text and Retry, also after a reload
  TC_009  Retry sends the same message again and replaces the failed turn
  TC_010  The shared chat page shows the error and no Retry
  TC_012  An old turn stored as success with an empty answer shows the frontend's own
          error text and Retry
  Retry on a failed turn that is not the last one, or on a failed variant of a turn,
  replaces that failed answer in place: the other turns and variants are kept. Retry is
  hidden while a reply generates, and never offered on the shared page or in a workflow chat.
  Retry on a failed variant that is not the latest of its turn adds a version and keeps the
  failed one; Retry is also offered on an earlier failed turn sent with only an attachment.

The failed turns are written to the conversation history through the API (no model call
produces them), then opened in the browser. Each test seeds and deletes its own conversation.
"""

import pytest
from hamcrest import assert_that, equal_to, has_item, has_length, is_not

from codemie_test_harness.tests.test_data.conversation_empty_answer_test_data import (
    EMPTY_ANSWER_TEXT,
    ERROR_STATUS,
    version_counter,
)
from codemie_test_harness.tests.ui.pageobject.chats.chat_page import ChatPage
from codemie_test_harness.tests.ui.test_data.chat_test_data import (
    get_long_running_prompt_message,
)

EXTRA_VERSION_AFTER_RETRY = (
    "known bug: right after Retry on a failed answer the chat still lists the failed answer "
    "as one more version of the turn, until the page is reloaded"
)


def _stored_rows(conversation_utils, conversation_id, role, history_index):
    """The stored history items of one role at one history index."""
    history = conversation_utils.get_conversation_by_id(conversation_id).history
    return [
        item
        for item in history
        if item.role == role and item.historyIndex == history_index
    ]


# @case empty-ai-replies-active-chat_TC_008
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.ui
def test_failed_turn_shows_backend_error_and_retry_also_after_reload(
    page, failed_empty_answer_conversation
):
    """A stored failed turn shows the backend's error text and a Retry button in place of
    a blank reply, and shows the same after the page is reloaded."""
    _assistant, conversation_id, texts = failed_empty_answer_conversation
    chat_page = ChatPage(page)

    chat_page.open_conversation(conversation_id)
    chat_page.should_show_user_message_once(texts.original_question)
    chat_page.should_show_empty_answer_error()

    chat_page.refresh_page()

    chat_page.should_show_empty_answer_error()


# @case empty-ai-replies-active-chat_TC_009
# @case offer-retry-on-earlier-failed_TC_003
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.timeout(600)
@pytest.mark.ui
def test_retry_on_failed_turn_resends_message_and_replaces_failed_turn(
    page, failed_turn_after_success_conversation, conversation_utils
):
    """Retry on a failed turn sends its question again: the error and Retry are gone, the
    question appears once, the chat answers with text that is not the error, and the
    earlier turn is unchanged. The failed turn is replaced, not given a second version:
    no version switcher, also after a reload, and one stored answer at its index."""
    _assistant, conversation_id, texts = failed_turn_after_success_conversation
    chat_page = ChatPage(page)

    chat_page.open_conversation(conversation_id)
    chat_page.should_show_empty_answer_error()
    chat_page.should_have_first_turn(texts.earlier_question, texts.earlier_answer)
    chat_page.should_show_user_message_once(texts.original_question)

    chat_page.click_retry()

    chat_page.should_have_replaced_failed_turn(assistant_messages=2)
    chat_page.should_not_have_retry_button()
    chat_page.should_have_message_counts(user_messages=2, assistant_messages=2)
    chat_page.should_show_user_message_once(texts.original_question)
    chat_page.should_have_first_turn(texts.earlier_question, texts.earlier_answer)
    chat_page.should_have_no_version_switcher_in_turn(2)

    chat_page.refresh_page()

    chat_page.should_have_first_turn(texts.earlier_question, texts.earlier_answer)
    chat_page.should_have_turn_count(2)
    chat_page.should_show_answer_in_turn(2)
    chat_page.should_have_no_version_switcher_in_turn(2)
    chat_page.should_show_user_message_once(texts.original_question)

    stored_answers = _stored_rows(conversation_utils, conversation_id, "Assistant", 1)
    assert_that(
        stored_answers, has_length(1), "history index 1 must hold only the new answer"
    )
    assert_that(stored_answers[0].status, is_not(equal_to(ERROR_STATUS)))
    assert_that(stored_answers[0].message, is_not(equal_to(EMPTY_ANSWER_TEXT)))


# @case empty-ai-replies-active-chat_TC_010
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.ui
def test_shared_chat_shows_failed_turn_error_without_retry(
    failed_empty_answer_conversation, conversation_utils, reader_chat_page
):
    """A second user who opens the shared conversation sees the error text of the failed
    turn and no Retry button."""
    _assistant, conversation_id, _texts = failed_empty_answer_conversation
    share_token = conversation_utils.share_conversation(conversation_id).token

    reader_chat_page.navigate_to_shared_conversation(share_token)

    reader_chat_page.should_show_error_in_ai_message(EMPTY_ANSWER_TEXT)
    reader_chat_page.should_not_have_retry_button()


# @case empty-ai-replies-active-chat_TC_012
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.ui
def test_turn_stored_as_success_with_empty_answer_shows_frontend_error_and_retry(
    page, empty_message_conversation, conversation_utils
):
    """An old turn stored as a success whose answer is an empty string shows the
    frontend's own error text and a Retry button instead of a blank reply."""
    _assistant, conversation_id, texts = empty_message_conversation
    chat_page = ChatPage(page)

    # Precondition: the stored Assistant item has an empty message and no error status
    stored = conversation_utils.get_conversation_by_id(conversation_id).history
    stored_assistant = [item for item in stored if item.role == "Assistant"]
    assert_that(stored_assistant, has_length(1))
    assert_that(stored_assistant[0].message, equal_to(""))
    assert_that(stored_assistant[0].status, is_not(equal_to(ERROR_STATUS)))

    chat_page.open_conversation(conversation_id)

    chat_page.should_show_user_message_once(texts.original_question)
    chat_page.should_show_frontend_error()


# @case offer-retry-on-earlier-failed_TC_001
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.prod_regression
@pytest.mark.ui
def test_retry_on_earlier_failed_turn_replaces_it_and_keeps_later_turn(
    page, failed_earlier_turn_conversation, conversation_utils
):
    """Retry is offered on a failed turn that is not the last one, and only there. It
    answers that turn in place: after a reload the turn shows just the new answer (no
    version switcher), the turns before and after it keep their answers, and the stored
    history holds one answer, not failed, at the turn's index."""
    _assistant, conversation_id, texts = failed_earlier_turn_conversation
    chat_page = ChatPage(page)

    chat_page.open_conversation(conversation_id)
    chat_page.dismiss_guided_tour_if_shown()
    chat_page.should_show_text_in_ai_turn(2, EMPTY_ANSWER_TEXT)
    chat_page.should_have_retry_button_only_in_turn(2)

    chat_page.click_retry_in_turn(2)

    chat_page.should_have_answered_retry_in_turn(2, turns=3)
    chat_page.should_show_text_in_ai_turn(1, texts.earlier_answer)
    chat_page.should_show_text_in_ai_turn(3, texts.later_answer)
    chat_page.should_show_user_message_once(texts.original_question)

    chat_page.refresh_page()

    chat_page.should_show_text_in_ai_turn(3, texts.later_answer)
    chat_page.should_have_turn_count(3)
    chat_page.should_show_answer_in_turn(2)
    chat_page.should_have_no_version_switcher_in_turn(2)
    chat_page.should_show_text_in_ai_turn(1, texts.earlier_answer)
    chat_page.should_show_user_message_once(texts.original_question)

    stored_answers = _stored_rows(conversation_utils, conversation_id, "Assistant", 1)
    assert_that(
        stored_answers, has_length(1), "history index 1 must hold only the new answer"
    )
    assert_that(stored_answers[0].status, is_not(equal_to(ERROR_STATUS)))
    assert_that(stored_answers[0].message, is_not(equal_to(EMPTY_ANSWER_TEXT)))
    later_answers = _stored_rows(conversation_utils, conversation_id, "Assistant", 2)
    assert_that(
        [item.message for item in later_answers],
        equal_to([texts.later_answer]),
        "the later turn must keep its answer",
    )


# @case offer-retry-on-earlier-failed_TC_001
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=EXTRA_VERSION_AFTER_RETRY)
@pytest.mark.ui
def test_retry_on_earlier_failed_turn_shows_single_answer_before_reload(
    page, failed_earlier_turn_conversation
):
    """Right after Retry on a failed earlier turn, before any reload, the turn shows just
    the new answer and no version switcher."""
    _assistant, conversation_id, _texts = failed_earlier_turn_conversation
    chat_page = ChatPage(page)

    chat_page.open_conversation(conversation_id)
    chat_page.dismiss_guided_tour_if_shown()
    chat_page.click_retry_in_turn(2)
    chat_page.should_have_answered_retry_in_turn(2, turns=3)

    chat_page.should_have_no_version_switcher_in_turn(2)


# @case offer-retry-on-earlier-failed_TC_002
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.prod_regression
@pytest.mark.ui
def test_retry_on_failed_variant_replaces_it_and_keeps_answered_sibling(
    page, failed_variant_after_answer_conversation, conversation_utils
):
    """A failed variant of a two-variant turn shows the version switcher and Retry, and
    the answered variant is reachable. Retry replaces the failed variant: after a reload
    the turn has two variants, the new answer and the answered one, and the stored history
    holds two answers at the turn's index, none failed."""
    _assistant, conversation_id, texts = failed_variant_after_answer_conversation
    chat_page = ChatPage(page)

    chat_page.open_conversation(conversation_id)
    chat_page.dismiss_guided_tour_if_shown()
    chat_page.should_show_text_in_ai_turn(1, EMPTY_ANSWER_TEXT)
    chat_page.should_have_version_counter_in_turn(1, version_counter(2, 2))
    chat_page.should_have_retry_button_in_turn(1)

    chat_page.show_previous_version_in_turn(1)

    chat_page.should_show_text_in_ai_turn(1, texts.earlier_answer)
    chat_page.should_have_version_counter_in_turn(1, version_counter(1, 2))

    chat_page.show_next_version_in_turn(1)
    chat_page.should_have_version_counter_in_turn(1, version_counter(2, 2))
    chat_page.click_retry_in_turn(1)

    chat_page.should_have_answered_retry_in_turn(1, turns=1)

    chat_page.refresh_page()

    chat_page.should_have_version_counter_in_turn(1, version_counter(2, 2))
    chat_page.should_show_answer_in_turn(1)
    chat_page.show_previous_version_in_turn(1)
    chat_page.should_have_version_counter_in_turn(1, version_counter(1, 2))
    chat_page.should_show_text_in_ai_turn(1, texts.earlier_answer)

    stored_answers = _stored_rows(conversation_utils, conversation_id, "Assistant", 0)
    assert_that(stored_answers, has_length(2), "history index 0 must hold two answers")
    assert_that(
        [item.status for item in stored_answers],
        is_not(has_item(ERROR_STATUS)),
        "no stored answer of the turn may be failed",
    )
    assert_that(
        [item.message for item in stored_answers], has_item(texts.earlier_answer)
    )
    assert_that(
        [item.message for item in stored_answers], is_not(has_item(EMPTY_ANSWER_TEXT))
    )


# @case offer-retry-on-earlier-failed_TC_002
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.xfail(strict=True, raises=AssertionError, reason=EXTRA_VERSION_AFTER_RETRY)
@pytest.mark.ui
def test_retry_on_failed_variant_shows_two_versions_before_reload(
    page, failed_variant_after_answer_conversation
):
    """Right after Retry on the failed variant of a two-variant turn, before any reload,
    the turn shows two versions: the new answer and the answered one."""
    _assistant, conversation_id, _texts = failed_variant_after_answer_conversation
    chat_page = ChatPage(page)

    chat_page.open_conversation(conversation_id)
    chat_page.dismiss_guided_tour_if_shown()
    chat_page.click_retry_in_turn(1)
    chat_page.should_have_answered_retry_in_turn(1, turns=1)

    chat_page.should_have_version_counter_in_turn(1, version_counter(2, 2))


# @case offer-retry-on-earlier-failed_TC_004
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.prod_regression
@pytest.mark.ui
def test_shared_chat_offers_no_retry_on_earlier_failed_turn(
    failed_earlier_turn_conversation, conversation_utils, reader_chat_page
):
    """A second user who opens the shared conversation sees the failed earlier turn's error
    text between the answered turns, and no Retry button on any turn."""
    _assistant, conversation_id, texts = failed_earlier_turn_conversation
    share_token = conversation_utils.share_conversation(conversation_id).token

    reader_chat_page.navigate_to_shared_conversation(share_token)

    reader_chat_page.should_show_shared_conversation_view()
    reader_chat_page.should_show_text_in_ai_turn(1, texts.earlier_answer)
    reader_chat_page.should_show_text_in_ai_turn(2, EMPTY_ANSWER_TEXT)
    reader_chat_page.should_show_text_in_ai_turn(3, texts.later_answer)
    reader_chat_page.should_not_have_retry_button()


# @case offer-retry-on-earlier-failed_TC_004
@pytest.mark.chat
@pytest.mark.workflow
@pytest.mark.conversations
@pytest.mark.prod_regression
@pytest.mark.ui
def test_workflow_chat_offers_no_retry_on_earlier_failed_turn(
    page, failed_earlier_turn_workflow_chat
):
    """A workflow chat shows the failed earlier turn's error text before the later turn,
    and no Retry button on any turn."""
    conversation_id, texts = failed_earlier_turn_workflow_chat
    chat_page = ChatPage(page)

    chat_page.navigate_to(conversation_id)

    chat_page.should_show_workflow_details_button()
    chat_page.should_show_text_in_ai_turn(2, EMPTY_ANSWER_TEXT)
    chat_page.should_show_text_in_ai_turn(3, texts.later_answer)
    chat_page.should_not_have_retry_button()


# @case offer-retry-on-earlier-failed_TC_008
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.ui
def test_retry_on_earlier_failed_turn_hidden_while_reply_generates(
    page, failed_earlier_turn_conversation
):
    """While the reply to a new message generates, the failed earlier turn shows no Retry;
    once the reply has finished, its Retry is back."""
    _assistant, conversation_id, _texts = failed_earlier_turn_conversation
    chat_page = ChatPage(page)

    chat_page.open_conversation(conversation_id)
    chat_page.dismiss_guided_tour_if_shown()
    chat_page.should_have_retry_button_only_in_turn(2)

    chat_page.send_message(get_long_running_prompt_message().content)

    chat_page.should_hide_retry_in_turn_while_generating(2)
    chat_page.wait_for_idle_state(timeout=180000)
    chat_page.should_have_turn_count(4)
    chat_page.should_have_retry_button_in_turn(2)


# @case offer-retry-on-earlier-failed_TC_009
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.ui
def test_retry_on_failed_variant_not_latest_adds_version_and_keeps_failed_one(
    page, failed_variant_before_answer_conversation, conversation_utils
):
    """A turn whose failed variant comes before its answered one opens on the answered
    variant ("2 / 2"). Retry on the failed variant adds a third variant: the turn shows a
    new answer at "3 / 3", also after a reload, where the seeded answer and the failed
    variant with its Retry are still reachable. The stored history holds three answers at
    the turn's index: the failed one still failed, the seeded one unchanged."""
    _assistant, conversation_id, texts = failed_variant_before_answer_conversation
    chat_page = ChatPage(page)

    chat_page.open_conversation(conversation_id)
    chat_page.dismiss_guided_tour_if_shown()
    chat_page.should_have_version_counter_in_turn(1, version_counter(2, 2))
    chat_page.should_show_text_in_ai_turn(1, texts.earlier_answer)

    chat_page.show_previous_version_in_turn(1)

    chat_page.should_have_version_counter_in_turn(1, version_counter(1, 2))
    chat_page.should_show_text_in_ai_turn(1, EMPTY_ANSWER_TEXT)
    chat_page.should_have_retry_button_only_in_turn(1)

    chat_page.click_retry_in_turn(1)

    # The counter reads "1 / 2" for a moment before the new variant is counted.
    chat_page.should_have_answered_retry_in_turn(1, turns=1)
    chat_page.should_have_version_counter_in_turn(1, version_counter(3, 3))

    chat_page.refresh_page()

    chat_page.should_have_version_counter_in_turn(1, version_counter(3, 3))
    chat_page.should_show_answer_in_turn(1)
    chat_page.show_previous_version_in_turn(1)
    chat_page.should_have_version_counter_in_turn(1, version_counter(2, 3))
    chat_page.should_show_text_in_ai_turn(1, texts.earlier_answer)
    chat_page.show_previous_version_in_turn(1)
    chat_page.should_have_version_counter_in_turn(1, version_counter(1, 3))
    chat_page.should_show_text_in_ai_turn(1, EMPTY_ANSWER_TEXT)
    chat_page.should_have_retry_button_in_turn(1)

    stored_answers = _stored_rows(conversation_utils, conversation_id, "Assistant", 0)
    assert_that(
        stored_answers, has_length(3), "history index 0 must hold three answers"
    )
    assert_that(
        [item.status for item in stored_answers].count(ERROR_STATUS),
        equal_to(1),
        "the failed answer must still be stored as failed",
    )
    stored_messages = [item.message for item in stored_answers]
    assert_that(stored_messages, has_item(EMPTY_ANSWER_TEXT))
    assert_that(
        stored_messages,
        has_item(texts.earlier_answer),
        "the seeded answer must be unchanged",
    )


# @case offer-retry-on-earlier-failed_TC_010
@pytest.mark.chat
@pytest.mark.conversations
@pytest.mark.timeout(600)
@pytest.mark.ui
def test_retry_on_earlier_failed_attachment_only_turn_answers_it_in_place(
    page, failed_attachment_only_turn_conversation, conversation_utils
):
    """An earlier failed turn whose question is only an attached file shows the file and
    Retry. Retry answers that turn, and the turns before and after it keep their answers.
    After a reload the turn shows one answer and no version switcher, and the stored
    history holds one answer, not failed, at the turn's index.

    The version switcher is not checked right after Retry: until a reload the chat still
    lists the failed answer as a second version (the known defect the xfail tests above
    cover)."""
    _assistant, conversation_id, texts, file_name = (
        failed_attachment_only_turn_conversation
    )
    chat_page = ChatPage(page)

    chat_page.open_conversation(conversation_id)
    chat_page.dismiss_guided_tour_if_shown()
    chat_page.should_show_inline_file_chip(file_name)
    chat_page.should_show_text_in_ai_turn(2, EMPTY_ANSWER_TEXT)
    chat_page.should_have_retry_button_only_in_turn(2)
    chat_page.should_show_text_in_ai_turn(3, texts.later_answer)

    chat_page.click_retry_in_turn(2)

    chat_page.should_have_answered_retry_in_turn(2, turns=3)
    chat_page.should_show_text_in_ai_turn(1, texts.earlier_answer)
    chat_page.should_show_text_in_ai_turn(3, texts.later_answer)

    chat_page.refresh_page()

    chat_page.should_show_text_in_ai_turn(3, texts.later_answer)
    chat_page.should_have_turn_count(3)
    chat_page.should_show_answer_in_turn(2)
    chat_page.should_have_no_version_switcher_in_turn(2)
    chat_page.should_show_text_in_ai_turn(1, texts.earlier_answer)

    stored_answers = _stored_rows(conversation_utils, conversation_id, "Assistant", 1)
    assert_that(
        stored_answers, has_length(1), "history index 1 must hold only the new answer"
    )
    assert_that(stored_answers[0].status, is_not(equal_to(ERROR_STATUS)))
    assert_that(stored_answers[0].message, is_not(equal_to(EMPTY_ANSWER_TEXT)))
    later_answers = _stored_rows(conversation_utils, conversation_id, "Assistant", 2)
    assert_that(
        [item.message for item in later_answers],
        equal_to([texts.later_answer]),
        "the later turn must keep its answer",
    )
