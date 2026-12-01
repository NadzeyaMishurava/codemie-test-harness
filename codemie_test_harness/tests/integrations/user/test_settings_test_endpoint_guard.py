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

"""API tests for the endpoint guard of POST /v1/settings/test/.

Testing a stored setting by ``setting_id`` merges the stored secret into the request. Before
the guard, a caller could supply a different endpoint (or none) together with the masked
secret and make the platform send the stored secret to that endpoint. The guard refuses such
a request with 422 and tests a request that keeps the stored endpoint as before.

The refusal happens before any connection, so a refused case needs no reachable endpoint; only
the stored values must be real enough for the backend to treat the secret as stored.

Covers TC_001, TC_004, TC_005 and TC_008.
"""

import json

import pytest
from hamcrest import assert_that, equal_to, is_not, contains_string
from requests import HTTPError

from codemie_sdk.models.integration import (
    CredentialTypes,
    CredentialValues,
    IntegrationTestRequest,
    IntegrationTestResponse,
    IntegrationType,
)
from codemie_test_harness.tests.test_data.settings_test_endpoint_guard_test_data import (
    CHANGED_HOST,
    ENDPOINT_CHANGED_DETAILS,
    ENDPOINT_CHANGED_HELP,
    ENDPOINT_CHANGED_MESSAGE,
    MASKED_SECRET,
    jira_stored_values,
    jira_changed_endpoint_test_data,
    jira_unchanged_endpoint_test_data,
    ms_exchange_changed_endpoint,
    other_types_changed_endpoint_test_data,
    RefusedEndpointChange,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name


def _stored_values(integration_utils, setting_id: str) -> list[CredentialValues]:
    """The credential values of the saved USER integration, read back by id."""
    stored = integration_utils.get_integration_by_id(setting_id, IntegrationType.USER)
    assert_that(stored is not None, equal_to(True), "Saved integration is not listed.")
    return stored.credential_values


def _assert_refused_and_unchanged(
    integration_utils, general_integration, case: RefusedEndpointChange
):
    """Create the integration, test it by id with the supplied values, expect the refusal.

    The refusal is the 422 with the fixed text, the supplied host is not echoed back, and the
    saved integration is the same afterwards.
    """
    saved = general_integration(
        integration_type=IntegrationType.USER,
        credential_type=case.credential_type,
        credential_values=case.stored_values(),
        integration_alias=get_random_name(),
    )
    values_before = _stored_values(integration_utils, saved.id)

    with pytest.raises(HTTPError) as exc_info:
        integration_utils.test_integration(
            IntegrationTestRequest(
                credential_type=saved.credential_type,
                setting_id=saved.id,
                credential_values=case.supplied,
            ),
            IntegrationTestResponse,
        )

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(422), "Status code is not expected.")
    error = json.loads(response.content).get("error", {})
    assert_that(
        error.get("message"),
        equal_to(ENDPOINT_CHANGED_MESSAGE),
        "Refusal message is not expected.",
    )
    assert_that(
        error.get("details"),
        equal_to(ENDPOINT_CHANGED_DETAILS),
        "Refusal details are not expected.",
    )
    assert_that(
        error.get("help"),
        equal_to(ENDPOINT_CHANGED_HELP),
        "Refusal help is not expected.",
    )
    assert_that(
        response.text,
        is_not(contains_string(CHANGED_HOST)),
        "The supplied host is echoed in the refusal response.",
    )

    assert_that(
        _stored_values(integration_utils, saved.id),
        equal_to(values_before),
        "The saved integration changed after the refused test.",
    )


# @case settings-test-endpoint-guard_TC_001
@pytest.mark.integration
@pytest.mark.user_integration
@pytest.mark.jira
@pytest.mark.project_management
@pytest.mark.parametrize("case", jira_changed_endpoint_test_data)
@pytest.mark.oss_standalone
@pytest.mark.api
def test_by_id_test_with_changed_jira_endpoint_and_no_fresh_secret_is_refused(
    case, general_integration, integration_utils
):
    _assert_refused_and_unchanged(integration_utils, general_integration, case)


# @case settings-test-endpoint-guard_TC_004
@pytest.mark.integration
@pytest.mark.user_integration
@pytest.mark.jira
@pytest.mark.project_management
@pytest.mark.parametrize("spell", jira_unchanged_endpoint_test_data)
@pytest.mark.oss_standalone
@pytest.mark.api
def test_by_id_test_with_unchanged_jira_endpoint_and_masked_secret_succeeds(
    spell, general_integration, integration_utils
):
    stored_values = jira_stored_values()
    stored_url = next(value.value for value in stored_values if value.key == "url")
    saved = general_integration(
        integration_type=IntegrationType.USER,
        credential_type=CredentialTypes.JIRA,
        credential_values=stored_values,
        integration_alias=get_random_name(),
    )

    test_response = integration_utils.test_integration(
        IntegrationTestRequest(
            credential_type=saved.credential_type,
            setting_id=saved.id,
            credential_values=[
                CredentialValues(key="url", value=spell(stored_url)),
                CredentialValues(key="token", value=MASKED_SECRET),
            ],
        ),
        IntegrationTestResponse,
    )

    assert_that(
        test_response.success,
        equal_to(True),
        "Test with the stored endpoint and a masked secret did not succeed.",
    )


# @case settings-test-endpoint-guard_TC_005
@pytest.mark.integration
@pytest.mark.user_integration
@pytest.mark.oss_standalone
@pytest.mark.api
def test_by_id_test_with_changed_ms_exchange_ews_url_and_masked_password_is_refused(
    general_integration, integration_utils
):
    _assert_refused_and_unchanged(
        integration_utils, general_integration, ms_exchange_changed_endpoint
    )


# @case settings-test-endpoint-guard_TC_008
@pytest.mark.integration
@pytest.mark.user_integration
@pytest.mark.parametrize("case", other_types_changed_endpoint_test_data)
@pytest.mark.oss_standalone
@pytest.mark.api
def test_by_id_test_with_changed_endpoint_of_other_credential_type_is_refused(
    case, general_integration, integration_utils
):
    _assert_refused_and_unchanged(integration_utils, general_integration, case)
