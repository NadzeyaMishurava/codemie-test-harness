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

"""Test data for listing users as a project admin or a plain project member.

A scope names the projects to list by label, because the projects are created per run:
"own" is the project the caller belongs to, "foreign" one the caller does not belong to.
"""

import json
from dataclasses import dataclass
from typing import Optional

SERVICE_ACCOUNT_USER_TYPE = "service_account"

DENIED_FOREIGN_PROJECT = "Access denied: you can only list members of your projects"
DENIED_SERVICE_ACCOUNTS = "Access denied: service accounts can only be listed by project admins of that project"


@dataclass(frozen=True)
class UserListScope:
    projects: tuple = ()  # labels: "own" or "foreign"
    user_type: Optional[str] = None  # None leaves the filter out
    denial: str = (
        ""  # message part of the 403 the scope must get; empty when it is allowed
    )

    def filters(self, own: str, foreign: str) -> Optional[str]:
        """The `filters` query value of GET /v1/admin/users for this scope.

        None for an empty scope, so the request leaves the parameter out.
        """
        names = {"own": own, "foreign": foreign}
        filters = {}
        if self.projects:
            filters["projects"] = [names[label] for label in self.projects]
        if self.user_type is not None:
            filters["user_type"] = self.user_type
        return json.dumps(filters) if filters else None


# A project admin of "own" listing members of a project they do not administer.
PROJECT_ADMIN_DENIED_SCOPES = [
    UserListScope(("foreign",), denial=DENIED_FOREIGN_PROJECT),
    UserListScope(
        ("foreign",), SERVICE_ACCOUNT_USER_TYPE, denial=DENIED_SERVICE_ACCOUNTS
    ),
    UserListScope(("own", "foreign"), denial=DENIED_FOREIGN_PROJECT),
]
PROJECT_ADMIN_DENIED_SCOPE_IDS = [
    "foreign-project",
    "foreign-project-service-accounts",
    "own-and-foreign-projects",
]

# A plain member of "own" asking for service accounts.
PLAIN_MEMBER_DENIED_SCOPES = [
    UserListScope(("own",), SERVICE_ACCOUNT_USER_TYPE, denial=DENIED_SERVICE_ACCOUNTS),
    UserListScope((), SERVICE_ACCOUNT_USER_TYPE, denial=DENIED_SERVICE_ACCOUNTS),
]
PLAIN_MEMBER_DENIED_SCOPE_IDS = [
    "own-project-service-accounts",
    "service-accounts-without-project",
]

# A plain member of "own" listing users without asking for service accounts.
PLAIN_MEMBER_ALLOWED_SCOPES = [
    UserListScope(("own",)),
    UserListScope(),
    UserListScope(("own",), ""),
]
PLAIN_MEMBER_ALLOWED_SCOPE_IDS = [
    "own-project",
    "no-filters",
    "own-project-empty-user-type",
]
