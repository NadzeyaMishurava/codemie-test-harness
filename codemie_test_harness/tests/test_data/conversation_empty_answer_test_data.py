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

"""Test data for a failed or empty assistant turn: its texts and the stored history that seeds it."""

from dataclasses import dataclass
from datetime import datetime

from codemie_sdk.models.conversation import HistoryItem

from codemie_test_harness.tests.utils.base_utils import get_random_name

# Default text the backend stores for an assistant turn that finished without an answer.
EMPTY_ANSWER_TEXT = (
    "The assistant finished without producing an answer. "
    "Please try again or rephrase your request."
)
# Text the frontend shows for a stored turn with an empty answer and no stored error status.
FRONTEND_ERROR_TEXT = "Oops! Something went wrong"
# Text the frontend shows when the user stops a reply (GENERATION_CANCELLED_MESSAGE,
# src/constants/chats.ts); a stopped turn must not show it as its reply.
GENERATION_CANCELLED_TEXT = "Completion generation has been cancelled"
ERROR_STATUS = "error"
RETRY_BUTTON_NAME = "Retry"


@dataclass
class EmptyAnswerRetry:
    """The texts of a failed turn: its question, the question sent to retry it through the
    API, an earlier successful turn that some seeds hold before it, and a later successful
    turn that some seeds hold after it."""

    original_question: str
    retry_question: str
    earlier_question: str
    earlier_answer: str
    later_question: str
    later_answer: str


def empty_answer_retry() -> EmptyAnswerRetry:
    suffix = get_random_name()
    return EmptyAnswerRetry(
        original_question=f"original question {suffix}",
        retry_question=f"retry question {suffix}",
        earlier_question=f"earlier question {suffix}",
        earlier_answer=f"earlier answer {suffix}",
        later_question=f"later question {suffix}",
        later_answer=f"later answer {suffix}",
    )


def version_counter(position: int, total: int) -> str:
    """The text of a turn's version switcher, e.g. ``2 / 2`` (ChatHistoryControls.tsx)."""
    return f"{position} / {total}"


def _item(
    role: str,
    message: str,
    history_index: int,
    status: str | None = None,
    file_names: list[str] | None = None,
) -> HistoryItem:
    return HistoryItem(
        role=role,
        message=message,
        historyIndex=history_index,
        date=datetime.now(),
        fileNames=file_names or [],
        status=status,
    )


def failed_turn_history(texts: EmptyAnswerRetry) -> list[HistoryItem]:
    """One turn at index 0: the question and the empty-answer text with status ``error``."""
    return [
        _item("User", texts.original_question, 0),
        _item("Assistant", EMPTY_ANSWER_TEXT, 0, ERROR_STATUS),
    ]


def failed_turn_after_success_history(texts: EmptyAnswerRetry) -> list[HistoryItem]:
    """A successful turn at index 0, then the failed turn at index 1."""
    return [
        _item("User", texts.earlier_question, 0),
        _item("Assistant", texts.earlier_answer, 0),
        _item("User", texts.original_question, 1),
        _item("Assistant", EMPTY_ANSWER_TEXT, 1, ERROR_STATUS),
    ]


def failed_earlier_turn_history(texts: EmptyAnswerRetry) -> list[HistoryItem]:
    """A successful turn at index 0, the failed turn at index 1, and a successful turn at
    index 2: the failed turn is not the last one."""
    return [
        _item("User", texts.earlier_question, 0),
        _item("Assistant", texts.earlier_answer, 0),
        _item("User", texts.original_question, 1),
        _item("Assistant", EMPTY_ANSWER_TEXT, 1, ERROR_STATUS),
        _item("User", texts.later_question, 2),
        _item("Assistant", texts.later_answer, 2),
    ]


def failed_variant_after_answer_history(texts: EmptyAnswerRetry) -> list[HistoryItem]:
    """One turn at index 0 with two variants of the same question: an answered one, then a
    failed one. The chat groups the rows of one index into (User, Assistant) pairs, one pair
    per variant, so the four rows go in one upsert of a new conversation (the backend keeps
    one row per index and role when it appends to an existing conversation)."""
    return [
        _item("User", texts.original_question, 0),
        _item("Assistant", texts.earlier_answer, 0),
        _item("User", texts.original_question, 0),
        _item("Assistant", EMPTY_ANSWER_TEXT, 0, ERROR_STATUS),
    ]


def failed_variant_before_answer_history(texts: EmptyAnswerRetry) -> list[HistoryItem]:
    """One turn at index 0 with two variants of the same question: a failed one, then an
    answered one, so the failed variant is not the latest of its turn. Written in one
    upsert of a new conversation, like ``failed_variant_after_answer_history``."""
    return [
        _item("User", texts.original_question, 0),
        _item("Assistant", EMPTY_ANSWER_TEXT, 0, ERROR_STATUS),
        _item("User", texts.original_question, 0),
        _item("Assistant", texts.earlier_answer, 0),
    ]


def failed_attachment_only_turn_history(
    texts: EmptyAnswerRetry, file_reference: str
) -> list[HistoryItem]:
    """A successful turn at index 0, a failed turn at index 1 whose question is only an
    attached file (``file_reference``, the reference an upload returns) and no text, and a
    successful turn at index 2."""
    return [
        _item("User", texts.earlier_question, 0),
        _item("Assistant", texts.earlier_answer, 0),
        _item("User", "", 1, file_names=[file_reference]),
        _item("Assistant", EMPTY_ANSWER_TEXT, 1, ERROR_STATUS),
        _item("User", texts.later_question, 2),
        _item("Assistant", texts.later_answer, 2),
    ]


def empty_message_history(texts: EmptyAnswerRetry) -> list[HistoryItem]:
    """One turn at index 0 saved as a success whose Assistant message is an empty string,
    with no stored status (a turn saved before the backend recorded failures)."""
    return [
        _item("User", texts.original_question, 0),
        _item("Assistant", "", 0),
    ]
