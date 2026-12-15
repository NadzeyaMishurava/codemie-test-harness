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

"""Test data for the hosted application usage analytics tests.

Nothing here touches the network. The views, the roles and the raw responses a test walks
through are tables, so a test body stays linear.
"""

from dataclasses import dataclass
from typing import Optional

# A launch of an application with no live version is refused as a conflict.
NO_ACTIVE_VERSION_STATUS = 409
NO_ACTIVE_VERSION_CODE = "NO_ACTIVE_VERSION"

ANALYTICS_ROUTE = "/v1/analytics/hosted-applications"
APPLICATION_ROUTE = "/v1/hosted-applications"
LIST_PAGE_SIZE = 1000

# The two labels of the view switch on the Usage tab, in order.
VIEW_LABELS = ("Last 30 days, by day", "Last 6 months, by week")
BUCKET_CAPTION = "Unique users per bucket do not add up to the period's unique users."
TRACKING_NOTE = (
    "Preview launches and refused launches are excluded. "
    "Usage statistics are counted since tracking started."
)
PRIVATE_APPLICATION = "Private application"
NO_VALUE = "—"


@dataclass(frozen=True)
class UsageView:
    """A view of the one-app usage route and the shape of its answer.

    The daily window starts at midnight UTC 29 days ago, so it holds 30 buckets; the weekly one
    starts on the Monday 26 weeks before this week's Monday, so it holds 27.
    """

    id: str
    view: str
    interval: str
    buckets: int
    window: str


USAGE_VIEWS = [
    UsageView("daily", "daily_30d", "day", 30, "Last 30 days"),
    UsageView("weekly", "weekly_6m", "week", 27, "Last 6 months"),
]

# Roles of a SharingWorld that manage the application and read its usage.
USAGE_MANAGER_ROLES = ["creator", "project_admin", "platform_admin"]
# The same, plus the auditor, who reads usage without managing the application.
MANAGER_AND_AUDITOR_ROLES = USAGE_MANAGER_ROLES + ["auditor"]
# Roles that cannot manage it: the usage route answers them like an unknown application.
USAGE_REFUSED_ROLES = [
    "project_member",
    "named_grantee",
    "marketplace_viewer",
    "admin_of_other_project",
]


@dataclass(frozen=True)
class SortOrder:
    """The order of two applications under a sort key: one with 3 opens by one user, one with 2
    opens by two users."""

    id: str
    sort: str
    labels: tuple[str, str]


SORT_ORDERS = [
    SortOrder("opens", "opens", ("busy", "wide")),
    SortOrder("unique_users", "unique_users", ("wide", "busy")),
]


@dataclass(frozen=True)
class UsageViewer:
    """A person reading the Insights list after a project member and a named grantee opened a
    project-shared application, and what the list shows them.

    ``role`` is a ``SharingWorld`` role or ``auditor``.
    """

    id: str
    role: str
    opens: int
    unique_users: int
    manageable: bool


USAGE_VIEWERS = [
    UsageViewer("platform_admin", "platform_admin", 2, 2, True),
    UsageViewer("auditor", "auditor", 2, 2, False),
    UsageViewer("project_admin", "project_admin", 1, 1, True),
    UsageViewer("project_member", "project_member", 1, 1, False),
    UsageViewer("named_grantee", "named_grantee", 1, 1, False),
]


@dataclass(frozen=True)
class UsageSource:
    """A response that must name no opener, read by the person in ``role``.

    A string in ``params`` may hold ``{opener_email}``; the list is narrowed to the opener's opens
    so the test application is on the page whatever else the stand holds. That filter is echoed
    back in ``metadata.filters_applied``, so such a response is checked under its ``scope`` key only.
    """

    id: str
    role: str
    endpoint: str
    params: dict
    scope: Optional[str] = None

    def params_for(self, opener_email: str) -> dict:
        """The query parameters with the opener's e-mail filled in."""
        return {
            key: value.format(opener_email=opener_email)
            if isinstance(value, str)
            else value
            for key, value in self.params.items()
        }


USAGE_SOURCES = [
    UsageSource("one_app_usage", "creator", ANALYTICS_ROUTE + "/{app_id}/usage", {}),
    UsageSource(
        "insights_list",
        "platform_admin",
        ANALYTICS_ROUTE + "/usage",
        {"per_page": LIST_PAGE_SIZE, "users": "{opener_email}"},
        scope="data",
    ),
    UsageSource(
        "app_projection", "marketplace_viewer", APPLICATION_ROUTE + "/{app_id}", {}
    ),
]
