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


import pytest

MASKED_VALUE = "**********"

WEBHOOK_SECRET_KEYS = ("github_webhook_secret", "gitlab_webhook_token")

# Provider -> the credential key its authenticated delivery is checked against.
WEBHOOK_SECRET_KEY_BY_PROVIDER = {
    "github": "github_webhook_secret",
    "gitlab": "gitlab_webhook_token",
}

# (is_platform_admin, is_project_admin): project member, project admin, platform admin.
SECRET_VISIBILITY_ROLES = [
    pytest.param(False, False, id="project_member"),
    pytest.param(False, True, id="project_admin"),
    pytest.param(True, False, id="platform_admin"),
]

SIGNED_CALL_PROVIDERS = [
    pytest.param("github", id="github"),
    pytest.param("gitlab", id="gitlab"),
]
