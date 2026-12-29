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

"""
UI E2E tests: Allow creating Git datasource for public
repositories without specifying an integration.

Both tests sign in as platform_user, who has no Git integration, so the form has
nothing it could select by itself. The datasource goes to the user's personal
project, which the create form preselects.

Scenarios:
    TC-002  Create public Git datasource without integration (UI)
    TC-007  UI shows error notification when private repo used without integration
"""

import pytest
from hamcrest import assert_that, equal_to, not_none

from codemie_test_harness.tests.ui.pageobject.datasources.create_edit_datasource_page import (
    CreateEditDatasourcePage,
)
from codemie_test_harness.tests.ui.pageobject.datasources.datasource_page import (
    DataSourcePage,
)
from codemie_test_harness.tests.ui.test_data.datasource_test_data import (
    DataSourceFilterType,
    DataSourceStatus,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.datasource_utils import DataSourceUtils
from codemie_test_harness.tests.utils.marketplace_management_utils import (
    personal_project_of,
)


# ---------------------------------------------------------------------------
# TC-002 — Create public Git datasource without integration (UI)
# ---------------------------------------------------------------------------


@pytest.mark.datasource
@pytest.mark.git
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.ui_login_as("platform_user")
def test_create_public_git_datasource_without_integration_ui(
    page, platform_user, cleanup_platform_user_datasources
):
    """Public repo without an integration: datasource reaches COMPLETED status.

    Steps:
        1. Navigate to create datasource form.
        2. Create datasource with public repo URL, no integration.
        3. Verify datasource row appears with COMPLETED status (AC-1, AC-4, AC-5).
        4. Teardown: delete datasource via API.
    """
    create_page = CreateEditDatasourcePage(page)
    datasource_page = DataSourcePage(page)

    user = platform_user.client.users.about_me()
    personal_project = personal_project_of(user)
    assert_that(
        personal_project,
        not_none(),
        "the fresh user must have a personal project to check the datasource row against",
    )

    create_page.navigate_to()
    create_page.dismiss_guided_tour_if_shown()

    datasource_name = create_page.create_git_datasource(
        # no project_name — the form preselects the user's personal project
        repo_link=CredentialsManager.get_parameter("GITHUB_PUBLIC_PROJECT"),
        branch="main",
        # no integration — public repo, no credentials needed; the Git form
        # must leave the integration empty once its settings have loaded
        # @case git-datasource-creation-integration-field_TC_001
        expect_empty_integration=True,
    )
    cleanup_platform_user_datasources.append(datasource_name)

    # AC-1, AC-4, AC-5: Datasource created successfully, indexing completes
    datasource_page.dismiss_guided_tour_if_shown()
    datasource_page.should_see_table_row_with_values(
        name=datasource_name,
        status=DataSourceStatus.COMPLETED,
        project=personal_project,
        type_=DataSourceFilterType.CODE,
        created_by=user.name,
    )


# ---------------------------------------------------------------------------
# TC-007 — UI shows error notification for private repo without integration
# ---------------------------------------------------------------------------


@pytest.mark.gitlab
@pytest.mark.datasource
@pytest.mark.git
@pytest.mark.ui
@pytest.mark.prod_regression
@pytest.mark.ui_login_as("platform_user")
def test_private_git_repo_without_integration_shows_error_notification(
    page, platform_user, cleanup_platform_user_datasources
):
    """Submitting a private repo URL without integration shows an error notification.

    The frontend health check (useCreateIndex.ts) probes the repo before creation.
    For a private repo with no integration the health check fails and the UI
    renders an error notification — no datasource entity is created.

    Steps:
        1. Navigate to create datasource form.
        2. Submit with private repo URL, no integration selected.
        3. Verify error notification is visible (AC-6).
    """
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    create_page.dismiss_guided_tour_if_shown()

    # Attempt creation — the health check will fail for the private repo
    datasource_name = create_page.create_git_datasource(
        repo_link=CredentialsManager.get_parameter("GITLAB_PROJECT"),
        branch="main",
        # no integration — private repo, will be rejected by health check; the
        # Git form must leave the integration empty once its settings have loaded
        # @case git-datasource-creation-integration-field_TC_001
        expect_empty_integration=True,
    )
    # No datasource is expected; if one is created anyway, the test fails and teardown removes it
    cleanup_platform_user_datasources.append(datasource_name)

    # AC-6: Error notification visible; no datasource created
    create_page.should_see_public_access_error_notification()
    personal_project = personal_project_of(platform_user.client.users.about_me())
    assert_that(
        personal_project,
        not_none(),
        "the fresh user must have a personal project to count datasources in",
    )
    assert_that(
        DataSourceUtils(platform_user.client).count_datasources_by_name(
            datasource_name, project_name=personal_project
        ),
        equal_to(0),
        "a private repo without an integration must not create a datasource",
    )
