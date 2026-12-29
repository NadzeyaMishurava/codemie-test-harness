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

"""Test data for sending a chat workspace file, folder or root to hosted applications from the browser."""

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    MAX_OPEN_UPLOADS,
    html_page,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name

SEND_DIALOG_TITLE = "Send to hosted applications"
NEW_APPLICATION_MODE = "New application"
NEW_VERSION_MODE = "New version"
UPLOADED_TO_CHAT_MARK = "(uploaded to chat)"
REFERENCES_WARNING = "This page references other workspace files that will not be sent:"
SEND_FOLDER_INSTEAD = "Send the folder instead"
DESCRIPTION_REQUIRED_MESSAGE = "Description is required"
UPLOAD_LIMIT_MESSAGE = (
    f"You can have up to {MAX_OPEN_UPLOADS} uploads in progress; "
    "finish or cancel one first"
)
SEND_DESCRIPTION = "Application sent from a chat workspace by an automated test"

ROOT_SEND = "root"
SITE_FOLDER = "site"
SITE_PAGE = "site/index.html"
SITE_PAGE_ALIAS = "site/page.htm"
SITE_NOTES = "site/notes.txt"
SITE_SCRIPT = "site/app.js"
OUTSIDE_FILE = "other/readme.txt"


def mixed_site_files() -> dict[str, str]:
    """A workspace with two HTML pages and a text file in the folder ``site``."""
    return {
        SITE_PAGE: html_page(get_random_name()),
        SITE_PAGE_ALIAS: html_page(get_random_name()),
        SITE_NOTES: "plain notes, no send action",
    }


def folder_send_files() -> dict[str, str]:
    """A workspace with a site of two files and one file outside it."""
    return {
        SITE_PAGE: html_page(get_random_name()),
        SITE_SCRIPT: "document.title = 'workspace send';",
        OUTSIDE_FILE: "outside the folder",
    }


def chat_upload() -> tuple[str, str]:
    """Name and text of a file the user uploads to the chat, which lands at the workspace root."""
    return f"{get_random_name()}.txt", "uploaded to the chat"


LINKED_PAGE = "index.html"
LINKED_STYLE = "style.css"


def linking_page_files() -> dict[str, str]:
    """A page at the workspace root that links a style sheet next to it."""
    page = (
        '<!doctype html><html><head><meta charset="utf-8">'
        f'<link rel="stylesheet" href="{LINKED_STYLE}"><title>linking</title></head>'
        "<body><h1>linking page</h1></body></html>"
    )
    return {LINKED_PAGE: page, LINKED_STYLE: "body { margin: 0; }"}
