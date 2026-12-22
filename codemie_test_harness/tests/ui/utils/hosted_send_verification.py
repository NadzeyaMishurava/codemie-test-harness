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

"""What a browser send left on the platform, read through the API after the test sent it."""

from hamcrest import assert_that, contains_inanyorder, equal_to, has_length

from codemie_test_harness.tests.utils.hosted_application_utils import (
    HostedApplicationUtils,
)
from codemie_test_harness.tests.utils.hosted_workspace_send_utils import zip_entries


def should_have_stored_zip_of_exactly(
    apps: HostedApplicationUtils, app_name: str, entries: list[str]
) -> None:
    """The one application of this name holds a newest version whose ZIP has exactly these entries."""
    found = apps.adopt(app_name)
    assert_that(found, has_length(1), f"one application is named '{app_name}'")
    versions = apps.service.list_versions(found[0].id).items
    original = apps.download_accepted_original(found[0].id, versions[0].id)
    assert_that(
        list(zip_entries(original.content)),
        contains_inanyorder(*entries),
        "the stored ZIP holds exactly the selected files, named relative to the folder",
    )


def should_have_added_a_version_and_kept_the_live_one(
    apps: HostedApplicationUtils,
    app_id: str,
    live_version_id: str,
    version_count: int,
) -> None:
    """The application lists this many versions and its live version is still the given one."""
    assert_that(
        apps.service.list_versions(app_id).items,
        has_length(version_count),
        "the send added one version",
    )
    assert_that(
        apps.get_app(app_id).active_version_id,
        equal_to(live_version_id),
        "the live version did not change",
    )
