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

"""Fixtures for the AWS vendor settings UI tests."""

import pytest
from codemie_sdk.models.integration import CredentialTypes
from codemie_sdk.models.vendor_assistant import VendorType

from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)


@pytest.fixture
def aws_knowledge_base_setting(integration, vendor_knowledge_base_utils):
    """AWS setting of a fresh AWS integration; uninstalls its knowledge bases in teardown.

    The integration fixture deletes the integration after this teardown has run.
    """
    created = integration(CredentialTypes.AWS, CredentialsManager.aws_credentials())
    setting = vendor_knowledge_base_utils.find_setting_for_integration(
        vendor=VendorType.AWS, integration_id=created.id
    )
    if setting is None:
        pytest.fail(f"No AWS knowledge base setting found for integration {created.id}")
    yield setting
    knowledge_bases = vendor_knowledge_base_utils.get_knowledgebases(
        vendor=VendorType.AWS, setting_id=setting.setting_id, per_page=50
    ).data
    for knowledge_base in knowledge_bases:
        if not knowledge_base.aiRunId:
            continue
        try:
            vendor_knowledge_base_utils.uninstall_knowledgebase(
                vendor=VendorType.AWS, codemie_id=knowledge_base.aiRunId
            )
        except Exception as error:
            logger.warning(
                f"Could not uninstall knowledge base {knowledge_base.id} "
                f"(codemie id {knowledge_base.aiRunId}) of setting {setting.setting_id}; "
                f"it may be left installed: {error}"
            )


@pytest.fixture
def prepared_aws_knowledge_base(
    aws_knowledge_base_setting, vendor_knowledge_base_utils
):
    """First PREPARED knowledge base of the AWS setting; fails setup when there is none."""
    knowledge_base = vendor_knowledge_base_utils.find_first_available_knowledge_base(
        vendor=VendorType.AWS, setting_id=aws_knowledge_base_setting.setting_id
    )
    if knowledge_base is None:
        pytest.fail(
            "No PREPARED knowledge base in AWS setting "
            f"{aws_knowledge_base_setting.setting_id}"
        )
    return knowledge_base
