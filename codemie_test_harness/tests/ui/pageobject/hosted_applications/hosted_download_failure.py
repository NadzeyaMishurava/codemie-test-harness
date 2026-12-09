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

"""Answers the hosted-application download routes with a failure, and reads what the page says."""

import json
import re

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_page_base import (
    HostedPageBase,
)

# The routes of the live original and of the original of one version, matched by their stable tail.
ORIGINAL_ROUTES = re.compile(
    r"/v1/hosted-applications/[^/]+/(versions/[^/]+/)?original(\?.*)?$"
)
FAILURE_MESSAGE_TIMEOUT_MS = 15_000


class HostedDownloadFailure(HostedPageBase):
    """Fault injection in the browser: the stand cannot fail a download on demand."""

    @step
    def answer_downloads_with(self, status: int, code: str | None = None):
        """Answer every original download of the page with this HTTP status and error code.

        The request never reaches the backend. The body is the platform's error shape; ``code``
        goes into ``error.details.code`` when given.
        """
        details = {"code": code} if code else {}
        body = json.dumps({"error": {"message": "stubbed", "details": details}})
        self.page.route(
            ORIGINAL_ROUTES,
            lambda route: route.fulfill(
                status=status, content_type="application/json", body=body
            ),
        )
        return self

    @step
    def should_show_message(self, message: str):
        """An alert on the page carries this message."""
        expect(
            self.page.get_by_role("alert").filter(has_text=message).first
        ).to_be_visible(timeout=FAILURE_MESSAGE_TIMEOUT_MS)
        return self
