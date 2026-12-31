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

"""Test data for the retention of activity events."""

from datetime import datetime, timedelta, timezone

# Groups the backend keeps for 2555 days by default.
LONG_RETENTION_DOMAINS = [
    "budget_management",
    "user_management",
    "project_management",
]

# Groups without a period of their own: the default of 90 days applies.
DEFAULT_RETENTION_DOMAINS = [
    "customer_config",
    "marketplace",
    "assistant",
    "hosted_application",
    "internal_integrations",
]

DEFAULT_RETENTION_DAYS = 90
# The default period, plus one daily purge run and one day of slack.
EXPIRED_AFTER_DAYS = DEFAULT_RETENTION_DAYS + 2
# Records from this age up to the default period are the next ones the purge deletes.
NEAR_LIMIT_FROM_DAYS = 80


def days_ago(days: int) -> str:
    """The UTC time `days` days before now, in the format of the from/to filters."""
    moment = datetime.now(timezone.utc) - timedelta(days=days)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
