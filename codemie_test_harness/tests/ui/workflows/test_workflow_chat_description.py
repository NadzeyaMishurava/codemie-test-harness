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

"""Tests for workflow description displayed in workflow chat intro area.

TC-001: A workflow with a configured description shows that description in the
workflow chat intro/welcome area before any message is sent.

Acceptance criteria covered:
- AC-1: Workflow chat displays the workflow description when configured.
- AC-2: Description appears in the same intro area used by assistant chat.
- AC-3 (inline): No empty placeholder / broken-layout element is present.
"""

import pytest
from hamcrest import assert_that, equal_to

from codemie_test_harness.tests.ui.pageobject.chats.chat_page import ChatPage
from codemie_test_harness.tests.ui.pageobject.workflows import (
    EditWorkflowPage,
    WorkflowDetailsPage,
    WorkflowsPage,
)
from codemie_test_harness.tests.ui.test_data.workflows_test_data import (
    NON_WRITER_STARTER_EDIT,
    WORKFLOW_UPDATE_ACCESS_DENIED_ERROR,
    WorkflowStartersUiDataFactory,
)


@pytest.mark.sanity
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflow_chat_displays_description(page, test_workflow_with_description):
    """Workflow with a configured description shows it in the workflow chat intro area.

    Steps:
    1. Arrange  — fixture creates a workflow whose ``description`` field is set to a
                  unique per-run string.
    2. Act      — navigate to workflow details, click Run Chat; browser lands on
                  /chats/<id>.
    3. Assert   — AC-1: description text is visible in the chat intro area.
                  AC-2: text is scoped inside the ChatPromptStarters intro container.
                  AC-3 (inline): no empty description placeholder element is present.
    """
    workflow, description_text = test_workflow_with_description

    # Act: open the workflow details page and start a chat session
    details_page = WorkflowDetailsPage(page)
    details_page.navigate_to(workflow.id)
    details_page.click_run_chat()

    chat_page = ChatPage(page)

    # Wait for the chat input to confirm the page has fully loaded
    chat_page.should_have_chat_input_visible()

    # Assert AC-1 & AC-2: description is visible in the intro/welcome area
    chat_page.should_show_chat_description(description_text)

    # Assert AC-3 (inline negative path): no empty description placeholder in DOM
    chat_page.should_not_show_empty_description_placeholder()


# @case add-configurable-conversation-starters-to_TC_005
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.prod_regression
def test_workflow_chat_shows_conversation_starters_and_click_fills_prompt(
    page, create_starters_workflow
):
    """A new workflow chat shows the seeded starters as buttons in order; clicking one
    puts its text in the prompt input and sends nothing."""
    workflow, data = create_starters_workflow()

    details_page = WorkflowDetailsPage(page)
    details_page.navigate_to(workflow.id)
    details_page.click_run_chat()

    chat_page = ChatPage(page)
    chat_page.should_have_chat_input_visible()
    chat_page.should_show_conversation_starters(data.starters)

    chat_page.click_conversation_starter(data.starters[1])

    chat_page.should_have_prompt_text(data.starters[1])
    chat_page.should_have_no_user_messages()
    # The intro with its starters stays only while the chat has no message.
    chat_page.should_show_conversation_starters(data.starters)


# @case add-configurable-conversation-starters-to_TC_006
@pytest.mark.workflow
@pytest.mark.ui
def test_workflow_chat_shows_edited_conversation_starters_and_none_after_clearing(
    page, create_starters_workflow, workflow_utils
):
    """Starters saved through the API show in the next new chat; after clearing them the
    intro shows the description and no starter area."""
    workflow, data = create_starters_workflow()
    edited_starters = WorkflowStartersUiDataFactory.starters("Edited", 2)
    details_page = WorkflowDetailsPage(page)
    chat_page = ChatPage(page)

    workflow_utils.update_workflow(
        workflow, start_hint=data.start_hint, conversation_starters=edited_starters
    )
    details_page.navigate_to(workflow.id)
    details_page.click_run_chat()

    chat_page.should_have_chat_input_visible()
    chat_page.should_show_conversation_starters(edited_starters)

    workflow_utils.update_workflow(
        workflow, start_hint=data.start_hint, conversation_starters=[]
    )
    details_page.navigate_to(workflow.id)
    details_page.click_run_chat()

    chat_page.should_have_chat_input_visible()
    chat_page.should_show_chat_description(data.description)
    chat_page.should_not_show_conversation_starters()


# @case add-configurable-conversation-starters-to_TC_009
@pytest.mark.workflow
@pytest.mark.ui
def test_workflow_non_writer_cannot_edit_starters_and_sees_them_in_new_chat(
    page, create_starters_workflow, starters_non_writer, workflow_utils
):
    """A project member without WRITE is offered no edit action, is refused on a direct
    edit, and still sees the seeded starters in a new chat."""
    workflow, data = create_starters_workflow()
    workflows_page = WorkflowsPage(page)
    details_page = WorkflowDetailsPage(page)

    workflows_page.open_workflow_from_all_workflows(workflow.name)
    details_page.should_have_workflow_name(workflow.name)
    details_page.click_configuration()
    details_page.should_not_offer_edit()

    edit_page = EditWorkflowPage(page)
    edit_page.navigate_to(workflow.id)
    config_panel = edit_page.open_workflow_config_panel()
    config_panel.conversation_starters.fill_row(1, NON_WRITER_STARTER_EDIT)
    # The backend refuses this user's save, so no "saved" confirmation is awaited here.
    config_panel.click_save()
    edit_page.click_save()

    edit_page.toast.should_show_error_text(WORKFLOW_UPDATE_ACCESS_DENIED_ERROR)
    assert_that(
        workflow_utils.get_workflow(workflow.id).conversation_starters,
        equal_to(data.starters),
        "A refused save by a user without WRITE must leave the starters unchanged.",
    )

    workflows_page.open_workflow_from_all_workflows(workflow.name)
    details_page.click_run_chat()

    chat_page = ChatPage(page)
    chat_page.should_have_chat_input_visible()
    chat_page.should_show_conversation_starters(data.starters)
