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

"""Test data of the tests that send a chat workspace file, folder or root to hosted applications."""

from dataclasses import dataclass
from typing import Any, Callable

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    APPLICATION_NOT_FOUND_MESSAGE,
    HIDDEN_FROM_READER,
    NOT_FOUND_CODE,
    html_page,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.hosted_workspace_send_utils import (
    HOSTED_BASE,
    WORKSPACE_SENDS_PATH,
    RawHostedRequest,
    Refusal,
    new_send_key,
    refusal_of,
)

WORKSPACE_SEND_INVALID_CODE = "WORKSPACE_SEND_INVALID"
PROJECT_ACCESS_DENIED_CODE = "PROJECT_ACCESS_DENIED"
# A hosted request that fails validation is refused with this code, naming each field by its location.
INVALID_REQUEST_CODE = "INVALID_REQUEST"
# The send key travels in this header; the refusal names it by its location, in any letter case.
SEND_KEY_HEADER = "idempotency-key"
# An origin that is not the web application's: a write from it is a cross-site request.
CROSS_SITE_ORIGIN = "https://cross-site.example.com"

# What a folder send keeps out of the ZIP: source maps, hidden files and sidecars.
DROPPED_PATH = "site/app.js.map"


def folder_send_files() -> dict[str, str]:
    """A workspace for a folder send: the files of ``site``, one the packer drops, and one outside it."""
    return {
        "site/index.html": html_page(get_random_name()),
        "site/app.js": "document.title = 'workspace send';",
        "site/css/style.css": "body { margin: 0; }",
        "site/notes.txt": "kept out of the send by the selection",
        DROPPED_PATH: "{}",
        "other/readme.txt": "outside the folder",
    }


# The paths a folder send selects, and the entries the ZIP then holds (relative to the folder).
FOLDER_SEND_SELECTED = (
    "site/index.html",
    "site/app.js",
    "site/css/style.css",
    DROPPED_PATH,
)
FOLDER_SEND_ENTRIES = ("index.html", "app.js", "css/style.css")


@dataclass(frozen=True)
class InvalidSelection:
    """A selection the platform refuses as ``WORKSPACE_SEND_INVALID``, with a part of its message."""

    id: str
    mode: str
    folder: str
    paths: tuple[str, ...]
    message_part: str


INVALID_SELECTION_FILES = {
    "site/index.html": html_page("invalid-selection"),
    "site/notes.txt": "plain text",
    "site/empty.html": "",
    "other/readme.txt": "outside the folder",
}

INVALID_SELECTIONS = [
    InvalidSelection(
        "outside-the-folder",
        "folder",
        "site",
        ("other/readme.txt",),
        "Path 'other/readme.txt' is outside the folder 'site'",
    ),
    InvalidSelection(
        "not-in-the-workspace",
        "folder",
        "site",
        ("site/missing.html",),
        "File 'site/missing.html' was not found in the workspace",
    ),
    InvalidSelection(
        "empty-selection",
        "folder",
        "site",
        (),
        "Select at least one file to send",
    ),
    InvalidSelection(
        "not-html",
        "file",
        "",
        ("site/notes.txt",),
        "Only an .html or .htm file can be sent as a single file",
    ),
    InvalidSelection(
        "zip-file",
        "file",
        "",
        ("site/bundle.zip",),
        "A ZIP file cannot be sent as is; send its contents as a folder",
    ),
    InvalidSelection(
        "empty-html",
        "file",
        "",
        ("site/empty.html",),
        "File 'site/empty.html' is empty",
    ),
]


@dataclass(frozen=True)
class RefusedSend:
    """A send the platform refuses for who sends it or where to: how it is built and what refuses it.

    The callables read the people of ``SendWorld`` (``owner``, ``reader`` and their chats).
    """

    id: str
    caller: Callable[[Any], Any]
    conversation_id: Callable[[Any], str]
    target: Callable[[Any], dict[str, Any]]
    status: int
    code: str
    message_part: str


def _new_app_in(project: str) -> dict[str, Any]:
    return {
        "name": get_random_name(),
        "description": "Application created by an automated test",
        "project": project,
    }


REFUSED_SENDS = [
    RefusedSend(
        "someone-elses-conversation",
        caller=lambda world: world.reader,
        conversation_id=lambda world: world.owner_chat.conversation_id,
        target=lambda world: {"new_app": _new_app_in(world.reader.personal_project)},
        status=422,
        code=WORKSPACE_SEND_INVALID_CODE,
        message_part="Workspace for conversation",
    ),
    RefusedSend(
        "application-the-caller-only-views",
        caller=lambda world: world.reader,
        conversation_id=lambda world: world.reader_chat.conversation_id,
        target=lambda world: {"app_id": world.owner_app_id},
        status=HIDDEN_FROM_READER,
        code=NOT_FOUND_CODE,
        message_part=APPLICATION_NOT_FOUND_MESSAGE,
    ),
    RefusedSend(
        "project-the-caller-has-no-access-to",
        caller=lambda world: world.owner,
        conversation_id=lambda world: world.owner_chat.conversation_id,
        target=lambda world: {"new_app": _new_app_in(world.reader.personal_project)},
        status=403,
        code=PROJECT_ACCESS_DENIED_CODE,
        message_part="permission for the project",
    ),
]


# The version an upload starts, whatever its caller: a one-page HTML file of ten bytes.
UPLOAD_START_BODY = {
    "filename": "index.html",
    "artifact_kind": "html",
    "byte_size": 10,
    "routing_mode": "static",
}
# The platform reads the If-Match only after it has judged the caller, so any value will do.
UNREAD_IF_MATCH = '"app:unread:1"'


def _send_body(world: Any) -> dict[str, Any]:
    return {
        "conversation_id": world.conversation_id,
        "mode": "file",
        "folder": "",
        "paths": ["index.html"],
        "new_app": _new_app_in(world.owner.personal_project),
    }


def _external_send(world: Any) -> Refusal:
    return refusal_of(
        lambda: world.external.send_workspace_artifact(
            world.conversation_id,
            "file",
            ["index.html"],
            new_app=_new_app_in(world.owner.personal_project),
        )
    )


def _external_upload(world: Any) -> Refusal:
    return refusal_of(
        lambda: world.external.start_version(
            world.app_id,
            "index.html",
            "html",
            UPLOAD_START_BODY["byte_size"],
            UNREAD_IF_MATCH,
        )
    )


def _raw_send(world: Any, token: str | None, origin: str | None) -> Refusal:
    return Refusal.of_response(
        RawHostedRequest(token).post(
            WORKSPACE_SENDS_PATH,
            _send_body(world),
            idempotency_key=new_send_key(),
            origin=origin,
        )
    )


def _raw_upload(world: Any, token: str | None, origin: str | None) -> Refusal:
    return Refusal.of_response(
        RawHostedRequest(token).post(
            f"{HOSTED_BASE}/{world.app_id}/versions",
            UPLOAD_START_BODY,
            idempotency_key=new_send_key(),
            origin=origin,
            if_match=UNREAD_IF_MATCH,
        )
    )


# On the stands the login gateway answers a request with no login itself, with a redirect to its
# sign-in page, before the API could answer 401.
GATEWAY_REDIRECT_STATUS = 302


@dataclass(frozen=True)
class RefusedCaller:
    """A caller the hosted-applications API turns away: how it sends, how it uploads, and the status."""

    id: str
    status: int
    send: Callable[[Any], Refusal]
    upload: Callable[[Any], Refusal]


REFUSED_CALLERS = [
    RefusedCaller("external-account", 403, _external_send, _external_upload),
    RefusedCaller(
        "no-login",
        GATEWAY_REDIRECT_STATUS,
        lambda world: _raw_send(world, None, None),
        lambda world: _raw_upload(world, None, None),
    ),
    RefusedCaller(
        "cross-site-origin",
        403,
        lambda world: _raw_send(world, world.owner.client.token, CROSS_SITE_ORIGIN),
        lambda world: _raw_upload(world, world.owner.client.token, CROSS_SITE_ORIGIN),
    ),
]
