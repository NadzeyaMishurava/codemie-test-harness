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

"""Test data for the Generate Workflow with AI UI popup and workflow categories."""

from dataclasses import dataclass

import pytest

from codemie_test_harness.tests.test_data.workspace_script_test_data import JIRA_TOOL
from codemie_test_harness.tests.utils.base_utils import get_random_name

# A valid NL description used to fill the "What should your workflow do?"
# textarea in the "Generate Workflow with AI" popup happy-path UI tests
# (TC-01/TC-02/TC-03) that only need *some* generated workflow to render,
# edit, or drag on the canvas — the exact behavior doesn't matter for those.
GENERATE_WORKFLOW_DESCRIPTION = "Create a workflow that will say hi. Nothing else"

# Tooltip shown on the disabled "Remove" option for a workflow execution
# history item that is still linked to a live conversation.
EXECUTION_REMOVE_BLOCKED_TOOLTIP_TEXT = (
    "This execution is part of a Chat and can't be deleted from this interface"
)

# Minimal YAML used when a workflow is created through the UI form
CATEGORIES_WORKFLOW_YAML = """
assistants:
  - id: categories_assistant
    system_prompt: You are helpful assistant

states:
  - id: categories_assistant
    assistant_id: categories_assistant
    next:
      state_id: end
"""

# The UI categories field accepts at most this many categories
MAX_UI_CATEGORIES = 3


@dataclass
class WorkflowCategoriesUiData:
    """Names for the workflows used by the categories UI tests.

    Both names share ``prefix`` so the list can be narrowed with the search box
    and the category filter checked on just these two workflows.
    """

    prefix: str
    with_category_name: str
    without_category_name: str


class WorkflowCategoriesUiDataFactory:
    """Factory producing unique names for the categories UI tests."""

    @staticmethod
    def create() -> WorkflowCategoriesUiData:
        prefix = get_random_name()
        return WorkflowCategoriesUiData(
            prefix=prefix,
            with_category_name=f"{prefix}-with-cat",
            without_category_name=f"{prefix}-no-cat",
        )


# Exchange "Read messages" tool bound to a workflow Tool node. Its Folder, Start and
# Count arguments are required: codemie's args_schema extraction
# (ToolConfigExtractor) marks a non-optional field required unless its default is frozen,
# and ReadInput's folder/start/count defaults are plain ones
# (codemie_tools.ms_exchange.tools). Start is an int with ge=0, so 0 is a valid value.
EXCHANGE_TOOLKIT_NAME = "Microsoft Exchange"
EXCHANGE_READ_TOOL_NAME = "Exchange: Read messages"
EXCHANGE_READ_TOOL_ID = "exchange_read"
EXCHANGE_READ_FOLDER = "ocr"
EXCHANGE_READ_COUNT = 10
EXCHANGE_READ_START = 0

WORKFLOW_UPDATED_TOAST = "Workflow has been updated successfully!"

# Saving a global workflow whose script step may call the Jira tool through the author's own
# integration: the editor shows this one warning toast, kept open for 8 s (3 s is the default).
OWNER_INTEGRATION_TOAST = (
    "Saved. Script steps run these tools under the workflow author's integration "
    f"for everyone who runs the workflow: {JIRA_TOOL}."
)
# Part of the backend's raw warning message, which no toast may show.
OWNER_INTEGRATION_RAW_MESSAGE = "runs under the workflow author's integration ("
# Open time is measured from when the test first sees the toast, so it reads a little under the
# real 8 s; the lower bound rules out anything near the 3 s default, the upper bound leaves room
# for a slow runner and the closing animation.
OWNER_INTEGRATION_TOAST_MIN_OPEN_MS = 6_500
OWNER_INTEGRATION_TOAST_MAX_OPEN_MS = 11_000


# Conversation starters field of the workflow forms (WorkflowConversationStartersField.tsx,
# workflowSchema.ts) and the refusal shown when a user without WRITE saves a workflow.
MAX_UI_CONVERSATION_STARTERS = 4
CONVERSATION_STARTERS_HINT = "These will appear as suggestions to the user when they start a new chat with this workflow."
CONVERSATION_STARTERS_LIMIT_NOTE = "You can add up to 4 conversation starters."
BLANK_CONVERSATION_STARTERS_NOTE = "Empty conversation starters are not saved."
CONVERSATION_STARTER_TOO_LONG_ERROR = (
    "Conversation starter must be at most 200 characters"
)
TOO_LONG_CONVERSATION_STARTER = "a" * 201
# The Configure form of the workflow details page saves without running the form validation:
# a starter over 200 characters shows the inline error and is still sent, and the backend's
# 422 opens error toasts (WorkflowExecutionConfigForm.tsx; the Edit page validates first).
CONFIGURE_FORM_SAVES_INVALID_STARTERS_BUG = (
    "known bug: workflow-configure-form-sends-a-save-its-validation-refuses"
)
WORKFLOW_UPDATE_ACCESS_DENIED_ERROR = (
    "Access denied: You do not have the necessary permissions to update this entity."
)
NON_WRITER_STARTER_EDIT = "Non-writer edit"


@dataclass
class WorkflowStartersUiData:
    """Per-run name, description, start hint and starters of a workflow seeded for UI tests."""

    name: str
    description: str
    start_hint: str
    starters: list[str]


class WorkflowStartersUiDataFactory:
    """Factory producing unique workflow data and starter strings for starters UI tests."""

    @staticmethod
    def starters(label: str, count: int) -> list[str]:
        suffix = get_random_name()
        return [f"{label} starter {index} {suffix}" for index in range(1, count + 1)]

    @staticmethod
    def create(starters_count: int = 3) -> WorkflowStartersUiData:
        suffix = get_random_name()
        return WorkflowStartersUiData(
            name=get_random_name(),
            description=f"Workflow with conversation starters {suffix}",
            start_hint=f"Start hint {suffix}",
            starters=WorkflowStartersUiDataFactory.starters("Seeded", starters_count),
        )


# ---------------------------------------------------------------------------
# Uses label on a global (marketplace) workflow card
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkflowUsesLabelScenario:
    """How often the test account runs a published workflow and what its card shows.

    ``unique_users`` is the count the card renders: every run here is by the same
    account, which counts once. ``caption`` is the visible text of the uses label,
    ``exact_label`` its aria-label and tooltip.
    """

    executions: int
    unique_users: int
    caption: str
    exact_label: str


WORKFLOW_USES_LABEL_SCENARIOS = [
    pytest.param(
        WorkflowUsesLabelScenario(
            executions=0, unique_users=0, caption="0 uses", exact_label="0 total uses"
        ),
        id="zero-uses",
    ),
    pytest.param(
        WorkflowUsesLabelScenario(
            executions=1, unique_users=1, caption="1 use", exact_label="1 total use"
        ),
        id="one-use",
    ),
]

# A count the stand cannot reach: the marketplace list response is rewritten to serve it
COMPACT_USES_COUNT = 1200
COMPACT_USES_CAPTION = "1.2K uses"
COMPACT_USES_EXACT_LABEL = "1,200 total uses"
