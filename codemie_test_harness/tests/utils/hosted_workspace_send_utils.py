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

"""Chat workspaces for the "send to hosted applications" tests, built without a model turn.

``ChatWorkspaceSeeder`` creates a conversation, gives it one completed turn (a user message carrying the chat
uploads, when there are any, and a reply), creates its workspace and writes the files into it through the API.
The same seeder serves the API tests and the UI tests, so a chat holds exactly the files the test
names. ``RawHostedRequest`` posts to the hosted-applications API the way the SDK does not: with a
header left out, with no login, or with a foreign ``Origin``.
"""

import io
import logging
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Optional
from uuid import uuid4

import pytest
import requests
from codemie_sdk import CodeMieClient
from requests import HTTPError
from codemie_sdk.models.conversation import ConversationCreateRequest, HistoryItem

from codemie_test_harness.tests import VERIFY_SSL
from codemie_test_harness.tests.utils.base_utils import BaseUtils
from codemie_test_harness.tests.utils.hosted_application_utils import (
    error_code,
    error_message,
    error_status,
)
from codemie_test_harness.tests.utils.conversation_utils import (
    CLI_IMPORT_ASSISTANT_ID,
    ConversationUtils,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.workspace_script_utils import upload_text_file

logger = logging.getLogger(__name__)

SEED_MESSAGE = "Chat seeded by an automated test"
SEED_REPLY = "Chat seeded by an automated test, reply"
REQUEST_TIMEOUT_SECONDS = 60
HOSTED_BASE = "/v1/hosted-applications"
WORKSPACE_SENDS_PATH = f"{HOSTED_BASE}/workspace-sends"


@dataclass(frozen=True)
class SeededChat:
    """A seeded conversation: its id, the id of its workspace and the file reference of each chat upload."""

    conversation_id: str
    workspace_id: str
    upload_urls: dict[str, str] = field(default_factory=dict)


class ChatWorkspaceSeeder(BaseUtils):
    """Seeds chat workspaces of one user and deletes their conversations afterwards."""

    def __init__(self, client: CodeMieClient):
        super().__init__(client)
        self._conversation_ids: list[str] = []

    def seed(
        self,
        files: Optional[dict[str, str]] = None,
        uploads: Optional[dict[str, str]] = None,
        assistant_id: Optional[str] = None,
    ) -> SeededChat:
        """A conversation whose workspace holds ``files``, plus ``uploads`` as the chat's own uploads.

        ``files`` maps a workspace path to its text; they are written the way the workspace panel
        writes, so they are not listed as uploaded to the chat. ``uploads`` maps a file name to its
        text; each is uploaded and attached to the conversation's user message, so the workspace
        lists it at the root as uploaded to the chat. Without an ``assistant_id`` the history route's
        documented placeholder for imports names the message's assistant.
        """
        request = {"folder": ""}
        if assistant_id is not None:
            request["initial_assistant_id"] = assistant_id
        conversation = self.client.conversations.create(
            ConversationCreateRequest(**request)
        )
        conversation_id = conversation["id"]
        # Registered at once, so the teardown deletes the chat even when a later step fails.
        self._conversation_ids.append(conversation_id)
        upload_urls = {
            name: upload_text_file(self.client, name, content)
            for name, content in (uploads or {}).items()
        }
        ConversationUtils(self.client).upsert_history(
            conversation_id,
            [
                HistoryItem(
                    role="User",
                    message=SEED_MESSAGE,
                    historyIndex=0,
                    date=datetime.now(),
                    fileNames=list(upload_urls.values()),
                ),
                # A user message with no reply is shown as a turn still in progress, which
                # leaves the composer read-only; the reply completes the turn.
                HistoryItem(
                    role="Assistant",
                    message=SEED_REPLY,
                    historyIndex=0,
                    date=datetime.now(),
                    fileNames=[],
                    assistantId=assistant_id or CLI_IMPORT_ASSISTANT_ID,
                ),
            ],
            assistant_id=assistant_id or CLI_IMPORT_ASSISTANT_ID,
        )
        workspace = self.client.workspaces.create(conversation_id)
        for path, content in (files or {}).items():
            self.client.workspaces.write_file(workspace.id, path, content)
        return SeededChat(conversation_id, workspace.id, upload_urls)

    def overwrite(self, chat: SeededChat, path: str, content: str) -> None:
        """Replace the text of a file the chat's workspace already holds."""
        self.client.workspaces.write_file(chat.workspace_id, path, content)

    def cleanup(self) -> None:
        """Delete the conversations this seeder created; a failure is logged and never stops the teardown."""
        for conversation_id in self._conversation_ids:
            try:
                self.client.conversations.delete(conversation_id)
            except Exception as error:
                logger.warning(
                    f"Failed to delete conversation {conversation_id}: {error}"
                )
        self._conversation_ids.clear()


def zip_entries(content: bytes) -> dict[str, bytes]:
    """The entries of a ZIP, by name, with their bytes."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


class RawHostedRequest:
    """A write to the hosted-applications API sent without the SDK, for what the SDK never sends.

    The SDK always sends a valid idempotency key, its own content type and the token of a signed-in
    user, so a request without a key, without a login or from a foreign origin has no SDK call.
    ``token`` is the bearer token of the caller; ``None`` sends no login at all.
    """

    def __init__(self, token: Optional[str]):
        self.token = token

    def post(
        self,
        path: str,
        body: dict[str, Any],
        idempotency_key: Optional[str] = None,
        origin: Optional[str] = None,
        if_match: Optional[str] = None,
    ) -> requests.Response:
        headers = {"Content-Type": "application/json"}
        if self.token is not None:
            headers["Authorization"] = f"Bearer {self.token}"
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key
        if origin is not None:
            headers["Origin"] = origin
        if if_match is not None:
            headers["If-Match"] = if_match
        domain = CredentialsManager.get_required_parameter("CODEMIE_API_DOMAIN")
        return requests.post(
            f"{domain.rstrip('/')}{path}",
            json=body,
            headers=headers,
            verify=VERIFY_SSL,
            timeout=REQUEST_TIMEOUT_SECONDS,
            # A request with no login is answered by the login gateway with a redirect; following it
            # would end on the login page with a 200 and hide the refusal.
            allow_redirects=False,
        )


def new_send_key() -> str:
    """A fresh idempotency key, which the platform accepts (16 to 128 letters, digits and ``._:-``)."""
    return f"send-{uuid4()}"


@dataclass(frozen=True)
class Refusal:
    """How the platform refused a request: its status, its error code and its message."""

    status: int
    code: Optional[str]
    message: str

    @classmethod
    def of_error(cls, error: HTTPError) -> "Refusal":
        """The refusal an SDK call raised."""
        return cls(error_status(error), error_code(error), error_message(error))

    @classmethod
    def of_response(cls, response: requests.Response) -> "Refusal":
        """The refusal a raw request got."""
        try:
            error = response.json()["error"]
        except (KeyError, TypeError, ValueError):
            return cls(response.status_code, None, "")
        details = error.get("details")
        code = details.get("code") if isinstance(details, dict) else None
        return cls(response.status_code, code, error.get("message", ""))


def refusal_of(call: Callable[[], Any]) -> Refusal:
    """The refusal ``call`` raises; the call failing to raise one fails the test."""
    with pytest.raises(HTTPError) as refused:
        call()
    return Refusal.of_error(refused.value)
