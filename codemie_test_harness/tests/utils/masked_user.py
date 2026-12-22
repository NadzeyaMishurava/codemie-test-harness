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

"""A signed-in test user whose representation hides the credentials.

pytest prints the arguments of a failing test in its report and JUnit file; a plain
`LoggedInUser` there carries the e-mail and the password.
"""

from codemie_test_harness.tests.utils.user_lifecycle_utils import LoggedInUser


class MaskedUser:
    """Same fields as `LoggedInUser`; `repr` and `str` show none of them."""

    def __init__(self, user: LoggedInUser):
        self._user = user

    @property
    def email(self) -> str:
        return self._user.email

    @property
    def password(self) -> str:
        return self._user.password

    @property
    def user_id(self) -> str:
        return self._user.user_id

    @property
    def client(self):
        return self._user.client

    def __repr__(self) -> str:
        return "<plain user, credentials redacted>"

    __str__ = __repr__
