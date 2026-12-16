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

"""API tests for changing the project of an existing integration.

PUT /v1/settings/project/{id} and PUT /v1/settings/user/{id} move the integration to the
``project_name`` of the request while keeping its id. Covers TC_002, TC_003, TC_004, TC_006
and TC_007, plus the refusal to move a subsystem-managed row. DELETE /v1/settings/project/{id}
on a personal integration is covered at the end of the module.
"""

import time
from typing import List, Optional

import pytest
from hamcrest import (
    any_of,
    assert_that,
    contains_string,
    equal_to,
    has_item,
    is_not,
    none,
    not_none,
)
from requests import HTTPError

from codemie_sdk.models.integration import (
    CredentialTypes,
    CredentialValues,
    Integration,
    IntegrationType,
)
from codemie_test_harness.tests.test_data.integration_project_change_test_data import (
    ACCESS_DENIED_DETAILS,
    ALIAS_COLLISION_DETAILS,
    INTEGRATION_DELETED_MESSAGE,
    INTEGRATION_UPDATED_MESSAGE,
    MANAGED_ALIAS_DETAILS,
    NOT_OWNER_ACCESS_DENIED_MESSAGE,
    NOT_OWNER_DELETE_DETAILS,
    NOT_OWNER_UPDATE_DETAILS,
    RESERVED_IDENTIFIERS_MESSAGE,
    SCHEDULE_MANAGED_ALIAS,
    git_datasource_source,
    non_owner_caller_test_data,
    personal_integration_deleter_test_data,
    project_change_scope_test_data,
    project_managed_alias_test_data,
    user_managed_alias_test_data,
)
from codemie_test_harness.tests.utils.base_utils import (
    assert_error_details,
    get_random_name,
    wait_for_entity,
)
from codemie_test_harness.tests.utils.cli_classification_utils import wait_until_profile
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.integration_utils import IntegrationUtils
from codemie_test_harness.tests.utils.logger_util import expected_http_errors
from codemie_test_harness.tests.utils.user_utils import wait_until_auth_cache_expired


def _integration_request(
    project_name: str,
    alias: str,
    setting_type: IntegrationType,
    setting_id: Optional[str] = None,
    credential_type: CredentialTypes = CredentialTypes.GIT,
    credential_values: Optional[List[CredentialValues]] = None,
) -> Integration:
    """Request body for creating (no id) or updating (with id) an integration."""
    return Integration(
        id=setting_id,
        project_name=project_name,
        alias=alias,
        credential_type=credential_type,
        credential_values=credential_values or CredentialsManager.gitlab_credentials(),
        setting_type=setting_type,
    )


@pytest.fixture
def create_integration_in_project(integration_utils):
    """Factory creating an integration in an explicit project; deletes it by id on teardown.

    ``IntegrationUtils.create_integration`` finds the new row by alias only, which is
    ambiguous when two projects hold the same alias, so the row is looked up by
    project and alias here. ``utils`` lets a non-admin client create the row.
    """
    created = []

    def _create(
        project_name: str,
        alias: Optional[str] = None,
        setting_type: IntegrationType = IntegrationType.PROJECT,
        credential_type: CredentialTypes = CredentialTypes.GIT,
        credential_values: Optional[List[CredentialValues]] = None,
        utils: Optional[IntegrationUtils] = None,
    ) -> Integration:
        utils = utils or integration_utils
        alias = alias or get_random_name()
        utils.send_create_integration_request(
            _integration_request(
                project_name,
                alias,
                setting_type,
                credential_type=credential_type,
                credential_values=credential_values,
            )
        )
        found = utils.get_integration_by_project_and_alias(
            project_name, alias, setting_type
        )
        assert_that(
            found,
            not_none(),
            f"Integration '{alias}' was not found in project '{project_name}' after creation.",
        )
        created.append((found.id, setting_type))
        return found

    yield _create

    for integration_id, setting_type in created:
        try:
            integration_utils.delete_integration_by_id(integration_id, setting_type)
        except Exception:
            pass


@pytest.fixture
def create_code_datasource_in_project(datasource_utils, default_embedding_llm):
    """Factory creating an indexed code datasource bound to an integration; deletes it on teardown."""
    created = []

    def _create(project_name: str, setting_id: str, link: str):
        datasource = datasource_utils.create_code_datasource(
            project_name=project_name,
            link=link,
            branch="main",
            embeddings_model=default_embedding_llm.base_name,
            setting_id=setting_id,
        )
        created.append(datasource)
        return datasource

    yield _create

    for datasource in created:
        try:
            datasource_utils.delete_datasource(datasource)
        except Exception:
            pass


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.api
@pytest.mark.parametrize("setting_type", project_change_scope_test_data)
@pytest.mark.oss_standalone
def test_change_integration_project_moves_integration_keeping_id(
    project, integration_utils, create_integration_in_project, setting_type
):
    # @case integration-project-change_TC_002
    """PUT with a different project_name moves the integration to that project and keeps its id."""
    source = project()
    target = project()
    created = create_integration_in_project(source.name, setting_type=setting_type)

    response = integration_utils.update_integration(
        _integration_request(target.name, created.alias, setting_type, created.id)
    )

    assert_that(
        response["message"],
        equal_to(INTEGRATION_UPDATED_MESSAGE),
        "Project change update response message is not as expected.",
    )
    assert_that(
        integration_utils.list_integration_ids_in_project(target.name, setting_type),
        has_item(created.id),
        "Integration with its original id is missing from the target project.",
    )
    assert_that(
        integration_utils.list_integration_ids_in_project(source.name, setting_type),
        is_not(has_item(created.id)),
        "Integration is still listed in the source project after the move.",
    )


@pytest.fixture
def source_project_admin_member(project, user_utils, platform_user):
    """Plain user (no platform role) who is admin of a fresh source project but not of a fresh target.

    The project integration is created by the platform admin, so the user owns nothing: the
    backend lets them update it only because they are admin of its (source) project
    (``ProjectSetting.is_managed_by``). They hold no membership at all in the target project.
    """
    member_id, member_client = platform_user.user_id, platform_user.client
    source = project()
    target = project()
    user_utils.assign_user_to_project(member_id, source.name, is_project_admin=True)
    return source, target, IntegrationUtils(member_client)


@pytest.fixture
def integration_visible_to_source_admin_member(
    source_project_admin_member, create_integration_in_project
):
    """Source-project integration that the plain-user project admin can already see.

    The role change reaches the backend through a cache, so the fixture waits until the member
    can list the row before the test acts on it.
    """
    source, target, member_utils = source_project_admin_member
    created = create_integration_in_project(source.name)
    wait_for_entity(
        lambda: member_utils.list_integrations(IntegrationType.PROJECT, per_page=200),
        entity_name=created.alias,
        timeout=60,
    )
    return source, target, member_utils, created


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.api
@pytest.mark.oss_standalone
def test_change_integration_project_denied_without_target_project_admin(
    integration_utils, integration_visible_to_source_admin_member
):
    # @case integration-project-change_TC_003
    """A caller who is admin of the source but not of the target project gets 403; the integration stays put."""
    source, target, member_utils, created = integration_visible_to_source_admin_member

    with expected_http_errors(), pytest.raises(HTTPError) as exc_info:
        member_utils.update_integration(
            _integration_request(
                target.name,
                created.alias,
                IntegrationType.PROJECT,
                created.id,
            )
        )

    assert_error_details(
        exc_info.value.response,
        403,
        f"{ACCESS_DENIED_DETAILS} '{target.name}'",
    )
    unchanged = integration_utils.get_integration_by_id(
        created.id, IntegrationType.PROJECT
    )
    assert_that(
        unchanged,
        not_none(),
        "Integration disappeared after the denied project change.",
    )
    assert_that(
        unchanged.project_name,
        equal_to(source.name),
        "Integration moved despite the caller not being admin of the target project.",
    )


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.api
@pytest.mark.oss_standalone
def test_change_integration_project_rejected_on_alias_collision(
    project, integration_utils, create_integration_in_project
):
    # @case integration-project-change_TC_004
    """An alias already used in the target project gives 422 and leaves the integration in the source project."""
    source = project()
    target = project()
    alias = get_random_name()
    source_integration = create_integration_in_project(source.name, alias=alias)
    target_integration = create_integration_in_project(target.name, alias=alias)

    with pytest.raises(HTTPError) as exc_info:
        integration_utils.update_integration(
            _integration_request(
                target.name,
                alias,
                IntegrationType.PROJECT,
                source_integration.id,
            )
        )

    assert_error_details(
        exc_info.value.response, 422, f"{ALIAS_COLLISION_DETAILS} {alias}"
    )
    still_in_source = integration_utils.get_integration_by_project_and_alias(
        source.name, alias, IntegrationType.PROJECT
    )
    assert_that(
        still_in_source,
        not_none(),
        "Integration is no longer in the source project after the rejected move.",
    )
    assert_that(
        still_in_source.id,
        equal_to(source_integration.id),
        "Source integration id changed after the rejected move.",
    )
    assert_that(
        still_in_source.credential_type,
        equal_to(source_integration.credential_type),
        "Source integration credential type changed after the rejected move.",
    )
    still_in_target = integration_utils.get_integration_by_project_and_alias(
        target.name, alias, IntegrationType.PROJECT
    )
    assert_that(
        still_in_target.id,
        equal_to(target_integration.id),
        "Target project's integration was altered by the rejected move.",
    )


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.api
def test_change_ms_teams_integration_project_rejected(
    default_llm,
    project,
    assistant_factory,
    integration_utils,
    create_integration_in_project,
):
    # @case integration-project-change_TC_006
    """An MS Teams integration cannot change project: 400 'Project mismatch', it stays in its project."""
    source = project()
    target = project()
    assistant = assistant_factory.create(
        llm_model_type=default_llm.base_name, project_name=source.name
    )
    assistant_ids = [CredentialValues(key="assistant_ids", value=[assistant.id])]
    created = create_integration_in_project(
        source.name,
        credential_type=CredentialTypes.MS_TEAMS,
        credential_values=assistant_ids,
    )

    with pytest.raises(HTTPError) as exc_info:
        integration_utils.update_integration(
            _integration_request(
                target.name,
                created.alias,
                IntegrationType.PROJECT,
                created.id,
                credential_type=CredentialTypes.MS_TEAMS,
                credential_values=assistant_ids,
            )
        )

    assert_error_details(
        exc_info.value.response,
        400,
        f"belongs to project '{source.name}', not '{target.name}'",
    )
    unchanged = integration_utils.get_integration_by_id(
        created.id, IntegrationType.PROJECT
    )
    assert_that(
        unchanged,
        not_none(),
        "MS Teams integration disappeared after the rejected project change.",
    )
    assert_that(
        unchanged.project_name,
        equal_to(source.name),
        "MS Teams integration moved to another project.",
    )


@pytest.mark.requires_capability("retrieval")
@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.api
def test_change_integration_project_unlinks_source_project_datasources(
    project,
    integration_utils,
    datasource_utils,
    create_integration_in_project,
    create_code_datasource_in_project,
):
    # @case integration-project-change_TC_007
    """Moving an integration clears setting_id on the source-project datasources that used it."""
    source = project()
    target = project()
    git_source = git_datasource_source()
    created = create_integration_in_project(
        source.name, credential_values=git_source.credentials
    )
    datasource = create_code_datasource_in_project(
        source.name, created.id, git_source.link
    )
    assert_that(
        datasource_utils.get_datasource(datasource.id).setting_id,
        equal_to(created.id),
        "Datasource is not bound to the integration before the move.",
    )

    response = integration_utils.update_integration(
        _integration_request(
            target.name,
            created.alias,
            IntegrationType.PROJECT,
            created.id,
            credential_values=git_source.credentials,
        )
    )

    assert_that(
        response["message"],
        equal_to(INTEGRATION_UPDATED_MESSAGE),
        "Project change update response message is not as expected.",
    )
    moved = integration_utils.get_integration_by_id(created.id, IntegrationType.PROJECT)
    assert_that(
        moved.project_name,
        equal_to(target.name),
        "Integration was not moved to the target project.",
    )
    assert_that(
        datasource_utils.get_datasource(datasource.id).setting_id,
        any_of(none(), equal_to("")),
        "Datasource left in the source project still references the moved integration.",
    )


@pytest.fixture
def owner_project(project, user_utils, platform_user):
    """Fresh project whose only plain member is ``platform_user``, the owner of the personal integration."""
    created = project()
    user_utils.assign_user_to_project(platform_user.user_id, created.name)
    return created


def _wait_until_project_admin_effective(member_client, project_name, granted_at):
    """Wait until every replica sees the member as admin of the project.

    Each pod caches the authenticated user for the auth-cache TTL, and a role change clears that
    cache only on the pod that handled it. A plain member can already list the project
    integrations, so listing does not prove the admin grant; the profile's admin projects show
    it, and waiting out the TTL since ``granted_at`` (``time.monotonic()`` right after the grant)
    covers a pod the profile reads did not reach.
    """
    wait_until_profile(
        member_client,
        lambda profile: project_name in profile["applications_admin"],
        f"the project admin grant on {project_name}",
    )
    wait_until_auth_cache_expired(granted_at)


def _create_as_member_once_effective(create, timeout=60, interval=3):
    """Run ``create`` until the backend accepts it, i.e. until the member's role is effective.

    A plain member cannot list project integrations, so there is nothing to poll for them; their
    own create call is the access check. Only 403/404 mean the access is not effective yet and are
    retried; any other status is a real defect and propagates at once. ``create`` must reuse one
    alias across attempts, so a row created before a failed follow-up lookup is never duplicated.
    The last rejection is raised when the timeout elapses.
    """
    deadline = time.monotonic() + timeout
    while True:
        try:
            with expected_http_errors():
                return create()
        except HTTPError as error:
            status = error.response.status_code if error.response is not None else None
            if status not in (403, 404) or time.monotonic() >= deadline:
                raise
            time.sleep(interval)


@pytest.fixture
def owner_personal_integration(
    owner_project, platform_user, integration_utils, create_integration_in_project
):
    """Personal (USER-type) integration that ``platform_user`` created in ``owner_project``.

    The factory records the row as USER, which is wrong once the owner converts it to PROJECT, so
    this fixture deletes the row by the type it has at teardown, tolerating it being gone.
    """
    owner_utils = IntegrationUtils(platform_user.client)
    alias = get_random_name()
    created = _create_as_member_once_effective(
        lambda: create_integration_in_project(
            owner_project.name,
            alias=alias,
            setting_type=IntegrationType.USER,
            utils=owner_utils,
        )
    )
    yield owner_utils, created

    try:
        if created.id in integration_utils.list_integration_ids_in_project(
            owner_project.name, IntegrationType.PROJECT
        ):
            integration_utils.delete_integration_by_id(
                created.id, IntegrationType.PROJECT
            )
        else:
            owner_utils.delete_integration_by_id(created.id, IntegrationType.USER)
    except HTTPError as error:
        if error.response is None or error.response.status_code != 404:
            raise


@pytest.fixture
def project_admin_non_owner_utils(owner_project, second_platform_user, user_utils):
    """Client of a plain user who is admin of ``owner_project`` but not the integration owner."""
    user_utils.assign_user_to_project(
        second_platform_user.user_id, owner_project.name, is_project_admin=True
    )
    _wait_until_project_admin_effective(
        second_platform_user.client, owner_project.name, time.monotonic()
    )
    return IntegrationUtils(second_platform_user.client)


@pytest.fixture
def platform_admin_non_owner_utils(admin_user):
    """Client of a platform admin who is not the integration owner."""
    return IntegrationUtils(admin_user.client)


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.parametrize("non_owner_fixture", non_owner_caller_test_data)
@pytest.mark.api
def test_convert_personal_integration_to_project_denied_for_non_owner_allowed_for_owner(
    request,
    integration_utils,
    owner_project,
    owner_personal_integration,
    non_owner_fixture,
):
    # @case personal-integration-conversion-owner-only_TC_001
    # Denial and owner success stay in one test on purpose: the owner step relies on the denied state.
    """A non-owner gets 403 'Access denied' and the integration stays personal; the owner converts it."""
    non_owner_utils = request.getfixturevalue(non_owner_fixture)
    owner_utils, personal = owner_personal_integration

    with expected_http_errors(), pytest.raises(HTTPError) as exc_info:
        non_owner_utils.update_integration(
            _integration_request(
                owner_project.name,
                personal.alias,
                IntegrationType.PROJECT,
                personal.id,
            )
        )

    assert_error_details(
        exc_info.value.response,
        403,
        NOT_OWNER_ACCESS_DENIED_MESSAGE,
        field="message",
    )
    assert_error_details(exc_info.value.response, 403, NOT_OWNER_UPDATE_DETAILS)
    unchanged = owner_utils.get_integration_by_id(personal.id, IntegrationType.USER)
    assert_that(
        unchanged,
        not_none(),
        "Personal integration disappeared after the denied conversion.",
    )
    assert_that(
        unchanged.project_name,
        equal_to(owner_project.name),
        "Personal integration changed project after the denied conversion.",
    )
    assert_that(
        integration_utils.list_integration_ids_in_project(
            owner_project.name, IntegrationType.PROJECT
        ),
        is_not(has_item(personal.id)),
        "Personal integration became a project integration despite the non-owner caller.",
    )

    response = owner_utils.update_integration(
        _integration_request(
            owner_project.name,
            personal.alias,
            IntegrationType.PROJECT,
            personal.id,
        )
    )

    assert_that(
        response["message"],
        equal_to(INTEGRATION_UPDATED_MESSAGE),
        "Owner conversion response message is not as expected.",
    )
    assert_that(
        integration_utils.list_integration_ids_in_project(
            owner_project.name, IntegrationType.PROJECT
        ),
        has_item(personal.id),
        "Integration is not a project integration after the owner converted it.",
    )


def _assert_managed_move_refused(
    response, integration_utils, setting_type, created, source, target, alias
):
    """The move got 422 'Reserved integration identifiers' naming ``alias``; the row stayed in its source project."""
    assert_error_details(
        response,
        422,
        RESERVED_IDENTIFIERS_MESSAGE,
        field="message",
    )
    assert_error_details(response, 422, f"{MANAGED_ALIAS_DETAILS} {alias}")
    stayed = integration_utils.get_integration_by_project_and_alias(
        source.name, alias, setting_type
    )
    assert_that(
        stayed,
        not_none(),
        f"Managed integration '{alias}' is no longer in its source project after the refused move.",
    )
    assert_that(
        stayed.id,
        equal_to(created.id),
        "Managed integration id changed after the refused move.",
    )
    assert_that(
        integration_utils.list_integration_ids_in_project(target.name, setting_type),
        is_not(has_item(created.id)),
        "Managed integration reached the target project despite the refusal.",
    )


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.parametrize("managed_alias", project_managed_alias_test_data)
@pytest.mark.oss_standalone
@pytest.mark.api
def test_change_project_of_managed_integration_refused_on_project_route(
    project, integration_utils, create_integration_in_project, managed_alias
):
    # @case one-row-transfer-subsystem-rows_TC_001
    """PUT /v1/settings/project with a changed project_name on a subsystem-managed row gives 422; the row stays."""
    source = project()
    target = project()
    created = create_integration_in_project(source.name, alias=managed_alias)

    with expected_http_errors(), pytest.raises(HTTPError) as exc_info:
        integration_utils.update_integration(
            _integration_request(
                target.name, managed_alias, IntegrationType.PROJECT, created.id
            )
        )

    _assert_managed_move_refused(
        exc_info.value.response,
        integration_utils,
        IntegrationType.PROJECT,
        created,
        source,
        target,
        managed_alias,
    )


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.parametrize("managed_alias", user_managed_alias_test_data)
@pytest.mark.oss_standalone
@pytest.mark.api
def test_change_project_of_managed_integration_refused_on_user_route(
    project, integration_utils, create_integration_in_project, managed_alias
):
    # @case one-row-transfer-subsystem-rows_TC_002
    """PUT /v1/settings/user with a changed project_name on a subsystem-managed row gives 422; the row stays."""
    source = project()
    target = project()
    created = create_integration_in_project(
        source.name, alias=managed_alias, setting_type=IntegrationType.USER
    )

    with expected_http_errors(), pytest.raises(HTTPError) as exc_info:
        integration_utils.update_integration(
            _integration_request(
                target.name, managed_alias, IntegrationType.USER, created.id
            )
        )

    _assert_managed_move_refused(
        exc_info.value.response,
        integration_utils,
        IntegrationType.USER,
        created,
        source,
        target,
        managed_alias,
    )


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.oss_standalone
@pytest.mark.api
def test_change_project_and_rename_of_managed_integration_refused(
    project, integration_utils, create_integration_in_project
):
    # @case one-row-transfer-subsystem-rows_TC_003
    """Renaming a managed row to an ordinary alias in the same PUT that changes the project is still refused."""
    source = project()
    target = project()
    new_alias = get_random_name()
    created = create_integration_in_project(source.name, alias=SCHEDULE_MANAGED_ALIAS)

    with expected_http_errors(), pytest.raises(HTTPError) as exc_info:
        integration_utils.update_integration(
            _integration_request(
                target.name, new_alias, IntegrationType.PROJECT, created.id
            )
        )

    _assert_managed_move_refused(
        exc_info.value.response,
        integration_utils,
        IntegrationType.PROJECT,
        created,
        source,
        target,
        SCHEDULE_MANAGED_ALIAS,
    )
    assert_that(
        integration_utils.get_integration_by_project_and_alias(
            target.name, new_alias, IntegrationType.PROJECT
        ),
        none(),
        "Managed integration was renamed into the target project despite the refusal.",
    )


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.parametrize("setting_type", project_change_scope_test_data)
@pytest.mark.oss_standalone
@pytest.mark.api
def test_update_managed_integration_keeping_project_succeeds(
    project, integration_utils, create_integration_in_project, setting_type
):
    # @case one-row-transfer-subsystem-rows_TC_004
    """PUT on a subsystem-managed row with the same project_name is not refused and the row stays in its project."""
    source = project()
    created = create_integration_in_project(
        source.name, alias=SCHEDULE_MANAGED_ALIAS, setting_type=setting_type
    )

    response = integration_utils.update_integration(
        _integration_request(source.name, created.alias, setting_type, created.id)
    )

    assert_that(
        response["message"],
        equal_to(INTEGRATION_UPDATED_MESSAGE),
        "In-place update of a managed row was not accepted.",
    )
    updated = integration_utils.get_integration_by_id(created.id, setting_type)
    assert_that(
        updated,
        not_none(),
        "Managed integration disappeared after the in-place update.",
    )
    assert_that(
        updated.project_name,
        equal_to(source.name),
        "Managed integration changed project during an in-place update.",
    )
    assert_that(
        updated.alias,
        equal_to(SCHEDULE_MANAGED_ALIAS),
        "Managed integration alias changed during an in-place update.",
    )


@pytest.fixture
def owner_project_admin_utils(
    owner_project,
    owner_personal_integration,
    platform_user,
    user_utils,
):
    """Client of the integration owner after being made admin of ``owner_project``.

    The project-level delete first checks the caller's access to the row's project, so the owner
    must be its admin to reach the ownership check, on every replica.
    """
    owner_utils, _ = owner_personal_integration
    user_utils.update_user_project_role(
        platform_user.user_id, owner_project.name, is_project_admin=True
    )
    _wait_until_project_admin_effective(
        platform_user.client, owner_project.name, time.monotonic()
    )
    return owner_utils


@pytest.fixture
def platform_admin_deleter_utils(admin_client):
    """Client of a platform admin whose role is active on all replicas."""
    return IntegrationUtils(admin_client)


@pytest.fixture
def maintainer_deleter_utils(maintainer_client):
    """Client of a maintainer who logged in after the maintainer flag was set."""
    return IntegrationUtils(maintainer_client)


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.api
def test_delete_personal_integration_denied_for_project_admin_non_owner(
    platform_user,
    owner_personal_integration,
    project_admin_non_owner_utils,
):
    # @case personal-integration-delete-guard_TC_001
    """A Project Admin who is not the owner gets 403 'Access denied' without the owner revealed; the row stays."""
    owner_utils, personal = owner_personal_integration

    with expected_http_errors(), pytest.raises(HTTPError) as exc_info:
        project_admin_non_owner_utils.delete_integration_by_id(
            personal.id, IntegrationType.PROJECT
        )

    response = exc_info.value.response
    assert_error_details(
        response, 403, NOT_OWNER_ACCESS_DENIED_MESSAGE, field="message"
    )
    assert_error_details(response, 403, NOT_OWNER_DELETE_DETAILS)
    assert_that(
        response.text,
        is_not(contains_string(platform_user.user_id)),
        "Refusal body reveals the owner's user id.",
    )
    assert_that(
        response.text,
        is_not(contains_string(platform_user.email)),
        "Refusal body reveals the owner's e-mail.",
    )
    retained = owner_utils.get_integration_by_id(personal.id, IntegrationType.USER)
    assert_that(
        retained,
        not_none(),
        "Personal integration was removed despite the refused delete.",
    )


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.parametrize("deleter_fixture", personal_integration_deleter_test_data)
@pytest.mark.api
def test_delete_personal_integration_allowed_for_owner_platform_admin_and_maintainer(
    request, owner_personal_integration, deleter_fixture
):
    # @case personal-integration-delete-guard_TC_002
    """The owner, a platform admin and a maintainer delete the personal integration; it leaves the owner's list."""
    owner_utils, personal = owner_personal_integration
    deleter_utils = request.getfixturevalue(deleter_fixture)

    response = deleter_utils.delete_integration_by_id(
        personal.id, IntegrationType.PROJECT
    )

    assert_that(
        response["message"],
        equal_to(INTEGRATION_DELETED_MESSAGE),
        "Personal integration delete response is not as expected.",
    )
    assert_that(
        owner_utils.get_integration_by_id(personal.id, IntegrationType.USER),
        none(),
        "Personal integration is still listed for the owner after the delete.",
    )


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.api
def test_delete_project_integration_allowed_for_project_admin(
    integration_utils,
    owner_project,
    project_admin_non_owner_utils,
    create_integration_in_project,
):
    # @case personal-integration-delete-guard_TC_003
    """A Project Admin deletes a project integration of their project; it leaves the project's list."""
    created = create_integration_in_project(owner_project.name)

    response = project_admin_non_owner_utils.delete_integration_by_id(
        created.id, IntegrationType.PROJECT
    )

    assert_that(
        response["message"],
        equal_to(INTEGRATION_DELETED_MESSAGE),
        "Project integration delete response is not as expected.",
    )
    assert_that(
        integration_utils.list_integration_ids_in_project(
            owner_project.name, IntegrationType.PROJECT
        ),
        is_not(has_item(created.id)),
        "Project integration is still listed after the Project Admin deleted it.",
    )


@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.api
def test_delete_integration_of_other_project_denied_for_project_admin(
    project,
    integration_utils,
    project_admin_non_owner_utils,
    create_integration_in_project,
):
    # @case personal-integration-delete-guard_TC_004
    """A Project Admin of project A gets 403 on an integration under project B; it stays in project B."""
    other_project = project()
    other = create_integration_in_project(other_project.name)

    with expected_http_errors(), pytest.raises(HTTPError) as exc_info:
        project_admin_non_owner_utils.delete_integration_by_id(
            other.id, IntegrationType.PROJECT
        )

    response = exc_info.value.response
    assert_error_details(
        response, 403, NOT_OWNER_ACCESS_DENIED_MESSAGE, field="message"
    )
    assert_error_details(
        response, 403, f"{ACCESS_DENIED_DETAILS} '{other_project.name}'"
    )
    assert_that(
        integration_utils.list_integration_ids_in_project(
            other_project.name, IntegrationType.PROJECT
        ),
        has_item(other.id),
        "Integration under project B was removed by a Project Admin of project A.",
    )
