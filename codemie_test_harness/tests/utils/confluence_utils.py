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
            # Cloud v1 API path for search — /wiki/api/v2/pages does not support spaceKey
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
            response = requests.delete(
                url=endpoint,
                headers=self.headers,
                auth=self.auth,
                verify=True,
            )
            if not response.ok:
                logger.warning(
                    f"Confluence page {page_id} was not deleted: "
                    f"HTTP {response.status_code} {response.text[:200]}"
                )
        except requests.exceptions.RequestException as e:
            logger.error(f"Error deleting Confluence page {page_id}: {str(e)}")

    def search_pages_in_space(
        self, space_key: str = None, limit: int = 100
    ) -> list[dict]:
        """List pages (type=page) in a Confluence space."""
        space_key = self.space_key if not space_key else space_key
        endpoint = f"{self.confluence_url}{self.search_api_path}"
        response = requests.get(
            url=endpoint,
            headers=self.headers,
            auth=self.auth,
            params={"spaceKey": space_key, "type": "page", "limit": limit},
            verify=True,
            timeout=60,
        )
        response.raise_for_status()
        return response.json().get("results", [])

    def create_page(self, title: str, body: str) -> str:
        """Create a page in this instance's configured space; returns its id."""
        return self.create_page_content(title, body)["id"]

    def create_page_content(self, title: str, body: str) -> dict:
        """Create a page in this instance's configured space; returns the created content."""
        endpoint = f"{self.confluence_url}{self.search_api_path}"
        payload = {
            "type": "page",
            "title": title,
            "space": {"key": self.space_key},
            "body": {"storage": {"value": body, "representation": "storage"}},
        }
        response = requests.post(
            url=endpoint,
            headers=self.headers,
            auth=self.auth,
            json=payload,
            verify=True,
            timeout=60,
        )
        response.raise_for_status()
        return response.json()

    def add_labels(self, page_id: str, labels: list[str]) -> None:
        """Add global labels to a page (``POST /rest/api/content/{id}/label``)."""
        response = requests.post(
            url=f"{self.confluence_url}{self.search_api_path}/{page_id}/label",
            headers=self.headers,
            auth=self.auth,
            json=[{"prefix": "global", "name": label} for label in labels],
            verify=True,
            timeout=60,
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
        the search must return them CQL_SEARCH_CONSECUTIVE times in a row. Transient errors
        (connection errors, timeouts, HTTP 429 and 5xx) are retried until the deadline.
        """
        endpoint = f"{self.confluence_url}{self.search_api_path}/search"
        params = {
            "cql": cql,
            "limit": max(len(labels_by_page_id), 25),
            "expand": "metadata.labels",
        }
        last = {"found": [], "error": None}
        streak = [0]

        def all_pages_found_now() -> bool:
            try:
                response = self._get(endpoint, params=params)
            except requests.exceptions.RequestException as error:
                if not _is_transient(error):
                    raise
                logger.warning(f"Transient error from Confluence CQL search: {error}")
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
            )

        def all_pages_found() -> bool:
            streak[0] = streak[0] + 1 if all_pages_found_now() else 0
            return streak[0] >= CQL_SEARCH_CONSECUTIVE

        if not _poll_until(all_pages_found, timeout_seconds, CQL_SEARCH_POLL_SECONDS):
            raise TimeoutError(
                f"CQL '{cql}' did not return pages {sorted(labels_by_page_id)} with "
                f"their labels after {timeout_seconds}s; returned {last['found']}, "
                f"last error: {last['error']}"
            )

    def _get(self, url: str, headers: Optional[dict] = None, **kwargs):
        """GET with this instance's auth; raises on an error status."""
        response = requests.get(
            url=url,
            headers=self.headers if headers is None else headers,
            auth=self.auth,
            verify=True,
            timeout=60,
            **kwargs,
        )
        response.raise_for_status()
        return response

    def get_page_storage_body(self, page_id: str) -> str:
        """Return the storage-format body of a page."""
        response = self._get(
            f"{self.confluence_url}{self.search_api_path}/{page_id}",
            params={"expand": "body.storage"},
        )
        return response.json()["body"]["storage"]["value"]

    def list_attachments(self, page_id: str) -> list[dict]:
        """Return the attachments of a page (each with ``title`` and ``_links.download``)."""
        response = self._get(
            f"{self.confluence_url}{self.search_api_path}/{page_id}/child/attachment",
            params={"limit": 100},
        )
        return response.json().get("results", [])

    def download_attachment(self, attachment: dict) -> bytes:
        """Return the bytes of an attachment returned by ``list_attachments``.

        Only the Server path is exercised by the tests. The Cloud branch is untested: Cloud
        serves downloads through a redirect to its media host, which may drop Basic auth.
        """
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
        return find_seed_page_id(self.search_pages_in_space())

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
            # Use the v1 content API for both Server and Cloud — it supports spaceKey filtering.
            # The Cloud v2 API (/wiki/api/v2/pages) does NOT support the spaceKey query parameter.
            search_endpoint = f"{self.confluence_url}{self.search_api_path}"
            params = {
                "spaceKey": space_key,
                "type": "page",
                "limit": 100,
            }

            filter_desc = title_prefix or title_contains or "(none)"
            logger.info(
                "Searching Confluence pages in space %s (filter: '%s', %s)",
                space_key,
                filter_desc,
                label,
            )
            response = requests.get(
                url=search_endpoint,
                headers=self.headers,
                auth=self.auth,
                params=params,
                verify=True,
            )

            if response.status_code != 200:
                # Suppress errors during cleanup — space may not exist or token may be expired
                logger.debug(
                    "Could not search Confluence pages (%s). Status: %d",
                    label,
                    response.status_code,
                )
                return 0

            all_pages = response.json().get("results", [])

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

        except requests.exceptions.RequestException as e:
            # Suppress errors during cleanup — credentials may be expired
            logger.debug("Confluence cleanup skipped (%s): %s", label, str(e))
            return 0
