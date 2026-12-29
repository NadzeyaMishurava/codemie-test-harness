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
UI Test Suite for Chat Feature - Critical Happy Path Scenarios

This test suite implements UI automated tests for the "chat" feature
following Page Object Model (POM) best practices as specified in the ticket.

Test Coverage:
- Critical happy path for chat creation workflow
- Message sending and receiving functionality
- Basic chat interface interactions
- Navigation and UI component verification

Exclusions (as per requirements):
- Edge cases and negative scenarios
- Advanced error handling scenarios
- Complex multi-user scenarios

Architecture:
- Follows Page Object Model (POM) pattern
- Reusable UI components abstracted into dedicated classes
- Comprehensive locator strategies with fallbacks
- Property-based element access for maintainability
- Integration with ChatConfigurationModal component
"""

import pytest
from hamcrest import equal_to, assert_that, has_key

from codemie_test_harness.tests.ui.pageobject.chats.chat_page import ChatPage
from codemie_test_harness.tests.ui.pageobject.chats.chats_sidebar import ChatsSidebar
from codemie_test_harness.tests.ui.pageobject.profile.date_time_format_card import (
    DateTimeFormatCard,
)
from codemie_test_harness.tests.ui.test_data.date_format_test_data import (
    DMY_DOT,
    to_local,
)
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.ui.pageobject.components.external_host_traffic import (
    ExternalHostTraffic,
)
from codemie_test_harness.tests.ui.test_data.links_names_test_data import (
    AssistantNames,
)
from codemie_test_harness.tests.ui.test_data.chat_test_data import (
    BUNDLED_AI_RUN_ICON_FILES,
    CHAT_ERROR_MESSAGE,
    CHATBOT_ASSISTANT_SLUG,
    CHATBOT_ICON_FILE,
    FAILED_FIRST_MESSAGE,
    MESSAGE_FAILURE_FIRST_READ,
    MESSAGE_FAILURE_HTTP_500,
    MESSAGE_FAILURE_MID_STREAM,
    MESSAGE_FAILURE_PARTIAL_REPLY,
    RECOVERY_SECOND_MESSAGE,
    FAQ_ASSISTANT_SLUG,
    FAQ_ICON_FILE,
    bundled_icon_stem,
    sidebar_assistant_name,
    get_simple_test_message,
    get_coding_question_message,
    get_coding_help_message,
    get_long_running_prompt_message,
)


@pytest.mark.smoke
@pytest.mark.sanity
@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_chat_page_elements_visibility(page, navigate_to_new_chat_page):
    """
    Test that all main elements are visible on Chat page.

    This test verifies the basic page structure and essential UI components
    are properly rendered and accessible to users.

    Critical Elements Verified:
    - Chat input field and send button
    - Messages container
    - Configuration access
    - Navigation elements
    """
    chat_page = navigate_to_new_chat_page(page)

    # Verify common page components
    chat_page.should_have_page_content_visible()
    chat_page.should_not_have_loading_indicator()

    # Verify we are on the correct page
    chat_page.should_be_on_chat_page()

    # Verify essential chat elements are visible
    chat_page.verify_all_essential_elements_visible()
    chat_page.verify_all_action_buttons_visible()


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_new_chat_button_visibility_and_interaction(page, navigate_to_new_chat_page):
    """
    Test new chat button visibility and basic interaction.

    This test verifies that users can access the new chat functionality
    and that the button responds appropriately to user interaction.

    Interaction Flow:
    1. Navigate to chat page
    2. Verify new chat button is visible
    3. Test new chat button interaction
    4. Verify chat interface is ready for use
    """
    chat_page = navigate_to_new_chat_page(page)

    # Verify new chat button is accessible
    chat_page.should_have_new_chat_button_visible()

    # Test new chat interaction
    chat_page.start_new_chat()

    # Verify we are on the correct page
    chat_page.should_be_on_chat_page()

    # Verify chat interface is ready
    chat_page.should_have_chat_input_visible()
    chat_page.should_have_send_button_visible()


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_chats_sidebar_elements(page):
    """
    Test chats sidebar elements.

    This test verifies that the chat history sidebar is accessible.

    Sidebar Tests:
    - Sidebar visibility
    - Chat sections (Assistants, Chats, Folders)
    - Active chat item (test_user always has existing chats)
    """
    # Navigate via menu — redirects to the most recent existing chat
    chats_sidebar = ChatsSidebar(page)
    chats_sidebar.go_to_chats_page()

    chats_sidebar.verify_all_sidebar_sections_visibility()


@pytest.mark.sanity
@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_hover_sidebar_toggle_button_shows_and_hides_ctrl_b_tooltip(page):
    """Test the Ctrl+B tooltip on the Chats page sidebar toggle button.

    Verifies:
    - Hover-and-hold over the sidebar toggle button shows the tooltip with the
      exact text "Toggle Sidebar (Ctrl + B)" (AC1).
    - Moving the mouse away hides the tooltip (AC3).
    - The toggle button still collapses and re-expands the sidebar after the
      tooltip interaction, confirming no regression to existing behavior (AC5).
    """
    chats_sidebar = ChatsSidebar(page)
    chats_sidebar.go_to_chats_page()

    chats_sidebar.should_have_sidebar_visible()

    # Checkpoint A: hover-and-hold shows the tooltip with the exact text
    chats_sidebar.hover_sidebar_toggle_button()
    chats_sidebar.should_have_tooltip_visible("Toggle Sidebar (Ctrl + B)")

    # Checkpoint B: moving the mouse away hides the tooltip
    chats_sidebar.move_mouse_away_from_sidebar_toggle_button()
    chats_sidebar.should_have_tooltip_hidden()

    # Checkpoint C: clicking the toggle button collapses the sidebar
    chats_sidebar.click_hide_sidebar()
    chats_sidebar.should_have_sidebar_collapsed()

    # Checkpoint D: clicking the toggle button again expands the sidebar
    chats_sidebar.click_open_sidebar()
    chats_sidebar.should_have_sidebar_visible()


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_chat_input_field_interactions(page, navigate_to_new_chat_page):
    """
    Test chat input field interactions and input handling.

    This test verifies that users can successfully interact with the
    chat input field and that input values are properly handled.

    Input Field Tests:
    - Text input and retention
    - Input clearing functionality
    - Input field state management
    """
    chat_page = navigate_to_new_chat_page(page)

    # Test input field interaction
    test_message = get_simple_test_message()
    chat_page.type_message_without_sending(test_message.content)
    chat_page.should_have_chat_input_value(test_message.content)
    chat_page.should_have_send_button_visible()

    # Test input clearing
    chat_page.clear_chat_input()
    chat_page.should_have_empty_chat_input()


@pytest.mark.smoke
@pytest.mark.sanity
@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_message_sending_functionality(page, navigate_to_new_chat_page):
    """
    Test message sending functionality with different message types.

    This test verifies that different types of messages can be sent
    successfully and that the chat interface handles them appropriately.
    """
    chat_page = navigate_to_new_chat_page(page)

    # Send the test message
    test_message = get_simple_test_message()
    chat_page.send_message(test_message.content)

    # Verify message was sent and appears in chat
    chat_page.should_have_history_visible()
    chat_page.should_have_message_sent(test_message.content)

    # Verify assistant response is appeared
    chat_page.wait_for_assistant_response()
    chat_page.should_have_assistant_response()


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_multiple_messages_workflow(page, navigate_to_new_chat_page):
    """
    Test sending multiple messages in sequence.

    This test verifies that the chat can handle multiple messages
    and maintains proper conversation flow.

    Multi-Message Flow:
    1. Send initial message
    2. Send follow-up message
    3. Verify both messages are preserved
    4. Verify conversation continuity
    """
    chat_page = navigate_to_new_chat_page(page)

    # Send first message
    first_message = get_coding_help_message()
    chat_page.send_message(first_message.content)
    chat_page.should_have_message_sent(first_message.content)
    chat_page.wait_for_assistant_response()

    # Send second message
    second_message = get_coding_question_message()
    chat_page.send_message(second_message.content)
    chat_page.should_have_message_sent(second_message.content)
    chat_page.wait_for_assistant_response()

    # Verify both messages are present
    user_messages = chat_page.get_user_message_count()
    assistant_messages = chat_page.get_assistant_message_count()
    assert_that(user_messages, equal_to(2))
    assert_that(assistant_messages, equal_to(2))


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_chat_history_action_buttons_visibility(page, navigate_to_new_chat_page):
    """Test that chat history action buttons are visible after sending a message."""
    chat_page = navigate_to_new_chat_page(page)
    test_message = get_simple_test_message()
    chat_page.send_message(test_message.content)
    chat_page.wait_for_assistant_response()

    # Verify chat messages action buttons
    chat_page.verify_all_chat_history_action_buttons_visible()


# ==================== CHAT MESSAGE ACTION BUTTON FUNCTIONALITY TESTS ====================


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_user_message_copy_to_clipboard(page, navigate_to_new_chat_page):
    """
    Test copying user message to clipboard.

    Scenario: User clicks copy button on their message
    Expected: Message text is copied to clipboard and can be verified
    """
    chat_page = navigate_to_new_chat_page(page)

    # 1. Send a test message
    test_message = get_simple_test_message()
    chat_page.send_message(test_message.content)
    chat_page.wait_for_assistant_response()

    # 2. Grant clipboard permissions to the context
    context = page.context
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    chat_page.click_user_message_copy()

    # 4. Verify clipboard content matches user message
    chat_page.verify_clipboard_content(test_message.content)


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_user_message_edit_and_regenerate(page, navigate_to_new_chat_page):
    """
    Test editing user message and regenerating assistant response.

    Scenario: User edits their message and triggers regeneration
    Expected: Edit mode opens, message updates, new assistant response is generated
    """
    chat_page = navigate_to_new_chat_page(page)

    # 1. Send initial message
    test_message = get_simple_test_message()
    chat_page.send_message(test_message.content)
    chat_page.wait_for_assistant_response()

    # Get initial assistant response count
    initial_assistant_count = chat_page.get_assistant_message_count()

    # 2. Click edit button (buttons are always visible)
    chat_page.click_user_message_edit()

    # 3. Verify edit mode is active - Confirm and Cancel buttons appear
    chat_page.should_have_edit_mode_active()
    chat_page.should_have_confirm_changes_button_visible()
    chat_page.should_have_cancel_changes_button_visible()

    # 4. Edit the message (append text) - message becomes editable in place
    edited_message = f"{test_message.content} - edited"
    chat_page.edit_message_text(edited_message)

    # 5. Click Confirm Changes button to save the edit and regenerate
    chat_page.click_confirm_changes()

    # 6. Wait for new assistant response
    chat_page.wait_for_assistant_response()

    # 7. Verify edited message appears in chat
    chat_page.should_have_message_sent(edited_message)

    # 8. Verify new assistant response was generated (count should stay the same - regeneration replaces)
    final_assistant_count = chat_page.get_assistant_message_count()
    assert_that(final_assistant_count, equal_to(initial_assistant_count))

    # 9. Assistant message history indicator becomes visible and has correct count
    chat_page.should_have_assistant_message_history_indicator_visible()
    chat_page.should_have_assistant_message_history_indicator_count(2)


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_user_message_regenerate_assistant_response(page, navigate_to_new_chat_page):
    """
    Test regenerating assistant response from user message.

    Scenario: User clicks regenerate button on their message
    Expected: New assistant response is generated
    """
    chat_page = navigate_to_new_chat_page(page)

    # 1. Send a test message
    test_message = get_simple_test_message()
    chat_page.send_message(test_message.content)
    chat_page.wait_for_assistant_response()

    # 2. Click regenerate button
    chat_page.click_user_message_regenerate()

    # 3. Wait for new assistant response
    chat_page.wait_for_assistant_response()

    # 4. Verify assistant response was regenerated
    chat_page.should_have_assistant_response()
    # Response count should remain the same (regeneration replaces)
    assert_that(chat_page.get_assistant_message_count(), equal_to(1))

    # Assistant message history indicator becomes visible and has correct count
    chat_page.should_have_assistant_message_history_indicator_visible()
    chat_page.should_have_assistant_message_history_indicator_count(2)


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_user_message_delete(page, navigate_to_new_chat_page):
    """
    Test deleting user message from chat history.

    Scenario: User clicks delete button on their message
    Expected: Message is removed from visible chat history
    """
    chat_page = navigate_to_new_chat_page(page)

    # 1. Send a test message
    test_message = get_simple_test_message()
    chat_page.send_message(test_message.content)
    chat_page.wait_for_assistant_response()

    # Get initial message count
    initial_user_count = chat_page.get_user_message_count()

    # 2. Click delete button (buttons are always visible)
    chat_page.click_user_message_delete()

    # 3. Confirm deletion in the confirmation dialog
    chat_page.confirm_delete()

    # 4. Verify message was deleted (count decreased)
    chat_page.should_have_message_deleted(initial_user_count)


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_assistant_message_copy_to_clipboard(page, navigate_to_new_chat_page):
    """
    Test copying assistant message to clipboard.

    Scenario: User clicks copy button on assistant's message
    Expected: Assistant message text is copied to clipboard
    """
    chat_page = navigate_to_new_chat_page(page)

    # 1. Send a test message and wait for assistant response
    test_message = get_simple_test_message()
    chat_page.send_message(test_message.content)
    chat_page.wait_for_assistant_response()

    # Get assistant message text
    assistant_response = chat_page.get_last_assistant_message_text()

    # 2. Grant clipboard permissions and click copy
    context = page.context
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    chat_page.click_assistant_message_copy()

    # 4. Verify clipboard content matches assistant message
    chat_page.verify_clipboard_content(assistant_response)


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_assistant_message_edit(page, navigate_to_new_chat_page):
    """
    Test editing assistant message.

    Scenario: User clicks edit button on assistant's message
    Expected: Edit mode opens for assistant message
    """
    chat_page = navigate_to_new_chat_page(page)

    # 1. Send a test message and wait for assistant response
    test_message = get_simple_test_message()
    chat_page.send_message(test_message.content)
    chat_page.wait_for_assistant_response()
    assistant_response = chat_page.get_last_assistant_message_text()

    # 2. Click edit button (buttons are always visible)
    chat_page.click_assistant_message_edit()

    # 3. Verify edit mode is active
    chat_page.should_have_edit_mode_active()

    # 4. Edit the assistant message text
    edited_response = f"{assistant_response} - edited"
    chat_page.edit_assistant_response(edited_response)
    assistant_response = chat_page.get_last_assistant_message_text()

    assert_that(assistant_response, equal_to(edited_response))


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_assistant_message_export_menu(page, navigate_to_new_chat_page):
    """
    Test assistant message export menu.

    Scenario: User clicks export button on assistant's message
    Expected: Export menu appears
    """
    chat_page = navigate_to_new_chat_page(page)

    # 1. Send a test message and wait for assistant response
    test_message = get_simple_test_message()
    chat_page.send_message(test_message.content)
    chat_page.wait_for_assistant_response()

    # 2. Click export button
    chat_page.click_assistant_message_share_export()

    # 3. Verify export popup menu is visible
    chat_page.should_have_export_popup_menu_visible()


# ==================== STOP GENERATION BUTTON TESTS ====================


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.sanity
@pytest.mark.prod_regression
def test_stop_generation_button_css_state_and_halt_flow(
    page, navigate_to_new_chat_page
):
    chat_page = navigate_to_new_chat_page(page)

    chat_page.should_not_have_stop_button_visible()

    # The reply goes to the server, but the page holds it before its first text, so
    # Stop is clicked before any reply text has streamed, on every run.
    chat_page.install_message_failure_injector()
    chat_page.arm_message_failure("hold_first_text")

    long_prompt = get_long_running_prompt_message()
    chat_page.send_message(long_prompt.content)

    chat_page.wait_for_generation_to_start()

    chat_page.should_have_stop_button_visible()
    chat_page.should_have_stop_button_enabled()
    chat_page.should_have_stop_button_row_full_opacity()
    chat_page.should_have_stop_button_row_pointer_events_auto()

    chat_page.should_not_have_forwarded_reply_text()
    chat_page.click_stop_generation_and_wait_for_backend_stop()

    chat_page.wait_for_idle_state()
    # An assistant chat has no step to resume after Stop: the workflow
    # "Continue" mode is limited to workflow chats, so "Send" comes back.
    chat_page.should_have_send_button_visible()
    chat_page.should_not_have_stop_button_visible()

    # @case empty-ai-replies-active-chat_TC_011
    # A deliberate stop before the first token is not a failed turn: the turn shows no
    # error text, in the chat right away and after a reload. The Retry button is checked
    # in test_stop_before_first_token_offers_no_retry.
    chat_page.should_have_message_sent(long_prompt.content)
    chat_page.should_not_show_error_text_in_turn(1)

    chat_page.refresh_page()

    chat_page.should_have_message_sent(long_prompt.content)
    chat_page.should_not_show_error_text_in_turn(1)


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.sanity
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "The UI offers Retry on a turn the user stopped before the first token, "
        "although a deliberate stop is not a failed turn."
    ),
)
def test_stop_before_first_token_offers_no_retry(page, navigate_to_new_chat_page):
    chat_page = navigate_to_new_chat_page(page)

    # The reply goes to the server, but the page holds it before its first text, so
    # Stop is clicked before any reply text has streamed, on every run.
    chat_page.install_message_failure_injector()
    chat_page.arm_message_failure("hold_first_text")

    long_prompt = get_long_running_prompt_message()
    chat_page.send_message(long_prompt.content)

    chat_page.wait_for_generation_to_start()
    chat_page.should_have_stop_button_visible()
    chat_page.should_not_have_forwarded_reply_text()
    chat_page.click_stop_generation_and_wait_for_backend_stop()

    chat_page.wait_for_idle_state()
    chat_page.should_have_send_button_visible()
    chat_page.should_not_have_stop_button_visible()
    chat_page.should_have_message_sent(long_prompt.content)
    chat_page.should_not_show_error_text_in_turn(1)

    # @case empty-ai-replies-active-chat_TC_011
    # The stop happened before the first token (checked above), so the turn offers no
    # Retry, in the chat right away and after a reload.
    chat_page.should_not_have_retry_button_in_turn(1)

    chat_page.refresh_page()

    chat_page.should_have_message_sent(long_prompt.content)
    chat_page.should_not_have_retry_button_in_turn(1)


@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.sanity
@pytest.mark.prod_regression
def test_stop_button_visible_after_resend_first_message_in_multi_message_chat(
    page, navigate_to_new_chat_page
):
    chat_page = navigate_to_new_chat_page(page)

    first_message = get_long_running_prompt_message()

    chat_page.send_message(first_message.content)
    chat_page.wait_for_generation_to_start()
    chat_page.should_have_stop_button_visible()
    chat_page.should_have_stop_button_enabled()
    chat_page.wait_for_assistant_response()

    second_message = get_simple_test_message()

    chat_page.send_message(second_message.content)
    chat_page.wait_for_generation_to_start()
    chat_page.should_have_stop_button_visible()
    chat_page.should_have_stop_button_enabled()
    chat_page.wait_for_idle_state()
    chat_page.should_have_send_button_visible()
    chat_page.should_not_have_stop_button_visible()

    chat_page.click_user_message_regenerate()
    chat_page.wait_for_generation_to_start()
    chat_page.should_have_stop_button_visible()

    chat_page.click_stop_generation()
    chat_page.wait_for_idle_state()
    chat_page.should_not_have_stop_button_visible()
    # Stopped again in an assistant chat, so "Send" is expected here too.
    chat_page.should_have_send_button_visible()


@pytest.mark.sanity
@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_chat_displays_assistant_description(page, chat_with_described_assistant):
    """Assistant with a configured description shows it in the chat intro area."""
    chat_page, description_text = chat_with_described_assistant(page)
    chat_page.should_have_chat_input_visible()
    chat_page.should_show_chat_description(description_text)
    chat_page.should_not_show_empty_description_placeholder()


# @case consistent-date-format-across-codemie_TC_006
@pytest.mark.chat
@pytest.mark.ui
def test_chat_history_tooltip_dates_follow_chosen_format(
    page, create_conversation_with_assistant
):
    """The Created and Last updated lines of the chat history tooltip use the format chosen in Profile."""
    chat_id = create_conversation_with_assistant.get("id")
    details = get_client().conversations.get_conversation(chat_id)
    DateTimeFormatCard(page).choose_format(DMY_DOT)
    ChatPage(page).navigate_to(chat_id)
    sidebar = ChatsSidebar(page)

    sidebar.hover_chat(chat_id)

    sidebar.should_show_chat_tooltip_dates(
        created=DMY_DOT.render(to_local(details.date)),
        updated=DMY_DOT.render(to_local(details.update_date)),
    )


# @case faq-chatbot-icons-not-displayed_TC_001
@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.parametrize(
    "github_pages_blocked",
    [False, True],
    ids=["github_io_reachable", "github_io_blocked"],
)
@pytest.mark.parametrize(
    "assistant_slug, icon_file",
    [
        (CHATBOT_ASSISTANT_SLUG, CHATBOT_ICON_FILE),
        (FAQ_ASSISTANT_SLUG, FAQ_ICON_FILE),
    ],
    ids=["chatbot", "faq"],
)
def test_prebuilt_assistant_icons_come_from_the_app_bundle(
    page, prebuilt_assistant_names, assistant_slug, icon_file, github_pages_blocked
):
    """The AI/Run Chatbot and FAQ icons never depend on github.io.

    The stand's prebuilt assistant stores the github.io icon URL. The app must show its own
    bundled copy whether or not github.io is reachable, and an icon that fails to load must
    be replaced by a fallback, never left as a broken image. Blocking github.io in the
    browser approximates a client network that cannot reach it. The FAQ assistant is
    optional on a stand: the case is skipped, visibly, when the stand does not list it.
    """
    if (
        assistant_slug == FAQ_ASSISTANT_SLUG
        and assistant_slug not in prebuilt_assistant_names
    ):
        pytest.skip(
            f"The stand does not list the assistant with the '{assistant_slug}' slug "
            "using the AI/Run GitHub Pages icon."
        )
    assert_that(
        prebuilt_assistant_names,
        has_key(assistant_slug),
        f"The stand must list the assistant with the '{assistant_slug}' slug, "
        f"with the AI/Run GitHub Pages {icon_file} as its icon.",
    )

    traffic = ExternalHostTraffic(page).start_watching(block=github_pages_blocked)
    chats_sidebar = ChatsSidebar(page)
    chats_sidebar.go_to_chats_page()
    # The login happened before the block was installed: reload so the navigation asks for
    # its icons again under the block.
    chats_sidebar.refresh_page()
    chats_sidebar.should_have_sidebar_visible()

    chats_sidebar.menu.should_show_bundled_assistant_icon(
        prebuilt_assistant_names[assistant_slug],
        bundled_icon_stem(icon_file),
    )
    chats_sidebar.menu.should_have_no_broken_assistant_icons()
    traffic.should_not_have_requested_files(BUNDLED_AI_RUN_ICON_FILES)


# @case recent-assistants-loses-ai-run_TC_001
@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.parametrize(
    "assistant_name, icon_file, assistant_required",
    [
        (AssistantNames.AI_RUN_FAQ, FAQ_ICON_FILE, False),
        (AssistantNames.AI_RUN_CHATBOT, CHATBOT_ICON_FILE, True),
    ],
    ids=["faq", "chatbot"],
)
def test_recent_assistants_keeps_full_name_and_icon_of_prebuilt_assistants(
    page, prebuilt_assistant_on_stand, assistant_name, icon_file, assistant_required
):
    """The Recent Assistants entry of AI/Run FAQ and AI/Run Chatbot keeps its full name and
    its own icon when the assistant is opened from the left-navigation shortcut and from
    Recent Assistants, and the same assistant stays open.

    A defective build lists the entry as "FAQ" / "Chatbot" with a generated initials
    avatar. The assistant is optional on a stand only for FAQ. The flow only adds the
    assistant to the signed-in user's recent list (an id already listed is replaced in
    place), so nothing is cleaned up and the position of the entry is not asserted.
    """
    icon_stem = bundled_icon_stem(icon_file)
    shortcut_label = sidebar_assistant_name(assistant_name)
    chats_sidebar = ChatsSidebar(page)
    chat_page = ChatPage(page)
    chats_sidebar.go_to_chats_page()
    chats_sidebar.should_have_sidebar_visible()
    # /chats opens the account's last conversation on load, which replaces a new chat started
    # before it finishes. The editor and the Send button are in the chat pane of both states
    # (last conversation open, empty account), so they show the initial load is done.
    chat_page.should_have_chat_input_visible()
    chat_page.should_have_send_button_visible()

    chats_sidebar.menu.navigate_to_prebuilt_assistant(shortcut_label)

    chat_page.should_have_assistant_open_in_new_chat(assistant_name, icon_stem)
    chats_sidebar.should_show_recent_assistant_with_bundled_icon(
        assistant_name, icon_stem
    )

    chats_sidebar.open_recent_assistant(assistant_name)

    chat_page.should_have_assistant_open_in_new_chat(assistant_name, icon_stem)
    chats_sidebar.menu.navigate_to_prebuilt_assistant(shortcut_label)

    chat_page.should_have_assistant_open_in_new_chat(assistant_name, icon_stem)
    chats_sidebar.should_show_recent_assistant_with_bundled_icon(
        assistant_name, icon_stem
    )


# @case safari-chat-composer-remains-disabled_TC_001
# @case offer-retry-on-earlier-failed_TC_006
@pytest.mark.chat
@pytest.mark.ui_login_as("isolated_user")
@pytest.mark.ui
@pytest.mark.parametrize(
    "failure_mode, partial_reply",
    [
        (MESSAGE_FAILURE_FIRST_READ, None),
        (MESSAGE_FAILURE_MID_STREAM, MESSAGE_FAILURE_PARTIAL_REPLY),
        (MESSAGE_FAILURE_HTTP_500, None),
    ],
    ids=["stream_fails_on_first_read", "stream_fails_mid_reply", "http_500"],
)
def test_composer_recovers_and_failed_first_turn_stays_after_response_failure(
    page, isolated_user_new_conversation, failure_mode, partial_reply
):
    """When the response to the first message of a new chat fails, the turn shows the
    error, the composer is usable again without a page reload, the failed turn survives
    the chat being re-read from the server, and a second message is sent.

    The browser signs in as isolated_user and the chat is its own. The composer is checked
    in place, before the chat is left: a Send that stays disabled until the chat is reopened
    fails here. The second message is sent only after the reopen: the failed turn never
    reached the server, and the server copy replaces the local history once the last turn
    has succeeded, so the reopen is the check of the failed turn. The mid-reply failure
    first shows its partial reply in the turn, then the held stream is made to fail, so
    the recovery is checked after a partial reply was on screen.

    Once the second turn has its reply, the failed first turn is an earlier failed turn:
    Retry is offered on it, answers it in place (the server never stored that turn), and
    the second turn keeps its reply, also after the chat is reopened.
    """
    chat_id = isolated_user_new_conversation.get("id")
    chat_page = ChatPage(page)
    chat_page.open_conversation(chat_id)
    chat_page.wait_for_model_selector()
    chat_page.dismiss_guided_tour_if_shown()
    chat_page.install_message_failure_injector()
    chat_page.arm_message_failure(failure_mode, partial_reply)

    chat_page.send_message(FAILED_FIRST_MESSAGE)
    chat_page.should_have_injected_message_failure(failure_mode)
    chat_page.should_show_partial_reply_then_release_failure(partial_reply)
    chat_page.should_show_text_in_assistant_turn(1, CHAT_ERROR_MESSAGE)

    chat_page.should_have_message_composer_enabled()
    chat_page.type_message_without_sending(RECOVERY_SECOND_MESSAGE)
    chat_page.should_have_send_button_enabled()
    chat_page.clear_chat_input()

    chat_page.reopen_chat_from_sidebar(chat_id)
    chat_page.should_have_message_sent(FAILED_FIRST_MESSAGE)
    chat_page.should_show_text_in_assistant_turn(1, CHAT_ERROR_MESSAGE)

    chat_page.disarm_message_failure()
    chat_page.should_send_message_to_server_and_get_reply(
        RECOVERY_SECOND_MESSAGE, reply_number=2
    )
    chat_page.should_have_message_sent(RECOVERY_SECOND_MESSAGE)
    chat_page.should_have_assistant_message_count(2)
    chat_page.should_not_show_text_in_assistant_turn(2, CHAT_ERROR_MESSAGE)
    # Checked again once the reopened chat has answered: the failed turn is still listed,
    # not only in a render from before the refetch was applied.
    chat_page.should_have_message_sent(FAILED_FIRST_MESSAGE)
    chat_page.should_show_text_in_assistant_turn(1, CHAT_ERROR_MESSAGE)

    second_reply = chat_page.get_answer_text_in_turn(2)
    chat_page.should_have_retry_button_only_in_turn(1)

    chat_page.click_retry_in_turn(1)

    chat_page.should_have_answered_retry_in_turn(1, turns=2)
    chat_page.should_show_text_in_ai_turn(2, second_reply)
    chat_page.should_show_user_messages_in_order(
        FAILED_FIRST_MESSAGE, RECOVERY_SECOND_MESSAGE
    )

    chat_page.reopen_chat_from_sidebar(chat_id)

    chat_page.should_show_text_in_ai_turn(2, second_reply)
    chat_page.should_have_turn_count(2)
    chat_page.should_show_answer_in_turn(1)
    chat_page.should_show_user_messages_in_order(
        FAILED_FIRST_MESSAGE, RECOVERY_SECOND_MESSAGE
    )
