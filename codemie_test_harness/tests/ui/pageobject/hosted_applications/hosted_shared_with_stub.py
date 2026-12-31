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

"""Answers the shared-with route of hosted applications in the browser, instead of the platform."""

import json
import re

from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_page_base import (
    HostedPageBase,
)

SHARED_WITH_ROUTE = re.compile(r"/v1/hosted-applications/[^/]+/shared-with(\?.*)?$")


class HostedSharedWithStub(HostedPageBase):
    """For states the stand cannot give a test: dozens of people, or a list that fails to load.

    The request never reaches the backend.
    """

    def _answer(self, status: int, body: dict) -> None:
        self.page.route(
            SHARED_WITH_ROUTE,
            lambda route: route.fulfill(
                status=status, content_type="application/json", body=json.dumps(body)
            ),
        )

    @step
    def answer_with_downloaders(self, names: list[str]):
        """Every application is shared with these people, and each may download it."""
        self._answer(
            200,
            {
                "shared_with": [
                    {
                        "id": f"stub-person-{index}",
                        "username": f"stub-person-{index}",
                        "email": f"stub-person-{index}@example.com",
                        "name": name,
                        "picture": "",
                        "grant_source": None,
                        "can_download": True,
                    }
                    for index, name in enumerate(names)
                ]
            },
        )
        return self

    @step
    def answer_with_failure(self):
        """The list of people cannot be loaded."""
        self._answer(500, {"error": {"message": "stubbed", "details": {}}})
        return self
