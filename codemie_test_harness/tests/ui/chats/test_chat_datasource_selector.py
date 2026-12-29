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

"""UI tests: choosing the datasources of a chat, in the Configuration panel and in the
chat input toolbar.

Both places read and write one selection. The Configuration field applies each change at
once; the toolbar modal applies its draft on Confirm. Cases that look at the chat request
assert only the outbound model request captured in the browser, never the answer.
"""

from datetime import datetime

import pytest
from requests import HTTPError

from codemie_sdk.models.conversation import ConversationCreateRequest, HistoryItem
from codemie_test_harness.tests.test_data.file_test_data import file_test_data
from codemie_test_harness.tests.ui.pageobject.chats.chat_page import ChatPage
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.test_data.chat_datasource_selector_test_data import (
    CONFIGURATION,
    KNOWLEDGE_BASE_BADGE,
    MALFORMED_STORED_SELECTION,
    MESSAGE_TEXT,
    OTHER_PLACE,
    PLACES,
    RESET_BY_TAG_TOAST,
    TOOLBAR,
    default_indication,
    ordering_datasource_names,
    stored_selection_key,
    well_formed_stored_selection,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.constants import FILES_PATH
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)


@pytest.fixture
def file_datasource_factory(datasource_utils, default_embedding_llm):
    """Factory ``(name=None, project_name=None) -> DataSource``: a completed file datasource,
    deleted on teardown (a failed delete is logged)."""
    created = []

    def _create(name: str = None, project_name: str = None):
        file_name = file_test_data[2][0]
        params = {
            "name": name or get_random_name(),
            "description": f"[Autotest] {file_name} for the chat datasource selector",
            "files": [str(FILES_PATH / file_name)],
            "embeddings_model": default_embedding_llm.base_name,
        }
        if project_name:
            params["project_name"] = project_name
        datasource = datasource_utils.create_file_datasource(**params)
        created.append(datasource)
        return datasource

    yield _create

    for datasource in created:
        datasource_utils.safe_delete_datasource(datasource)


@pytest.fixture
def second_datasource(file_datasource_factory):
    """A second completed file datasource in the default project, with its own name."""
    return file_datasource_factory()


@pytest.fixture
def other_project_datasource(project, file_datasource_factory):
    """A completed file datasource in a freshly created second project. The project is
    requested first so it is torn down after the datasource."""
    return file_datasource_factory(project_name=project().name)


@pytest.fixture
def ordering_datasources(file_datasource_factory):
    """``(target, decoy)``: the target sorts last by name and is created first (so it is not
    first by date either); the decoy leads both orders among the two."""
    target_name, decoy_name = ordering_datasource_names()
    target = file_datasource_factory(name=target_name)
    decoy = file_datasource_factory(name=decoy_name)
    return target, decoy


@pytest.fixture
def new_chat_with_datasource(page, navigate_to_new_chat_page, file_datasource):
    """``(chat_page, datasource)``: a new chat with the Configuration panel open, for a
    user who has a completed datasource."""
    chat_page = navigate_to_new_chat_page(page)
    chat_page.open_configuration()
    return chat_page, file_datasource


@pytest.fixture
def other_user_chat_page(new_context, platform_user):
    """A ``ChatPage`` of a fresh user in its own signed-in browser context, who opens a chat
    created through that user's own client. The chat is deleted on teardown."""
    reader_page = new_context().new_page()
    LoginPage(reader_page).login_suppressing_popups(
        platform_user.email,
        platform_user.password,
        platform_user.user_id,
        CredentialsManager.get_parameter("FRONTEND_URL", ""),
    )
    reader_page.set_viewport_size({"width": 1920, "height": 980})
    conversation = platform_user.client.conversations.create(
        ConversationCreateRequest(folder="")
    )
    yield ChatPage(reader_page), conversation.get("id")

    try:
        platform_user.client.conversations.delete(conversation.get("id"))
    except HTTPError as e:
        logger.warning(f"Failed to delete conversation {conversation.get('id')}: {e}")


@pytest.fixture
def workflow_chat_id(workflow_with_virtual_assistant, conversation_utils):
    """Id of a workflow chat (a conversation of a workflow). Deleted on teardown."""
    workflow = workflow_with_virtual_assistant(get_random_name().replace("_", "-"))
    conversation = conversation_utils.create_conversation(
        initial_assistant_id=workflow.id, is_workflow_conversation=True
    )
    yield conversation["id"]
    try:
        conversation_utils.delete_conversation(conversation["id"])
    except Exception as e:
        logger.warning(f"Failed to delete conversation {conversation['id']}: {e}")


@pytest.fixture
def shared_conversation_token(client, assistant_factory, conversation_utils):
    """Share token of a conversation that holds one saved exchange. Deleted on teardown."""
    chat_assistant = assistant_factory.create()
    conversation = client.conversations.create(
        ConversationCreateRequest(initial_assistant_id=chat_assistant.id, folder="")
    )
    chat_id = conversation.get("id")
    conversation_utils.upsert_history(
        conversation_id=chat_id,
        history=[
            HistoryItem(
                role="User",
                message=MESSAGE_TEXT,
                messageRaw=f"<p>{MESSAGE_TEXT}</p>",
                historyIndex=0,
                date=datetime.now(),
                fileNames=[],
            ),
            HistoryItem(
                role="Assistant",
                message="Hello",
                historyIndex=0,
                date=datetime.now(),
                fileNames=[],
            ),
        ],
        assistant_id=chat_assistant.id,
    )
    yield conversation_utils.share_conversation(chat_id).token
    try:
        client.conversations.delete(chat_id)
    except HTTPError as e:
        logger.warning(f"Failed to delete conversation {chat_id}: {e}")


# @case ui-datasource-selector-in-chat_TC_001
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
def test_chat_shows_both_datasource_controls(new_chat_with_datasource):
    """The Datasource Context selector is in the Configuration panel, and the Datasources
    button sits directly after the Skills button in the chat input toolbar.

    The user has a completed datasource, so the controls are available.
    """
    chat_page, _ = new_chat_with_datasource

    chat_page.datasources.should_have_configuration_selector_visible()
    chat_page.datasources.should_have_toolbar_button_directly_after_skills()


# @case ui-datasource-selector-in-chat_TC_002
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.parametrize("place", PLACES)
def test_datasource_list_covers_every_accessible_project(
    place, new_chat_with_datasource, other_project_datasource
):
    """The list lists completed datasources of the default project and of another project,
    each with its name and context type badge."""
    chat_page, default_project_datasource = new_chat_with_datasource

    chat_page.datasources.open(place)

    chat_page.datasources.should_find_by_search(
        place, default_project_datasource.name, KNOWLEDGE_BASE_BADGE
    )
    chat_page.datasources.should_find_by_search(
        place, other_project_datasource.name, KNOWLEDGE_BASE_BADGE
    )


# @case ui-datasource-selector-in-chat_TC_003
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.parametrize("place", PLACES)
def test_datasource_search_narrows_list_and_keeps_ticked_datasources(
    place, new_chat_with_datasource, second_datasource
):
    """Searching narrows the list to the matching datasource; ticked datasources stay
    ticked while the search changes and after it is cleared."""
    chat_page, first = new_chat_with_datasource

    chat_page.datasources.open(place)
    chat_page.datasources.should_narrow_to(
        place, listed=first.name, hidden=second_datasource.name
    )
    chat_page.datasources.toggle(place, first.name)
    chat_page.datasources.find_and_toggle(place, second_datasource.name)
    chat_page.datasources.clear_search(place)

    chat_page.datasources.should_keep_selection(
        place, first.name, second_datasource.name
    )


# @case ui-datasource-selector-in-chat_TC_004
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.parametrize("place", PLACES)
def test_reopened_datasource_list_shows_selected_first(
    place, page, navigate_to_new_chat_page, ordering_datasources
):
    """A selected datasource that sorts last in the list is listed first after the list is
    closed and reopened."""
    target, _ = ordering_datasources
    chat_page = navigate_to_new_chat_page(page)
    chat_page.open_configuration()

    chat_page.datasources.open(place)
    chat_page.datasources.should_not_list_first(place, target.name)
    chat_page.datasources.close(place)
    chat_page.datasources.select(place, target.name)
    chat_page.datasources.open(place)
    # select() typed the name into the search field, which the dropdown keeps while closed
    chat_page.datasources.clear_search(place)

    chat_page.datasources.should_list_unfiltered(place)
    chat_page.datasources.should_list_selected_first(place, target.name)


# @case ui-datasource-selector-in-chat_TC_005
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
def test_fresh_chat_shows_default_indication_and_sends_no_datasource(
    page, assistant, kb_context, file_datasource, open_chat_for_assistant
):
    """With nothing selected, Configuration shows 'Default: <assistant datasource>', the
    toolbar tooltip and the modal hint name the assistant's datasource, and the model request
    has no context_override field."""
    chat_assistant = assistant(context=kb_context(file_datasource))
    chat_page = open_chat_for_assistant(page, chat_assistant.id)
    chat_page.open_configuration()

    chat_page.datasources.should_have_default_badge_text(
        default_indication(file_datasource.name)
    )
    chat_page.datasources.should_have_toolbar_button_visible()
    chat_page.datasources.hover_toolbar_button()
    chat_page.datasources.should_have_default_in_tooltip(file_datasource.name)
    chat_page.datasources.open(TOOLBAR)
    chat_page.datasources.should_have_default_hint_in_modal(
        default_indication(file_datasource.name)
    )
    chat_page.datasources.close(TOOLBAR)

    request = chat_page.send_message_and_capture_model_request(MESSAGE_TEXT)

    chat_page.should_not_carry_context_override(request)


# @case ui-datasource-selector-in-chat_TC_006
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
def test_tagging_another_assistant_resets_selection_and_hides_controls(
    new_chat_with_datasource, assistant_factory
):
    """Tagging another assistant in the prompt resets the selection with an info toast and
    removes both controls; deleting the tag brings them back showing Default."""
    chat_page, datasource = new_chat_with_datasource
    other_assistant = assistant_factory.create()
    chat_page.datasources.select(TOOLBAR, datasource.name)
    chat_page.datasources.should_show_selection(CONFIGURATION, datasource.name)

    chat_page.tag_assistant_without_sending(other_assistant.name)

    chat_page.toast.should_show(RESET_BY_TAG_TOAST, ("info",))
    chat_page.datasources.should_not_be_in_dom()

    chat_page.remove_assistant_tag()

    chat_page.should_have_empty_prompt()
    chat_page.datasources.should_show_default(CONFIGURATION)
    chat_page.datasources.should_show_default(TOOLBAR)


# @case ui-datasource-selector-in-chat_TC_008
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.parametrize("place", PLACES)
def test_selected_datasource_is_sent_and_survives_reload(
    place, new_chat_with_datasource
):
    """The datasource selected in either place goes out as context_override with its id, and
    after a reload both places still show it. A different new chat in the same browser
    session does not inherit it: Default in both places and no context_override sent."""
    chat_page, datasource = new_chat_with_datasource
    first_chat_id = chat_page.chat_id
    chat_page.datasources.select(place, datasource.name)

    request = chat_page.send_message_and_capture_model_request(MESSAGE_TEXT)
    chat_page.wait_for_assistant_response()

    chat_page.should_carry_context_override(request, [datasource.id])
    chat_page.refresh_page()
    chat_page.should_have_chat_input_visible()
    chat_page.open_configuration()
    chat_page.datasources.should_show_selection(CONFIGURATION, datasource.name)
    chat_page.datasources.should_show_selection(TOOLBAR, datasource.name)

    chat_page.start_new_chat()
    chat_page.should_have_left_chat(first_chat_id)
    chat_page.should_have_chat_input_visible()
    chat_page.open_configuration()
    chat_page.datasources.should_show_default(CONFIGURATION)
    chat_page.datasources.should_have_default_badge_text(default_indication())
    chat_page.datasources.should_show_default(TOOLBAR)
    second_request = chat_page.send_message_and_capture_model_request(MESSAGE_TEXT)

    chat_page.should_not_carry_context_override(second_request)


# @case offer-retry-on-earlier-failed_TC_007
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
def test_retry_on_earlier_failed_turn_sends_selected_datasource(
    page, file_datasource, failed_earlier_turn_conversation
):
    """Retry on a failed earlier turn answered by the chat's own assistant sends the
    datasource selected in the chat as context_override with its id."""
    _assistant, conversation_id, _texts = failed_earlier_turn_conversation
    chat_page = ChatPage(page)
    chat_page.open_conversation(conversation_id)
    chat_page.dismiss_guided_tour_if_shown()
    chat_page.datasources.select(TOOLBAR, file_datasource.name)

    request = chat_page.click_retry_in_turn_and_capture_model_request(2)

    chat_page.should_carry_context_override(request, [file_datasource.id])


# @case ui-datasource-selector-in-chat_TC_009
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.parametrize("place", PLACES)
def test_cleared_selection_sends_no_datasource(place, new_chat_with_datasource):
    """After the selection is cleared (Clear in Configuration, Clear All plus Confirm in the
    toolbar) both places show Default and the model request has no context_override."""
    chat_page, datasource = new_chat_with_datasource
    chat_page.datasources.select(place, datasource.name)
    chat_page.datasources.should_show_selection(place, datasource.name)

    chat_page.datasources.clear(place)

    chat_page.datasources.should_show_default(CONFIGURATION)
    chat_page.datasources.should_show_default(TOOLBAR)
    request = chat_page.send_message_and_capture_model_request(MESSAGE_TEXT)
    chat_page.should_not_carry_context_override(request)


# @case ui-datasource-selector-in-chat_TC_014
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
def test_user_without_accessible_datasource_sees_no_controls(
    other_user_chat_page, file_datasource
):
    """A user with no completed datasource of their own sees neither control, although
    another user's private datasource exists, and the model request has no context_override."""
    chat_page, chat_id = other_user_chat_page

    availability = chat_page.datasources.open_chat_and_get_availability_check(
        chat_page, chat_id
    )

    chat_page.datasources.should_report_no_completed_datasource(availability)
    chat_page.should_have_chat_input_visible()
    chat_page.open_configuration()
    chat_page.datasources.should_not_be_in_dom()
    request = chat_page.send_message_and_capture_model_request(MESSAGE_TEXT)
    chat_page.should_not_carry_context_override(request)


# @case ui-datasource-selector-in-chat_TC_015
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.parametrize("place", PLACES)
def test_selection_change_in_one_place_shows_in_the_other(
    place, new_chat_with_datasource
):
    """A selection made in one place shows in the other, and clearing it there brings the
    Default indication back in the other."""
    chat_page, datasource = new_chat_with_datasource
    other = OTHER_PLACE[place]

    chat_page.datasources.select(place, datasource.name)

    chat_page.datasources.should_show_selection(other, datasource.name)

    chat_page.datasources.clear(place)

    chat_page.datasources.should_show_default(other)


# @case ui-datasource-selector-in-chat_TC_016
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.workflow
@pytest.mark.ui
def test_datasource_controls_are_hidden_in_workflow_chat(
    page, file_datasource, workflow_chat_id
):
    """A workflow chat has no Datasources button and no Datasource Context selector,
    though a completed datasource exists."""
    chat_page = ChatPage(page)
    page.set_viewport_size({"width": 1920, "height": 980})
    checks = chat_page.datasources.watch_availability_checks()

    chat_page.navigate_to(workflow_chat_id)

    chat_page.should_have_chat_input_visible()
    chat_page.should_show_workflow_details_button()
    # A workflow chat hides the controls by rule and sends no availability check, so absence
    # is asserted once the page is idle (and once any check that was sent has been answered)
    chat_page.datasources.should_not_be_in_dom_once_settled(checks)


# @case ui-datasource-selector-in-chat_TC_016
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
def test_datasource_controls_are_hidden_on_shared_chat_page(
    page, file_datasource, shared_conversation_token
):
    """A shared conversation page has no Datasources button and no Datasource Context
    selector, though a completed datasource exists."""
    chat_page = ChatPage(page)
    checks = chat_page.datasources.watch_availability_checks()

    chat_page.navigate_to_shared_conversation(shared_conversation_token)

    chat_page.should_show_shared_conversation_view()
    # The shared view renders no prompt or configuration, so no availability check is sent;
    # absence is asserted once the page is idle (and once any check that was sent has been answered)
    chat_page.datasources.should_not_be_in_dom_once_settled(checks)


# @case ui-datasource-selector-in-chat_TC_017
@pytest.mark.chat
@pytest.mark.datasource
@pytest.mark.ui
def test_malformed_stored_selection_is_dropped_and_chat_shows_default(
    client, new_chat_with_datasource
):
    """A stored selection of the wrong shape is ignored on load: both places show Default
    and the toolbar has no count badge. A well-formed one under the same key is shown, which
    proves the app reads that key."""
    chat_page, datasource = new_chat_with_datasource
    key = stored_selection_key(client.users.about_me().user_id, chat_page.chat_id)
    chat_page.seed_local_storage(
        key, well_formed_stored_selection(datasource.id, datasource.name)
    )
    chat_page.refresh_page()
    chat_page.should_have_chat_input_visible()
    chat_page.open_configuration()
    chat_page.datasources.should_show_selection(CONFIGURATION, datasource.name)
    chat_page.datasources.should_show_selection(TOOLBAR, datasource.name)

    chat_page.seed_local_storage(key, MALFORMED_STORED_SELECTION)
    chat_page.refresh_page()
    chat_page.should_have_chat_input_visible()
    chat_page.open_configuration()

    chat_page.datasources.should_show_default(CONFIGURATION)
    chat_page.datasources.should_show_default(TOOLBAR)
