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

"""
Component that watches, and optionally blocks, the browser's requests to one external host.

It approximates a client network that cannot reach a public site: blocked requests are
aborted in the browser context, the same way a firewall would drop them.
"""

import re
from typing import Iterable
from urllib.parse import urlparse

from hamcrest import assert_that, empty
from reportportal_client import step

GITHUB_PAGES_URL = re.compile(r"^https://[^/]+\.github\.io/")


class ExternalHostTraffic:
    """Records requests to a host and can abort them."""

    def __init__(self, page, host_url: re.Pattern = GITHUB_PAGES_URL):
        self.page = page
        self.host_url = host_url
        self._requested_urls: list[str] = []

    def _remember_request(self, request):
        if self.host_url.search(request.url):
            self._requested_urls.append(request.url)

    @step
    def start_watching(self, block: bool):
        """Record the requests to the host from now on; abort them when ``block`` is set.

        The route lives on the browser context, so it also covers pages opened later."""
        self.page.on("request", self._remember_request)
        if block:
            self.page.context.route(self.host_url, lambda route: route.abort())
        return self

    @step
    def should_not_have_requested_files(self, file_names: Iterable[str]):
        """Verify that none of the files was requested from the host."""
        names = set(file_names)
        requested = [
            url
            for url in self._requested_urls
            if urlparse(url).path.rsplit("/", 1)[-1] in names
        ]
        assert_that(
            requested,
            empty(),
            "The bundled icons must be served by the app itself, "
            "without a request to the external host.",
        )
        return self
