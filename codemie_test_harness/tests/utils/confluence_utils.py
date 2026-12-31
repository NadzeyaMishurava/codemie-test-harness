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

import logging
import time
from typing import Callable, Optional

import requests

from codemie_test_harness.tests.utils.confluence_seed import (
    SEED_BODY,
    SEED_TITLE,
    SeedPage,
    find_seed_page_id,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager

logger = logging.getLogger(__name__)

SEED_SEARCH_TIMEOUT_SECONDS = 60
SEED_SEARCH_POLL_SECONDS = 3
CQL_SEARCH_TIMEOUT_SECONDS = 180
CQL_SEARCH_CONSECUTIVE = 3
CQL_SEARCH_POLL_SECONDS = 5
# Confluence Server is a cluster behind a load balancer. A node can answer 404 or 403 for a page
# or a space that exists: a just-created one, but now and then also a long-existing one, although
# the user is signed in and has access. The same request sent again gets through.
NODE_LAG_STATUSES = (403, 404, 429)
NODE_LAG_TIMEOUT_SECONDS = 30
# Shorter for a delete: cleanup often meets pages that another run has deleted already.
NODE_LAG_DELETE_TIMEOUT_SECONDS = 6
NODE_LAG_POLL_SECONDS = 2


def _poll_until(
    condition: Callable[[], bool], timeout_seconds: int, poll_seconds: int
) -> bool:
    """Call ``condition`` every ``poll_seconds`` until it is true; False after the timeout."""
    deadline = time.monotonic() + timeout_seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(poll_seconds)
    return True


def _is_transient(error: requests.exceptions.RequestException) -> bool:
    """A connection error, a timeout, HTTP 429 or a 5xx status: worth retrying."""
    if isinstance(error, requests.exceptions.HTTPError):
        status = error.response.status_code if error.response is not None else 0
        return status == 429 or status >= 500
    return isinstance(
        error, (requests.exceptions.ConnectionError, requests.exceptions.Timeout)
    )


def _is_refused_by_node(error: requests.exceptions.RequestException) -> bool:
    """An answer that a single cluster node can give although the content exists."""
    return getattr(error.response, "status_code", None) in NODE_LAG_STATUSES


def _send_until_node_caught_up(
    send: Callable[[], requests.Response],
    timeout_seconds: int = NODE_LAG_TIMEOUT_SECONDS,
) -> requests.Response:
    """Repeat a request that a cluster node refused; return the last response.

    Only NODE_LAG_STATUSES are repeated: the node did not apply such a write, so sending it
    again cannot create a duplicate. A refusal that is real is returned after the timeout.
    """
    deadline = time.monotonic() + timeout_seconds
    while True:
        response = send()
        if response.status_code not in NODE_LAG_STATUSES or time.monotonic() > deadline:
            return response
        logger.warning(
            f"Confluence refused {response.request.method} {response.request.path_url}: "
            f"HTTP {response.status_code} {response.text[:200]}; trying again"
        )
        time.sleep(NODE_LAG_POLL_SECONDS)


class ConfluenceUtils:
    """Utility class for interacting with Confluence API."""

    def __init__(self, is_cloud: bool = False):
        """
        Initialize Confluence utilities with credentials from CredentialsManager.

        Args:
            is_cloud: Whether to use Confluence Cloud or Confluence Server credentials
        """
        self.is_cloud = is_cloud

        if is_cloud:
            self.confluence_url = CredentialsManager.get_parameter(
                "CONFLUENCE_CLOUD_URL"
            )
            self.token = CredentialsManager.get_parameter("CONFLUENCE_CLOUD_TOKEN")
            self.email = CredentialsManager.get_parameter("CONFLUENCE_CLOUD_EMAIL")
            self.auth = (self.email, self.token)
            self.headers = {
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
            self.confluence_api = "/wiki/api/v2"
            self.pages_endpoint = "/pages"
            # v1 path. On Cloud only CQL search, page restrictions and the attachment upload
            # still answer: Atlassian removed the page, label and attachment-list endpoints
            # (HTTP 410), so pages and attachments are read and written through v2.
            self.search_api_path = "/wiki/rest/api/content"
            self.space_key = CredentialsManager.confluence_cloud_space_key()
        else:
            self.confluence_url = CredentialsManager.get_parameter("CONFLUENCE_URL")
            self.token = CredentialsManager.get_parameter("CONFLUENCE_TOKEN")
            self.email = None
            self.auth = None
            self.headers = {
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
            self.confluence_api = "/rest/api"
            self.pages_endpoint = "/content"
            self.search_api_path = "/rest/api/content"
            self.space_key = CredentialsManager.confluence_space_key()

        if not self.space_key:
            env_var = (
                "CONFLUENCE_CLOUD_SPACE_KEY" if is_cloud else "CONFLUENCE_SPACE_KEY"
            )
            raise ValueError(
                f"{env_var} is not set; a Confluence space key is required "
                f"(is_cloud={is_cloud})"
            )

    def delete_confluence_page(self, page_id: str):
        """
        Delete a Confluence page via Confluence API.

        Args:
            page_id: The Confluence page ID
        """
        # Construct API endpoint
        endpoint = (
            f"{self.confluence_url}{self.confluence_api}{self.pages_endpoint}/{page_id}"
        )

        try:
            logger.info(f"Deleting Confluence page: {page_id}")
            response = _send_until_node_caught_up(
                lambda: requests.delete(
                    url=endpoint,
                    headers=self.headers,
                    auth=self.auth,
                    verify=True,
                    timeout=60,
                ),
                timeout_seconds=0 if self.is_cloud else NODE_LAG_DELETE_TIMEOUT_SECONDS,
            )
            if not response.ok:
                logger.warning(
                    f"Confluence page {page_id} was not deleted: "
                    f"HTTP {response.status_code} {response.text[:200]}"
                )
        except requests.exceptions.RequestException as e:
            logger.error(f"Error deleting Confluence page {page_id}: {str(e)}")

    def search_pages_in_space(
        self, space_key: str = None, limit: int = 100, title: Optional[str] = None
    ) -> list[dict]:
        """List current pages (type=page) in a Confluence space, optionally of one exact title."""
        space_key = self.space_key if not space_key else space_key
        if self.is_cloud:
            url = (
                f"{self.confluence_url}{self.confluence_api}"
                f"/spaces/{self._cloud_space_id(space_key)}/pages"
            )
            # Without a status v2 lists archived pages too, which v1 and CQL leave out.
            params = {"limit": limit, "status": "current"}
        else:
            url = f"{self.confluence_url}{self.search_api_path}"
            params = {"spaceKey": space_key, "type": "page", "limit": limit}
        if title is not None:
            params["title"] = title
        return self._get(url, params=params).json().get("results", [])

    def _cloud_space_id(self, space_key: str) -> str:
        """Id of a Cloud space: the v2 page endpoints take it instead of the space key."""
        spaces = self._get(
            f"{self.confluence_url}{self.confluence_api}/spaces",
            params={"keys": space_key},
        ).json()["results"]
        if not spaces:
            raise ValueError(f"Confluence Cloud space {space_key} was not found")
        return spaces[0]["id"]

    def create_page(self, title: str, body: str) -> str:
        """Create a page in this instance's configured space; returns its id."""
        return self.create_page_content(title, body)["id"]

    def create_page_content(self, title: str, body: str) -> dict:
        """Create a page in this instance's configured space; returns the created content."""
        if self.is_cloud:
            endpoint = (
                f"{self.confluence_url}{self.confluence_api}{self.pages_endpoint}"
            )
            payload = {
                "spaceId": self._cloud_space_id(self.space_key),
                "status": "current",
                "title": title,
                "body": {"value": body, "representation": "storage"},
            }
        else:
            endpoint = f"{self.confluence_url}{self.search_api_path}"
            payload = {
                "type": "page",
                "title": title,
                "space": {"key": self.space_key},
                "body": {"storage": {"value": body, "representation": "storage"}},
            }
        response = _send_until_node_caught_up(
            lambda: requests.post(
                url=endpoint,
                headers=self.headers,
                auth=self.auth,
                json=payload,
                verify=True,
                timeout=60,
            )
        )
        response.raise_for_status()
        return response.json()

    def add_labels(self, page_id: str, labels: list[str]) -> None:
        """Add global labels to a page (``POST /rest/api/content/{id}/label``)."""
        response = _send_until_node_caught_up(
            lambda: requests.post(
                url=f"{self.confluence_url}{self.search_api_path}/{page_id}/label",
                headers=self.headers,
                auth=self.auth,
                json=[{"prefix": "global", "name": label} for label in labels],
                verify=True,
                timeout=60,
            )
        )
        response.raise_for_status()

    def page_web_url(self, content: dict) -> str:
        """Web URL of a page from its content JSON, e.g. the response of ``create_page_content``.

        This is the ``source`` the CodeMie Confluence loader stores for the page:
        ``base_url.strip("/") + page["_links"]["webui"]``, where ``base_url`` is the
        integration URL (``CONFLUENCE_URL``). Reading ``_links.webui`` from the create response avoids a GET that can return 404
        right after the page is created.
        """
        return self.confluence_url.strip("/") + content["_links"]["webui"]

    def wait_until_cql_finds_pages(
        self,
        cql: str,
        labels_by_page_id: dict[str, list[str]],
        timeout_seconds: int = CQL_SEARCH_TIMEOUT_SECONDS,
    ) -> None:
        """Poll a CQL search until it returns every page, each carrying its expected labels.

        A just-created page reaches the Confluence search index with a delay; a datasource
        created over it before then imports no pages. Search results can differ between
        consecutive requests, so one full result does not mean the backend's own CQL check will
        see the pages (it then
        rejects the datasource with 422 "Based on CQL expression empty result returned."):
        the search must return them CQL_SEARCH_CONSECUTIVE times in a row. Each time the
        restrictions of every page must be readable too: the backend reads them per page while
        indexing and skips a page that answers 404, so a lagging node leaves the datasource
        with "No chunks were imported". Transient errors (connection errors, timeouts, HTTP 429
        and 5xx) and a search that one node refused are retried until the deadline.
        """
        endpoint = f"{self.confluence_url}{self.search_api_path}/search"
        params = {
            "cql": cql,
            "limit": max(len(labels_by_page_id), 25),
            "expand": "metadata.labels",
        }
        last = {"found": [], "error": None}
        streak = [0]

        def restrictions_readable(page_id: str) -> bool:
            try:
                self._get(
                    f"{self.confluence_url}{self.search_api_path}/{page_id}"
                    "/restriction/byOperation",
                    repeat_refused=False,
                )
            except requests.exceptions.RequestException as error:
                if not _is_refused_by_node(error) and not _is_transient(error):
                    raise
                logger.warning(
                    f"Confluence page {page_id} is not readable yet: {error}"
                )
                last["error"] = error
                return False
            return True

        def all_pages_found_now() -> bool:
            try:
                response = self._get(endpoint, params=params, repeat_refused=False)
            except requests.exceptions.RequestException as error:
                if not _is_refused_by_node(error) and not _is_transient(error):
                    raise
                logger.warning(f"Confluence CQL search failed, trying again: {error}")
                last["error"] = error
                return False
            found = {
                page["id"]: {
                    label["name"]
                    for label in page.get("metadata", {})
                    .get("labels", {})
                    .get("results", [])
                }
                for page in response.json().get("results", [])
            }
            last["found"], last["error"] = sorted(found), None
            return all(
                page_id in found and set(labels) <= found[page_id]
                for page_id, labels in labels_by_page_id.items()
            ) and all(restrictions_readable(page_id) for page_id in labels_by_page_id)

        def all_pages_found() -> bool:
            streak[0] = streak[0] + 1 if all_pages_found_now() else 0
            return streak[0] >= CQL_SEARCH_CONSECUTIVE

        if not _poll_until(all_pages_found, timeout_seconds, CQL_SEARCH_POLL_SECONDS):
            raise TimeoutError(
                f"CQL '{cql}' did not return pages {sorted(labels_by_page_id)}, readable "
                f"and with their labels, after {timeout_seconds}s; returned {last['found']}, "
                f"last error: {last['error']}"
            )

    def _get(
        self,
        url: str,
        headers: Optional[dict] = None,
        repeat_refused: bool = True,
        **kwargs,
    ):
        """GET with this instance's auth; raises on an error status.

        On Server a refusal of one cluster node is repeated, see NODE_LAG_STATUSES. Pass
        ``repeat_refused=False`` to see each refusal, e.g. to check that no node refuses.
        """
        response = _send_until_node_caught_up(
            lambda: requests.get(
                url=url,
                headers=self.headers if headers is None else headers,
                auth=self.auth,
                verify=True,
                timeout=60,
                **kwargs,
            ),
            timeout_seconds=NODE_LAG_TIMEOUT_SECONDS
            if repeat_refused and not self.is_cloud
            else 0,
        )
        response.raise_for_status()
        return response

    def get_page_storage_body(self, page_id: str) -> str:
        """Return the storage-format body of a page."""
        params = (
            {"body-format": "storage"} if self.is_cloud else {"expand": "body.storage"}
        )
        response = self._get(
            f"{self.confluence_url}{self.confluence_api}{self.pages_endpoint}/{page_id}",
            params=params,
        )
        return response.json()["body"]["storage"]["value"]

    def list_attachments(self, page_id: str) -> list[dict]:
        """Return the attachments of a page (each with ``title`` and ``_links.download``)."""
        attachments_path = "attachments" if self.is_cloud else "child/attachment"
        response = self._get(
            f"{self.confluence_url}{self.confluence_api}{self.pages_endpoint}/{page_id}"
            f"/{attachments_path}",
            params={"limit": 100},
        )
        return response.json().get("results", [])

    def download_attachment(self, attachment: dict) -> bytes:
        """Return the bytes of an attachment returned by ``list_attachments``."""
        # The download link is relative to the site base, which on Cloud includes /wiki.
        site_base = (
            f"{self.confluence_url}/wiki" if self.is_cloud else self.confluence_url
        )
        # JSON Accept/Content-Type headers do not apply to a binary download.
        headers = {
            key: value for key, value in self.headers.items() if key == "Authorization"
        }
        return self._get(
            f"{site_base}{attachment['_links']['download']}", headers=headers
        ).content

    def find_seed_page_id(self) -> Optional[str]:
        return find_seed_page_id(self.search_pages_in_space(title=SEED_TITLE))

    def _create_seed_page(self) -> str:
        page_id = self.create_page(SEED_TITLE, SEED_BODY)
        logger.info(
            f"Created Confluence seed page {page_id} in space {self.space_key} "
            f"(is_cloud={self.is_cloud})"
        )
        # A just-created page may not appear in the space listing immediately.
        if not _poll_until(
            lambda: self.find_seed_page_id() is not None,
            SEED_SEARCH_TIMEOUT_SECONDS,
            SEED_SEARCH_POLL_SECONDS,
        ):
            raise TimeoutError(
                f"Confluence seed page {page_id} not searchable after "
                f"{SEED_SEARCH_TIMEOUT_SECONDS}s"
            )
        # Concurrent runs may each have created a seed; all settle on the oldest.
        settled = self.find_seed_page_id()
        if settled != page_id:
            logger.warning(
                f"Duplicate Confluence seed page {page_id} exists next to "
                f"{settled}; it can be deleted"
            )
        return settled

    def ensure_seed_page(self) -> SeedPage:
        """Find or create the seed page."""
        page_id = self.find_seed_page_id() or self._create_seed_page()
        return SeedPage(id=page_id, space_key=self.space_key)

    def cleanup_confluence_space(
        self,
        title_prefix: str = None,
        title_contains: str = None,
        space_key: str = None,
    ) -> int:
        """
        Clean up Confluence pages in a space matching the given title filter.

        Args:
            title_prefix: Delete pages whose title starts with this string (session-scoped cleanup).
            title_contains: Delete pages whose title contains this string (session-agnostic cleanup).
            space_key: Override the default space key for this instance.

        Returns:
            Number of pages deleted.
        """
        space_key = self.space_key if not space_key else space_key
        label = f"is_cloud={self.is_cloud}, space={space_key}"

        try:
            filter_desc = title_prefix or title_contains or "(none)"
            logger.info(
                "Searching Confluence pages in space %s (filter: '%s', %s)",
                space_key,
                filter_desc,
                label,
            )
            all_pages = self.search_pages_in_space(space_key)

            if title_prefix:
                pages_to_delete = [
                    p for p in all_pages if p.get("title", "").startswith(title_prefix)
                ]
            elif title_contains:
                pages_to_delete = [
                    p for p in all_pages if title_contains in p.get("title", "")
                ]
            else:
                pages_to_delete = list(all_pages)

            # The seed page is shared by every run and must survive cleanup.
            pages_to_delete = [
                p for p in pages_to_delete if p.get("title") != SEED_TITLE
            ]

            for page in pages_to_delete:
                self.delete_confluence_page(page["id"])

            if pages_to_delete:
                logger.info(
                    "✓ Deleted %d Confluence page(s) (%s)", len(pages_to_delete), label
                )

            return len(pages_to_delete)

        except (requests.exceptions.RequestException, ValueError) as e:
            # Suppress errors during cleanup — space may not exist, credentials may be expired
            logger.debug("Confluence cleanup skipped (%s): %s", label, str(e))
            return 0
