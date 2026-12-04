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

"""Request data for the chat datasource override tests."""

import uuid

from codemie_sdk.models.assistant import AssistantChatRequest

UNPROCESSABLE_ENTITY = 422

# The message the API returns for an id it rejects; the id is the one the caller sent.
INVALID_DATASOURCE_MESSAGE = "Invalid datasource: {datasource_id}"

# Files that take a while to index, so a datasource of them is still indexing when the
# first list call is made.
SLOW_INDEXING_FILES = ["test_multipage.pdf", "test_extended.docx", "test.pptx"]


def unknown_datasource_id() -> str:
    """An id no datasource has."""
    return str(uuid.uuid4())


def get_override_chat_request(datasource_ids: list[str]) -> AssistantChatRequest:
    """A non-streaming chat request that names ``datasource_ids`` as its datasources."""
    return AssistantChatRequest(
        text=(
            f"REQUEST_UUID: {uuid.uuid4()}; Show KB context. Return all information "
            "available in the context. Query may be 'Show content of the KB'"
        ),
        conversation_id=str(uuid.uuid4()),
        stream=False,
        context_override=datasource_ids,
    )
