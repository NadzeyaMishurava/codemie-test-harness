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

"""API tests for the project filter of the assistant list (GET /v1/assistants)."""

from typing import NamedTuple

import pytest
from hamcrest import assert_that, equal_to, has_item, has_items, not_

from codemie_test_harness.tests.test_data.assistant_project_filter_test_data import (
    MARKETPLACE_SCOPE,
)
from codemie_test_harness.tests.utils.assistant_utils import AssistantUtils
from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)


class MemberAssistants(NamedTuple):
    """The ids of a plain member's own assistants, one in each of three projects."""

    in_project_a: str
    in_project_b: str
    in_personal_project: str


@pytest.fixture
def member_assistants(default_project_member, default_llm):
    """One non-global assistant of default_project_member in each project it belongs to.

    The member's token is refreshed first: it logged in before it joined project_a and
    project_b, and a backend pod may have cached its profile by the old token. The
    assistants are deleted after the test, also when creating one of them fails.
    """
    default_project_member.client.refresh_token()
    assistant_utils = AssistantUtils(default_project_member.client)
    created = []
    try:
        for project_name in (
            default_project_member.project_a,
            default_project_member.project_b,
            default_project_member.personal_project,
        ):
            created.append(
                assistant_utils.create_assistant(
                    llm_model_type=default_llm.base_name, project_name=project_name
                )
            )
        yield MemberAssistants(*(assistant.id for assistant in created))
    finally:
        for assistant in created:
            try:
                assistant_utils.delete_assistant(assistant)
            except Exception as e:
                logger.warning(f"Failed to delete assistant {assistant.id}: {e}")


@pytest.mark.assistant
@pytest.mark.api
def test_marketplace_list_filtered_by_several_projects_returns_each_projects_assistants(
    default_project_member, member_assistants
):
    # @case personal-project-filter-email-casing_TC_006
    # Listed by a plain member: an admin's list is not limited to the assistants the caller
    # may access, so it does not show whether that rule handles several projects.
    list_client = default_project_member.client

    unfiltered = list_client.assistants.list(
        minimal_response=False, scope=MARKETPLACE_SCOPE, per_page=200
    )
    assert_that(
        [a.id for a in unfiltered],
        has_items(*member_assistants),
        "without a project filter the list should hold the assistant of the third project too",
    )

    listed = list_client.assistants.list(
        minimal_response=False,
        scope=MARKETPLACE_SCOPE,
        filters={
            "project": [
                default_project_member.project_a,
                default_project_member.project_b,
            ]
        },
        per_page=200,
    )

    by_id = {a.id: (a.project, a.is_global) for a in listed}
    assert_that(
        {
            assistant_id: by_id.get(assistant_id)
            for assistant_id in (
                member_assistants.in_project_a,
                member_assistants.in_project_b,
            )
        },
        equal_to(
            {
                member_assistants.in_project_a: (
                    default_project_member.project_a,
                    False,
                ),
                member_assistants.in_project_b: (
                    default_project_member.project_b,
                    False,
                ),
            }
        ),
        "the list filtered by two projects should hold the non-global assistant of each",
    )
    assert_that(
        list(by_id),
        not_(has_item(member_assistants.in_personal_project)),
        "the list filtered by two projects should not hold the assistant of a third project",
    )
