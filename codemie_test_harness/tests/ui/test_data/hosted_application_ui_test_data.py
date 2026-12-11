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

"""Test data for the hosted application UI tests."""

from dataclasses import dataclass

# What the probe page of the sandbox test writes when nothing escapes: one line per attempt, in
# the order the page makes them. The report is compared with whitespace normalised.
PROBE_REPORT_LINES = (
    "parent=blocked",
    "top=blocked",
    "cookie=none",
    "foreign_storage=none",
    "management_api=blocked",
)
PROBE_REPORT = " ".join(PROBE_REPORT_LINES)
# What the page that keeps a value in its own storage says once it has done so.
HOLDER_WRITTEN_TEXT = "storage written"
# The probe page reaches the management API of the stand by this route.
MANAGEMENT_ROUTE = "/v1/hosted-applications/capabilities"

# Sharing by the app's managers. Texts of the share dialog and the details page.
SHARE_MENU_ITEM = "Share"
SUSPEND_MENU_ITEM = "Suspend"
REVOKE_LINK_MENU_ITEM = "Revoke share link"
# Frontend src/components/sharing/SharePopup.tsx:266.
SEARCH_EMPTY_TEXT = "Type to search users"
# Frontend src/pages/applications/hosted/HostedSharePopup.tsx:96 and :98.
SHARING_UPDATED_TOAST = "Application sharing updated."
USER_REMOVED_TOAST = "User removed from application sharing."
# Frontend src/components/sharing/ShareLinkSection.tsx:80, :113 and :39.
LINK_COPIED_TOAST = "Share link copied to clipboard"
LINK_REVOKED_TOAST = "Share link revoked"
REVOKE_LINK_CONFIRMATION = "Revoke the share link?"
# The copied link opens the share route of the Applications area with the link's token
# (frontend src/pages/applications/hosted/hostedRoutes.ts:23).
SHARE_LINK_ROUTE = "/apps/share/"
CLIPBOARD_PERMISSIONS = ["clipboard-read", "clipboard-write"]
NON_MANAGER_HINT = "Only signed-in members of your organization can open it."
CREATOR_PRIVATE_HINT = "Only you can open this link until you share it."
MANAGER_PRIVATE_HINT = (
    "Only people who manage it can open this link until it is shared."
)


@dataclass(frozen=True)
class HostedSharingView:
    """The person the browser signs in as, and the application they look at.

    ``role`` is a ``SharingWorld`` role; ``shared`` is the application's "Shared with project"
    switch; ``collection`` is the Applications tab that lists the application for the person;
    ``hint`` is the access hint the details page shows them.
    """

    id: str
    role: str
    shared: bool = True
    collection: str = "project"
    hint: str = ""


SHARE_MANAGER_VIEWS = [
    HostedSharingView("project_admin", "project_admin"),
    HostedSharingView("platform_admin", "platform_admin"),
]
MODERATOR_VIEWS = [HostedSharingView("platform_admin", "platform_admin")]
SHARE_DIALOG_VIEWS = [HostedSharingView("project_admin", "project_admin")]
NON_MANAGER_VIEWS = [
    HostedSharingView("project_member", "project_member", hint=NON_MANAGER_HINT),
    HostedSharingView(
        "named_grantee",
        "named_grantee",
        shared=False,
        collection="shared",
        hint=NON_MANAGER_HINT,
    ),
]
PRIVATE_APP_HINT_VIEWS = [
    HostedSharingView("creator", "creator", shared=False, hint=CREATOR_PRIVATE_HINT),
    HostedSharingView(
        "project_admin", "project_admin", shared=False, hint=MANAGER_PRIVATE_HINT
    ),
]


# Downloading the original file. Menu items: frontend hostedAccess.ts and HostedVersionList.tsx.
DOWNLOAD_LIVE_ITEM = "Download live version"
DOWNLOAD_VERSION_ITEM = "Download"


@dataclass(frozen=True)
class DownloadFailure:
    """A failure of the download route and the message the page shows for it.

    Messages: frontend src/store/hostedApplications.ts, ``downloadErrorMessage`` and its code table.
    ``code`` is the platform error code the answer carries, when the message depends on it.
    """

    id: str
    status: int
    message: str
    code: str | None = None


DOWNLOAD_FAILURES = [
    DownloadFailure(
        "busy",
        503,
        "Downloads are busy right now. Try again in a moment.",
        "DOWNLOADS_BUSY",
    ),
    DownloadFailure("not-found", 404, "This version cannot be downloaded."),
    DownloadFailure("forbidden", 403, "Hosted applications are not available."),
    DownloadFailure(
        "unauthorized", 401, "Your session has expired. Sign in again to download."
    ),
    DownloadFailure(
        "too-many-requests", 429, "Too many download requests. Try again in a moment."
    ),
]

# The failure that stands for all of them where one is enough.
DOWNLOAD_BUSY = DOWNLOAD_FAILURES[0]
# Rows of a version that has no Download: a rejected one and one waiting for its configuration.
VALIDATION_DETAILS_ITEM = "Validation details"
CHOOSE_CONFIGURATION_ITEM = "Choose configuration"
