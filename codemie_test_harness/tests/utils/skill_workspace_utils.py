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

"""Helpers for tests of skill bundle files in the conversation workspace."""

import hashlib
import mimetypes
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable

from codemie_sdk.models.assistant import (
    AssistantChatRequest,
    ToolDetails,
    ToolKitDetails,
    VirtualAssistantChatRequest,
)
from requests import HTTPError

from codemie_test_harness.tests.enums.tools import AgentWorkspaceTool, Toolkit
from codemie_test_harness.tests.test_data.skill_workspace_test_data import (
    BUNDLE_SKILL_MD_TEMPLATE,
    SEED_PROMPT,
    SKILL_FOLDER_ID_LENGTH,
    SKILL_FOLDER_PREFIX,
    TURN_RUNNING_REASON,
    BundleFile,
)
from codemie_test_harness.tests.utils.workspace_script_utils import build_file_token


def skill_folder(skill) -> str:
    """The workspace folder that holds a skill's files: ``skills/<name>-<first 8 chars of id>``."""
    return f"{SKILL_FOLDER_PREFIX}{skill.name}-{skill.id[:SKILL_FOLDER_ID_LENGTH]}"


def folder_paths(skill, bundle: Iterable[BundleFile]) -> list[str]:
    """Workspace paths the files of ``bundle`` take once ``skill`` is placed in a workspace."""
    folder = skill_folder(skill)
    return [f"{folder}/{bundle_file.path}" for bundle_file in bundle]


def list_paths(client, workspace_id: str) -> list[str]:
    """Paths of every file currently listed in the workspace."""
    return [item.path for item in client.workspaces.list_files(workspace_id)]


def skill_blob_token(skill_id: str, path: str, content: str) -> str:
    """File reference of a skill's stored file, as the backend encodes it.

    The stored file lives under the owner ``skill-<skill id>`` with a content-addressed name
    ``<first 32 hex chars of the content's sha-256>/<path>``. The mime type is the one the
    backend guesses from the path when it stores the skill file, and copies onto the workspace
    row: a download matches the token's mime type against that row, so ``text/plain`` for
    ``note.md`` (stored as ``text/markdown``) 404s.
    """
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    mime_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
    return build_file_token(mime_type, f"skill-{skill_id}", f"{digest[:32]}/{path}")


def send_message(assistant_utils, assistant, conversation_id: str) -> str:
    """Send one message in the conversation; the skill files are placed before the assistant answers."""
    return assistant_utils.ask_assistant(
        assistant, SEED_PROMPT, conversation_id=conversation_id
    )


def send_virtual_message(client, llm_model_type: str, skills, conversation_id: str):
    """Send one message in a chat with no assistant record (an inline assistant definition).

    The inline assistant carries ``skills`` and the workspace script tool, so its skill files are
    placed in the conversation's workspace before it answers, as for a saved assistant."""
    request = VirtualAssistantChatRequest(
        llm_model_type=llm_model_type,
        system_prompt="Answer briefly and never call a tool unless asked.",
        toolkits=[
            ToolKitDetails(
                toolkit=Toolkit.AGENT_WORKSPACE,
                tools=[
                    ToolDetails(name=AgentWorkspaceTool.EXECUTE_WORKSPACE_SCRIPT.value)
                ],
            )
        ],
        skill_ids=[skill.id for skill in skills],
        conversation_id=conversation_id,
        text=SEED_PROMPT,
    )
    return client.assistants.ask_virtual(request)


def send_message_with_chat_skills(client, assistant, skills, conversation_id: str):
    """Send one message that adds ``skills`` at chat level (request ``skill_ids``), not on the assistant.

    The server merges the request's skill ids into the assistant's own for this request only."""
    request = AssistantChatRequest(
        text=SEED_PROMPT,
        content_raw=f"<p>{SEED_PROMPT}</p>",
        conversation_id=conversation_id,
        stream=False,
        skill_ids=[skill.id for skill in skills],
    )
    return client.assistants.chat(assistant_id=assistant.id, request=request)


def write_skill_bundle_zip(path: Path, name: str, bundle: Iterable[BundleFile]) -> Path:
    """Write a skill bundle zip as the UI imports it: ``SKILL.md`` plus the bundle files at their paths."""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("SKILL.md", BUNDLE_SKILL_MD_TEMPLATE.replace("__NAME__", name))
        for bundle_file in bundle:
            archive.writestr(bundle_file.path, bundle_file.content)
    return path


def is_turn_running_rejection(error: HTTPError) -> bool:
    """Whether the request was refused because another answer is running in the conversation."""
    response = error.response
    if response is None or response.status_code != 409:
        return False
    try:
        details = response.json()["error"]["details"]
    except (ValueError, KeyError, TypeError):
        return False
    return isinstance(details, dict) and details.get("reason") == TURN_RUNNING_REASON


def send_messages_in_parallel(
    assistant_utils, assistant, conversation_id: str, count: int
) -> tuple[list[str], list[HTTPError]]:
    """Send ``count`` messages at the same moment in one conversation.

    One conversation runs one answer at a time: a request that arrives while another
    answer runs is refused with 409 ``turn_running``. Returns the replies and those
    refusals; any other error is raised.
    """
    replies: list[str] = []
    refusals: list[HTTPError] = []
    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [
            pool.submit(send_message, assistant_utils, assistant, conversation_id)
            for _ in range(count)
        ]
        for future in futures:
            try:
                replies.append(future.result())
            except HTTPError as error:
                if not is_turn_running_rejection(error):
                    raise
                refusals.append(error)
    return replies, refusals
