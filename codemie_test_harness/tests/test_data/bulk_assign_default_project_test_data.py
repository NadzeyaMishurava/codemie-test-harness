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

"""Test data for bulk adding users to a project with 'Set as default'.

Messages and statuses come from the backend: project_assignment_service.py
(personal-project, duplicate, missing and deactivated checks, all before any write) and
authentication.py (require_admin_or_maintainer, 'Access denied').
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class InvalidBulkBatch:
    """A bulk request the backend rejects before writing, and the error it answers with.

    `kind` selects how the user/conftest.py fixture `invalid_bulk_batch` builds the request.
    """

    kind: str
    expected_status: int
    message: str


UNKNOWN_USER = InvalidBulkBatch("unknown-user", 404, "One or more users not found")
DUPLICATE_USER = InvalidBulkBatch(
    "duplicate-user", 400, "Duplicate user IDs in request"
)
DEACTIVATED_USER = InvalidBulkBatch("deactivated-user", 409, "Users are deactivated")
# The harness account is a platform admin, so the personal project is answered with 403
# (a caller who could not see the project would get 404).
PERSONAL_PROJECT = InvalidBulkBatch(
    "personal-project", 403, "Cannot modify membership of a personal project"
)

INVALID_BULK_BATCHES = [
    UNKNOWN_USER,
    DUPLICATE_USER,
    DEACTIVATED_USER,
    PERSONAL_PROJECT,
]

ACCESS_DENIED_MESSAGE = "Access denied"
