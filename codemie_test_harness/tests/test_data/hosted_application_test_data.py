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

"""Test data for the hosted application tests: artifacts built in memory, and the rejection table.

Nothing here touches the network. A test uploads what a builder returns and asserts what the
platform made of it.
"""

import hashlib
import io
import stat
import zipfile
from dataclasses import dataclass
from typing import Callable

from codemie_test_harness.tests.utils.base_utils import get_random_name

# The platform's own error code of a version that did not pass validation, and of an
# application that may not be opened.
HIDDEN_FROM_READER = 404
ACCOUNT_REFUSAL_CODE = "ACCOUNT_NOT_SUPPORTED"
SESSION_ENDED_STATUS = 401
# How long a replica that has not yet seen a revocation may keep serving the content.
REVOCATION_WAIT_SECONDS = 30
APPLICATION_LIMIT_CODE = "APPLICATION_LIMIT"
UPLOAD_CONCURRENCY_LIMIT_CODE = "UPLOAD_CONCURRENCY_LIMIT"
CONFIGURATION_CONFLICT_CODE = "CONFIGURATION_CONFLICT"
INDEPENDENT_REVIEW_CODE = "INDEPENDENT_REVIEW_REQUIRED"
NOT_SUSPENDED_CODE = "NOT_SUSPENDED"
# What the content host answers for a path the version does not hold.
CONTENT_UNAVAILABLE_BODY = b"Application unavailable"
# The platform allows 4 open uploads and 500 applications per person.
MAX_OPEN_UPLOADS = 4
MAX_APPLICATIONS = 500


@dataclass(frozen=True)
class HostedArtifact:
    """A file to upload as a version: an HTML page or a ZIP."""

    filename: str
    kind: str
    content: bytes
    marker: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()


def html_page(marker: str, body: str = "") -> str:
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        f"<title>{marker}</title></head>"
        f'<body><h1 id="marker">{marker}</h1>{body}</body></html>'
    )


def html_artifact(marker: str | None = None, filename: str = "index.html"):
    """A single valid HTML page whose text carries a unique marker."""
    marker = marker or get_random_name()
    return HostedArtifact(filename, "html", html_page(marker).encode(), marker)


def build_zip(entries: list[tuple[zipfile.ZipInfo | str, bytes]]) -> bytes:
    """A ZIP with the given entries, in order; a name or a ready ``ZipInfo`` each."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
        for entry, data in entries:
            bundle.writestr(entry, data)
    return buffer.getvalue()


def zip_artifact(
    entries: list[tuple[zipfile.ZipInfo | str, bytes]],
    marker: str | None = None,
    filename: str = "site.zip",
) -> HostedArtifact:
    return HostedArtifact(
        filename, "zip", build_zip(entries), marker or get_random_name()
    )


@dataclass(frozen=True)
class SpaBundle:
    """The file layout of a prebuilt single-page application."""

    id: str
    asset_paths: tuple[str, ...]
    script_tag: str


SPA_BUNDLES = [
    SpaBundle(
        id="vite-style",
        asset_paths=("assets/index-4f2a9c1e.js", "assets/index-7b1d3e8a.css"),
        script_tag='<script type="module" src="/assets/index-4f2a9c1e.js"></script>',
    ),
    SpaBundle(
        id="angular-style",
        asset_paths=("main.js", "styles.css"),
        script_tag='<script src="main.js" defer></script>',
    ),
]
# A page route of the application: no file extension, not a file of the bundle.
SPA_CLIENT_ROUTE = "/dashboard/settings"
SPA_MISSING_ASSET = "/assets/missing-chunk.js"


def spa_artifact(bundle: SpaBundle) -> HostedArtifact:
    marker = get_random_name()
    entries: list[tuple[zipfile.ZipInfo | str, bytes]] = [
        ("index.html", html_page(marker, bundle.script_tag).encode())
    ]
    for path in bundle.asset_paths:
        entries.append(
            (
                path,
                b"/* bundle file */"
                if path.endswith(".js")
                else b"body { margin: 0; }",
            )
        )
    return zip_artifact(entries, marker)


@dataclass(frozen=True)
class HostedSite(HostedArtifact):
    """A ZIP application of several pages, each with a heading of its own, and how it is routed."""

    routing_mode: str = "static"

    def heading(self, name: str) -> str:
        """The heading of the page called ``name``; no other page or site has it."""
        return f"{self.marker}-{name}"


@dataclass(frozen=True)
class SitePage:
    """A page inside an application.

    ``address`` is its path, query and fragment, empty for the start page; ``heading`` names the
    heading it shows (``HostedSite.heading``); ``control`` is the link or button that opens it.
    """

    address: str
    heading: str
    control: str = ""


START_PAGE = SitePage("", "start", "home-root")
ABOUT_PAGE = SitePage("/about.html", "about", "about")
GUIDE_PAGE = SitePage("/docs/guide.html", "guide", "guide")
# Routes of the single-page application, changed with history.pushState.
REPORTS_ROUTE = SitePage("/reports", "reports", "go-reports")
SETTINGS_ROUTE = SitePage("/settings", "settings", "go-settings")
# Other controls on every page of the multi-page site.
HOME_INDEX_LINK = "home-index"
GO_ABOUT_BUTTON = "go-about"
OPEN_WINDOW_BUTTON = "open-window"
OPEN_NAMED_WINDOW_BUTTON = "open-named-window"
# Elements the pages report themselves in.
SHOWN_ADDRESS_ID = "shown-address"
LOAD_MARK_ID = "load-mark"
NOTE_FIELD = "note"

# The longest page a launch and a viewer address may name: path, query and fragment together
# (backend src/codemie/service/hosted_applications/launch.py:59, frontend
# src/utils/hostedApplicationWindows.ts:23).
MAX_PAGE_LENGTH = 4096
PADDED_PAGE_START = f"{ABOUT_PAGE.address}?q="
BACKSLASH_PAGE = f"{PADDED_PAGE_START}a\\b"
PUSH_BACKSLASH_BUTTON = "push-backslash"
PUSHED_LENGTHS = (MAX_PAGE_LENGTH - 1, MAX_PAGE_LENGTH, MAX_PAGE_LENGTH + 1)

# Pages the viewer address carries as ?path=: the start page with a query or fragment, a "#/" route,
# and a query that uses a name the viewer reads for itself. Each is a link named by its address.
FALLBACK_PAGES = [
    SitePage(address, heading, address)
    for address, heading in (
        ("/?x=1", START_PAGE.heading),
        ("/#top", START_PAGE.heading),
        ("/about.html#/reports", ABOUT_PAGE.heading),
        ("/about.html?version=2", ABOUT_PAGE.heading),
        ("/about.html?path=a", ABOUT_PAGE.heading),
        ("/about.html?opener=a", ABOUT_PAGE.heading),
    )
]


def padded_page(length: int) -> str:
    """The address of the about page, padded in its query to exactly ``length`` characters."""
    return PADDED_PAGE_START + "a" * (length - len(PADDED_PAGE_START))


def push_button(length: int) -> str:
    """The button that pushes ``padded_page(length)`` to the history."""
    return f"push-{length}"


# Writes the page's own address and a value that changes with every load of the document.
_SITE_SCRIPT = f"""
function showAddress() {{
  document.getElementById('{SHOWN_ADDRESS_ID}').textContent =
    location.pathname + location.search + location.hash;
}}
function push(address) {{ history.pushState({{}}, '', address); showAddress(); }}
addEventListener('popstate', showAddress);
addEventListener('hashchange', showAddress);
showAddress();
document.getElementById('{LOAD_MARK_ID}').textContent = Math.random().toString(36).slice(2);
"""
_SITE_REPORT = (
    f'<p id="{SHOWN_ADDRESS_ID}"></p><p id="{LOAD_MARK_ID}"></p>'
    f"<script>{_SITE_SCRIPT}</script>"
)


def _link(name: str, address: str) -> str:
    return f'<p><a href="{address}">{name}</a></p>'


def _button(name: str, action: str) -> str:
    return f'<button onclick="{action}">{name}</button>'


def multi_page_site() -> HostedSite:
    """A static site of three pages; every page links to the others and holds the same controls."""
    marker = get_random_name()
    about = ABOUT_PAGE.address
    links = [
        _link(START_PAGE.control, "/"),
        _link(HOME_INDEX_LINK, "/index.html"),
        *[_link(page.control, page.address) for page in (ABOUT_PAGE, GUIDE_PAGE)],
        *[_link(page.control, page.address) for page in FALLBACK_PAGES],
    ]
    buttons = [
        _button(GO_ABOUT_BUTTON, f"location.href='{about}'"),
        _button(OPEN_WINDOW_BUTTON, f"window.open('{about}')"),
        _button(OPEN_NAMED_WINDOW_BUTTON, f"window.open('{about}', 'report')"),
        *[
            _button(
                push_button(length),
                f"push('{PADDED_PAGE_START}' + 'a'.repeat({length - len(PADDED_PAGE_START)}))",
            )
            for length in PUSHED_LENGTHS
        ],
        # The script needs the backslash escaped once more.
        _button(
            PUSH_BACKSLASH_BUTTON,
            "push('" + BACKSLASH_PAGE.replace("\\", "\\\\") + "')",
        ),
    ]
    body = "".join([*links, *buttons, _SITE_REPORT])
    files: list[tuple[zipfile.ZipInfo | str, bytes]] = [
        (name, html_page(f"{marker}-{heading}", body).encode())
        for name, heading in (
            ("index.html", START_PAGE.heading),
            (ABOUT_PAGE.address.lstrip("/"), ABOUT_PAGE.heading),
            (GUIDE_PAGE.address.lstrip("/"), GUIDE_PAGE.heading),
        )
    ]
    return HostedSite("site.zip", "zip", build_zip(files), marker)


def single_page_site() -> HostedSite:
    """A single-page application: one document whose heading follows the route it shows.

    The heading of ``/`` is ``start``; of ``/dashboard/settings``, ``dashboard-settings``.
    """
    marker = get_random_name()
    script = f"""
function showRoute() {{
  var route = location.pathname === '/' ? '{START_PAGE.heading}'
    : location.pathname.slice(1).split('/').join('-');
  document.getElementById('marker').textContent = '{marker}-' + route;
}}
addEventListener('popstate', showRoute);
showRoute();
"""
    body = "".join(
        [
            f'<input aria-label="{NOTE_FIELD}">',
            *[
                _button(route.control, f"push('{route.address}'); showRoute()")
                for route in (REPORTS_ROUTE, SETTINGS_ROUTE)
            ],
            _SITE_REPORT,
            f"<script>{script}</script>",
        ]
    )
    entry = html_page(f"{marker}-{START_PAGE.heading}", body).encode()
    return HostedSite(
        "site.zip", "zip", build_zip([("index.html", entry)]), marker, "spa_history"
    )


def two_root_zip() -> HostedArtifact:
    """A ZIP holding two sites: the owner has to choose which one is the application."""
    marker = get_random_name()
    return zip_artifact(
        [
            ("site-a/index.html", html_page(marker + "-a").encode()),
            ("site-b/index.html", html_page(marker + "-b").encode()),
        ],
        marker,
    )


def eicar_text() -> bytes:
    """The standard anti-malware test string, assembled at run time so no scanner flags the repository."""
    return (
        "X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + "EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    ).encode()


def _access_key_text() -> bytes:
    """A string shaped like a cloud access key id, assembled at run time."""
    return ("const key = '" + "AK" + "IA" + "QWERTYUIOPASDFGH" + "';").encode()


def malware_zip() -> HostedArtifact:
    return zip_artifact(
        [
            ("index.html", html_page("clean-page").encode()),
            ("assets/probe.js", eicar_text()),
        ]
    )


def secret_zip() -> HostedArtifact:
    return zip_artifact(
        [
            ("index.html", html_page("secret-page").encode()),
            ("config.js", _access_key_text()),
        ]
    )


def secret_value() -> str:
    """The credential-shaped value inside ``secret_zip`` that no report may repeat."""
    return _access_key_text().decode().split("'")[1]


def symlink_zip() -> HostedArtifact:
    link = zipfile.ZipInfo("link.html")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    return zip_artifact(
        [("index.html", html_page("link-page").encode()), (link, b"index.html")]
    )


def case_collision_zip() -> HostedArtifact:
    return zip_artifact(
        [
            ("Index.html", html_page("upper").encode()),
            ("index.html", html_page("lower").encode()),
        ]
    )


def unsafe_path_zip() -> HostedArtifact:
    return zip_artifact(
        [
            ("index.html", html_page("path-page").encode()),
            ("../outside.html", html_page("outside").encode()),
        ]
    )


def zip_bomb_zip() -> HostedArtifact:
    """A page plus one script that unpacks to far more than 100 times its packed size."""
    return zip_artifact(
        [
            ("index.html", html_page("bomb-page").encode()),
            ("assets/padding.js", b"a" * (8 * 1024 * 1024)),
        ]
    )


def server_code_zip() -> HostedArtifact:
    return zip_artifact(
        [
            ("index.html", html_page("server-page").encode()),
            ("server.py", b"print('not a browser file')"),
        ]
    )


@dataclass(frozen=True)
class InvalidUpload:
    id: str
    build: Callable[[], HostedArtifact]
    code: str


# Each code is the one the validator raises for that input; the guidance text of a code is fixed
# and never quotes the upload. An unsafe path is INVALID_ARCHIVE_PATH and an inflating archive is
# ARCHIVE_EXPANSION_LIMIT in the validator (the vocabulary also lists INVALID_PATH and ZIP_BOMB,
# which it does not raise for these inputs).
INVALID_UPLOADS = [
    InvalidUpload("malware", malware_zip, "MALWARE_DETECTED"),
    InvalidUpload("secret", secret_zip, "SECRET_DETECTED"),
    InvalidUpload("symlink-entry", symlink_zip, "UNSUPPORTED_ARCHIVE"),
    InvalidUpload("case-collision", case_collision_zip, "ARCHIVE_PATH_COLLISION"),
    InvalidUpload("unsafe-path", unsafe_path_zip, "INVALID_ARCHIVE_PATH"),
    InvalidUpload("inflating-archive", zip_bomb_zip, "ARCHIVE_EXPANSION_LIMIT"),
    InvalidUpload("server-code", server_code_zip, "UNSUPPORTED_ARTIFACT"),
]

PROBE_RESULT_ID = "probe-result"
STORAGE_KEY = "foreign-storage-key"


def probe_artifact(management_url: str) -> HostedArtifact:
    """A page whose script tries to reach out of its sandbox and writes each outcome into its own page."""
    marker = get_random_name()
    script = f"""
(function () {{
  var out = document.getElementById('{PROBE_RESULT_ID}');
  function report(name, value) {{ out.textContent += name + '=' + value + '\\n'; }}
  try {{ void window.parent.document.title; report('parent', 'reachable'); }}
  catch (e) {{ report('parent', 'blocked'); }}
  try {{ void window.top.document.title; report('top', 'reachable'); }}
  catch (e) {{ report('top', 'blocked'); }}
  report('cookie', document.cookie === '' ? 'none' : 'visible');
  try {{
    var seen = window.localStorage.getItem('{STORAGE_KEY}');
    report('foreign_storage', seen === null ? 'none' : 'visible');
  }} catch (e) {{ report('foreign_storage', 'none'); }}
  fetch('{management_url}')
    .then(function () {{ report('management_api', 'reachable'); }})
    .catch(function () {{ report('management_api', 'blocked'); }});
}})();
"""
    body = f'<pre id="{PROBE_RESULT_ID}"></pre><script>{script}</script>'
    return HostedArtifact(
        "probe.html", "html", html_page(marker, body).encode(), marker
    )


def storage_holder_artifact() -> HostedArtifact:
    """A page that keeps a value in its own local storage and says so."""
    marker = get_random_name()
    script = (
        f"window.localStorage.setItem('{STORAGE_KEY}', 'held');"
        "document.getElementById('holder-state').textContent = 'storage written';"
    )
    body = f'<p id="holder-state"></p><script>{script}</script>'
    return HostedArtifact(
        "holder.html", "html", html_page(marker, body).encode(), marker
    )


@dataclass(frozen=True)
class ReaderRequest:
    """One way a user without access tries to reach an application."""

    id: str
    call: Callable[[object, str], object]


# Each takes the hosted-application service of the user and the application id.
HIDDEN_REQUESTS = [
    ReaderRequest("metadata", lambda service, app_id: service.get_application(app_id)),
    ReaderRequest("thumbnail", lambda service, app_id: service.get_thumbnail(app_id)),
    ReaderRequest(
        "view-launch", lambda service, app_id: service.launch(app_id, "published_view")
    ),
    ReaderRequest(
        "preview-launch",
        lambda service, app_id: service.launch(app_id, "owner_preview"),
    ),
    # @case hosted-app-page-addresses_TC_020
    # The start page with a query, a page every version serves, and a page this one does not:
    # the refusal must not tell them apart.
    ReaderRequest(
        "view-launch-at-a-served-page",
        lambda service, app_id: service.launch(app_id, path="/?x=1"),
    ),
    ReaderRequest(
        "view-launch-at-a-missing-page",
        lambda service, app_id: service.launch(app_id, path="/missing.html"),
    ),
]
NOT_FOUND_CODE = "NOT_FOUND"


@dataclass(frozen=True)
class Revocation:
    """A way the owner takes access away from a recipient who already holds a viewing session.

    ``grant`` gives the recipient access, ``revoke`` takes it away; both take the owner, the
    recipient (both ``HostedUser``) and the application id.
    """

    id: str
    grant: Callable[[object, object, str], object]
    revoke: Callable[[object, object, str], object]


def _share_with(owner, recipient, app_id):
    return owner.service.share_with_users(app_id, [recipient.user_id])


REVOCATIONS = [
    Revocation(
        "unpublish",
        lambda owner, recipient, app_id: owner.apps.publish(app_id),
        lambda owner, recipient, app_id: owner.apps.unpublish(app_id),
    ),
    Revocation(
        "unshare",
        _share_with,
        lambda owner, recipient, app_id: owner.service.unshare(
            app_id, [recipient.user_id]
        ),
    ),
    Revocation(
        "delete",
        _share_with,
        lambda owner, recipient, app_id: owner.apps.delete_app(app_id),
    ),
]


@dataclass(frozen=True)
class PersonalLimit:
    """A per-person limit: the helper method that fills it, the refusal code and a part of its message."""

    id: str
    reach: str
    code: str
    message_part: str


PERSONAL_LIMITS = [
    PersonalLimit(
        "applications",
        "reach_application_limit",
        APPLICATION_LIMIT_CODE,
        f"{MAX_APPLICATIONS} applications",
    ),
    PersonalLimit(
        "open-uploads",
        "reach_upload_limit",
        UPLOAD_CONCURRENCY_LIMIT_CODE,
        f"{MAX_OPEN_UPLOADS} uploads in progress",
    ),
]


@dataclass(frozen=True)
class ScopeView:
    """What a user with only a named grant sees in one catalog scope: the suffixes of the names listed."""

    id: str
    scope: str
    visible: tuple[str, ...]


# The grantee sees the shared application only under "shared"; the private one nowhere.
GRANTEE_SCOPE_VIEWS = [
    ScopeView("mine", "mine", ()),
    ScopeView("project", "project", ()),
    ScopeView("marketplace", "marketplace", ()),
    ScopeView("shared", "shared", ("shared",)),
]


@dataclass(frozen=True)
class ContentRequest:
    """A kind of content request and the status its answer has."""

    id: str
    path: str
    method: str
    page: bool
    status: int


CONTENT_REQUESTS = [
    ContentRequest("entry-page", "/", "GET", True, 200),
    ContentRequest("missing-path", "/no-such-file.js", "GET", False, 404),
    ContentRequest("head-request", "/", "HEAD", True, 200),
]
CSP_DIRECTIVES = (
    "default-src 'none'",
    "connect-src 'self'",
    "frame-ancestors",
    "sandbox",
)
DENIED_FEATURES = (
    "camera=()",
    "microphone=()",
    "geolocation=()",
    "payment=()",
    "usb=()",
)
# The content origin may present itself full screen.
FULLSCREEN_DELEGATION = "fullscreen=(self)"
FIXED_CONTENT_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


# Sharing by the app's managers: its creator, admins of its project, platform admins and maintainers.
ACTIVITY_DOMAIN = "hosted_application"
ACTIVITY_WAIT_SECONDS = 60
GRANT_ADDED_EVENT = "hosted_application.grant.added"
GRANT_REMOVED_EVENT = "hosted_application.grant.removed"
DOWNLOAD_ALLOWED_EVENT = "hosted_application.download.allowed"
DOWNLOAD_STOPPED_EVENT = "hosted_application.download.stopped"
LINK_CREATED_EVENT = "hosted_application.share_link.created"
LINK_REVOKED_EVENT = "hosted_application.share_link.revoked"
ACCESS_DENIED_CODE = "ACCESS_DENIED"
MANAGERS_ONLY_MESSAGE = (
    "Only the app's managers (its creator, admins of its project, platform admins and "
    "maintainers) can share it or manage its access"
)
# The 404 of an application the caller cannot read (backend
# src/codemie/repository/hosted_applications/repository.py:48), with NOT_FOUND_CODE.
APPLICATION_NOT_FOUND_MESSAGE = "Application not found"
CREATOR_ALREADY_HAS_ACCESS_CODE = "CREATOR_ALREADY_HAS_ACCESS"
CREATOR_ALREADY_HAS_ACCESS_MESSAGE = "The app's creator already has access"
APP_SUSPENDED_STATUS = 409
APP_SUSPENDED_CODE = "APP_SUSPENDED"
SHARE_SUSPENDED_MESSAGE = "The application is suspended; share_on is not allowed."
SHARING_SUSPENSION_REASON = (
    "Security review of a shared application by an automated test"
)
# Any text of two characters or more is a valid people search.
SHARABLE_USERS_QUERY = "autotest"

SHARING_MANAGERS = ("creator", "project_admin", "platform_admin", "maintainer")
NON_CREATOR_MANAGERS = ("project_admin", "platform_admin", "maintainer")


def unknown_user_id() -> str:
    """An id no user has."""
    return f"autotest-unknown-{get_random_name()}"


@dataclass(frozen=True)
class SharingPersona:
    """A person in one role and whether the application tells them they may share it.

    ``shared`` and ``published`` shape the application so the person can read it.
    """

    id: str
    can_share: bool
    shared: bool = True
    published: bool = False

    @property
    def role(self) -> str:
        return self.id


CAN_SHARE_PERSONAS = [
    SharingPersona("creator", can_share=True),
    SharingPersona("project_admin", can_share=True),
    SharingPersona("platform_admin", can_share=True),
    SharingPersona("maintainer", can_share=True),
    SharingPersona("project_member", can_share=False),
    SharingPersona("named_grantee", can_share=False, shared=False),
    SharingPersona("marketplace_viewer", can_share=False, shared=False, published=True),
    SharingPersona(
        "admin_of_other_project", can_share=False, shared=False, published=True
    ),
]


@dataclass(frozen=True)
class SharingRefusal:
    """How every sharing route refuses a non-manager: 403 when they can read the app, else 404."""

    id: str
    status: int
    code: str
    message: str
    shared: bool = True
    published: bool = False

    @property
    def role(self) -> str:
        return self.id


SHARING_REFUSALS = [
    SharingRefusal("project_member", 403, ACCESS_DENIED_CODE, MANAGERS_ONLY_MESSAGE),
    SharingRefusal(
        "named_grantee", 403, ACCESS_DENIED_CODE, MANAGERS_ONLY_MESSAGE, shared=False
    ),
    SharingRefusal(
        "download_grantee", 403, ACCESS_DENIED_CODE, MANAGERS_ONLY_MESSAGE, shared=False
    ),
    SharingRefusal(
        "marketplace_viewer",
        403,
        ACCESS_DENIED_CODE,
        MANAGERS_ONLY_MESSAGE,
        shared=False,
        published=True,
    ),
    SharingRefusal(
        "admin_of_other_project",
        HIDDEN_FROM_READER,
        NOT_FOUND_CODE,
        APPLICATION_NOT_FOUND_MESSAGE,
        shared=False,
    ),
]


@dataclass(frozen=True)
class SharingRoute:
    """One sharing route, called with the caller's service, the application id and a user id."""

    id: str
    call: Callable[[object, str, str], object]


DOWNLOAD_ACCESS_ROUTES = [
    SharingRoute(
        "download-allow",
        lambda service, app_id, user_id: service.allow_download(app_id, [user_id]),
    ),
    SharingRoute(
        "download-stop",
        lambda service, app_id, user_id: service.stop_download(app_id, [user_id]),
    ),
]
SHARING_ROUTES = [
    *DOWNLOAD_ACCESS_ROUTES,
    SharingRoute(
        "share",
        lambda service, app_id, user_id: service.share_with_users(app_id, [user_id]),
    ),
    SharingRoute(
        "unshare", lambda service, app_id, user_id: service.unshare(app_id, [user_id])
    ),
    SharingRoute(
        "shared-with", lambda service, app_id, user_id: service.shared_with(app_id)
    ),
    SharingRoute(
        "sharable-users",
        lambda service, app_id, user_id: service.sharable_users(
            app_id, SHARABLE_USERS_QUERY
        ),
    ),
    SharingRoute(
        "share-link-get",
        lambda service, app_id, user_id: service.get_share_link(app_id),
    ),
    SharingRoute(
        "share-link-create",
        lambda service, app_id, user_id: service.create_share_link(app_id),
    ),
    SharingRoute(
        "share-link-revoke",
        lambda service, app_id, user_id: service.delete_share_link(app_id),
    ),
]


@dataclass(frozen=True)
class GrantRemoval:
    """Who shares the application with a person, and which other manager takes the access away."""

    granter: str
    remover: str

    @property
    def id(self) -> str:
        return f"{self.granter}-grants-{self.remover}-removes"


GRANT_REMOVALS = [
    GrantRemoval("creator", "project_admin"),
    GrantRemoval("project_admin", "creator"),
    GrantRemoval("project_admin", "platform_admin"),
    GrantRemoval("platform_admin", "maintainer"),
]


@dataclass(frozen=True)
class RefusedShareInput:
    """A request to share or to allow download that a project admin makes, and how it is refused whole.

    ``recipients`` builds the user ids from the ``SharingWorld``; ``message`` takes those ids.
    ``code`` is None for a refusal of the platform's user checks, whose body carries no code.
    ``refused_fields`` holds the location of each request field the refusal names.
    """

    id: str
    recipients: Callable[[object], list[str]]
    status: int
    code: str | None
    message: Callable[[list[str]], str]
    refused_fields: tuple[tuple[str, ...], ...] = ()


REFUSED_SHARE_INPUTS = [
    RefusedShareInput(
        "creator-plus-valid-person",
        lambda world: [world.creator.user_id, world.people.user().user_id],
        400,
        CREATOR_ALREADY_HAS_ACCESS_CODE,
        lambda user_ids: CREATOR_ALREADY_HAS_ACCESS_MESSAGE,
    ),
    RefusedShareInput(
        "unknown-id",
        lambda world: [unknown_user_id()],
        404,
        None,
        lambda user_ids: f"User {user_ids[0]} not found",
    ),
    RefusedShareInput(
        "external-account",
        lambda world: [world.people.external_account_id()],
        400,
        None,
        lambda user_ids: f"User {user_ids[0]} is not a sharable internal user",
    ),
]


# How many people one request may allow to download (backend
# src/codemie/rest_api/models/hosted_application_requests.py:43).
MAX_DOWNLOAD_USERS = 100
# How a hosted route refuses a malformed request (backend
# src/codemie/hosted_apps_gateway/management.py:135).
INVALID_REQUEST_STATUS = 422
INVALID_REQUEST_CODE = "INVALID_REQUEST"
INVALID_REQUEST_MESSAGE = "Invalid application request"
USER_IDS_LOCATION = ("body", "user_ids")


def unknown_user_ids(count: int) -> list[str]:
    return [unknown_user_id() for _ in range(count)]


REFUSED_ALLOW_DOWNLOAD_INPUTS = [
    RefusedShareInput(
        "creator-plus-valid-person",
        lambda world: [world.creator.user_id, world.people.user().user_id],
        400,
        CREATOR_ALREADY_HAS_ACCESS_CODE,
        lambda user_ids: CREATOR_ALREADY_HAS_ACCESS_MESSAGE,
    ),
    RefusedShareInput(
        "nobody",
        lambda world: [],
        INVALID_REQUEST_STATUS,
        INVALID_REQUEST_CODE,
        lambda user_ids: INVALID_REQUEST_MESSAGE,
        refused_fields=(USER_IDS_LOCATION,),
    ),
    RefusedShareInput(
        "one-more-than-allowed",
        lambda world: [
            world.people.user().user_id,
            *unknown_user_ids(MAX_DOWNLOAD_USERS),
        ],
        INVALID_REQUEST_STATUS,
        INVALID_REQUEST_CODE,
        lambda user_ids: INVALID_REQUEST_MESSAGE,
        refused_fields=(USER_IDS_LOCATION,),
    ),
    # The largest number allowed: the refusal is about the first unknown person, not the length.
    RefusedShareInput(
        "as-many-as-allowed-but-unknown",
        lambda world: unknown_user_ids(MAX_DOWNLOAD_USERS),
        404,
        None,
        lambda user_ids: f"User {user_ids[0]} not found",
    ),
]


# Downloading the original of a version. A manager gets the uploaded bytes; the content type
# follows the kind of the artifact, never its file name.
NO_LIVE_VERSION_CODE = "NO_LIVE_VERSION"
NO_LIVE_VERSION_MESSAGE = "The application has no live version"
VERSION_NOT_DOWNLOADABLE_CODE = "VERSION_NOT_DOWNLOADABLE"
HTML_CONTENT_TYPE = "text/html"
ZIP_CONTENT_TYPE = "application/zip"
ATTACHMENT_DISPOSITION = "attachment"
DOWNLOAD_MANAGERS = ("creator", "project_admin")


def single_page_zip() -> HostedArtifact:
    """A valid ZIP of one site, accepted without any choice by the owner."""
    marker = get_random_name()
    return zip_artifact([("index.html", html_page(marker).encode())], marker)


@dataclass(frozen=True)
class NotDownloadableUpload:
    """An upload that settles in a state other than accepted, so its original is not served."""

    id: str
    build: Callable[[], HostedArtifact]
    state: str


NOT_DOWNLOADABLE_UPLOADS = [
    NotDownloadableUpload("rejected", server_code_zip, "rejected"),
    NotDownloadableUpload(
        "awaiting-configuration", two_root_zip, "awaiting_configuration"
    ),
]

# Everyone who can read an application but does not manage it, as the sharing tests build them.
DOWNLOAD_REFUSED_PERSONAS = [
    SharingPersona("project_member", can_share=False),
    SharingPersona("named_grantee", can_share=False, shared=False),
    SharingPersona("marketplace_viewer", can_share=False, shared=False, published=True),
]


@dataclass(frozen=True)
class DownloadRecipient:
    """A person who is allowed to download the live original, and the manager who allows it.

    ``role`` and ``sharer`` are ``SharingWorld`` roles; ``shared`` and ``published`` decide whether
    the person can read the application before that.
    """

    id: str
    role: str
    sharer: str
    shared: bool = False
    published: bool = False


DOWNLOAD_RECIPIENTS = [
    DownloadRecipient("new-person", "newcomer", "creator"),
    DownloadRecipient("already-shared-with", "named_grantee", "project_admin"),
    DownloadRecipient("project-member", "project_member", "creator", shared=True),
    DownloadRecipient(
        "marketplace-viewer", "marketplace_viewer", "project_admin", published=True
    ),
]


# Launching an application at one of its pages.
INVALID_LAUNCH_STATUS = 422
INVALID_LAUNCH_CODE = "INVALID_LAUNCH"


@dataclass(frozen=True)
class SiteLaunch:
    """A launch of a site at ``path``, and the page it opens when the launch is accepted."""

    id: str
    build: Callable[[], HostedSite]
    path: str | None
    served: str = "/"
    heading: str = START_PAGE.heading


UNSERVED_LAUNCHES = [
    SiteLaunch("static-missing-page", multi_page_site, "/missing.html"),
    SiteLaunch(
        "static-missing-page-with-query-and-fragment",
        multi_page_site,
        "/missing.html?x=1#/2",
    ),
    SiteLaunch("static-extensionless-route", multi_page_site, "/reports/42"),
    SiteLaunch("spa-missing-file", single_page_site, "/reports/42.json"),
]
# The fragment never reaches the content host, so the page is requested without it.
SERVED_LAUNCHES = [
    SiteLaunch(
        "static-page-with-query-and-fragment",
        multi_page_site,
        "/about.html?x=1#/3",
        "/about.html?x=1",
        ABOUT_PAGE.heading,
    ),
    SiteLaunch("spa-route", single_page_site, SPA_CLIENT_ROUTE, SPA_CLIENT_ROUTE),
    SiteLaunch("no-path", multi_page_site, None),
]


@dataclass(frozen=True)
class MalformedPath:
    """A launch path of the wrong shape; the page it points at exists, so only the shape is refused."""

    id: str
    path: str


MALFORMED_PATHS = [
    MalformedPath("one-character-too-long", padded_page(MAX_PAGE_LENGTH + 1)),
    MalformedPath("no-leading-slash", "about.html"),
    MalformedPath("two-leading-slashes", "//about.html"),
    MalformedPath("space", f"{PADDED_PAGE_START}a b"),
    MalformedPath("backslash", BACKSLASH_PAGE),
    MalformedPath("non-ascii", f"{PADDED_PAGE_START}\u00e9"),
]
LONGEST_PATH_LENGTHS = [MAX_PAGE_LENGTH - 1, MAX_PAGE_LENGTH]

# Addresses of the web application itself. The web server never looks at the id.
UNKNOWN_APP_ID = "00000000-0000-0000-0000-000000000000"
WEB_APPLICATION_ROOT = '<div id="app">'
