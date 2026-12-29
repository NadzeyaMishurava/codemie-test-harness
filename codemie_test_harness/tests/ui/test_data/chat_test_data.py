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

"""
Test Data for Chat UI Tests

This module provides test data generation and management for chat-related UI tests.
Following best practices by separating test data from test logic and providing
reusable data factories for consistent testing.

Architecture follows the same patterns as other test data modules in the framework.
"""

import os
import re
from dataclasses import dataclass

# The request the chat UI sends to start an assistant reply:
# POST v1/conversations/{id}/messages, with assistant_id in the body.
CHAT_SEND_REQUEST_URL = re.compile(r"/conversations/[^/]+/messages(?:\?.*)?$")


@dataclass
class ChatTestMessage:
    """
    Data class for chat message test data.

    Encapsulates message content and metadata for chat testing scenarios.
    """

    content: str
    expected_response: str


class ChatTestDataFactory:
    """
    Factory class for generating chat test data.

    This factory provides various methods to create different types of
    chat test data for different testing scenarios.
    """

    @staticmethod
    def create_simple_test_message() -> ChatTestMessage:
        """
        Create a simple test message for basic chat functionality testing.

        Returns:
            ChatTestMessage: Simple test message data
        """
        return ChatTestMessage(
            content="Hello, this is a test message for chat functionality validation.",
            expected_response="",
        )

    @staticmethod
    def create_coding_help_message() -> ChatTestMessage:
        """
        Create a coding-related question message.
        """
        return ChatTestMessage(
            content="Hello, I need help with a coding question.",
            expected_response="",
        )

    @staticmethod
    def create_coding_question_message() -> ChatTestMessage:
        """
        Create a coding-related question message.
        """
        return ChatTestMessage(
            content="Can you help me understand Python decorators?",
            expected_response="",
        )

    @staticmethod
    def create_long_running_prompt_message() -> ChatTestMessage:
        """
        Create a short prompt that still produces a long enough streamed response
        for Stop button tests.
        """
        return ChatTestMessage(
            content="List numbers 1 to 100, one per line.",
            expected_response="",
        )


# ==================== CONVENIENCE FUNCTIONS ====================


def get_simple_test_message() -> ChatTestMessage:
    """Convenience function to get simple test message."""
    return ChatTestDataFactory.create_simple_test_message()


def get_coding_help_message() -> ChatTestMessage:
    """Convenience function to get coding help message."""
    return ChatTestDataFactory.create_coding_help_message()


def get_coding_question_message() -> ChatTestMessage:
    """Convenience function to get coding question message."""
    return ChatTestDataFactory.create_coding_question_message()


def get_long_running_prompt_message() -> ChatTestMessage:
    """Convenience function to get a prompt that produces a long assistant response."""
    return ChatTestDataFactory.create_long_running_prompt_message()


@dataclass
class ToolInvokingMessage:
    """Data class for a message that reliably triggers tool execution."""

    content: str


def get_tool_invoking_message() -> ToolInvokingMessage:
    """Returns a prompt that reliably triggers tool execution (Wikipedia search tool)."""
    return ToolInvokingMessage(
        content=(
            "You must call the Wikipedia tool right now. "
            "Search Wikipedia for 'Python programming language'. "
            "Do not answer without calling the tool first."
        )
    )


# ==================== TEST DATA CONSTANTS ====================

# Common test messages for reuse
COMMON_TEST_MESSAGES = {
    "hello": "Hello, how can you help me today?",
    "coding_help": "Can you help me debug this Python code?",
    "documentation": "Please help me write documentation for this API.",
    "code_review": "Can you review this code and suggest improvements?",
    "testing_help": "What are the best practices for unit testing?",
    "architecture": "How should I design a microservices architecture?",
}

# Draft preservation tests
DRAFT_TEXT = "Draft prompt not yet submitted"

# ==================== FAILED RESPONSE RECOVERY ====================

# Text the chat shows for a failed assistant turn (DEFAULT_ERROR_MESSAGE, src/utils/api.ts).
# A stream failure appends the error's own message, so it is matched as "contains".
CHAT_ERROR_MESSAGE = "Oops! Something went wrong"

# Where the response to a sent message fails, as injected by ChatPage.arm_message_failure:
# the stream errors on its first read, errors after one partial NDJSON line, or the
# request is answered with HTTP 500.
MESSAGE_FAILURE_FIRST_READ = "first_read"
MESSAGE_FAILURE_MID_STREAM = "mid_stream"
MESSAGE_FAILURE_HTTP_500 = "http_500"

# Text the "mid_stream" failure streams into the first assistant turn before the stream fails.
MESSAGE_FAILURE_PARTIAL_REPLY = "Partial reply streamed before the failure"

FAILED_FIRST_MESSAGE = "Message whose response fails"
RECOVERY_SECOND_MESSAGE = "Hello again after the failed response"


# ==================== BUNDLED AI/RUN ASSISTANT ICONS ====================

# The frontend serves these three AI/Run icons from its own bundle instead of the public
# GitHub Pages site (src/utils/iconUrl.ts, BUNDLED_AI_RUN_ASSETS).
AI_RUN_ICONS_URL = "https://epam-gen-ai-run.github.io/ai-run-install/docs/assets/ai/"
BUNDLED_AI_RUN_ICON_FILES = (
    "chat_bot.png",
    "ai-run-codemie-new.png",
    "ai-run-codemie-logo-dark_bg.svg",
)
# The app takes this slug from its build setting (VITE_CHATBOT_ASSISTANT_SLUG), so it differs per
# deployment: set CHATBOT_ASSISTANT_SLUG when the stand uses another one, "chatbot" is the default.
CHATBOT_ASSISTANT_SLUG = os.getenv("CHATBOT_ASSISTANT_SLUG", "chatbot")
CHATBOT_ICON_FILE = "chat_bot.png"
# Legacy FAQ slug of the navigation menu page object (Menu.faq_assistant_link)
FAQ_ASSISTANT_SLUG = "codemie-onboarding"
FAQ_ICON_FILE = "ai-run-codemie-new.png"


def sidebar_assistant_name(assistant_name: str) -> str:
    """Name the navigation shows for a prebuilt assistant: the 'AI/Run' prefix is removed
    (NavigationPinnedSection.tsx, normalizeName)."""
    return " ".join(assistant_name.replace("AI/Run", "").split())


def bundled_icon_stem(icon_file: str) -> str:
    """File name without its extension; the bundler adds a content hash to it."""
    return icon_file.rsplit(".", 1)[0]
