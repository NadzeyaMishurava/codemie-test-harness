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

"""UI tests for the model override sign on the Members tab of a project.

Covers:
  - the sign of a member with a model override: shown, enabled, and a click opens the
    'Model Override' popup for that member alone, with the member's models and default
  - the row action and the "Bulk Actions" item "Override models", which open the same popup

The project, the member and the member's override are created through the API
(`ownership_project`, `project_regular_member`, `overridden_member`) and removed by their
fixtures; the browser, signed in as a platform admin, only drives the flow under test.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_members_model_override_section import (
    ProjectMembersModelOverrideSection,
)
from codemie_test_harness.tests.ui.test_data.project_members_model_override_test_data import (
    OverriddenMember,
)
from codemie_test_harness.tests.utils.user_model_override_utils import (
    pick_override_models,
)


@pytest.fixture
def overridden_member(client, ownership_project, project_regular_member, project_utils):
    """`project_regular_member` with an override of two regular enabled chat models, the first
    of them the default; the override is removed before the member is unassigned."""
    member = project_regular_member
    models = pick_override_models(2, client, member.client)
    if len(models) < 2:
        pytest.skip("Fewer than two regular enabled chat models on this stand")
    first, second = models
    labels = {m.base_name: m.label or m.base_name for m in client.llms.list()}
    profile = member.client.users.about_me()
    project_utils.set_user_model_override(
        ownership_project.name, member.user_id, [first, second], first
    )
    yield OverriddenMember(
        email=member.email,
        display_name=profile.name or member.email,
        model_labels=(labels[first], labels[second]),
        default_model_label=labels[first],
    )
    try:
        project_utils.delete_user_model_override(ownership_project.name, member.user_id)
    except Exception:
        pass


@pytest.mark.project
@pytest.mark.requires_capability("features:userModelOverride")
@pytest.mark.ui
def test_model_override_sign_opens_popup_with_members_models(
    page, ownership_project, overridden_member
):
    """The sign in a member's row is shown and enabled; a click opens the 'Model Override'
    popup for that member alone, listing the seeded models as enabled with the seeded default,
    and leaves the row unselected."""
    # @case model-override-sign_TC_001
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersModelOverrideSection(page)
    member = overridden_member

    details_page.navigate_to_members(ownership_project.name)
    members.should_show_enabled_model_override_sign(member.email, member.display_name)

    popup = members.open_popup_from_sign(member.email, member.display_name)
    popup.should_be_open_for_user()
    popup.should_show_models_enabled(member.model_labels)
    popup.should_show_default_model(member.default_model_label)

    popup.close()
    members.should_have_row_not_selected(member.email)


@pytest.mark.project
@pytest.mark.requires_capability("features:userModelOverride")
@pytest.mark.parametrize(
    "open_popup",
    [
        pytest.param(
            ProjectMembersModelOverrideSection.open_popup_from_row_action,
            id="row_action",
        ),
        pytest.param(
            ProjectMembersModelOverrideSection.open_popup_from_bulk_actions,
            id="bulk_actions",
        ),
    ],
)
@pytest.mark.ui
def test_override_models_action_opens_popup_for_member(
    page, ownership_project, overridden_member, open_popup
):
    """The row action "Override models" and the "Bulk Actions" item of that name, each used on
    a fresh Members tab, open the 'Model Override' popup for the member."""
    # @case model-override-sign_TC_002
    details_page = ProjectDetailsPage(page)
    members = ProjectMembersModelOverrideSection(page)
    member = overridden_member

    details_page.navigate_to_members(ownership_project.name)
    popup = open_popup(members, member.email, member.display_name)

    popup.should_be_open_for_user()
    popup.should_show_default_model(member.default_model_label)
