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

"""Test data for testing a stored integration by id with a changed endpoint.

``POST /v1/settings/test/`` with a ``setting_id`` must not run the stored secret against an
endpoint the caller supplied. The service refuses the request when the supplied endpoint
differs from the stored one and the stored secret is not supplied again (a client sends the
masked value back for a secret it did not re-enter).
"""

from dataclasses import dataclass
from functools import partial
from typing import Callable

import pytest

from codemie_sdk.models.integration import CredentialTypes, CredentialValues
from codemie_test_harness.tests.enums.integrations import DataBaseDialect
from codemie_test_harness.tests.utils.credentials_manager import (
    CredentialsManager,
    MissingRequiredSettingError,
)
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver

# What a client sends back for a stored secret it did not re-enter.
MASKED_SECRET = "*" * 10

# Host the caller supplies in place of the stored one. The refusal must never echo it.
CHANGED_HOST = "changed-endpoint.example.test"

# Fixed refusal text of the endpoint guard (HTTP 422).
ENDPOINT_CHANGED_MESSAGE = "Cannot test specified setting"
ENDPOINT_CHANGED_DETAILS = (
    "The endpoint was changed. Re-enter the credentials to test the new endpoint."
)
ENDPOINT_CHANGED_HELP = (
    "Enter the credentials again for the new endpoint, "
    "or test the setting without changing its endpoint."
)


def _require_settings(
    credential_type: CredentialTypes,
    values: list[CredentialValues],
    required: tuple[tuple[str, str], ...],
) -> list[CredentialValues]:
    """Return the values, or raise when a required one is blank (setting not configured)."""
    stored = {value.key: value.value for value in values}
    for key, setting in required:
        if not stored.get(key):
            raise MissingRequiredSettingError(
                f"Setting '{setting}' is not configured, so the {credential_type} "
                f"integration for this case cannot be created."
            )
    return values


@dataclass(frozen=True)
class RefusedEndpointChange:
    """A stored integration and the by-id test request that must be refused.

    ``required`` lists ``(stored key, setting name)`` pairs the stand must provide: a blank
    stored value means the setting is not configured and the case cannot run there.
    ``skip_on_azure`` is the reason to skip the case on an Azure stand, decided at run time.
    """

    credential_type: CredentialTypes
    build_stored: Callable[[], list[CredentialValues]]
    supplied: list[CredentialValues]
    required: tuple[tuple[str, str], ...] = ()
    skip_on_azure: str = ""

    def stored_values(self) -> list[CredentialValues]:
        """The credential values to store; the case is blocked when a required one is blank."""
        if self.skip_on_azure and EnvironmentResolver.is_azure():
            pytest.skip(self.skip_on_azure)
        return _require_settings(
            self.credential_type, self.build_stored(), self.required
        )


def _jira_without_url() -> list[CredentialValues]:
    return [
        value for value in CredentialsManager.jira_credentials() if value.key != "url"
    ]


_JIRA_URL_AND_TOKEN = (("url", "JIRA_URL"), ("token", "JIRA_TOKEN"))


def jira_stored_values() -> list[CredentialValues]:
    """The Jira values to store; the case is blocked when the url or token is blank."""
    return _require_settings(
        CredentialTypes.JIRA, CredentialsManager.jira_credentials(), _JIRA_URL_AND_TOKEN
    )


jira_changed_endpoint_test_data = [
    pytest.param(
        RefusedEndpointChange(
            credential_type=CredentialTypes.JIRA,
            build_stored=CredentialsManager.jira_credentials,
            supplied=[
                CredentialValues(key="url", value=f"https://{CHANGED_HOST}"),
                CredentialValues(key="token", value=MASKED_SECRET),
            ],
            required=_JIRA_URL_AND_TOKEN,
        ),
        id="changed_url",
    ),
    pytest.param(
        RefusedEndpointChange(
            credential_type=CredentialTypes.JIRA,
            build_stored=CredentialsManager.jira_credentials,
            supplied=[
                CredentialValues(key="url", value=""),
                CredentialValues(key="token", value=MASKED_SECRET),
            ],
            required=_JIRA_URL_AND_TOKEN,
        ),
        id="blank_url",
    ),
    pytest.param(
        RefusedEndpointChange(
            credential_type=CredentialTypes.JIRA,
            build_stored=_jira_without_url,
            supplied=[
                CredentialValues(key="url", value=f"https://{CHANGED_HOST}"),
                CredentialValues(key="token", value=MASKED_SECRET),
            ],
            required=(("token", "JIRA_TOKEN"),),
        ),
        id="url_absent_from_stored_row",
    ),
    pytest.param(
        RefusedEndpointChange(
            credential_type=CredentialTypes.JIRA,
            build_stored=CredentialsManager.jira_credentials,
            supplied=[CredentialValues(key="url", value=f"https://{CHANGED_HOST}")],
            required=_JIRA_URL_AND_TOKEN,
        ),
        id="secret_omitted",
    ),
]

# The same stored endpoint, spelled the way a client may send it back.
jira_unchanged_endpoint_test_data = [
    pytest.param(lambda url: url, id="identical_url"),
    pytest.param(lambda url: url.rstrip("/") + "/", id="url_with_trailing_slash"),
]

# Integration creation does not validate MS Exchange credentials live, and the refusal happens
# before any connection, so the builder's dummy NTLM values are enough.
ms_exchange_changed_endpoint = RefusedEndpointChange(
    credential_type=CredentialTypes.MS_EXCHANGE,
    build_stored=CredentialsManager.ms_exchange_credentials,
    supplied=[
        CredentialValues(
            key="ews_url", value=f"https://{CHANGED_HOST}/EWS/Exchange.asmx"
        ),
        CredentialValues(key="service_account_password", value=MASKED_SECRET),
    ],
)

# One row per credential type whose endpoint key is not the plain ``url`` of the Jira rows.
other_types_changed_endpoint_test_data = [
    pytest.param(
        RefusedEndpointChange(
            credential_type=CredentialTypes.KUBERNETES,
            build_stored=CredentialsManager.kubernetes_credentials,
            supplied=[
                CredentialValues(key="kubernetes_url", value=f"https://{CHANGED_HOST}"),
                CredentialValues(key="kubernetes_token", value=MASKED_SECRET),
            ],
            required=(
                ("kubernetes_url", "KUBERNETES_URL"),
                ("kubernetes_token", "KUBERNETES_TOKEN"),
            ),
            skip_on_azure="Still have an issue with encoding long strings",
        ),
        marks=[pytest.mark.kubernetes, pytest.mark.cloud],
        id="kubernetes_url",
    ),
    pytest.param(
        RefusedEndpointChange(
            credential_type=CredentialTypes.EMAIL,
            build_stored=CredentialsManager.azure_email_credentials,
            supplied=[
                CredentialValues(
                    key="oauth_authority", value=f"https://{CHANGED_HOST}"
                ),
                CredentialValues(key="oauth_client_secret", value=MASKED_SECRET),
            ],
            required=(("oauth_client_secret", "AZURE_EMAIL_CLIENT_SECRET"),),
        ),
        marks=[pytest.mark.email, pytest.mark.notification],
        id="email_oauth_authority",
    ),
    pytest.param(
        RefusedEndpointChange(
            credential_type=CredentialTypes.SQL,
            build_stored=partial(
                CredentialsManager.sql_credentials, DataBaseDialect.POSTGRES
            ),
            supplied=[
                CredentialValues(key="url", value=CHANGED_HOST),
                CredentialValues(key="password", value=MASKED_SECRET),
            ],
            required=(("url", "POSTGRES_URL"), ("password", "POSTGRES_PASSWORD")),
        ),
        marks=pytest.mark.sql,
        id="sql_host",
    ),
]
