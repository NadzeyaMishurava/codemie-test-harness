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

"""Test data for the datasource selector in the chat (Configuration panel and toolbar)."""

from codemie_test_harness.tests.utils.base_utils import get_random_name

# The two places a datasource can be chosen in a chat
CONFIGURATION = "configuration"
TOOLBAR = "toolbar"
PLACES = [CONFIGURATION, TOOLBAR]
OTHER_PLACE = {CONFIGURATION: TOOLBAR, TOOLBAR: CONFIGURATION}

# Context type badge of a file datasource (humanized `knowledge_base`)
KNOWLEDGE_BASE_BADGE = "Knowledge Base"

# Info toast shown when tagging another assistant clears the selection
RESET_BY_TAG_TOAST = (
    "Datasource selection was reset because another assistant is tagged"
)

# Per-chat browser-storage key suffix of the stored selection (prefixed with the user id)
STORED_SELECTION_KEY_PREFIX = "chat-context-override"

# Entries that do not have the {id, name, context_type} shape the app expects
MALFORMED_STORED_SELECTION = [
    "a-plain-datasource-id",
    {"id": 12345, "name": None},
    {"name": "no-id-and-no-type"},
]

# Context type a file datasource is stored with in a selection
KNOWLEDGE_BASE_CONTEXT_TYPE = "knowledge_base"

MESSAGE_TEXT = "Hello, please answer briefly"


def default_indication(*datasource_names: str) -> str:
    """Text of the Default badge: 'Default' or 'Default: <name1>, <name2>'."""
    if not datasource_names:
        return "Default"
    return f"Default: {', '.join(datasource_names)}"


def well_formed_stored_selection(datasource_id: str, datasource_name: str) -> list:
    """A stored selection of one file datasource, in the {id, name, context_type} shape."""
    return [
        {
            "id": datasource_id,
            "name": datasource_name,
            "context_type": KNOWLEDGE_BASE_CONTEXT_TYPE,
        }
    ]


def stored_selection_key(user_id: str, chat_id: str) -> str:
    """Local-storage key of a chat's stored selection: `<user id>_chat-context-override-<chat id>`."""
    return f"{user_id}_{STORED_SELECTION_KEY_PREFIX}-{chat_id}"


def ordering_datasource_names() -> tuple[str, str]:
    """Names of (target, decoy) for the reopened-list ordering case.

    The target sorts last alphabetically, which is the Configuration list's order. Create it
    before the decoy: with nothing selected the toolbar list is newest first, so the decoy leads.
    """
    suffix = get_random_name().removeprefix("autotest-")
    return f"autotest-zzzzzzzz-{suffix}", f"autotest-{suffix}-decoy"
