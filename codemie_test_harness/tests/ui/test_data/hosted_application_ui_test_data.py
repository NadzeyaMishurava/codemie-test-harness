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
REINSTATE_MENU_ITEM = "Reinstate"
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
    switch; with ``live`` off the application has an accepted version but no live one;
    ``collection`` is the Applications tab that lists the application for the person;
    ``hint`` is the access hint the details page shows them.
    """

    id: str
    role: str
    shared: bool = True
    collection: str = "project"
    hint: str = ""
    live: bool = True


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
CREATOR_VIEWS = [HostedSharingView("creator", "creator")]
# Who allows people to download: the creator, and a manager who is not the creator.
DOWNLOAD_SHARER_VIEWS = [*CREATOR_VIEWS, *SHARE_DIALOG_VIEWS]
# A project admin manages an application that is not shared with the project, so the only way in
# for everyone else is a grant by name.
PRIVATE_APP_SHARER_VIEWS = [
    HostedSharingView("project_admin", "project_admin", shared=False)
]
DOWNLOAD_GRANTEE_VIEWS = [
    HostedSharingView(
        "download_grantee", "download_grantee", shared=False, collection="shared"
    )
]
DOWNLOAD_GRANTEE_NO_LIVE_VIEWS = [
    HostedSharingView(
        "download_grantee",
        "download_grantee",
        shared=False,
        collection="shared",
        live=False,
    )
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

# The access of a person in the share dialog (frontend src/components/sharing/SharedWithList.tsx:42)
# and the confirmation of a download (HostedSharePopup.tsx:39 and SharePopup.tsx:348).
VIEW_ONLY = "View only"
VIEW_AND_DOWNLOAD = "View and download"
VIA_LINK_BADGE = "via link"
ALLOW_DOWNLOAD_TITLE = "Allow download?"
ALLOW_DOWNLOAD_CONFIRMATION = (
    "This person will be able to download the full original upload of the live version and of "
    "every future live version, including files the live site does not serve."
)
# After Cancel in the confirmation the visible access is right, but the access input keeps the
# refused choice and the live region still announces it (frontend
# src/components/form/Select/Select.tsx, handleChange announces a choice before it is accepted).
CANCELLED_ACCESS_STILL_ANNOUNCED_BUG = (
    "known bug: share-dialog-tells-screen-readers-a-cancelled-download-access"
)
# Frontend src/store/hostedApplications.ts:139.
ALLOW_DOWNLOAD_SUSPENDED_MESSAGE = (
    "This application is suspended. Download access cannot be allowed."
)
# What a window that makes a version live says about downloads (frontend DownloadReminder.tsx).
DOWNLOAD_REMINDER = (
    "People with download access can download this version's full original upload, including "
    "files the live site does not serve."
)
DOWNLOAD_REMINDER_INTRO = "The following users will have access to downloading:"
# The windows of the download flow stay narrow: none is wider than the share dialog.
MAX_DIALOG_WIDTH_PX = 560
REINSTATE_REASON = "Reviewed and safe, reinstated by an automated test"
# Enough people for the list in the activation window to overflow its height.
MANY_DOWNLOADERS = [f"Download Person {number:02d}" for number in range(1, 26)]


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
