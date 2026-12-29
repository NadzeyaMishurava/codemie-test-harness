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

"""Create hosted applications and their versions through the SDK, wait for validation, and
remove everything afterwards."""

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from codemie_sdk import CodeMieClient
from codemie_sdk.exceptions import HostedAppError
from codemie_sdk.models.hosted_application import (
    HostedApplication,
    HostedApplicationVersion,
    HostedApplicationVersionStart,
    HostedApplicationWorkspaceSend,
)
from hamcrest import assert_that, empty, equal_to, is_not
from requests import HTTPError

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    MAX_APPLICATIONS,
    MAX_OPEN_UPLOADS,
    HostedArtifact,
    HostedSite,
    html_artifact,
)
from codemie_test_harness.tests.utils.base_utils import (
    BaseUtils,
    get_random_name,
    poll_until,
)

logger = logging.getLogger(__name__)

VERSION_SETTLED_STATES = (
    "accepted",
    "awaiting_configuration",
    "rejected",
    "failed",
    "canceled",
)
VERSION_WAIT_SECONDS = 240
PURGE_WAIT_SECONDS = 180
VALIDATION_SLOTS_FULL = "VALIDATION_CONCURRENCY_LIMIT"
VALIDATION_SLOT_WAIT_SECONDS = 180
VALIDATION_SLOT_INTERVAL_SECONDS = 3.0
BULK_WORKERS = 8
CATALOG_PAGE_SIZE = 100
# A category name made of plain words: a browser picks it by its text, and no other
# category on the stand has the same text.
PLAIN_CATEGORY_NAME = re.compile(r"[A-Za-z][A-Za-z ]{2,38}[A-Za-z]")


def error_code(error: HTTPError) -> Optional[str]:
    """The platform's error code carried by a failed hosted-application call."""
    try:
        return error.response.json()["error"]["details"]["code"]
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def error_status(error: HTTPError) -> int:
    return error.response.status_code


def error_message(error: HTTPError) -> str:
    """The readable message of a failed hosted-application call."""
    try:
        return error.response.json()["error"]["message"]
    except (AttributeError, KeyError, TypeError, ValueError):
        return ""


def error_text(error: HTTPError) -> str:
    """Everything a failed call says in words: its message and the message of each refused field."""
    try:
        details = error.response.json()["error"]["details"]
    except (AttributeError, KeyError, TypeError, ValueError):
        details = {}
    fields = details.get("fields") or []
    return " | ".join(
        [error_message(error), *(str(field.get("message", "")) for field in fields)]
    )


def refused_field_locations(error: HTTPError) -> list[tuple[str, ...]]:
    """Where each request field a failed call refuses sits; empty when the refusal names no field."""
    try:
        fields = error.response.json()["error"]["details"]["fields"]
    except (AttributeError, KeyError, TypeError, ValueError):
        return []
    return [tuple(field["location"]) for field in fields]


def category_pairs(app: HostedApplication) -> list[tuple[str, str]]:
    """The ``(id, name)`` of each category of an application, in the order the platform lists them."""
    return [(category.id, category.name) for category in app.categories]


def category_ids(app: HostedApplication) -> list[str]:
    """The ids of the categories of an application, in the order the platform lists them."""
    return [category.id for category in app.categories]


@dataclass(frozen=True)
class DownloadedOriginal:
    """What the platform sent for the original of a version: the file and how it was announced."""

    filename: Optional[str]
    content_type: str
    disposition: str
    content: bytes


class HostedApplicationUtils(BaseUtils):
    """Hosted-application calls of one user, and the applications that user created."""

    def __init__(self, client: CodeMieClient):
        super().__init__(client)
        self.service = client.hosted_applications
        self._app_ids: list[str] = []
        self._category_id: Optional[str] = None

    def create_app(
        self,
        project: str,
        shared: bool = False,
        name: Optional[str] = None,
        description: Optional[str] = None,
        categories: Optional[list[str]] = None,
        idempotency_key: Optional[str] = None,
    ) -> HostedApplication:
        app = self.service.create_application(
            name or get_random_name(),
            description or "Application created by an automated test",
            project,
            shared=shared,
            idempotency_key=idempotency_key,
            categories=categories,
        )
        self._app_ids.append(app.id)
        return app

    def track(self, app_id: str) -> None:
        """Delete this application in ``cleanup``, for one made outside ``create_app`` (a workspace send)."""
        if app_id not in self._app_ids:
            self._app_ids.append(app_id)

    def send_workspace(
        self,
        conversation_id: str,
        mode: str,
        paths: list[str],
        folder: str = "",
        project: Optional[str] = None,
        app_id: Optional[str] = None,
        name: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> HostedApplicationWorkspaceSend:
        """Send files of a chat workspace as a new application in ``project``, or as a new version of ``app_id``.

        An application the send creates is deleted in ``cleanup``.
        """
        new_app = None
        if app_id is None:
            new_app = {
                "name": name or get_random_name(),
                "description": "Application created by an automated test",
                "project": project,
            }
        sent = self.service.send_workspace_artifact(
            conversation_id,
            mode,
            paths,
            folder=folder,
            new_app=new_app,
            app_id=app_id,
            idempotency_key=idempotency_key,
        )
        self.track(sent.app_id)
        return sent

    def update_categories(
        self, app_id: str, categories: list[str]
    ) -> HostedApplication:
        """Replace the categories of an application; an empty list clears them."""
        return self.service.update_application(
            app_id, self.get_app(app_id).etag, categories=categories
        )

    def adopt(self, name: str) -> list[HostedApplication]:
        """Applications of this user with this name that were created outside the helper, such as
        through the browser; ``cleanup`` deletes them too."""
        found = self.service.list_applications(scope="mine", q=name).items
        self._app_ids.extend(app.id for app in found if app.id not in self._app_ids)
        return found

    def get_app(self, app_id: str) -> HostedApplication:
        return self.service.get_application(app_id)

    def start_upload(
        self, app_id: str, artifact: HostedArtifact, routing_mode: str = "static"
    ) -> HostedApplicationVersionStart:
        """Start a version and leave its upload open."""
        return self.service.start_version(
            app_id,
            artifact.filename,
            artifact.kind,
            len(artifact.content),
            self.get_app(app_id).etag,
            routing_mode=routing_mode,
        )

    def upload_version(
        self,
        app_id: str,
        artifact: HostedArtifact,
        routing_mode: str = "static",
        wait: bool = True,
    ) -> HostedApplicationVersion:
        """Upload an artifact as a new version; with ``wait`` return once validation has settled."""
        start = self.start_upload(app_id, artifact, routing_mode)
        receipt = self.service.upload_artifact(
            app_id,
            start.version_id,
            artifact.content,
            start.upload_etag,
            start.generation,
        )
        assert_that(
            receipt.sha256,
            equal_to(artifact.sha256),
            "the platform stored the bytes that were sent",
        )
        self.complete_when_a_validation_slot_is_free(app_id, start, receipt)
        if not wait:
            return self.service.get_version(app_id, start.version_id)
        return self.wait_for_version(app_id, start.version_id)

    def complete_when_a_validation_slot_is_free(
        self, app_id: str, start: HostedApplicationVersionStart, receipt: Any
    ) -> None:
        """Complete an upload; while the owner's validation slots are full, wait and ask again.

        The platform validates two versions of one owner at a time and answers a third completion
        with 409 before it changes anything, so workers sharing an account ask again once a
        slot frees.
        """
        deadline = time.monotonic() + VALIDATION_SLOT_WAIT_SECONDS
        while True:
            try:
                self.service.complete_version(
                    app_id,
                    start.version_id,
                    start.upload_id,
                    receipt.sha256,
                    start.generation,
                    receipt.version_etag,
                )
                return
            except HostedAppError as refused:
                if (
                    refused.code != VALIDATION_SLOTS_FULL
                    or time.monotonic() >= deadline
                ):
                    raise
                time.sleep(VALIDATION_SLOT_INTERVAL_SECONDS)

    def wait_for_version(
        self,
        app_id: str,
        version_id: str,
        states: tuple[str, ...] = VERSION_SETTLED_STATES,
        timeout: float = VERSION_WAIT_SECONDS,
    ) -> HostedApplicationVersion:
        """Poll until the version reaches one of ``states``; return its last reading."""
        return poll_until(
            lambda: self.service.get_version(app_id, version_id),
            lambda version: version.validation_state in states,
            timeout=timeout,
            interval=2.0,
        )

    def upload_accepted_version(
        self, app_id: str, artifact: HostedArtifact, routing_mode: str = "static"
    ) -> HostedApplicationVersion:
        version = self.upload_version(app_id, artifact, routing_mode)
        assert_that(
            version.validation_state,
            equal_to("accepted"),
            f"the version of '{artifact.filename}' is accepted",
        )
        return version

    def download_original(
        self, app_id: str, version_id: Optional[str] = None
    ) -> DownloadedOriginal:
        """Download the original of a version, or of the live version, and read all of it.

        The SDK exposes the file name and type of the stream but not the disposition type, so
        that header is read from the response the stream wraps.
        """
        with self.service.download_original(app_id, version_id) as download:
            response = getattr(download, "_response", None)
            assert_that(
                response,
                is_not(None),
                "the SDK download stream exposes the response to read the Content-Disposition "
                "header from; the SDK may have renamed its private '_response' attribute",
            )
            disposition = response.headers.get("Content-Disposition", "")
            content = b"".join(download.iter_content())
            return DownloadedOriginal(
                filename=download.filename,
                content_type=download.content_type,
                disposition=disposition,
                content=content,
            )

    def download_accepted_original(
        self, app_id: str, version_id: str
    ) -> DownloadedOriginal:
        """Wait until the version is accepted, the state its original is served in, then download it."""
        settled = self.wait_for_version(app_id, version_id)
        assert_that(
            settled.validation_state,
            equal_to("accepted"),
            "the version is accepted, so its original is served",
        )
        return self.download_original(app_id, version_id)

    def activate(self, app_id: str, version_id: str) -> HostedApplication:
        return self.service.activate(app_id, version_id, self.get_app(app_id).etag)

    def select_version(self, app_id: str, version_id: str) -> HostedApplication:
        """Make an accepted version the working version; the live version is untouched."""
        return self.service.select_version(
            app_id, version_id, self.get_app(app_id).etag
        )

    def upload_cover(
        self, app_id: str, image: bytes, media_type: str
    ) -> HostedApplication:
        """Set the uploaded cover of an application, replacing the current one."""
        return self.service.upload_cover(
            app_id, image, media_type, self.get_app(app_id).etag
        )

    def remove_cover(self, app_id: str) -> HostedApplication:
        """Remove the uploaded cover of an application."""
        return self.service.remove_cover(app_id, self.get_app(app_id).etag)

    def go_live(
        self, app_id: str, artifact: HostedArtifact, routing_mode: str = "static"
    ) -> HostedApplicationVersion:
        """Upload an artifact and make it the live version; return the version."""
        version = self.upload_accepted_version(app_id, artifact, routing_mode)
        live = self.activate(app_id, version.id)
        assert_that(live.active_version_id, equal_to(version.id), "the version is live")
        return version

    def create_live_site(self, project: str, site: HostedSite) -> HostedApplication:
        """Create an application whose live version is ``site``, routed the way the site needs."""
        app = self.create_app(project)
        self.go_live(app.id, site, site.routing_mode)
        return self.get_app(app.id)

    def existing_category_id(self) -> str:
        """The id of a category the platform already has; the tests never delete it."""
        if self._category_id is None:
            categories = self.client.categories.get_categories()
            assert_that(categories, is_not(empty()), "the platform has a category")
            self._category_id = categories[0].id
        return self._category_id

    def plain_categories(self, count: int) -> list[Any]:
        """Up to ``count`` categories the platform already has, with distinct plain-word names.

        The tests only read them; fewer are returned when the platform holds fewer.
        """
        picked: list[Any] = []
        names: set[str] = set()
        for category in self.client.categories.get_categories():
            if len(picked) == count:
                break
            if PLAIN_CATEGORY_NAME.fullmatch(category.name) and (
                category.name.lower() not in names
            ):
                names.add(category.name.lower())
                picked.append(category)
        return picked

    def publish(
        self, app_id: str, categories: Optional[list[str]] = None
    ) -> HostedApplication:
        """Publish an application to the marketplace under ``categories``.

        Publishing needs a category, so without ``categories`` it sends one the platform has.
        """
        return self.service.marketplace_publish(
            app_id,
            self.get_app(app_id).etag,
            categories=categories or [self.existing_category_id()],
        )

    def unpublish(self, app_id: str) -> HostedApplication:
        return self.service.marketplace_unpublish(app_id, self.get_app(app_id).etag)

    def delete_app(self, app_id: str):
        return self.service.delete_application(app_id, self.get_app(app_id).etag)

    def wait_until_purged(self, app_id: str, timeout: float = PURGE_WAIT_SECONDS):
        """Poll the deletion status until the files are gone; return its last reading."""
        return poll_until(
            lambda: self.service.deletion_status(app_id),
            lambda status: status.state == "purged",
            timeout=timeout,
            interval=2.0,
        )

    def create_many(self, project: str, count: int) -> list[HostedApplication]:
        """Create ``count`` private applications, several requests at a time."""
        with ThreadPoolExecutor(max_workers=BULK_WORKERS) as pool:
            return list(pool.map(lambda _: self.create_app(project), range(count)))

    def all_app_ids(
        self, scope: str = "mine", q: str = "", **filters: Any
    ) -> list[str]:
        """Ids of every application the user lists in a scope, over all pages.

        ``filters`` are the catalog filters of ``list_applications``, such as ``category=[...]``.
        """
        ids: list[str] = []
        cursor = None
        while True:
            page = self.service.list_applications(
                scope=scope, q=q, limit=CATALOG_PAGE_SIZE, cursor=cursor, **filters
            )
            ids.extend(item.id for item in page.items)
            cursor = page.next_cursor
            if cursor is None:
                return ids

    def pages(self, limit: int, scope: str = "mine", **filters: Any) -> list[list[str]]:
        """The application ids of each page a list returns at this page size, in order."""
        pages: list[list[str]] = []
        cursor = None
        while True:
            page = self.service.list_applications(
                scope=scope, limit=limit, cursor=cursor, **filters
            )
            pages.append([item.id for item in page.items])
            cursor = page.next_cursor
            if cursor is None:
                return pages

    def reach_application_limit(self, project: str) -> Callable[[], Any]:
        """Create applications up to the per-person limit; return the call that asks for one more."""
        self.create_many(project, MAX_APPLICATIONS)
        return lambda: self.service.create_application(
            get_random_name(), "One more than allowed", project
        )

    def reach_upload_limit(self, project: str) -> Callable[[], Any]:
        """Open uploads up to the per-person limit; return the call that starts one more."""
        app = self.create_app(project)
        for _ in range(MAX_OPEN_UPLOADS):
            self.start_upload(app.id, html_artifact())
        return lambda: self.start_upload(app.id, html_artifact())

    def cleanup(self, wait_for_purge: bool = False) -> None:
        """Delete every application this helper created; an application already gone is skipped.

        The platform removes a deleted application in the background, and until that is done the
        application still blocks the deletion of its project. Pass ``wait_for_purge`` when the
        project is deleted next.
        """

        def delete(app_id: str) -> None:
            try:
                self.delete_app(app_id)
            except Exception as error:
                logger.warning(f"Failed to delete hosted application {app_id}: {error}")
            if wait_for_purge:
                wait(app_id)

        def wait(app_id: str) -> None:
            try:
                state = self.wait_until_purged(app_id).state
            except Exception as error:
                logger.warning(f"No deletion status of application {app_id}: {error}")
                return
            if state != "purged":
                logger.warning(f"Hosted application {app_id} is still '{state}'")

        with ThreadPoolExecutor(max_workers=BULK_WORKERS) as pool:
            list(pool.map(delete, list(self._app_ids)))
        self._app_ids.clear()


@dataclass
class HostedUser:
    """A user created for a hosted-application test, with their own client and helper."""

    email: str
    user_id: str
    client: CodeMieClient
    apps: HostedApplicationUtils
    # Kept for a browser sign-in; empty when the user only calls the API.
    password: str = field(default="", repr=False)

    @property
    def personal_project(self) -> str:
        return self.email

    @property
    def name(self) -> str:
        """Display name, as the people search and the share lists show it."""
        return self.client.users.about_me().name

    @property
    def service(self) -> Any:
        return self.client.hosted_applications
