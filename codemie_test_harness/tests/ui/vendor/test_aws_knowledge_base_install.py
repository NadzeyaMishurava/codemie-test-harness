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

"""UI tests for installing an AWS Bedrock knowledge base from Settings > AWS > Knowledge Bases."""

import pytest

from codemie_test_harness.tests.ui.pageobject.vendor.aws_knowledge_bases_page import (
    AwsKnowledgeBasesPage,
)
from codemie_test_harness.tests.ui.test_data.vendor_knowledge_base_ui_test_data import (
    KNOWLEDGE_BASE_INSTALLED_MESSAGE,
)


@pytest.mark.requires_capability("vendorIntegrationAWS")
@pytest.mark.vendor
@pytest.mark.aws
@pytest.mark.bedrock
@pytest.mark.ui
@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="known bug: kb-install-redirects-to-404"
)
def test_install_aws_knowledge_base_lands_on_valid_page(
    page, aws_knowledge_base_setting, prepared_aws_knowledge_base
):
    """Install on a prepared knowledge base lands on a valid page, not a 404 page."""
    setting_id = aws_knowledge_base_setting.setting_id
    kb_id = prepared_aws_knowledge_base.id
    kb_page = AwsKnowledgeBasesPage(page).navigate_to(setting_id)
    kb_page.require_install_offered(kb_id)  # repro:precondition

    kb_page.install(kb_id)
    kb_page.require_toast(KNOWLEDGE_BASE_INSTALLED_MESSAGE)

    kb_page.should_land_on_valid_page_after_install(setting_id, kb_id)  # repro:symptom
