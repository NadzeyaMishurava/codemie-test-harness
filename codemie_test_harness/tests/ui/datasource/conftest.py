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

import logging

import pytest
from codemie_sdk.models.integration import CredentialTypes

from codemie_test_harness.tests.test_data.provider_toolkit_test_data import (
    DEFAULT_GRAPHDB_PASSWORD_VALUE,
    DEFAULT_GRAPHDB_USERNAME_VALUE,
    default_repositories_json,
    provider_payload_with_default_value,
)
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.constants import FILES_PATH, test_project_name
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.datasource_utils import DataSourceUtils

logger = logging.getLogger(__name__)

_MIN_DATASOURCES = 10
_TARGET_DATASOURCES = 11
_TXT_FILE = str(FILES_PATH / "test.txt")

# Role of the ui_login_as marker -> fixture of the user the browser signs in as.
UI_LOGIN_USERS = {
    "platform_user": "platform_user",
}


@pytest.fixture
def ui_login_user(request):
    """The user the browser signs in as: the one of the `ui_login_as` marker, else None."""
    marker = request.node.get_closest_marker("ui_login_as")
    if marker is None:
        return None
    role = marker.args[0]
    if role not in UI_LOGIN_USERS:
        raise ValueError(
            f"Unknown ui_login_as role {role!r}; expected one of {sorted(UI_LOGIN_USERS)}"
        )
    return request.getfixturevalue(UI_LOGIN_USERS[role])


@pytest.fixture(autouse=True)
def login(page, ui_login_user):
    """Override tests/ui/conftest.py login: sign in as `ui_login_user`, else as the harness account."""
    frontend_url = CredentialsManager.get_parameter("FRONTEND_URL", "")
    if ui_login_user is None:
        LoginPage(page).login_suppressing_popups(
            CredentialsManager.get_parameter("AUTH_USERNAME"),
            CredentialsManager.get_parameter("AUTH_PASSWORD"),
            get_client().users.about_me().user_id,
            frontend_url,
        )
        return
    LoginPage(page).login_suppressing_popups(
        ui_login_user.email,
        ui_login_user.password,
        ui_login_user.user_id,
        frontend_url,
    )


@pytest.fixture
def enough_datasources():
    """Ensure at least _TARGET_DATASOURCES datasources exist before the test.

    If the current count is <= _MIN_DATASOURCES, creates file datasources using test.txt
    to reach _TARGET_DATASOURCES. All created datasources are deleted in teardown.
    """
    client = get_client()
    utils = DataSourceUtils(client)
    existing = client.datasources.list(per_page=200)
    created = []

    try:
        if len(existing) <= _MIN_DATASOURCES:
            needed = _TARGET_DATASOURCES - len(existing)
            for _ in range(needed):
                ds = utils.create_file_datasource(files=[_TXT_FILE])
                created.append(ds)

        yield
    finally:
        for ds in created:
            utils.safe_delete_datasource(ds)


@pytest.fixture
def gitlab_datasource_with_integration(
    datasource_utils, gitlab_integration, default_embedding_llm
):
    """Function-scoped Git datasource created via API with a saved integration.

    A test may edit or clear the integration of this datasource, which would
    break other tests if they shared the session-scoped `gitlab_datasource`, so
    every test gets its own copy. Teardown deletes it via the API and never
    raises.
    """
    datasource = datasource_utils.create_gitlab_datasource(
        setting_id=gitlab_integration.id,
        embeddings_model=default_embedding_llm.base_name,
    )
    yield datasource
    if datasource:
        datasource_utils.safe_delete_datasource(datasource)


@pytest.fixture
def gitlab_integration_in_test_project(integration_utils):
    """GitLab project integration in `test_project_name`, deleted in teardown.

    A project integration is visible only in its own project, so a Git datasource
    moved to `test_project_name` needs one there to keep repository access.
    """
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.GIT,
        credential_values=CredentialsManager.gitlab_credentials(),
        project_name=test_project_name,
    )
    yield integration
    if integration:
        try:
            integration_utils.delete_integration(integration)
        except Exception as e:
            logger.warning("Failed to delete integration %s: %s", integration.id, e)


@pytest.fixture
def public_git_datasource_with_integration(
    datasource_utils, gitlab_integration, default_embedding_llm
):
    """Function-scoped Git datasource on a public repository, with a saved integration.

    The repository is public so that saving the datasource after its integration
    has been cleared still passes the Save-time git connectivity check; on the
    private repository used by `gitlab_datasource_with_integration` that Save is
    rejected ("Repository not publicly accessible"). The datasource is created via
    the API with the integration attached. Teardown deletes it via the API and
    never raises.
    """
    datasource = datasource_utils.create_gitlab_datasource(
        link=CredentialsManager.get_parameter("GITHUB_PUBLIC_PROJECT"),
        setting_id=gitlab_integration.id,
        embeddings_model=default_embedding_llm.base_name,
    )
    yield datasource
    if datasource:
        datasource_utils.safe_delete_datasource(datasource)


@pytest.fixture
def updated_file_datasource(datasource_utils, default_embedding_llm):
    """Function-scoped file datasource whose description was changed through the SDK.

    The details page draws the 'Updated by' line only for an updated datasource. The
    yielded entity is read back after the update, so its `update_date` is the current one.
    Teardown deletes it via the API and never raises.
    """
    datasource = datasource_utils.create_file_datasource(
        name=get_random_name(),
        description="[Autotest] Updated date format",
        files=[_TXT_FILE],
        embeddings_model=default_embedding_llm.base_name,
    )
    try:
        datasource_utils.update_file_datasource(
            datasource.id,
            description="[Autotest] Updated date format, description changed",
        )
        yield datasource_utils.get_datasource(datasource.id)
    finally:
        datasource_utils.safe_delete_datasource(datasource)


def _delete_datasources_named(client, names):
    """Delete each listed datasource whose name is in names; logs and never raises per row.

    All pages are read before any delete: the list is newest first, so deleting while paging
    would shift later rows onto pages already read and skip them.
    """
    utils = DataSourceUtils(client)
    wanted = set(names)
    found = []
    page, per_page = 0, 200
    while wanted:
        chunk = client.datasources.list(page=page, per_page=per_page)
        for datasource in chunk:
            if datasource.name in wanted:
                wanted.discard(datasource.name)
                found.append(datasource)
        if len(chunk) < per_page:
            break
        page += 1
    for datasource in found:
        utils.safe_delete_datasource(datasource)


@pytest.fixture
def cleanup_file_datasources():
    """Track datasource names created during a test and delete them in teardown.

    UI-created datasources return only their name, so the entity is looked up to
    resolve its id. Best-effort — teardown never raises, so it cannot mask the
    test outcome. Append created names to the yielded list inside the test.
    """
    names = []
    yield names
    _delete_datasources_named(get_client(), names)


@pytest.fixture
def cleanup_platform_user_datasources(platform_user):
    """cleanup_file_datasources for datasources platform_user created through the UI."""
    names = []
    yield names
    _delete_datasources_named(platform_user.client, names)


@pytest.fixture
def provider_with_default_values(providers_utils):
    """Create an isolated AICE-based provider with `default_value` configured on
    every one of its base parameters — repositories, graphdb_username,
    graphdb_password — so a Create Data Source form
    driven by this provider pre-populates all of them without typing.
    `create_datasource`'s own name/description arguments are required with no
    default_value concept, so they are never defaulted and are always filled
    separately via `fill_name`/`fill_description`.

    `repositories` points at the real GitLab project the suite already
    indexes (via CredentialsManager, never os.getenv), so the resulting Data
    Source can actually complete indexing.

    Yields the created provider's unique `name` (used to locate it in the
    dynamically-populated Datasource Type dropdown) and deletes the
    provider via the API in teardown.
    """
    payload = providers_utils.provider_request_json()
    payload["name"] = get_random_name()
    payload = provider_payload_with_default_value(
        payload, "repositories", default_repositories_json()
    )
    payload = provider_payload_with_default_value(
        payload, "graphdb_username", DEFAULT_GRAPHDB_USERNAME_VALUE
    )
    payload = provider_payload_with_default_value(
        payload, "graphdb_password", DEFAULT_GRAPHDB_PASSWORD_VALUE
    )

    create_response = providers_utils.send_post_request_to_providers_endpoint(payload)
    provider_id = create_response.json()["id"]
    provider_name = payload["name"]

    yield provider_name

    providers_utils.send_delete_provider_request(provider_id)


@pytest.fixture
def provider_datasource_without_default_password(providers_utils, datasource_utils):
    """Provider-based data source on its own isolated AICE provider whose
    `graphdb_password` (a credential field, masked in the UI) has no
    `default_value`, while `repositories` and `graphdb_username` do, so a
    cloned form can only show a password if the clone copied the source's
    secret. `repositories` points at the real GitLab project the suite
    already indexes, so the data source can actually complete indexing.
    Teardown deletes the data source first, then the provider.
    """
    payload = providers_utils.provider_request_json()
    payload = provider_payload_with_default_value(
        payload, "repositories", default_repositories_json()
    )
    payload = provider_payload_with_default_value(
        payload, "graphdb_username", DEFAULT_GRAPHDB_USERNAME_VALUE
    )
    payload = provider_payload_with_default_value(payload, "graphdb_password", None)

    provider = providers_utils.send_post_request_to_providers_endpoint(payload).json()
    provider_id = provider["id"]
    toolkit = next(
        t
        for t in provider["provided_toolkits"]
        if t["name"] == "CodeExplorationToolkit"
    )

    datasource = datasource_utils.create_code_exploration_datasource(
        toolkit_id=toolkit["toolkit_id"],
        provider_name=provider["name"],
    )

    yield datasource

    datasource_utils.safe_delete_datasource(datasource)
    providers_utils.safe_delete_provider(provider_id)


@pytest.fixture
def isolated_provider(providers_utils):
    """Create an isolated copy of the AICE provider so a test
    can change its parameter definition without touching the shared provider
    other tests use. The `repositories` parameter defaults to the GitLab
    project the suite already indexes, since the backend rejects a datasource
    without it ("Toolkit config must include repositories"). Yields the created
    provider's JSON (`id`, `name`, `provided_toolkits`) and deletes the provider
    via the API in teardown.
    """
    payload = providers_utils.provider_request_json()
    payload["name"] = get_random_name()
    payload = provider_payload_with_default_value(
        payload, "repositories", default_repositories_json()
    )

    create_response = providers_utils.send_post_request_to_providers_endpoint(payload)
    provider = create_response.json()

    yield provider

    providers_utils.safe_delete_provider(provider["id"])


@pytest.fixture
def isolated_provider_datasource(isolated_provider, datasource_utils):
    """Create and index a CodeExplorationToolkit datasource through
    `isolated_provider` via the API. The AICE provider needs no
    other datasources, so the datasource is created from name and description
    alone. Yields the indexed datasource and deletes it in
    teardown, before the provider is deleted.

    Indexing a fresh, previously-unindexed provider can take longer than the
    default poll window; `create_code_exploration_datasource` already waits up
    to 1200s for exactly this reason.
    """
    toolkit = next(
        t
        for t in isolated_provider["provided_toolkits"]
        if t["name"] == "CodeExplorationToolkit"
    )
    datasource = datasource_utils.create_code_exploration_datasource(
        toolkit_id=toolkit["toolkit_id"],
        provider_name=isolated_provider["name"],
    )

    yield datasource

    datasource_utils.safe_delete_datasource(datasource)


@pytest.fixture
def managed_integration(integration_utils):
    """Factory fixture for creating global integrations with safe teardown.

    Tracks every integration created via the returned factory callable and
    deletes them in teardown with try/except to tolerate double-deletes (the
    integration may be explicitly deleted inside the test body before teardown
    runs, which is part of some test scenarios).

    Usage::

        def test_something(page, managed_integration, integration_utils):
            integration = managed_integration(
                credential_type=CredentialTypes.CONFLUENCE,
                credentials=CredentialsManager.confluence_credentials(),
            )
            # ... test body ...
            integration_utils.delete_integration(integration)  # explicit mid-test delete
            # teardown safely ignores the double-delete
    """
    created = []

    def _factory(credential_type, credentials):
        integration = integration_utils.create_global_integration(
            credential_type=credential_type,
            credentials=credentials,
        )
        created.append(integration)
        return integration

    yield _factory

    for integration in created:
        try:
            integration_utils.delete_integration(integration)
        except Exception:
            pass
