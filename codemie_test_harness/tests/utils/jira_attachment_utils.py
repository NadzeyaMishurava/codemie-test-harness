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

"""Helpers for tests that retrieve Jira issue attachments into a conversation workspace."""

import json
import logging
import re
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

from hamcrest import assert_that, has_length

from codemie_test_harness.tests.enums.tools import ProjectManagementTool
from codemie_test_harness.tests.test_data.jira_attachments_test_data import SampleFile
from codemie_test_harness.tests.utils.base_utils import (
    assert_tool_triggered,
    get_random_name,
)
from codemie_test_harness.tests.utils.jira_utils import JiraUtils

logger = logging.getLogger(__name__)

_CREATED_KEY = re.compile(r'"key"\s*:\s*"([A-Z][A-Z0-9_]*-\d+)"')


@dataclass(frozen=True)
class AttachedFile:
    """A file on a Jira issue: Jira's id for it, its name, its bytes and its link in Jira."""

    id: str
    name: str
    content: bytes
    relative_link: str


class IssueWithFiles:
    """A Jira issue of the test. Each sample file is attached once, when it is first asked for."""

    def __init__(self, jira: JiraUtils, key: str, summary: str):
        self.jira = jira
        self.key = key
        self.summary = summary
        self._attached: dict[str, AttachedFile] = {}

    def attach(self, sample: SampleFile) -> AttachedFile:
        """The sample file on the issue; uploaded unless the issue already has it."""
        if sample.name not in self._attached:
            self._attached[sample.name] = self.attach_again(sample)
        return self._attached[sample.name]

    def attach_again(self, sample: SampleFile) -> AttachedFile:
        """Upload the sample file even when the issue already has one of that name."""
        content = sample.build()
        uploaded = self.jira.upload_attachment(self.key, sample.name, content)
        return AttachedFile(
            id=str(uploaded["id"]),
            name=sample.name,
            content=content,
            relative_link=self.jira.relative_link(uploaded["content"]),
        )


def discard_issue(jira: JiraUtils, key: str) -> None:
    """Delete an issue in teardown: a failure is logged and never fails the test."""
    try:
        jira.delete_issue(key)
    except Exception as e:
        logger.warning(f"Failed to delete Jira issue '{key}': {e}")


@contextmanager
def temporary_issue(is_cloud: bool = False) -> Iterator[IssueWithFiles]:
    """A fresh Jira issue without attachments; deleted on exit."""
    jira = JiraUtils(is_cloud=is_cloud)
    summary = f"{get_random_name()} attachments"
    key = jira.create_issue(summary, "Created by an automated test")
    try:
        yield IssueWithFiles(jira, key, summary)
    finally:
        discard_issue(jira, key)


@dataclass
class AttachmentChat:
    """A conversation with an assistant that owns the Jira tool, and the conversation's workspace."""

    client: object
    assistant_utils: object
    conversation_utils: object
    assistant: object
    conversation_id: str
    workspace_id: str

    def ask(self, prompt: str, *expected_tools) -> str:
        """Send the prompt, check the expected tools ran (failed calls count) and return the reply."""
        reply, triggered_tools = self.assistant_utils.ask_assistant(
            self.assistant,
            prompt,
            minimal_response=False,
            conversation_id=self.conversation_id,
            extract_failed_tools=True,
        )
        assert_tool_triggered(expected_tools, triggered_tools)
        return reply

    def tool_output(self, tool) -> str:
        """Everything the tool returned in the saved conversation."""
        return self.conversation_utils.get_tool_output(self.conversation_id, tool)

    def retrieval_result(self) -> dict:
        """The JSON result of the conversation's single Jira tool call."""
        thoughts = self.conversation_utils.get_tool_thoughts(
            self.conversation_id, ProjectManagementTool.JIRA
        )
        assert_that(
            thoughts,
            has_length(1),
            f"one Jira tool call, got {[(t.input_text, t.message) for t in thoughts]}",
        )
        return parse_retrieval_result(thoughts[0].message)

    def file_sizes(self) -> dict:
        """Path -> size of every file in the conversation workspace."""
        return {
            item.path: item.size
            for item in self.client.workspaces.list_files(self.workspace_id)
        }

    def download(self, path: str) -> bytes:
        return self.client.workspaces.download_file(self.workspace_id, path)


def parse_retrieval_result(output: str) -> dict:
    """The retrieval's JSON object; any other output fails with the output in the message."""
    try:
        return json.loads(output)
    except (TypeError, ValueError) as error:
        raise AssertionError(
            f"The attachment retrieval did not return JSON: {output!r}"
        ) from error


def created_issue_keys(tool_output: str) -> list[str]:
    """Keys of the issues that create calls returned in the Jira tool's output."""
    return list(dict.fromkeys(_CREATED_KEY.findall(tool_output)))
