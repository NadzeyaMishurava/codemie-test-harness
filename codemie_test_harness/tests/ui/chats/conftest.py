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

from operator import methodcaller
from time import sleep
from urllib.parse import urlparse

import pytest
from hamcrest import assert_that, has_item
from requests import HTTPError

from codemie_sdk.models.conversation import ConversationCreateRequest
from codemie_test_harness.rp_guard import get_rp_logger, log_with_attachment
from codemie_test_harness.tests.test_data.conversation_empty_answer_test_data import (
    empty_answer_retry,
    failed_earlier_turn_history,
)
from codemie_test_harness.tests.ui.pageobject.assistants.assistants_page import (
    AssistantsPage,
)
from codemie_test_harness.tests.ui.pageobject.chats.chat_page import ChatPage
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.test_data.assistant_test_data import (
    AssistantPopUpMessages,
)
from codemie_test_harness.tests.ui.test_data.chat_test_data import (
    AI_RUN_ICONS_URL,
    CHATBOT_ASSISTANT_SLUG,
    CHATBOT_ICON_FILE,
    FAQ_ASSISTANT_SLUG,
    FAQ_ICON_FILE,
    sidebar_assistant_name,
)
from codemie_test_harness.tests.ui.test_data.mcp_discovery_failure_test_data import (
    build_catalog_mcp_server,
    build_sign_in_required_mcp_config_request,
    build_untrusted_inline_mcp_server,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name, wait_for_entity
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)


@pytest.fixture(scope="session")
def premium_model_name(client):
    """Display label of the first premium model in the environment.

    Skips the test session when no premium model is configured.
    """
    try:
        models = client.llms.list()
    except HTTPError as exc:
        pytest.skip(f"Could not fetch LLM models: {exc}")
    for model in models:
        if model.is_premium is True:
            return model.label or model.deployment_name
    pytest.skip(
        "No premium model found in this environment — skipping premium UI tests"
    )


@pytest.fixture(scope="session")
def non_premium_model_name(client):
    """Display label of the first enabled non-premium model in the environment."""
    try:
        models = client.llms.list()
    except HTTPError as exc:
        pytest.skip(f"Could not fetch LLM models: {exc}")
    for model in models:
        if model.is_premium is False and model.enabled:
            return model.label or model.deployment_name
    pytest.skip("No non-premium model found in this environment")


@pytest.fixture(scope="function")
def navigate_to_new_chat_page(create_new_conversation):
    def _navigate_to(page):
        chat_id = create_new_conversation.get("id")
        chat_page = ChatPage(page)
        page.set_viewport_size({"width": 1920, "height": 980})
        chat_page.navigate_to(chat_id)
        chat_page.model_selector_button.wait_for(state="visible", timeout=15000)
        return chat_page

    return _navigate_to


@pytest.fixture(scope="function")
def navigate_to_new_chat_page_with_assistant(assistant):
    created_conversation = None

    def _navigate_to(page):
        nonlocal created_conversation
        test_assistant = assistant()
        created_conversation = get_client().conversations.create(
            ConversationCreateRequest(initial_assistant_id=test_assistant.id, folder="")
        )
        chat_id = created_conversation.get("id")
        chat_page = ChatPage(page)
        page.set_viewport_size({"width": 1920, "height": 980})
        chat_page.navigate_to(chat_id)
        chat_page.chat_input.wait_for(state="visible", timeout=15000)
        return chat_page

    yield _navigate_to

    if created_conversation:
        try:
            get_client().conversations.delete(created_conversation.get("id"))
        except HTTPError:
            pass


@pytest.fixture(scope="function")
def create_conversation_with_assistant(assistant):
    """Create a chat bound to an assistant, so the SDK can read it back.

    The SDK's ConversationDetails requires initial_assistant_id, which a chat created without
    an assistant lacks (see the shared create_new_conversation fixture). Deletes the chat in
    teardown.
    """
    test_assistant = assistant()
    created_conversation = get_client().conversations.create(
        ConversationCreateRequest(initial_assistant_id=test_assistant.id, folder="")
    )

    yield created_conversation

    try:
        get_client().conversations.delete(created_conversation.get("id"))
    except HTTPError:
        pass


@pytest.fixture(scope="function")
def chat_with_described_assistant(assistant):
    created_conversation = None
    DESCRIPTION = "Uniquely described assistant for chat intro area verification"

    def _navigate_to(page):
        nonlocal created_conversation
        test_assistant = assistant(description=DESCRIPTION)
        created_conversation = get_client().conversations.create(
            ConversationCreateRequest(initial_assistant_id=test_assistant.id, folder="")
        )
        chat_id = created_conversation.get("id")
        chat_page = ChatPage(page)
        page.set_viewport_size({"width": 1920, "height": 980})
        chat_page.navigate_to(chat_id)
        sleep(5)
        return chat_page, DESCRIPTION

    yield _navigate_to

    if created_conversation:
        try:
            get_client().conversations.delete(created_conversation.get("id"))
        except HTTPError:
            pass


@pytest.fixture(scope="function")
def two_conversations():
    """Create two separate conversations for multi-chat navigation tests.

    Yields:
        tuple[str, str]: (chat_id_a, chat_id_b) — IDs of the two created conversations.
    """
    client = get_client()
    conv_a = client.conversations.create(ConversationCreateRequest(folder=""))
    conv_b = None
    try:
        conv_b = client.conversations.create(ConversationCreateRequest(folder=""))
        yield conv_a.get("id"), conv_b.get("id")
    finally:
        for conv in [c for c in (conv_a, conv_b) if c is not None]:
            try:
                client.conversations.delete(conv.get("id"))
            except Exception:
                pass


@pytest.fixture(scope="function")
def slow_response_conversation(assistant):
    """Conversation with an assistant instructed to answer at length.

    Keeps generation running long enough to reliably land a reload while the
    assistant is still replying.

    Yields:
        str: the created conversation's id.
    """
    test_assistant = assistant(
        system_prompt=(
            "Regardless of what the user says, ignore brevity: respond with a very "
            "detailed, at least 400-word, step-by-step explanation of your reasoning "
            "before giving a short final answer."
        )
    )
    created_conversation = get_client().conversations.create(
        ConversationCreateRequest(initial_assistant_id=test_assistant.id, folder="")
    )
    conversation_id = created_conversation.get("id")

    yield conversation_id

    try:
        get_client().conversations.delete(conversation_id)
    except HTTPError:
        pass


@pytest.fixture(scope="function")
def chat_with_attach_file_disabled(assistant):
    """
    Create an assistant, disable its "Enable file attachments" setting via
    the assistant edit UI, then open a new chat with that assistant.

    Used as the shared precondition for TC_003/TC_005/TC_006:
    "admin has disabled the Attach File setting for the assistant/project".

    Yields:
        callable: ``_navigate_to(page)`` that returns the ChatPage once the
        disabled setting has been saved and the chat has loaded.
    """
    created_conversation = None

    def _navigate_to(page):
        nonlocal created_conversation
        test_assistant = assistant()

        assistants_page = AssistantsPage(page)
        assistants_page.navigate_to()
        assistants_page.search_assistants(test_assistant.name)
        edit_page = assistants_page.click_assistant_edit(test_assistant.name)
        edit_page.toggle_attach_file_setting(enabled=False)
        edit_page.should_have_attach_file_setting_disabled()
        edit_page.click_save()
        assistants_page.should_see_updating_popup(
            AssistantPopUpMessages.ASSISTANT_UPDATED_SUCCESS.value
        )

        created_conversation = get_client().conversations.create(
            ConversationCreateRequest(initial_assistant_id=test_assistant.id, folder="")
        )
        chat_id = created_conversation.get("id")
        chat_page = ChatPage(page)
        page.set_viewport_size({"width": 1920, "height": 980})
        # The page shows the Attach File control until it has read the assistant's settings.
        with page.expect_response(
            lambda r: r.request.method == "GET"
            and urlparse(r.url).path.endswith(f"/v1/assistants/id/{test_assistant.id}")
        ):
            chat_page.navigate_to(chat_id)
        chat_page.chat_input.wait_for(state="visible", timeout=15000)
        return chat_page

    yield _navigate_to

    if created_conversation:
        try:
            get_client().conversations.delete(created_conversation.get("id"))
        except HTTPError:
            pass


def _edit_hide_tool_outputs_flag(page, assistant_name: str, toggle_method: str):
    """Open the assistant's edit form, flip the 'Hide tool outputs' switch with
    ``toggle_method`` (a CreateEditAssistantPage method name) and save."""
    assistants_page = AssistantsPage(page)
    assistants_page.navigate_to()
    assistants_page.search_assistants(assistant_name)
    edit_page = assistants_page.click_assistant_edit(assistant_name)
    # The form must be populated before the switch is touched, or loading the
    # stored values could overwrite the click.
    edit_page.should_have_name_value(assistant_name)
    methodcaller(toggle_method)(edit_page)
    edit_page.click_save()
    assistants_page.should_see_updating_popup(
        AssistantPopUpMessages.ASSISTANT_UPDATED_SUCCESS.value
    )


@pytest.fixture(scope="function")
def enable_hide_tool_outputs_on_assistant(page):
    """Callable ``(assistant_name)`` that turns the assistant-level 'Hide tool outputs
    from end users' flag ON through the edit form.

    The SDK AssistantCreateRequest has no hide_tool_outputs field, so the UI is the
    only way to set it. The assistant itself is cleaned up by its own fixture.
    """

    def _enable(assistant_name: str):
        _edit_hide_tool_outputs_flag(
            page, assistant_name, "enable_hide_tool_outputs_setting"
        )

    return _enable


@pytest.fixture(scope="function")
def disable_hide_tool_outputs_on_assistant(page):
    """Callable ``(assistant_name)`` that turns the assistant-level flag OFF through the
    edit form."""

    def _disable(assistant_name: str):
        _edit_hide_tool_outputs_flag(
            page, assistant_name, "disable_hide_tool_outputs_setting"
        )

    return _disable


@pytest.fixture(scope="function")
def open_chat_for_assistant():
    """Factory that opens a fresh chat conversation with an assistant in the browser.

    Creates the conversation through the API, sizes the viewport, navigates to it and
    waits for the chat input. Returns the ``ChatPage``. The conversations are deleted on
    teardown, a failure is logged rather than raised.
    """
    created_conversation_ids = []

    def _open(page, assistant_id):
        conversation = get_client().conversations.create(
            ConversationCreateRequest(initial_assistant_id=assistant_id, folder="")
        )
        chat_id = conversation.get("id")
        created_conversation_ids.append(chat_id)
        chat_page = ChatPage(page)
        page.set_viewport_size({"width": 1920, "height": 980})
        chat_page.navigate_to(chat_id)
        chat_page.chat_input.wait_for(state="visible", timeout=15000)
        return chat_page

    yield _open

    for chat_id in created_conversation_ids:
        try:
            get_client().conversations.delete(chat_id)
        except HTTPError as e:
            logger.warning(f"Failed to delete conversation {chat_id}: {e}")


@pytest.fixture(scope="function")
def chat_with_mcp_servers(assistant_factory, sonnet_46_llm, open_chat_for_assistant):
    """Factory that creates an assistant with the given MCP servers and opens its chat.

    Uses ``sonnet_46_llm`` (Bedrock Claude Sonnet 4.6), not the environment's flagged
    default model: the preview stand rejects assistant creation with the default model
    as deprecated (recon-report.md, "Unexpected gates").

    ``chat_with_mcp_servers(page, [server, ...])`` returns the ``ChatPage``.
    """

    def _open(page, mcp_servers):
        test_assistant = assistant_factory.create(
            llm_model_type=sonnet_46_llm.base_name,
            mcp_servers=mcp_servers,
        )
        return open_chat_for_assistant(page, test_assistant.id)

    return _open


@pytest.fixture(scope="function")
def chat_with_untrusted_mcp_server(chat_with_mcp_servers):
    """Chat for an assistant with one inline/manual HTTP MCP server configured with no
    auth_config, pointed at a host the environment does not trust for auth discovery.

    Shared precondition for TC_001 (discovery-failure chat warning). The returned
    callable gives ``(chat_page, mcp_server_name)``.
    """

    def _navigate_to(page):
        mcp_server = build_untrusted_inline_mcp_server()
        return chat_with_mcp_servers(page, [mcp_server]), mcp_server.name

    return _navigate_to


@pytest.fixture(scope="function")
def chat_with_two_untrusted_mcp_servers(chat_with_mcp_servers):
    """Chat for an assistant with two inline/manual HTTP MCP servers, each with no
    auth_config and no saved mcp_config_id, both pointed at untrusted hosts.

    Precondition for TC_002 (two inline discovery_failed rows render, each with its own
    syntheticKey-based identity, AC-5). The returned callable gives
    ``(chat_page, server_a_name, server_b_name)``.
    """

    def _navigate_to(page):
        mcp_server_a = build_untrusted_inline_mcp_server()
        mcp_server_b = build_untrusted_inline_mcp_server()
        chat_page = chat_with_mcp_servers(page, [mcp_server_a, mcp_server_b])
        return chat_page, mcp_server_a.name, mcp_server_b.name

    return _navigate_to


@pytest.fixture(scope="function")
def sign_in_required_mcp_config(client):
    """Catalog MCP config with ``auth_config`` set, requiring OAuth2 sign-in.

    Its own HTTP endpoint still answers with a 401 (recon-report.md confirms the host
    answers with an auth challenge) — with ``auth_config`` configured, the backend
    routes that 401 to "authentication_required" instead of "discovery_failed"
    (MCPToolkitService._build_auth_configured_tool_challenge_payload), giving the
    pre-existing AC-9 regression target a real, reachable state to anchor on.
    """
    request = build_sign_in_required_mcp_config_request()
    created = client.mcp_configs.create(request)
    yield created
    try:
        client.mcp_configs.delete(created.id)
    except Exception as e:
        logger.error(f"Failed to delete MCP config {created.name}: {e}")


@pytest.fixture(scope="function")
def chat_with_sign_in_required_mcp_server(
    # Keep the config first: fixtures are set up in argument order and torn down in
    # reverse, so the config outlives the assistant that references it.
    sign_in_required_mcp_config,
    chat_with_mcp_servers,
):
    """Chat for an assistant with a (saved, catalog) MCP server that requires sign-in
    (authentication_required), using the catalog config from
    ``sign_in_required_mcp_config``.

    Precondition for TC_003: the pre-existing auth gate for a recoverable status must
    stay unaffected by the discovery_failed fix (AC-9 regression anchor).
    """

    def _navigate_to(page):
        mcp_server = build_catalog_mcp_server(
            sign_in_required_mcp_config.id, sign_in_required_mcp_config.name
        )
        return chat_with_mcp_servers(page, [mcp_server])

    return _navigate_to


class _CreatedAssistantTracker:
    """Remembers assistants a test creates through the UI so teardown can delete them."""

    def __init__(self):
        self.names = []
        self.assistants = {}

    def track_name(self, name):
        """Register the name before the UI flow starts, so a test that fails midway
        still gets its assistant looked up and removed."""
        self.names.append(name)
        return name

    def track(self, assistant):
        """Register the created assistant, so teardown deletes it by id rather than
        searching the list by name."""
        self.assistants[assistant.name] = assistant


@pytest.fixture(scope="function")
def created_assistant_cleanup(assistant_utils, client):
    """Deletes assistants (and their conversations) created through the UI's own
    "Create Assistant" flow, after the test — even if the test fails.

    No assistant()/assistant_factory fixture fits this precondition: a test that builds
    the assistant end to end through the browser has no Python object with an id until
    the UI-driven creation completes. Call ``track_name`` first, then ``track`` once the
    assistant exists. A name that was never tracked with ``track`` is looked up in the
    list; when it is not found, or the delete fails, the failure is logged.
    """
    tracker = _CreatedAssistantTracker()

    yield tracker

    for name in tracker.names:
        assistant = tracker.assistants.get(name)
        if assistant is None:
            try:
                assistant = wait_for_entity(
                    lambda: client.assistants.list(per_page=200),
                    entity_name=name,
                    timeout=10,
                    poll_interval=2,
                )
            except Exception as e:
                logger.warning(f"Assistant '{name}' not found for cleanup: {e}")
                continue
        try:
            assistant_utils.delete_assistant(assistant)
        except Exception as e:
            logger.error(f"Failed to delete assistant '{name}': {e}")


@pytest.fixture(scope="session")
def prebuilt_assistant_names(client):
    """Sidebar names of the prebuilt assistants whose icon the app bundles, by slug.

    The navigation builds its AI/Run FAQ and Chatbot entries from the same slug-filtered
    listing (assistantsStore.getHelpAssistants). A slug the stand does not list, or lists
    with another icon than the AI/Run GitHub Pages one, is left out.
    """
    icon_urls = {
        CHATBOT_ASSISTANT_SLUG: AI_RUN_ICONS_URL + CHATBOT_ICON_FILE,
        FAQ_ASSISTANT_SLUG: AI_RUN_ICONS_URL + FAQ_ICON_FILE,
    }
    # The SDK declares two scopes; together they cover what the app's own "all" scope returns
    # (global assistants and the ones visible to the user). The minimal response drops the
    # slug, so ask for the full one.
    listed = [
        item
        for scope in ("marketplace", "visible_to_user")
        for item in client.assistants.list(
            minimal_response=False,
            scope=scope,
            per_page=len(icon_urls),
            filters={"slug": list(icon_urls)},
        )
    ]
    return {
        item.slug: sidebar_assistant_name(item.name)
        for item in listed
        if icon_urls.get(item.slug) == item.icon_url
    }


@pytest.fixture
def failed_earlier_turn_workflow_chat(
    workflow_with_virtual_assistant, conversation_utils
):
    """``(conversation id, texts)`` of a workflow chat whose stored history is
    ``failed_earlier_turn_history``: a failed empty-answer turn (status ``error``) at history
    index 1 between two successful turns. The history is written through the upsert (no
    workflow run); the conversation keeps its workflow flag. Deleted on teardown."""
    workflow = workflow_with_virtual_assistant(get_random_name().replace("_", "-"))
    conversation_id = conversation_utils.create_conversation(
        initial_assistant_id=workflow.id, is_workflow_conversation=True
    )["id"]
    texts = empty_answer_retry()
    try:
        conversation_utils.upsert_history(
            conversation_id,
            failed_earlier_turn_history(texts),
            assistant_id=workflow.id,
        )
        yield conversation_id, texts
    finally:
        try:
            conversation_utils.delete_conversation(conversation_id)
        except HTTPError as e:
            logger.warning(f"Failed to delete conversation {conversation_id}: {e}")


@pytest.fixture
def reader_chat_page(request, new_context, platform_user):
    """A ``ChatPage`` of a second, signed-in user in its own browser context, who is not
    the owner of the chats the test creates.

    The autouse ``screenshot_on_failure`` captures the default ``page``, which stays idle
    here, so on failure this fixture attaches a screenshot of the reader's page.
    """
    reader_page = new_context().new_page()
    LoginPage(reader_page).login_suppressing_popups(
        platform_user.email,
        platform_user.password,
        platform_user.user_id,
        CredentialsManager.get_parameter("FRONTEND_URL", ""),
    )
    yield ChatPage(reader_page)

    if hasattr(request.node, "rep_call") and request.node.rep_call.failed:
        test_name = request.node.name
        log_with_attachment(
            get_rp_logger(request.config),
            f"Test failed - Reader screenshot captured: {test_name}",
            {
                "name": f"{test_name}_reader_failure_screenshot.png",
                "data": reader_page.screenshot(full_page=True),
                "mime": "image/png",
            },
        )


@pytest.fixture
def prebuilt_assistant_on_stand(client, assistant_name, assistant_required):
    """The prebuilt assistant under test is listed on the stand, found by its full name.

    The name comes from the test's ``assistant_name`` parameter. Unlike
    ``prebuilt_assistant_names`` this does not depend on the slug, which differs per
    deployment (the Chatbot's does). A stand without an optional assistant skips the case
    visibly; a missing required one fails it.
    """
    listed_names = {
        item.name
        for scope in ("marketplace", "visible_to_user")
        for item in client.assistants.list(
            scope=scope, per_page=200, filters={"search": assistant_name}
        )
    }
    if assistant_name not in listed_names and not assistant_required:
        pytest.skip(f"The stand does not list the assistant '{assistant_name}'.")
    assert_that(
        listed_names,
        has_item(assistant_name),
        f"The stand must list the assistant '{assistant_name}'.",
    )
    return assistant_name
