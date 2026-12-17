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

"""Hosted applications API: sending files of a chat workspace as a new application or a new version.

A chat is seeded through the API (no model turn), so each test names the exact files its workspace
holds. Everything a send creates is deleted with the user who sent it.
"""

import pytest
from hamcrest import (
    assert_that,
    contains_inanyorder,
    contains_string,
    empty,
    equal_to,
    has_entries,
    has_item,
    greater_than_or_equal_to,
    has_items,
    has_length,
    is_,
    is_not,
    less_than,
    none,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    PERSONAL_LIMITS,
    html_artifact,
    html_page,
)
from codemie_test_harness.tests.test_data.hosted_workspace_send_test_data import (
    DROPPED_PATH,
    FOLDER_SEND_ENTRIES,
    FOLDER_SEND_SELECTED,
    INVALID_SELECTION_FILES,
    INVALID_REQUEST_CODE,
    INVALID_SELECTIONS,
    REFUSED_CALLERS,
    REFUSED_SENDS,
    SEND_KEY_HEADER,
    WORKSPACE_SEND_INVALID_CODE,
    folder_send_files,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.hosted_application_utils import (
    error_code,
    error_message,
    error_status,
)
from codemie_test_harness.tests.utils.hosted_workspace_send_utils import (
    WORKSPACE_SENDS_PATH,
    RawHostedRequest,
    Refusal,
    new_send_key,
    zip_entries,
)
from codemie_test_harness.tests.utils.workspace_file_utils import (
    workspace_path_of_upload,
)

CAPABILITY = "features:hostedApplications"


def version_ids(owner, app_id: str) -> list[str]:
    """Ids of every version the application holds."""
    return [item.id for item in owner.service.list_versions(app_id).items]


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_html_file_is_sent_as_a_new_application_holding_its_bytes(
    hosted_owner, workspace_chats
):
    # @case send-chat-workspace-artifact-hosted_TC_011
    page = html_page(get_random_name())
    chat = workspace_chats(hosted_owner).seed({"index.html": page})
    name = get_random_name()

    sent = hosted_owner.apps.send_workspace(
        chat.conversation_id,
        "file",
        ["index.html"],
        project=hosted_owner.personal_project,
        name=name,
    )

    assert_that(sent.name, equal_to(name), "the answer names the new application")
    assert_that(sent.excluded, empty(), "a single file leaves nothing out")
    assert_that(sent.content_changed, is_(False), "the bytes are the ones sent")
    app = hosted_owner.apps.get_app(sent.app_id)
    assert_that(app.name, equal_to(name), "the application exists under that name")
    assert_that(
        app.project,
        equal_to(hosted_owner.personal_project),
        "in the chosen project",
    )
    assert_that(
        version_ids(hosted_owner, sent.app_id),
        equal_to([sent.version_id]),
        "its one version is the one the send stored",
    )
    settled = hosted_owner.apps.wait_for_version(sent.app_id, sent.version_id)
    assert_that(
        settled.validation_state,
        equal_to("accepted"),
        "the version went through the same validation as a browser upload",
    )
    original = hosted_owner.apps.download_original(sent.app_id, sent.version_id)
    assert_that(
        original.content,
        equal_to(page.encode()),
        "the first version holds the bytes of the file",
    )
    assert_that(app.active_version_id, none(), "nothing goes live from a send")


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_folder_is_sent_as_one_zip_of_exactly_the_selected_files(
    hosted_owner, workspace_chats
):
    # @case send-chat-workspace-artifact-hosted_TC_012
    files = folder_send_files()
    chat = workspace_chats(hosted_owner).seed(files)

    sent = hosted_owner.apps.send_workspace(
        chat.conversation_id,
        "folder",
        list(FOLDER_SEND_SELECTED),
        folder="site",
        project=hosted_owner.personal_project,
    )

    assert_that(
        sent.excluded,
        equal_to([DROPPED_PATH]),
        "the response names the selected path the packer left out",
    )
    original = hosted_owner.apps.download_accepted_original(
        sent.app_id, sent.version_id
    )
    entries = zip_entries(original.content)
    assert_that(
        list(entries),
        contains_inanyorder(*FOLDER_SEND_ENTRIES),
        "the ZIP holds the selected files, named relative to the folder, and nothing else",
    )
    assert_that(
        entries,
        has_entries(
            {entry: files[f"site/{entry}"].encode() for entry in FOLDER_SEND_ENTRIES}
        ),
        "each entry holds the bytes of its workspace file",
    )
    version = hosted_owner.service.get_version(sent.app_id, sent.version_id)
    assert_that(version.filename, equal_to("site.zip"), "named after the folder")


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_file_is_sent_as_a_new_version_and_the_live_version_stays(
    hosted_owner, workspace_chats
):
    # @case send-chat-workspace-artifact-hosted_TC_013
    app = hosted_owner.apps.create_app(hosted_owner.personal_project)
    live = hosted_owner.apps.go_live(app.id, html_artifact())
    page = html_page(get_random_name())
    chat = workspace_chats(hosted_owner).seed({"index.html": page})

    sent = hosted_owner.apps.send_workspace(
        chat.conversation_id, "file", ["index.html"], app_id=app.id
    )

    assert_that(sent.app_id, equal_to(app.id), "the version is added to that app")
    assert_that(sent.version_id, is_not(equal_to(live.id)), "as a new version")
    assert_that(
        version_ids(hosted_owner, app.id),
        has_items(live.id, sent.version_id),
        "the application lists both versions",
    )
    assert_that(
        hosted_owner.apps.get_app(app.id).active_version_id,
        equal_to(live.id),
        "the live version does not change",
    )
    original = hosted_owner.apps.download_accepted_original(app.id, sent.version_id)
    assert_that(
        original.content, equal_to(page.encode()), "the new version holds the file"
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "selection", INVALID_SELECTIONS, ids=[item.id for item in INVALID_SELECTIONS]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_invalid_selection_is_refused_and_creates_nothing(
    hosted_owner, workspace_chats, selection
):
    # @case send-chat-workspace-artifact-hosted_TC_014
    chat = workspace_chats(hosted_owner).seed(INVALID_SELECTION_FILES)
    ids_before = hosted_owner.apps.all_app_ids()
    usage_before = hosted_owner.service.usage()

    with pytest.raises(HTTPError) as refused:
        hosted_owner.apps.send_workspace(
            chat.conversation_id,
            selection.mode,
            list(selection.paths),
            folder=selection.folder,
            project=hosted_owner.personal_project,
        )

    assert_that(error_status(refused.value), equal_to(422), "the selection is invalid")
    assert_that(
        error_code(refused.value),
        equal_to(WORKSPACE_SEND_INVALID_CODE),
        "the refusal names the send",
    )
    assert_that(
        error_message(refused.value),
        contains_string(selection.message_part),
        "the message says what is wrong with the selection",
    )
    assert_that(
        hosted_owner.apps.all_app_ids(),
        equal_to(ids_before),
        "no application was created",
    )
    usage_after = hosted_owner.service.usage()
    assert_that(
        usage_after.reserved_bytes,
        equal_to(usage_before.reserved_bytes),
        "no storage was reserved",
    )
    assert_that(
        usage_after.stored_bytes,
        equal_to(usage_before.stored_bytes),
        "and none was stored",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("send", REFUSED_SENDS, ids=[item.id for item in REFUSED_SENDS])
@pytest.mark.hosted_applications
@pytest.mark.api
def test_send_of_another_user_or_to_a_place_the_caller_may_not_write_is_refused(
    foreign_send_world, send
):
    # @case send-chat-workspace-artifact-hosted_TC_015
    world = foreign_send_world
    caller = send.caller(world)
    ids_before = caller.apps.all_app_ids()
    versions_before = version_ids(world.owner, world.owner_app_id)

    with pytest.raises(HTTPError) as refused:
        caller.service.send_workspace_artifact(
            send.conversation_id(world), "file", ["index.html"], **send.target(world)
        )

    assert_that(error_status(refused.value), equal_to(send.status), "the refusal")
    assert_that(error_code(refused.value), equal_to(send.code), "its code")
    assert_that(
        error_message(refused.value),
        contains_string(send.message_part),
        "its message",
    )
    assert_that(
        caller.apps.all_app_ids(), equal_to(ids_before), "no application was created"
    )
    assert_that(
        version_ids(world.owner, world.owner_app_id),
        equal_to(versions_before),
        "nothing was uploaded to the application of the owner",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "caller", REFUSED_CALLERS, ids=[item.id for item in REFUSED_CALLERS]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_caller_who_cannot_use_applications_is_refused_like_the_upload(
    refused_caller_world, caller
):
    # @case send-chat-workspace-artifact-hosted_TC_016
    world = refused_caller_world
    ids_before = world.owner.apps.all_app_ids()

    refused_send = caller.send(world)
    refused_upload = caller.upload(world)

    assert_that(refused_send.status, equal_to(caller.status), "the send is refused")
    assert_that(
        refused_send,
        equal_to(refused_upload),
        "the refusal is the one the upload gives the same caller",
    )
    assert_that(
        world.owner.apps.all_app_ids(),
        equal_to(ids_before),
        "no application was created",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "limit", PERSONAL_LIMITS, ids=[item.id for item in PERSONAL_LIMITS]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_send_at_a_personal_limit_is_refused_like_the_upload(
    hosted_owner, workspace_chats, limit
):
    # @case send-chat-workspace-artifact-hosted_TC_017
    chat = workspace_chats(hosted_owner).seed({"index.html": html_page(limit.id)})
    ask_for_one_more = getattr(hosted_owner.apps, limit.reach)(
        hosted_owner.personal_project
    )
    ids_before = hosted_owner.apps.all_app_ids()
    usage_before = hosted_owner.service.usage()

    with pytest.raises(HTTPError) as upload_refused:
        ask_for_one_more()
    with pytest.raises(HTTPError) as send_refused:
        hosted_owner.apps.send_workspace(
            chat.conversation_id,
            "file",
            ["index.html"],
            project=hosted_owner.personal_project,
        )

    assert_that(error_status(send_refused.value), equal_to(409), "the limit conflicts")
    assert_that(
        error_code(send_refused.value), equal_to(limit.code), "the limit's code"
    )
    assert_that(
        error_message(send_refused.value),
        contains_string(limit.message_part),
        "the message names the limit",
    )
    assert_that(
        error_code(send_refused.value),
        equal_to(error_code(upload_refused.value)),
        "the code is the upload's",
    )
    assert_that(
        error_message(send_refused.value),
        equal_to(error_message(upload_refused.value)),
        "the message is the upload's",
    )
    assert_that(
        hosted_owner.apps.all_app_ids(),
        equal_to(ids_before),
        "no application was created",
    )
    usage_after = hosted_owner.service.usage()
    assert_that(
        usage_after.reserved_bytes,
        equal_to(usage_before.reserved_bytes),
        "no storage was reserved for the refused send",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_retry_with_the_same_send_key_creates_one_application_and_one_version(
    hosted_owner, workspace_chats
):
    # @case send-chat-workspace-artifact-hosted_TC_019
    chat = workspace_chats(hosted_owner).seed({"index.html": html_page("retry")})
    ids_before = hosted_owner.apps.all_app_ids()
    key = new_send_key()
    name = get_random_name()

    def send():
        return hosted_owner.apps.send_workspace(
            chat.conversation_id,
            "file",
            ["index.html"],
            project=hosted_owner.personal_project,
            name=name,
            idempotency_key=key,
        )

    first = send()
    second = send()

    assert_that(second.app_id, equal_to(first.app_id), "the retry names the same app")
    assert_that(second.version_id, equal_to(first.version_id), "and the same version")
    created = [
        app_id for app_id in hosted_owner.apps.all_app_ids() if app_id not in ids_before
    ]
    assert_that(created, equal_to([first.app_id]), "one new application exists")
    assert_that(
        version_ids(hosted_owner, first.app_id),
        equal_to([first.version_id]),
        "and it holds one version",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_send_without_a_send_key_is_refused_and_creates_nothing(
    hosted_owner, workspace_chats
):
    # @case send-chat-workspace-artifact-hosted_TC_019
    chat = workspace_chats(hosted_owner).seed({"index.html": html_page("no-key")})
    ids_before = hosted_owner.apps.all_app_ids()

    body = {
        "conversation_id": chat.conversation_id,
        "mode": "file",
        "folder": "",
        "paths": ["index.html"],
        "new_app": {
            "name": get_random_name(),
            "description": "Application created by an automated test",
            "project": hosted_owner.personal_project,
        },
    }
    request = RawHostedRequest(hosted_owner.client.token)

    response = request.post(WORKSPACE_SENDS_PATH, body)

    refusal = Refusal.of_response(response)
    assert_that(refusal.status, equal_to(422), "the request is refused")
    assert_that(refusal.code, equal_to(INVALID_REQUEST_CODE), "as an invalid request")
    fields = response.json()["error"]["details"]["fields"]
    assert_that(
        [[part.lower() for part in field["location"]] for field in fields],
        equal_to([["header", SEND_KEY_HEADER]]),
        "the only invalid part is the send key header",
    )
    assert_that(
        hosted_owner.apps.all_app_ids(),
        equal_to(ids_before),
        "no application was created",
    )

    # Control: the same body with a send key is accepted, so the key was the only thing missing.
    accepted = request.post(WORKSPACE_SENDS_PATH, body, idempotency_key=new_send_key())
    for app_id in hosted_owner.apps.all_app_ids():
        if app_id not in ids_before:
            hosted_owner.apps.track(app_id)
    assert_that(
        accepted.status_code,
        is_(greater_than_or_equal_to(200)),
        "the same body with a send key is sent",
    )
    assert_that(accepted.status_code, is_(less_than(300)), "and is accepted")


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_later_workspace_edit_does_not_change_the_sent_version(
    hosted_owner, workspace_chats
):
    # @case send-chat-workspace-artifact-hosted_TC_020
    seeder = workspace_chats(hosted_owner)
    sent_page = html_page("sent")
    edited_page = html_page("edited")
    chat = seeder.seed({"index.html": sent_page})
    key = new_send_key()
    name = get_random_name()

    def send():
        return hosted_owner.apps.send_workspace(
            chat.conversation_id,
            "file",
            ["index.html"],
            project=hosted_owner.personal_project,
            name=name,
            idempotency_key=key,
        )

    first = send()
    seeder.overwrite(chat, "index.html", edited_page)

    original = hosted_owner.apps.download_accepted_original(
        first.app_id, first.version_id
    )
    assert_that(
        original.content,
        equal_to(sent_page.encode()),
        "the version still holds the bytes that were sent",
    )
    retry = send()

    assert_that(retry.content_changed, is_(True), "the retry says the bytes changed")
    assert_that(retry.version_id, equal_to(first.version_id), "the old version is kept")
    assert_that(
        version_ids(hosted_owner, first.app_id),
        equal_to([first.version_id]),
        "and no other version was added",
    )
    kept = hosted_owner.apps.download_original(first.app_id, first.version_id)
    assert_that(
        kept.content, equal_to(sent_page.encode()), "it still holds the sent bytes"
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_workspace_listing_says_which_files_the_user_uploaded(
    hosted_owner, workspace_chats
):
    # @case send-chat-workspace-artifact-hosted_TC_021
    upload_name = f"{get_random_name()}.txt"
    written_path = "report.html"
    chat = workspace_chats(hosted_owner).seed(
        files={written_path: html_page("listing")},
        uploads={upload_name: "uploaded to the chat"},
    )
    uploaded_path = workspace_path_of_upload(chat.upload_urls[upload_name])

    listed = hosted_owner.client.workspaces.list_files(chat.workspace_id)

    assert_that(listed, has_length(2), "the workspace lists both files")
    flags = {item.path: item.uploaded_to_chat for item in listed}
    assert_that(
        flags,
        has_entries({uploaded_path: True, written_path: False}),
        "the chat upload is marked as uploaded and the written file is not",
    )
    assert_that(
        [item.path for item in listed],
        has_item(written_path),
        "the written file is listed under its own path",
    )
