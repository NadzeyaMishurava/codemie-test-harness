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

"""Open hosted applications as a user and read the usage figures the platform keeps.

An open is a successful ``published_view`` launch; the launch ticket does not have to be
redeemed. All-time figures and the application projection come from the database and are current
at once. The period figures and the Insights list come from the metrics store, which indexes an
open a little later, so the readers here poll until the expected figures arrive.
"""

from datetime import datetime
from typing import Any, Optional

from codemie_sdk.models.analytics import HostedUsageQueryParams
from hamcrest import assert_that, equal_to

from codemie_test_harness.tests import API_DOMAIN, VERIFY_SSL
from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    html_artifact,
)
from codemie_test_harness.tests.test_data.hosted_usage_test_data import (
    LIST_PAGE_SIZE,
)
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.utils.http_utils import RequestHandler

# How long the metrics store may take to show an open, and how often to look.
USAGE_WAIT_SECONDS = 90
USAGE_POLL_SECONDS = 3.0
DEFAULT_VIEW = "daily_30d"


def open_app(user, app_id: str, times: int = 1) -> None:
    """The user opens the published application ``times`` times: each launch counts as one open."""
    for _ in range(times):
        user.service.launch(app_id)


def preview_app(user, app_id: str) -> None:
    """The user previews the application as its manager; a preview is never counted."""
    user.service.launch(app_id, "owner_preview")


def live_published_app(owner, project: str):
    """A live application of ``owner`` in ``project``, published to the marketplace."""
    app = owner.apps.create_app(project)
    owner.apps.go_live(app.id, html_artifact())
    owner.apps.publish(app.id)
    return app


def usage_of(client, app_id: str, view: str = DEFAULT_VIEW):
    """The one-application usage answer for ``view``, read as the user behind ``client``."""
    return client.analytics.get_hosted_application_usage(app_id, view)


def wait_for_opens(client, app_id: str, opens: int, view: str = DEFAULT_VIEW):
    """Poll the usage of an application until its period figure is ``opens``; return the last answer."""
    return poll_until(
        lambda: usage_of(client, app_id, view),
        lambda usage: usage.opens == opens,
        timeout=USAGE_WAIT_SECONDS,
        interval=USAGE_POLL_SECONDS,
    )


def opened_at(usage) -> datetime:
    """The all-time ``last_opened_at`` of a usage answer."""
    return datetime.fromisoformat(usage.last_opened_at)


def usage_rows(
    client, sort: Optional[str] = None, users: Optional[list[str]] = None
) -> list[dict[str, Any]]:
    """Every row of the Insights list the user behind ``client`` may see, as raw dicts.

    ``users`` (e-mails) narrows the list to the opens of those people, so a test finds its own
    applications on a stand that has many.
    """
    params = HostedUsageQueryParams(
        sort=sort, per_page=LIST_PAGE_SIZE, users=",".join(users) if users else None
    )
    return client.analytics.get_hosted_applications_usage(params).data.rows


def row_of(rows: list[dict[str, Any]], app_id: str) -> Optional[dict[str, Any]]:
    """The row of the application, or None when the list has none."""
    return next((row for row in rows if row["app_id"] == app_id), None)


def wait_for_rows(
    client,
    expected: dict[str, int],
    sort: Optional[str] = None,
    users: Optional[list[str]] = None,
) -> list[dict[str, Any]]:
    """Poll the Insights list until each application in ``expected`` has its number of opens.

    Returns the last reading, whether or not it matched; the caller asserts on it.
    """

    def reached(rows: list[dict[str, Any]]) -> bool:
        return all(
            (row := row_of(rows, app_id)) is not None and row["opens"] == opens
            for app_id, opens in expected.items()
        )

    return poll_until(
        lambda: usage_rows(client, sort, users),
        reached,
        timeout=USAGE_WAIT_SECONDS,
        interval=USAGE_POLL_SECONDS,
    )


def wait_for_hidden_name(
    client, app_id: str, users: Optional[list[str]] = None, timeout: int = 30
) -> list[dict[str, Any]]:
    """Poll the Insights list until the row of ``app_id`` exists and its name is hidden.

    Access is cached per pod, so a viewer who just lost access may still read the real name for a
    while. Returns the last reading, whether or not it matched; the caller asserts on it.
    """

    def hidden(rows: list[dict[str, Any]]) -> bool:
        row = row_of(rows, app_id)
        return row is not None and row["name"] is None

    return poll_until(
        lambda: usage_rows(client, users=users),
        hidden,
        timeout=timeout,
        interval=2.0,
    )


def open_as_new_users(hosted_people, app_id: str, count: int) -> None:
    """``count`` new users each open the application once."""
    for _ in range(count):
        open_app(hosted_people.user(), app_id)


def raw_body(client, endpoint: str, params: Optional[dict] = None) -> str:
    """The text of an answer as the platform sent it.

    The SDK models drop keys they do not know, so a check that a response names nobody reads the
    body itself, through the repository's request helper.
    """
    response = RequestHandler(API_DOMAIN, client.token, VERIFY_SSL).get(
        endpoint, params=params
    )
    assert_that(response.status_code, equal_to(200), f"{endpoint} answers")
    return response.text


def person_client(world, role: str, request):
    """The client of the person in ``role`` of a SharingWorld.

    ``auditor`` is not a SharingWorld role: it is the verified auditor of the module, taken from
    the fixtures of the test ``request`` only when asked for.
    """
    if role == "auditor":
        return request.getfixturevalue("verified_auditor_client")
    return world.person(role).client
