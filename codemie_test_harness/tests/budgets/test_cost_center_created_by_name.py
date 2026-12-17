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

"""API tests for the creator fields of the admin cost center endpoints.

The list, the detail and the linked projects of the detail carry `created_by_name` (the
creator's name, else the username) next to `created_by`, which stays the creator's user id.
Editing the cost center as another admin changes neither.
"""

import pytest
from hamcrest import assert_that, equal_to, has_length, is_not, none

from codemie_test_harness.tests.test_data.cost_center_creator_name_test_data import (
    CREATE_DESCRIPTION,
    EDIT_DESCRIPTION,
)
from codemie_test_harness.tests.utils.cost_center_utils import (
    CostCenterUtils,
    creator_display_name,
    get_random_cost_center_name,
)


@pytest.fixture
def created_cost_center(cost_center_utils):
    """A cost center created through the API by the harness account, deleted after the test.

    Yields the create response. Request it before `project`, so the project is deleted first.
    """
    created = cost_center_utils.create_cost_center(
        name=get_random_cost_center_name(), description=CREATE_DESCRIPTION
    )
    yield created
    try:
        cost_center_utils.delete_cost_center(created.id)
    except Exception:
        pass


@pytest.mark.project
@pytest.mark.api
def test_cost_center_creator_id_is_unchanged_beside_name_after_create_and_edit(
    cost_center_utils, created_cost_center, project, admin_client, cost_center_creator
):
    # @case cost-center-creator-name_TC_005
    creator_id = cost_center_creator.user_id
    creator_name = creator_display_name(cost_center_creator)
    editor = admin_client.users.about_me()
    assert_that(
        editor.user_id,
        is_not(equal_to(creator_id)),
        "the editing admin should be a different user than the creator",
    )
    assert_that(
        creator_display_name(editor),
        is_not(equal_to(creator_name)),
        "the editing admin should have a different display name than the creator",
    )
    linked_project = project(cost_center_id=created_cost_center.id)

    assert_that(
        created_cost_center.created_by,
        equal_to(creator_id),
        "POST /v1/admin/cost-centers: created_by should be the creator's user id",
    )

    listed = cost_center_utils.find_cost_center_in_list(created_cost_center.id)
    assert_that(
        listed,
        is_not(none()),
        "the cost center should be present in GET /v1/admin/cost-centers",
    )
    assert_that(
        listed.created_by,
        equal_to(creator_id),
        "GET /v1/admin/cost-centers: created_by should stay the creator's user id",
    )
    assert_that(
        listed.created_by_name,
        equal_to(creator_name),
        "GET /v1/admin/cost-centers: created_by_name should be the creator's name",
    )

    detail = cost_center_utils.get_cost_center(created_cost_center.id)
    assert_that(
        detail.created_by,
        equal_to(creator_id),
        "GET /v1/admin/cost-centers/{id}: created_by should be the creator's user id",
    )
    assert_that(
        detail.created_by_name,
        equal_to(creator_name),
        "GET /v1/admin/cost-centers/{id}: created_by_name should be the creator's name",
    )
    assert_that(
        detail.projects,
        has_length(1),
        "GET /v1/admin/cost-centers/{id}: the linked project should be listed",
    )
    assert_that(detail.projects[0].name, equal_to(linked_project.name))
    assert_that(
        detail.projects[0].created_by,
        equal_to(creator_id),
        "GET /v1/admin/cost-centers/{id}: the project's created_by should be the creator's user id",
    )
    assert_that(
        detail.projects[0].created_by_name,
        equal_to(creator_name),
        "GET /v1/admin/cost-centers/{id}: the project's created_by_name should be the creator's name",
    )

    updated = CostCenterUtils(admin_client).update_cost_center(
        created_cost_center.id, description=EDIT_DESCRIPTION
    )
    assert_that(
        updated.description,
        equal_to(EDIT_DESCRIPTION),
        "PATCH /v1/admin/cost-centers/{id}: the edit should be applied",
    )
    assert_that(
        updated.created_by,
        equal_to(creator_id),
        "PATCH /v1/admin/cost-centers/{id}: created_by should stay the creator's user id",
    )

    edited = cost_center_utils.get_cost_center(created_cost_center.id)
    assert_that(
        edited.description,
        equal_to(EDIT_DESCRIPTION),
        "GET /v1/admin/cost-centers/{id}: the edit should be stored",
    )
    assert_that(
        edited.created_by,
        equal_to(creator_id),
        "after the edit by a second admin, created_by should still be the creator's user id",
    )
    assert_that(
        edited.created_by_name,
        equal_to(creator_name),
        "after the edit by a second admin, created_by_name should still be the creator's name",
    )
    assert_that(
        edited.projects[0].created_by_name,
        equal_to(creator_name),
        "after the edit by a second admin, the project's created_by_name should be unchanged",
    )
