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

import contextlib
import json
import os
import re
import secrets
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from time import sleep
from typing import List, Optional

import pytest
from filelock import FileLock, Timeout
from hamcrest import assert_that, equal_to, has_item, is_not, not_none
from codemie_sdk import CodeMieClient
from codemie_sdk.models.assistant import (
    ToolKitDetails,
    ToolDetails,
    Context,
    ContextType,
    ToolPermissionsConfig,
)
from codemie_sdk.models.datasource import DataSource
from codemie_sdk.models.llm import ModelStatus
from codemie_sdk.models.mcp_config import MCPConfigUpdateRequest
from codemie_sdk.models.integration import (
    IntegrationType,
    CredentialValues,
    CredentialTypes,
    Integration,
)
from codemie_sdk.models.workflow import WorkflowCreateRequest, WorkflowMode, Workflow
from codemie_test_harness import capability_gate
from codemie_test_harness.tests.utils.categories_utils import CategoriesUtils
from codemie_test_harness.tests.utils.category_usage_utils import (
    CategoryUsageSeeder,
)
from requests import HTTPError

from codemie_test_harness.tests import (
    API_DOMAIN,
    PROJECT,
    TEST_USER,
    VERIFY_SSL,
    autotest_entity_prefix,
)
from codemie_test_harness.tests.test_data.conversation_empty_answer_test_data import (
    ERROR_STATUS,
    empty_answer_retry,
    empty_message_history,
    failed_attachment_only_turn_history,
    failed_earlier_turn_history,
    failed_turn_after_success_history,
    failed_turn_history,
    failed_variant_after_answer_history,
    failed_variant_before_answer_history,
)
from codemie_test_harness.tests.test_data.customer_config_test_data import (
    get_web_search_settings_data,
)
from codemie_test_harness.tests.test_data.file_test_data import file_test_data
from codemie_test_harness.tests.test_data.marketplace_test_data import (
    COMPLETE_CATEGORIES,
)
from codemie_test_harness.tests.test_data.marketplace_thresholds_test_data import (
    MARKETPLACE_THRESHOLDS_COMPONENT_ID,
)
from codemie_test_harness.tests.test_data.fixture_generator import (
    generate_large_text_file,
)
from codemie_test_harness.tests.test_data.google_datasource_test_data import (
    get_google_doc_url,
)
from codemie_test_harness.tests.test_data.scheduler_run_now_test_data import (
    scheduler_credential_values,
)
from codemie_test_harness.tests.utils.admin_budget_utils import AdminBudgetUtils
from codemie_test_harness.tests.utils.manual_budgets import ManualBudgets
from codemie_test_harness.tests.utils.admin_project_budget_utils import (
    AdminProjectBudgetUtils,
)
from codemie_test_harness.tests.utils.admin_utils import AdminUtils
from codemie_test_harness.tests.utils.assistant_utils import AssistantUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name, wait_for_entity
from codemie_test_harness.tests.test_data.projects_test_data import (
    get_project_create_data,
)
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.customer_config_utils import CustomerConfigUtils
from codemie_test_harness.tests.utils.constants import (
    ADO_FIELD_REFERENCE_SKILL_NAME,
    FILES_PATH,
)
from codemie_test_harness.tests.utils.ado_seed import AdoSeed, SeedTestPlan
from codemie_test_harness.tests.utils.ado_utils import AdoUtils
from codemie_test_harness.tests.utils.conversation_utils import ConversationUtils
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.datasource_utils import DataSourceUtils
from codemie_test_harness.tests.utils.env_resolver import (
    EnvironmentResolver,
)
from codemie_test_harness.tests.utils import cleanup_utils
from codemie_test_harness.tests.utils.gitbud_utils import GitBudUtils
from codemie_test_harness.tests.utils.mcp_config_utils import McpConfigUtils
from codemie_test_harness.tests.utils.mcp_linked_assets_utils import McpLinkedAssets
from codemie_test_harness.tests.test_data.mcp_link_test_data import (
    CATALOG_TEST_SERVER_URL,
    catalog_entry_create_request,
)
from codemie_test_harness.tests.utils.gitlab_seed import (
    GITLAB_SEED_FAKE_PNG_UPLOAD,
    GITLAB_SEED_IMAGE_UPLOAD,
    SEED_FAKE_PNG_UPLOAD_NAME,
    SEED_IMAGE_UPLOAD_NAME,
    SeedBranches,
    SeedImageUpload,
    SeedMergeRequest,
    png_bytes_from_image,
)
from codemie_test_harness.tests.utils.github_seed import (
    SeedFile as GitHubSeedFile,
    SeedIssue as GitHubSeedIssue,
)
from codemie_test_harness.tests.utils.github_utils import GitHubUtils
from codemie_test_harness.tests.utils.azure_devops_seed import SeedPullRequest
from codemie_test_harness.tests.utils.azure_devops_utils import AzureDevOpsUtils
from codemie_test_harness.tests.utils.hosted_application_utils import (
    HostedApplicationUtils,
)
from codemie_test_harness.tests.utils.hosted_sharing_utils import HostedPeople
from codemie_test_harness.tests.utils.http_utils import RequestHandler
from codemie_test_harness.tests.utils.integration_utils import IntegrationUtils
from codemie_test_harness.tests.utils.scheduler_utils import SchedulerUtils
from codemie_test_harness.tests.utils.scoped_integration_factory import (
    ScopedIntegrationFactory,
)
from codemie_test_harness.tests.utils.jira_attachment_utils import temporary_issue
from codemie_test_harness.tests.utils.jira_seed import (
    SeedIssue,
    resolve_seeded,
    resolve_shared,
)
from codemie_test_harness.tests.utils.jira_utils import JiraUtils
from codemie_test_harness.tests.utils.llm_model_status_utils import (
    LlmModelStatusUtils,
)
from codemie_test_harness.tests.utils.lite_llm_model_utils import (
    LiteLLMModelUtils,
    add_disposable_model,
    remove_disposable_model,
)
from codemie_test_harness.tests.utils.cloud_seed import (
    SeedAwsBucket,
    SeedAzureResourceGroup,
    SeedGcpBucket,
    SeedKubernetesService,
)
from codemie_test_harness.tests.utils.cloud_utils import (
    AwsUtils,
    AzureUtils,
    GcpUtils,
    KubernetesUtils,
)
from codemie_test_harness.tests.utils.confluence_seed import SeedPage
from codemie_test_harness.tests.utils.confluence_utils import ConfluenceUtils
from codemie_test_harness.tests.utils.servicenow_seed import SeedIncident
from codemie_test_harness.tests.utils.servicenow_utils import ServiceNowUtils
from codemie_test_harness.tests.utils.report_portal_seed import (
    SeedDashboard,
    SeedLaunch,
)
from codemie_test_harness.tests.utils.report_portal_utils import ReportPortalUtils
from codemie_test_harness.tests.utils.xwiki_seed import XWikiSeedPage
from codemie_test_harness.tests.utils.xwiki_utils import XWikiUtils
from codemie_test_harness.tests.utils.influxdb_seed import InfluxDBSeedPoint
from codemie_test_harness.tests.utils.influxdb_utils import InfluxDBUtils
from codemie_test_harness.tests.utils.keycloak_seed import SeedUser as KeycloakSeedUser
from codemie_test_harness.tests.utils.keycloak_utils import KeycloakUtils
from codemie_test_harness.tests.utils.lite_llm_budget_utils import LiteLLMBudgetUtils
from codemie_test_harness.tests.utils.project_budget_groups import ProjectBudgetGroups
from codemie_test_harness.tests.utils.llm_utils import LLMUtils
from codemie_test_harness.tests.utils.local_user_utils import LocalUserUtils
from codemie_test_harness.tests.utils.ordered_users_utils import OrderedUsersBuilder
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    get_user_lifecycle_utils,
    new_logged_in_user,
    user_email,
)
from codemie_test_harness.tests.utils.isolated_user import isolated_user_session
from codemie_test_harness.tests.utils.logger_util import setup_logger
from codemie_test_harness.tests.test_data.marketplace_approval_gate_test_data import (
    CORE_GATE_MINIMUM,
    CRITICAL,
    DESCRIPTION_LENGTH_RULE,
    PENDING_REVIEW,
    VALID_REASON,
    CoreGates,
    build_marketplace_submission,
    build_short_description,
)
from codemie_test_harness.tests.utils.marketplace_management_utils import (
    personal_project_of,
    MarketplaceManagementUtils,
    MarketplaceSubmitter,
    delete_submitter_assistant,
    poll_marketplace_listing,
)
from codemie_test_harness.tests.utils.notification_utils import (
    GmailUtils,
    AzureEmailUtils,
)
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.cli_analytics_api_utils import (
    assert_auditor_without_admin_roles,
    assert_principal_is,
    assert_stored_roles,
    delete_projects_strict,
    wait_until_auditor_effective,
)
from codemie_test_harness.tests.utils.cost_center_budget_projects import (
    CostCenterBudgetProjects,
)
from codemie_test_harness.tests.utils.cost_center_utils import CostCenterUtils
from codemie_test_harness.tests.utils.provider_utils import ProviderUtils
from codemie_test_harness.tests.utils.search_utils import SearchUtils
from codemie_test_harness.tests.utils.similarity_check import SimilarityCheck
from codemie_test_harness.tests.utils.swagger_utils import SwaggerUtils
from codemie_test_harness.tests.utils.user_utils import UserUtils
from codemie_test_harness.tests.utils.webhook_utils import WebhookUtils
from codemie_test_harness.tests.utils.vendor_runtime_utils import VendorRuntimeUtils
from codemie_test_harness.tests.utils.workflow_utils import WorkflowUtils
from codemie_test_harness.tests.utils.workspace_script_utils import (
    parse_file_token,
    upload_text_file,
)
from codemie_test_harness.tests.utils.yaml_utils import (
    WorkflowYamlModel,
    AssistantModel,
    ToolModel,
    StateModel,
    prepare_yaml_content,
)

logger = setup_logger(__name__)


def pg_collation_sort_key(name: str) -> tuple:
    # Replicates PostgreSQL locale-aware collation: alphanumeric chars as primary key;
    # spaces sort after other separators (hyphens, slashes, underscores) via a high-value sentinel.
    primary = re.sub(r"[^a-z0-9]", "", name)
    secondary = name.replace(" ", "￿")
    return (primary, secondary)


def expected_name_order_with_search(
    names: list, search_term: str, reverse: bool
) -> list:
    """Build the expected name sequence when sort_by=NAME is combined with an active search.

    The backend keeps a priority CASE expression in the ORDER BY when
    sort_by=NAME + search are active together.  This splits results into two groups:
      Group 0 — assistants whose *name* contains the search term (title matches), sorted by name.
      Group 1 — assistants that match only in their *description*, also sorted by name.
    Each group is ordered with PostgreSQL locale-aware collation (pg_collation_sort_key).
    The result is NOT a single globally-sorted list.
    """
    term = search_term.lower()
    title_matches = [n for n in names if term in n]
    desc_only = [n for n in names if term not in n]
    return sorted(title_matches, key=pg_collation_sort_key, reverse=reverse) + sorted(
        desc_only, key=pg_collation_sort_key, reverse=reverse
    )


COMMON_ASSISTANT_SYSTEM_PROMPT = """
            You are a helpful integration test assistant.
            If task requires tools triggering ALWAYS do it. Run tool at least once even when you see it may return error.
            If task requires information that is missing in user prompt take it from integration configuration if any.
            
            Carefully analyze tools descriptions and ensure you do not wrap tool query with redundant query object like
            this: 
            {
                "query": {"query": {TOOL ARGS HERE}}
            }
            
        """


def pytest_addoption(parser):
    """Add custom pytest options for UI test configuration."""
    capability_gate.pytest_addoption(parser)
    parser.addoption(
        "--ui-headless",
        action="store_true",
        default=False,
        help="Run UI tests in headless mode (no browser window)",
    )
    parser.addoption(
        "--ui-headed",
        action="store_true",
        default=False,
        help="Run UI tests in headed mode (visible browser window) - overrides --ui-headless",
    )


def pytest_configure(config):
    """Pytest hook that runs before test collection starts.

    This hook loads environment variables from .env file and optionally
    retrieves additional configuration from AWS Parameter Store.
    """
    import platform
    from codemie_test_harness.cli.runner import resolve_tests_path_and_root
    from codemie_test_harness.tests.utils.aws_parameters_store import SecretStoreError
    from codemie_test_harness.tests.utils.env_utils import EnvManager, load_env_file

    # Set timeout method based on OS
    # Windows requires 'thread' method, Unix-like systems can use 'signal'
    config.option.timeout_method = (
        "thread" if platform.system() == "Windows" else "signal"
    )

    # The controller takes a lease for the run; xdist workers inherit its id through the
    # environment (see `marketplace_core_gates`).
    if not hasattr(config, "workerinput"):
        _start_core_gates_lease()

    # Resolve the root directory and .env file path
    _, root_dir = resolve_tests_path_and_root()
    env_file_path = Path(root_dir) / ".env"

    # Load initial .env file (don't override existing environment variables from config).
    load_env_file(env_file_path)

    # Debug: Show which API domain is being used
    api_domain = os.getenv("CODEMIE_API_DOMAIN", "NOT SET")
    print(f"\n{'=' * 60}")
    print(f"[pytest_configure] CODEMIE_API_DOMAIN: {api_domain}")
    print(f"{'=' * 60}\n")

    # Opt-in secret store (HARNESS_SECRET_STORE): a misconfigured or unreachable
    # store stops the run here, before collection.
    try:
        if EnvManager.download_from_secret_store():
            print("[OK] AWS Parameter Store configuration loaded successfully")
    except SecretStoreError as e:
        pytest.exit(str(e), returncode=2)

    # Reads GET /v1/config once; exits with code 2 before any test when it fails.
    capability_gate.FETCHER = _fetch_capabilities
    capability_gate.pytest_configure(config)


def _fetch_capabilities() -> dict[str, bool]:
    """Resolve which runtime feature-flag components are enabled via GET /v1/config.

    A component is enabled only if it is present in the response AND its
    settings.enabled is True. A missing component means disabled.
    """
    api = RequestHandler(API_DOMAIN, get_client().token, VERIFY_SSL)
    response = api.get("/v1/config")
    response.raise_for_status()
    components = response.json()
    if not isinstance(components, list):
        raise TypeError(
            f"GET /v1/config returned unexpected response type: {type(components)!r}"
        )
    return {
        component["id"]: component.get("settings", {}).get("enabled") is True
        for component in components
    }


RETIRED_PARALLEL_MARKER = "not_for_parallel_run"


def pytest_collection_modifyitems(config, items):
    """Fail the run if any test still carries the retired not_for_parallel_run marker.

    Every test runs under -n: a test that changes shared state gets its own users and
    projects (isolated_user, platform_user, project) or shares one worker with the tests
    that touch that state (xdist_group with --dist=loadgroup).
    """
    marked = [
        item.nodeid
        for item in items
        if item.get_closest_marker(RETIRED_PARALLEL_MARKER)
    ]
    if marked:
        raise pytest.UsageError(
            f"@pytest.mark.{RETIRED_PARALLEL_MARKER} is retired; isolate the test with "
            "isolated_user or fresh users/projects, or group it with xdist_group. Marked: "
            + ", ".join(marked)
        )


@pytest.fixture(scope="session")
def large_file_fixture(tmp_path_factory):
    """Path to a generated >100MB text file (never committed).

    Under pytest-xdist each worker generates its own copy, so the file is
    removed after the session to keep temp dirs small.
    """
    path = generate_large_text_file(
        tmp_path_factory.mktemp("large-files") / "large_file.txt"
    )
    yield path
    path.unlink(missing_ok=True)


@pytest.fixture(scope="session")
def client():
    return get_client()


@pytest.fixture(scope="session")
def current_user_id(client):
    """Platform user id of the user the default ``client`` is logged in as."""
    return client.users.about_me().user_id


@pytest.fixture(scope="session")
def resolver_runtime_capabilities(request):
    """Runtime feature-flag components ({id: enabled}) read once from GET /v1/config."""
    return request.config.pluginmanager.get_plugin("capability-gate").capabilities


@pytest.fixture(scope="session")
def regular_client():
    """CodeMieClient authenticated as the plain (no-role) test user.

    Uses AUTH_USERNAME_DEFAULT / AUTH_PASSWORD_DEFAULT — a user without admin,
    auditor, or maintainer flags — so that write-denial parity checks (TC-014)
    correctly reflect what a fully unprivileged user receives.
    """
    return get_client(
        username=CredentialsManager.get_parameter(
            "AUTH_USERNAME_DEFAULT",
            CredentialsManager.get_parameter("AUTH_USERNAME"),
        ),
        password=CredentialsManager.get_parameter(
            "AUTH_PASSWORD_DEFAULT",
            CredentialsManager.get_parameter("AUTH_PASSWORD"),
        ),
    )


@pytest.fixture(scope="session")
def auditor_client():
    """CodeMieClient authenticated as the auditor test user."""
    return get_client(
        username=CredentialsManager.get_parameter("AUDITOR_USERNAME"),
        password=CredentialsManager.get_parameter("AUDITOR_PASSWORD"),
    )


@pytest.fixture(scope="session")
def default_llm(client):
    models = [row for row in client.llms.list() if row.default]
    return models[0]


@pytest.fixture(scope="session")
def sonnet_46_llm(client):
    models = [row for row in client.llms.list() if "claude-sonnet-4-6" in row.base_name]
    return models[0]


@pytest.fixture(scope="session")
def default_embedding_llm(client):
    embeddings_models = client.llms.list_embeddings()
    return embeddings_models[0]


@pytest.fixture(scope="session")
def first_available_llm_label(client):
    models = [row for row in client.llms.list() if row.enabled]
    model = models[0]
    return model.label or model.deployment_name


@pytest.fixture(scope="session")
def available_embedding_model_labels(client):
    models = client.llms.list_embeddings()
    return [m.label or m.deployment_name for m in models]


@pytest.fixture(scope="session")
def similarity_workflow_yaml(default_llm):
    assistant = AssistantModel(
        id="similarity_analysis",
        model=default_llm.base_name,
        system_prompt="""
            You are a similarity analyzer. Your task is to compare two texts and rank their semantic similarity.
            You will receive two texts from user input: text1 and text2.
            Your output should be a JSON object with a single key "similarity_rank" and an integer value from 0 to 100.
            A similarity rank of 0 indicates entirely different meanings and facts,
            A similarity rank of 100 means they are entirely the same.
            IMPORTANT! Output format MUST be an integer number from 0 to 100.
            Do not describe any your thoughts!
        """,
    )
    state = StateModel(
        id="similarity_analysis",
        assistant_id="similarity_analysis",
        task="""
            Compare two texts from user input: text1 and text2 and rank their semantic similarity from 0 to 100.
            A similarity rank of 0 indicates entirely different meanings and facts,
            A similarity rank of 100 means they are entirely the same.
            IMPORTANT! Output format MUST be an integer number from 0 to 100.
            Do not describe any your thoughts!
        """,
        output_schema="""
              ```json
              {
                "similarity_rank": "..."
              }
            """,
    )

    workflow_yaml = WorkflowYamlModel(
        assistants=[assistant],
        states=[state],
    )

    return prepare_yaml_content(workflow_yaml.model_dump(exclude_none=True))


@pytest.fixture(scope="session")
def similarity_check(client, similarity_workflow_yaml, workflow_utils):
    workflow_name = get_random_name()
    create_request = WorkflowCreateRequest(
        name=workflow_name,
        description="Similarity expert",
        project=PROJECT,
        yaml_config=similarity_workflow_yaml,
        mode=WorkflowMode.SEQUENTIAL,
        shared=False,
    )
    client.workflows.create_workflow(create_request)
    similarity_workflow = wait_for_entity(
        lambda: client.workflows.list(per_page=50),
        entity_name=workflow_name,
    )
    yield SimilarityCheck(client, similarity_workflow.id)
    if similarity_workflow:
        try:
            workflow_utils.delete_workflow(similarity_workflow)
        except Exception as e:
            logger.warning(f"Failed to delete workflow {similarity_workflow.id}: {e}")


@pytest.fixture(scope="session")
def integration_utils(client):
    return IntegrationUtils(client)


@pytest.fixture(scope="session")
def datasource_utils(client):
    return DataSourceUtils(client)


@pytest.fixture(scope="session")
def scheduler_utils(client):
    """Scheduler and scheduler-run helpers of the harness account."""
    return SchedulerUtils(client)


@pytest.fixture
def created_datasources(datasource_utils):
    """List collecting datasources a test creates in its body; deleted after the test, also when it fails."""
    datasources = []
    yield datasources
    for datasource in reversed(datasources):
        datasource_utils.safe_delete_datasource(datasource)


@pytest.fixture(scope="session")
def assistant_utils(client):
    return AssistantUtils(client)


@pytest.fixture(scope="session")
def customer_config_utils(client):
    return CustomerConfigUtils(client)


@pytest.fixture(scope="session")
def workflow_utils(client):
    return WorkflowUtils(client)


@pytest.fixture(scope="module")
def create_script_workflow(workflow_utils):
    """Factory ``(tools, states, assistants=None) -> workflow``; every workflow is deleted at module end."""
    created = []

    def _create(tools, states, assistants=None):
        workflow_yaml = WorkflowYamlModel(
            enable_summarization_node=False,
            tools=tools,
            assistants=assistants or [],
            states=states,
        )
        workflow = workflow_utils.create_workflow(
            workflow_name=get_random_name(),
            workflow_type=WorkflowMode.SEQUENTIAL,
            shared=True,
            workflow_yaml=prepare_yaml_content(
                workflow_yaml.model_dump(exclude_none=True)
            ),
        )
        created.append(workflow)
        return workflow

    yield _create
    for workflow in created:
        try:
            workflow_utils.delete_workflow(workflow)
        except Exception as e:
            logger.warning(f"Failed to delete workflow {workflow.id}: {e}")


@pytest.fixture
def workflow_cleanup(workflow_utils):
    """Yield a list for registering created Workflow objects; deletes all on teardown.

    For tests that call ``workflow_utils.create_workflow()`` directly instead of using the
    ``workflow`` factory: append the result right after creating it.
    """
    created = []
    yield created
    for wf in created:
        try:
            workflow_utils.delete_workflow(wf)
        except Exception as e:
            logger.warning(f"Failed to delete workflow {wf.id}: {e}")


@pytest.fixture(scope="session")
def jira_user_integration(client):
    """One USER-type Jira integration of the running user, shared by all tests of the run.

    A single integration for the whole run keeps tests that run side by side from deleting the
    integration another test is calling through."""
    integration_utils = IntegrationUtils(client)
    integration = integration_utils.create_user_integration(
        CredentialTypes.JIRA, CredentialsManager.jira_credentials()
    )
    yield integration
    integration_utils.delete_integration(integration)


@pytest.fixture
def publish_workflow_as_global(workflow_utils):
    """Factory ``(workflow_id, categories=None) -> dict``; publishes a workflow to the
    marketplace, which is the only way the public API sets ``is_global=True``.

    Unpublishes every workflow it published at teardown, so ``is_global`` reverts even
    when the test fails.
    """
    published_ids: list[str] = []

    def _publish(workflow_id: str, categories: Optional[list[str]] = None) -> dict:
        response = workflow_utils.publish_workflow_to_marketplace(
            workflow_id, categories or [COMPLETE_CATEGORIES]
        )
        published_ids.append(workflow_id)
        return response

    yield _publish
    for workflow_id in published_ids:
        try:
            workflow_utils.unpublish_workflow_from_marketplace(workflow_id)
        except Exception as e:
            logger.warning(f"Failed to unpublish workflow {workflow_id}: {e}")


@pytest.fixture(scope="session")
def mcp_config_utils(client):
    return McpConfigUtils(client)


@pytest.fixture
def catalog_mcp_config(client):
    """Factory: a public, active catalog MCP config used as an mcp_servers link target.

    Deletes every config it created on teardown, unless the test already deleted it
    (e.g. to simulate a dead ``mcp_config_id``; that 404 is ignored). Any other failed
    delete fails the teardown, so an orphaned config is reported.
    """
    created = []

    def _create(
        name=None,
        is_public=True,
        is_active=True,
        url=CATALOG_TEST_SERVER_URL,
        server_config=None,
    ):
        # server_config (an MCPServerConfigData) replaces the url-only config, e.g. a
        # stdio server from catalog_stdio_config().
        config = client.mcp_configs.create(
            catalog_entry_create_request(
                name=name, is_public=is_public, url=url, config=server_config
            )
        )
        created.append(config)
        # Create stores is_public=True whatever the request says; update applies it.
        flags = {}
        if not is_public:
            flags["is_public"] = False
        if not is_active:
            flags["is_active"] = False
        if flags:
            config = client.mcp_configs.update(
                config.id, MCPConfigUpdateRequest(**flags)
            )
            created[-1] = config
        return config

    yield _create

    failures = []
    for config in created:
        try:
            client.mcp_configs.delete(config.id)
        except HTTPError as e:
            # Already deleted by the test; anything else (a 409 from an asset still
            # linking it) leaves an orphaned config behind and must be seen.
            if e.response is None or e.response.status_code != 404:
                failures.append(f"{config.id}: {e}")
    if failures:
        raise AssertionError(
            "Catalogue MCP configs left behind: " + "; ".join(failures)
        )


@pytest.fixture
def mcp_linked_assets(catalog_mcp_config, client, default_llm):
    """Factory for assistants, skills and workflows carrying MCP server entries.

    Depends on ``catalog_mcp_config`` so its teardown (deleting every asset it created)
    runs before the configs are deleted: a config an enabled entry still uses cannot be
    deleted. Assets created with another user's client are deleted by that client, or by
    the default client once the user is gone, so fixture order does not matter; an asset
    neither can delete fails the teardown.
    """
    assets = McpLinkedAssets(client, default_llm.base_name)
    yield assets
    assets.cleanup()


@pytest.fixture(scope="session")
def providers_utils(client):
    utils = ProviderUtils(client)
    yield utils
    utils.cleanup_test_providers(f"autotest-{autotest_entity_prefix}")


@pytest.fixture(scope="session")
def git_utils():
    """Create GitBudUtils instance"""
    return GitBudUtils(
        url=CredentialsManager.get_parameter("GITLAB_URL"),
        token=CredentialsManager.get_parameter("GITLAB_TOKEN"),
        project_id=CredentialsManager.get_parameter("GITLAB_PROJECT_ID"),
    )


@pytest.fixture(scope="session")
def search_utils(client):
    return SearchUtils(client)


@pytest.fixture(scope="session")
def admin_utils(client):
    """Create AdminUtils instance for managing applications/projects"""
    return AdminUtils(client)


@pytest.fixture(scope="session")
def admin_project_budget_utils(client):
    return AdminProjectBudgetUtils(client)


@pytest.fixture(scope="session")
def admin_budget_utils(client):
    return AdminBudgetUtils(client)


@pytest.fixture(scope="session")
def lite_llm_budget_utils():
    """Session-scoped LiteLLM budget helper for customer teardown."""
    return LiteLLMBudgetUtils()


@pytest.fixture(scope="function")
def project_budget_groups(admin_project_budget_utils, lite_llm_budget_utils):
    """Creates project budget groups; deletes the remaining ones and their LiteLLM objects on teardown."""
    groups = ProjectBudgetGroups(admin_project_budget_utils, lite_llm_budget_utils)
    yield groups
    groups.cleanup()


@pytest.fixture
def raw_skill(skill_utils):
    """Factory: create skills via utils with auto-cleanup.

    Tracks every skill created during the test and deletes all of them on
    teardown. A 404 on deletion (entity already gone) is silently ignored.
    """
    created_ids = []

    def _create(
        enabled_builtin_subagents=None, name=None, content=None, description=None
    ):
        name = (name or get_random_name()).replace("_", "-")
        skill, _ = skill_utils.send_create_skill_request(
            skill_name=name,
            description=description,
            content=content,
            enabled_builtin_subagents=enabled_builtin_subagents,
        )
        created_ids.append(skill.id)
        return skill

    yield _create

    for skill_id in created_ids:
        try:
            skill_utils.delete_skill_by_id(skill_id)
        except Exception as e:
            logger.warning(f"Failed to delete skill {skill_id}: {e}")


@pytest.fixture
def created_skill_ids(skill_utils):
    """List collecting ids of skills a test created outside the `skill` factory; deleted after."""
    ids = []
    yield ids
    for skill_id in ids:
        try:
            skill_utils.delete_skill_by_id(skill_id)
        except Exception as e:
            logger.warning(f"Failed to delete skill {skill_id}: {e}")


@pytest.fixture
def raw_assistant(assistant_utils, skill_utils, default_llm):
    """Factory: create minimal assistants directly via send_create_assistant_request
    (bypassing the wait_for_entity round-trip the `assistant` factory does), with
    auto-cleanup and optional skill attachment.

    Tracks every assistant created during the test and deletes all of them on
    teardown. A 404 on deletion (entity already gone) is silently ignored.
    """
    created_ids = []

    def _create(
        enabled_builtin_subagents=None,
        name=None,
        system_prompt="Test assistant",
        sub_assistant_ids=None,
        description="Integration test assistant",
        skill_id=None,
    ):
        name = (name or get_random_name()).replace("_", "-")
        response, _ = assistant_utils.send_create_assistant_request(
            llm_model_type=default_llm.base_name,
            assistant_name=name,
            slug=name,
            description=description,
            shared=False,
            system_prompt=system_prompt,
            assistant_ids=sub_assistant_ids or [],
            enabled_builtin_subagents=enabled_builtin_subagents or [],
        )
        asst_id = response.assistant_id
        created_ids.append(asst_id)
        assert_that(
            asst_id, not_none(), f"No assistant ID in creation response: {response}"
        )
        if skill_id:
            skill_utils.attach_skill_to_assistant(asst_id, skill_id)
        sleep(1)
        return asst_id

    yield _create

    for asst_id in created_ids:
        try:
            assistant_utils.delete_assistant_by_id(asst_id)
        except Exception as e:
            logger.warning(f"Failed to delete assistant {asst_id}: {e}")


@pytest.fixture
def ado_work_item_ids_to_cleanup():
    """Yield a list for registering work item IDs; deletes all on teardown."""
    ids_to_delete = []
    yield ids_to_delete
    for item_id in ids_to_delete:
        try:
            AdoUtils().delete_work_item(item_id)
        except Exception as e:
            logger.warning(f"Failed to delete ADO work item {item_id}: {e}")


@pytest.fixture
def confluence_page_cleanup():
    """Yield a list for registering distinctive title fragments (e.g. the
    random name baked into a page title by a test); deletes any Confluence
    page (Server or Cloud) whose title contains one of them on teardown.
    Used by tests that create a page via a raw generic-tool call, where no
    page ID is ever returned to the test itself.
    """
    title_fragments = []
    yield title_fragments
    for fragment in title_fragments:
        try:
            cleanup_utils.delete_confluence_pages(title_contains=fragment)
        except Exception as e:
            logger.warning(
                f"Failed to delete Confluence pages matching '{fragment}': {e}"
            )


@pytest.fixture
def cleanup_cloned_assistants(assistant_utils):
    """Collect cloned assistants created during a test and delete them on
    teardown. API-created clones (which return an object) can be appended
    as the assistant object itself; UI-created clones (which don't return
    one) can be appended as just the name string.
    """
    cloned = []
    yield cloned
    for item in cloned:
        try:
            if isinstance(item, str):
                assistant_utils.delete_assistant(
                    assistant_utils.get_assistant_by_name(item)
                )
            else:
                assistant_utils.delete_assistant_by_id(item.id)
        except Exception as e:
            logger.warning(f"Failed to delete cloned assistant {item}: {e}")


_WEB_SEARCH_COMPONENT_ID = "features:webSearch"


@pytest.fixture(scope="function")
def web_search_disabled(customer_config_utils):
    """Force features:webSearch to enabled=False for the duration of the test,
    then reset back to the YAML default in teardown."""
    customer_config_utils.save_setting(
        _WEB_SEARCH_COMPONENT_ID,
        get_web_search_settings_data(enabled=False).as_settings,
    )
    yield
    try:
        customer_config_utils.reset_setting(_WEB_SEARCH_COMPONENT_ID)
    except Exception as e:
        logger.warning(f"Failed to reset {_WEB_SEARCH_COMPONENT_ID} setting: {e}")


@pytest.fixture(scope="function")
def clean_marketplace_thresholds(customer_config_utils):
    """Guarantee no marketplaceThresholds override exists before the test and
    reset it again in teardown (the reset is idempotent)."""
    customer_config_utils.reset_setting(MARKETPLACE_THRESHOLDS_COMPONENT_ID)
    yield
    try:
        customer_config_utils.reset_setting(MARKETPLACE_THRESHOLDS_COMPONENT_ID)
    except Exception as e:
        logger.warning(
            f"Failed to reset {MARKETPLACE_THRESHOLDS_COMPONENT_ID} setting: {e}"
        )


@pytest.fixture(scope="session")
def categories_utils(client):
    return CategoriesUtils(client)


@pytest.fixture(scope="session", autouse=True)
def ensure_test_project(admin_utils):
    """Ensure the test project exists before running tests"""
    logger.info(f"Ensuring test project '{PROJECT}' exists...")
    filtered_projects = admin_utils.list_projects(PROJECT)
    if PROJECT not in filtered_projects:
        admin_utils.create_project(PROJECT)
        logger.info(f"Created test project '{PROJECT}'.")
    logger.info(f"Test project '{PROJECT}' is ready.")


@pytest.fixture(scope="session")
def keycloak_utils(client):
    """Session-scoped user-lifecycle helper, chosen by domain: LocalUserUtils on
    localhost and OSS standalone (local IdP), KeycloakUtils elsewhere."""
    return get_user_lifecycle_utils(client)


@pytest.fixture
def hosted_people(keycloak_utils, admin_utils, user_utils, project_utils):
    """Users and shared projects for a hosted-application test, API or UI, removed after it.

    Each user keeps its password, so a browser can sign in as them; see ``HostedPeople``.
    """
    with contextlib.ExitStack() as cleanup:
        yield HostedPeople(
            cleanup, keycloak_utils, admin_utils, user_utils, project_utils
        )


HOSTED_CATEGORY_COUNT = 3


@pytest.fixture
def hosted_categories(client):
    """Three categories the platform already has, with plain names; the tests never change them.

    Skips the test when the platform holds fewer than three such categories.
    """
    categories = HostedApplicationUtils(client).plain_categories(HOSTED_CATEGORY_COUNT)
    if len(categories) < HOSTED_CATEGORY_COUNT:
        pytest.skip(
            f"the platform has fewer than {HOSTED_CATEGORY_COUNT} categories with plain names"
        )
    return categories


@pytest.fixture
def hosted_temp_category(categories_utils):
    """Factory: create a category for the test; it is deleted after the test.

    Category creation and deletion need an administrator, which the session client is. A category
    an application still carries cannot be deleted, so the test removes those applications first.
    """
    created = []

    def create():
        category = categories_utils.create_category()
        created.append(category.id)
        return category

    yield create
    for category_id in created:
        try:
            categories_utils.delete_category(category_id)
        except Exception as error:
            logger.warning(f"Failed to delete category {category_id}: {error}")


@pytest.fixture
def category_usage(
    categories_utils, assistant_utils, workflow_utils, hosted_people, default_llm
):
    """Categories created for the test and the items that use them; see ``CategoryUsageSeeder``.

    After the test the items are unpublished and deleted, then the categories. Category creation
    and deletion need an administrator, which the session client is; hosted apps belong to a
    fresh plain user from ``hosted_people``, removed after this fixture's cleanup.
    """
    seeder = CategoryUsageSeeder(
        categories_utils, assistant_utils, workflow_utils, hosted_people, default_llm
    )
    yield seeder
    seeder.cleanup()


# Role fixtures. Each yields a LoggedInUser (email, password, user_id, client) of a fresh
# user, created through keycloak_utils (local IdP or Keycloak, by domain) and deleted after
# the test. A test that needs two users of one role takes the second_* fixture as well.


@pytest.fixture
def platform_user(keycloak_utils, user_utils):
    """User with no platform role and no project beyond their own personal project."""
    with new_logged_in_user(
        keycloak_utils, user_email("member"), admin=False, admin_users=user_utils
    ) as user:
        yield user


@pytest.fixture
def second_platform_user(keycloak_utils):
    """A second platform_user, for tests that need two distinct ones."""
    with new_logged_in_user(keycloak_utils, user_email("extra"), admin=False) as user:
        yield user


@pytest.fixture
def admin_user(keycloak_utils, user_utils):
    """User with the platform admin role (not maintainer)."""
    with new_logged_in_user(keycloak_utils, user_email("admin"), admin=True) as user:
        user_utils.update_admin_user(user.user_id, is_admin=True)
        yield user


@pytest.fixture
def maintainer_user(keycloak_utils, user_utils):
    """User with the maintainer flag only; the backend stores is_admin as true for it."""
    with new_logged_in_user(
        keycloak_utils, user_email("maintainer"), admin=False
    ) as user:
        user_utils.update_admin_user(user.user_id, is_maintainer=True)
        UserUtils(user.client).wait_until_user_management_effective()
        yield user


@pytest.fixture(scope="module")
def auditor_user(keycloak_utils, user_utils):
    """User with the auditor flag only, shared within a module (and xdist worker).

    Used for read and denial checks; a test may assign it to its own project and remove it
    again. One per module avoids creating a user per parametrized case.
    """
    with new_logged_in_user(
        keycloak_utils, user_email("cliauditor"), admin=False
    ) as user:
        user_utils.update_admin_user(user.user_id, is_auditor=True)
        wait_until_auditor_effective(user.client)
        yield user


@pytest.fixture
def project_admin_user(keycloak_utils, user_utils, default_project_member):
    """platform_user made project admin of default_project_member's first project."""
    with new_logged_in_user(
        keycloak_utils, user_email("projadmin"), admin=False
    ) as user:
        user_utils.assign_user_to_project(
            user.user_id, default_project_member.project_a, is_project_admin=True
        )
        yield user


@pytest.fixture
def fresh_project_admin_client(project_admin_user):
    """A fresh login of project_admin_user, made after the project admin role was assigned.

    The client of the fixture itself logged in before the assignment, so a backend that caches
    the administered projects per token may still hold an empty list for it.
    """
    return get_client(
        username=project_admin_user.email, password=project_admin_user.password
    )


@pytest.fixture
def scoped_integrations():
    """Factory for user and project integrations created as any client; deleted after the test."""
    factory = ScopedIntegrationFactory()
    yield factory
    factory.delete_all()


@pytest.fixture
def personal_scheduler(integration_utils, scoped_integrations):
    """Factory: a USER scheduler of the harness account in the default project.

    It shows in the Schedulers list, at All and User scope, and is deleted after the test.
    The arguments are those of ``scheduler_credential_values``.
    """

    def _create(resource_type, resource_id, prompt=None, **credentials):
        return scoped_integrations.create(
            integration_utils,
            IntegrationType.USER,
            PROJECT,
            get_random_name(),
            credential_type=CredentialTypes.SCHEDULER,
            credential_values=scheduler_credential_values(
                resource_type, resource_id, prompt, **credentials
            ),
        )

    return _create


@pytest.fixture
def mixed_case_personal_user(keycloak_utils):
    """Function-scoped user whose email contains uppercase letters; deleted after each test.

    Built with the same helper as `disposable_user` (keycloak_utils.create_test_user) and
    logged in once (about_me), so the personal project is created under the application's
    real (mixed-case) name rather than a lowercase orphan.
    """
    uid = secrets.token_hex(4)
    email = f"AutoTest.Mixed.{uid}@Email.com"
    password = keycloak_utils.create_test_user(email=email, project_name=email)
    try:
        user_client = get_client(username=email, password=password)
        user_id = user_client.users.about_me().user_id
    except Exception:
        try:
            keycloak_utils.delete_user(email)
        except Exception as e:
            logger.warning(f"Failed to delete user {email} after setup failure: {e}")
        raise
    yield email, user_id, user_client
    try:
        keycloak_utils.delete_user(email)
    except Exception as e:
        logger.warning(f"Failed to delete user {email}: {e}")


@pytest.fixture
def new_user_id_factory(user_utils):
    """Factory for a fresh id to remap a disposable user onto.

    A remap rewrites the row's own id, so the Keycloak-side cleanup `admin_user`
    performs (by email, against the IDP) no longer reaches the backend row by its
    original id. The SDK has no admin delete-user call, only deactivate, so this
    factory best-effort deactivates the backend row at each id it handed out, after
    the test; the row itself, and the original email it still carries, are left
    behind in the backend permanently.
    """
    issued_ids = []

    def _issue():
        new_id = f"autotest-remap-{secrets.token_hex(6)}"
        issued_ids.append(new_id)
        return new_id

    yield _issue
    for issued_id in issued_ids:
        try:
            user_utils.deactivate_user(issued_id)
        except Exception as e:
            logger.warning(f"Failed to deactivate remapped user {issued_id}: {e}")


@pytest.fixture
def ordered_users(client, user_utils):
    """Factory: create the users of an OrderScenario with a per-run search token.

    Works on local-auth stands (admin API) and identity-provider stands (auth server plus a
    first login). Returns an OrderedUsers: the search token and the created users in their
    expected order. The users are removed after the test.
    """
    builder = OrderedUsersBuilder(client, user_utils)
    yield builder.create
    builder.delete_all()


@pytest.fixture(scope="session")
def user_utils(client):
    return UserUtils(client)


@pytest.fixture(scope="session")
def project_utils(client):
    return ProjectUtils(client)


@dataclass
class DefaultProjectMember:
    email: str
    user_id: str
    client: CodeMieClient
    personal_project: str
    project_a: str
    project_b: str


def _delete_projects_with_members(project_utils, project_names):
    for name in project_names:
        try:
            project_utils.delete_project_with_all_members(name)
        except Exception as e:
            logger.warning(f"Failed to delete project {name}: {e}")


@pytest.fixture
def default_project_member(
    request, platform_user, admin_utils, project_utils, user_utils
):
    """Plain user (no platform role) who owns a personal project and is a member of two extra projects."""
    email, user_id, member_client = (
        platform_user.email,
        platform_user.user_id,
        platform_user.client,
    )
    project_names = []
    request.addfinalizer(
        lambda: _delete_projects_with_members(project_utils, project_names)
    )
    for _ in range(2):
        name = get_random_name()
        admin_utils.create_project(name)
        project_names.append(name)
        user_utils.assign_user_to_project(user_id, name)
    return DefaultProjectMember(
        email=email,
        user_id=user_id,
        client=member_client,
        personal_project=email,
        project_a=project_names[0],
        project_b=project_names[1],
    )


@pytest.fixture
def admin_client(admin_user):
    """admin_user's client, once the role is active on all replicas."""
    UserUtils(admin_user.client).wait_until_user_management_effective()
    return admin_user.client


@pytest.fixture
def maintainer_client(maintainer_user):
    """A fresh login of maintainer_user, made after the maintainer flag is set."""
    return get_client(username=maintainer_user.email, password=maintainer_user.password)


@pytest.fixture
def orphaned_creator_budget(keycloak_utils, user_utils, client, manual_budgets):
    """Platform budget whose creator's backend record is deleted right after creation.
    The budget is deleted after the test (as the maintainer behind ``manual_budgets``, since
    its creator is gone).

    AC-7/AC-13: ``created_by`` keeps the (now unresolvable) id, so every endpoint that
    returns ``created_by_name`` must come back falsy with no error. Deleting only the
    identity-provider account is not enough — ``resolve_creator_names`` reads the backend's
    own user table (``user_repository.aget_users_by_ids`` filters ``deleted_at IS NOT
    NULL``), so the backend record is removed the same way ``LocalUserUtils.delete_user_by_id``
    does; a Keycloak-only deletion was confirmed live to still show the creator's name.
    The creator needs the maintainer flag to create a budget at all (``maintainer_access_only``
    on ``POST /v1/admin/budgets``; a plain admin test user gets 403, confirmed live).
    """
    uid = secrets.token_hex(4)
    with new_logged_in_user(
        keycloak_utils,
        f"autotest_orphan_{uid}@email.com",
        admin=False,
        test_budgets=False,
    ) as user:
        try:
            user_utils.update_admin_user(user.user_id, is_maintainer=True)
            UserUtils(user.client).wait_until_user_management_effective()
            budget_id = get_random_name()
            AdminBudgetUtils(user.client).create_budget(budget_id, "platform")
            manual_budgets.track(budget_id)
        finally:
            # The backend row goes first; leaving the block then removes the auth-server user.
            LocalUserUtils(client).delete_user_by_id(user.user_id)
    return budget_id


@pytest.fixture
def manual_budgets(maintainer_client, lite_llm_budget_utils):
    """The test's `ManualBudgets`: manual platform budgets created as the maintainer (only a
    maintainer creates and deletes budgets) and the users assigned to them.

    `manual_budget`, `assign_budget_user` and `manual_budget_factory` share it. The teardown
    unassigns the users, deletes each budget in CodeMie when the test has not (a 404 or 409
    is expected then) and removes any LiteLLM leftover, every step even when one fails.
    """
    budgets = ManualBudgets(AdminBudgetUtils(maintainer_client), lite_llm_budget_utils)
    yield budgets
    budgets.cleanup()


@pytest.fixture
def manual_budget(manual_budgets):
    """A manually created platform budget with no assigned users, owned by the maintainer.

    Returns the created budget (``budget_id``, ``name``, ...); ``manual_budgets`` removes it.
    """
    return manual_budgets.create()


@pytest.fixture
def assign_budget_user(manual_budget, manual_budgets):
    """Factory ``(user_id)``: assigns the user to ``manual_budget`` as their platform budget.

    The assignments are removed before the budget is, whether or not the user still exists.
    """

    def _assign(user_id: str):
        manual_budgets.assign(manual_budget["budget_id"], user_id)

    return _assign


@pytest.fixture
def manual_budget_factory(manual_budgets):
    """Factory ``(*user_ids)``: one more manual platform budget owned by the maintainer, with
    the given users assigned to it as their platform budget; returns the created budget.

    For tests that need budgets besides ``manual_budget`` (an empty one next to an assigned
    one, a second budget to switch a filter to). ``manual_budgets`` removes them.
    """
    return manual_budgets.create


@pytest.fixture
def project_admin_client(project_admin_user):
    """project_admin_user's client."""
    return project_admin_user.client


@pytest.fixture
def unrelated_client(keycloak_utils):
    """Fresh plain user with no project membership beyond their own personal project."""
    with new_logged_in_user(
        keycloak_utils, user_email("unrelated"), admin=False
    ) as user:
        yield user.client


def _module_user_client(
    keycloak_utils, user_utils, admin_utils, project_utils, label, **role
):
    """Generator body of the module-scoped sender fixtures: optional global role, deleted at the end."""
    with new_logged_in_user(keycloak_utils, user_email(label), admin=False) as user:
        if role:
            user_utils.update_admin_user(user.user_id, **role)
            UserUtils(user.client).wait_until_user_management_effective(
                changed_at=time.monotonic()
            )
            # The probe patches a project of its own, never one that already exists on the stand.
            probe = get_project_create_data()["name"]
            admin_utils.create_project(probe)
            try:
                ProjectUtils(user.client).wait_until_cli_analytics_setting_writable(
                    probe
                )
            finally:
                delete_projects_strict(project_utils, [probe])
        yield user.client


@pytest.fixture(scope="module")
def gate_admin_client(keycloak_utils, user_utils, admin_utils, project_utils):
    """Module-scoped global admin (ingest senders must outlive a single test)."""
    yield from _module_user_client(
        keycloak_utils,
        user_utils,
        admin_utils,
        project_utils,
        "gateadmin",
        is_admin=True,
    )


@pytest.fixture(scope="module")
def gate_maintainer_client(keycloak_utils, user_utils, admin_utils, project_utils):
    """Module-scoped user with the maintainer flag only."""
    yield from _module_user_client(
        keycloak_utils,
        user_utils,
        admin_utils,
        project_utils,
        "gatemaint",
        is_maintainer=True,
    )


@pytest.fixture(scope="module")
def gate_member_client(keycloak_utils, user_utils, admin_utils, project_utils):
    """Module-scoped plain user (MB); gate_projects makes it a member of p_on and p_off."""
    yield from _module_user_client(
        keycloak_utils, user_utils, admin_utils, project_utils, "gatemember"
    )


@pytest.fixture(scope="module")
def gate_outsider_client(keycloak_utils, user_utils, admin_utils, project_utils):
    """Module-scoped plain user with no membership in any gate project (NR)."""
    yield from _module_user_client(
        keycloak_utils, user_utils, admin_utils, project_utils, "gateoutsider"
    )


@pytest.fixture
def verified_maintainer_client(maintainer_user, user_utils):
    """Client of a user provisioned for this test through `create_platform_user` and promoted
    ONLY to maintainer (see `maintainer_user`), never a pre-existing manual account.
    Asserts the principal and the stored roles. Only the maintainer flag is set by the test; the
    backend's role normalization (UserManagementService._normalize_role_updates: a maintainer
    update sets is_admin to true, "maintainer implies admin") stores is_admin as true, so that is
    the expected stored state, not a second promotion."""
    client = get_client(
        username=maintainer_user.email, password=maintainer_user.password
    )
    assert_principal_is(client, maintainer_user.email)
    assert_stored_roles(
        user_utils, client.users.about_me().user_id, is_maintainer=True, is_admin=True
    )
    return client


@pytest.fixture(scope="module")
def verified_auditor_client(auditor_user):
    """Verified client of the freshly provisioned auditor, never a shared configured user."""
    client = get_client(username=auditor_user.email, password=auditor_user.password)
    assert_principal_is(client, auditor_user.email, not_admin=True)
    assert_auditor_without_admin_roles(client)
    return client


@pytest.fixture(scope="module")
def isolated_user(keycloak_utils, user_utils, project_utils):
    """A fresh platform admin who created two projects of its own (tests/utils/isolated_user.py).

    For tests that act as a user and change or read that user's own state: chats, workflow
    runs, "delete all my conversations", per-user analytics totals. Shared by the tests of one
    module on one xdist worker; each worker that runs the module creates its own user. Grants
    a platform role through the harness account, so a test that takes it is never
    prod_regression.
    """
    with isolated_user_session(keycloak_utils, user_utils, project_utils) as user:
        yield user


@pytest.fixture
def isolated_assistant(isolated_user, default_llm):
    """Factory: an assistant of isolated_user; every one is deleted after the test.

    Takes the keyword arguments of AssistantUtils.create_assistant. The model defaults to
    default_llm and the project to isolated_user.project_a.
    """
    created = []

    def _create(**kwargs):
        kwargs.setdefault("llm_model_type", default_llm.base_name)
        kwargs.setdefault("project_name", isolated_user.project_a)
        created_assistant = isolated_user.assistant_utils.create_assistant(**kwargs)
        created.append(created_assistant)
        return created_assistant

    yield _create
    for created_assistant in created:
        try:
            isolated_user.assistant_utils.delete_assistant(created_assistant)
        except Exception as e:
            logger.warning(f"Failed to delete assistant {created_assistant.id}: {e}")


@pytest.fixture
def isolated_conversation(isolated_user):
    """Factory ``(assistant_id) -> conversation id`` of isolated_user; every one is deleted
    after the test.

    Take it after ``isolated_assistant`` so the conversation is deleted before its assistant.
    """
    created = []

    def _create(assistant_id: str) -> str:
        conversation_id = isolated_user.conversation_utils.create_conversation(
            initial_assistant_id=assistant_id, folder=""
        ).get("id")
        created.append(conversation_id)
        return conversation_id

    yield _create
    for conversation_id in created:
        try:
            isolated_user.conversation_utils.delete_conversation(conversation_id)
        except Exception as e:
            logger.warning(f"Failed to delete conversation {conversation_id}: {e}")


@pytest.fixture
def isolated_integration(isolated_user):
    """Factory: an integration of isolated_user; every one is deleted after the test.

    Takes the arguments of general_integration. The project defaults to
    isolated_user.project_a. A test may delete an integration itself; its teardown then
    ignores the 404.
    """
    created = []

    def _create(
        integration_type: IntegrationType,
        credential_type: CredentialTypes,
        credential_values: List[CredentialValues],
        integration_alias: str = None,
        project_name: str = None,
        is_global: bool = False,
    ):
        integration = isolated_user.integration_utils.create_integration(
            setting_type=integration_type,
            credential_type=credential_type,
            credential_values=credential_values,
            integration_alias=integration_alias,
            project_name=project_name or isolated_user.project_a,
            is_global=is_global,
        )
        created.append(integration)
        return integration

    yield _create
    for integration in created:
        try:
            isolated_user.integration_utils.delete_integration_if_exists(integration)
        except Exception as e:
            logger.warning(f"Failed to delete integration {integration.id}: {e}")


@pytest.fixture
def isolated_datasources(isolated_user):
    """List collecting datasources isolated_user creates in a test body; deleted after the test, also when it fails."""
    datasources = []
    yield datasources
    for datasource in reversed(datasources):
        isolated_user.datasource_utils.safe_delete_datasource(datasource)


@pytest.fixture
def isolated_tool_assistant(isolated_assistant):
    """Factory: an assistant of isolated_user with one tool.

    The tool resolves its integration in the platform's default order (user, global,
    project), which the default-integration tests check, unless settings pins one on the
    toolkit and the tool. context is one Context or a list of them, for example
    code_context(datasource); a list gives the assistant several data sources, in that
    order. The project defaults to isolated_user.project_a.

    Create the integration the tool resolves BEFORE calling the factory: the platform
    refuses to create a tool assistant whose integration does not resolve yet (it answers
    without an assistant_id and create_assistant then times out).
    """

    def _create(toolkit, tool_name, context=None, project_name=None, settings=None):
        if not context:
            contexts = []
        elif isinstance(context, (list, tuple)):
            contexts = list(context)
        else:
            contexts = [context]
        kwargs = {
            "toolkits": [
                ToolKitDetails(
                    toolkit=toolkit,
                    tools=[ToolDetails(name=tool_name, settings=settings)],
                    settings=settings,
                )
            ],
            "context": contexts,
            "system_prompt": COMMON_ASSISTANT_SYSTEM_PROMPT,
        }
        if project_name:
            kwargs["project_name"] = project_name
        return isolated_assistant(**kwargs)

    return _create


@pytest.fixture
def isolated_workflow(isolated_user):
    """Factory: a one-state workflow of isolated_user, the counterpart of workflow.

    Created in isolated_user.project_a unless project_name is given; every workflow is
    deleted after the test.
    """
    created_workflows = []
    yield _sequential_workflow_factory(
        isolated_user.workflow_utils, created_workflows, isolated_user.project_a
    )
    _delete_workflows(isolated_user.workflow_utils, created_workflows)


@pytest.fixture
def isolated_workflow_with_virtual_assistant(isolated_workflow, default_llm):
    """Factory: workflow_with_virtual_assistant as isolated_user, in its project_a by default.

    A tool-bearing assistant needs its integration to exist first (request the
    isolated_integration fixture before creating the workflow), otherwise the stand
    returns no assistant id and creation times out.
    """
    return _virtual_assistant_workflow_factory(isolated_workflow, default_llm)


@pytest.fixture
def isolated_workflow_with_assistant(isolated_workflow, default_llm):
    """Factory: workflow_with_assistant as isolated_user, in its project_a by default."""
    return _assistant_workflow_factory(isolated_workflow, default_llm)


@pytest.fixture
def isolated_workflow_with_tool(isolated_workflow):
    """Factory: workflow_with_tool as isolated_user, in its project_a by default."""
    return _tool_workflow_factory(isolated_workflow)


@pytest.fixture(scope="session")
def cost_center_utils(client):
    return CostCenterUtils(client)


@pytest.fixture(scope="session")
def cost_center_creator(client):
    """The harness account's profile: it creates the cost centers and projects of a test, so
    its `user_id` is their `created_by` and its display name is their `created_by_name`."""
    return client.users.about_me()


@pytest.fixture(scope="function")
def cost_center(cost_center_utils):
    """Factory fixture that creates a cost center and yields its id, with auto-cleanup.

    Usage:
        def test_example(cost_center):
            cc_id = cost_center()
            # use cc_id ...

    Note: the id is tracked after create_cost_center() returns. If the HTTP POST
    succeeds server-side but the SDK raises before returning (e.g. unexpected response
    shape), the resource will not be tracked and cleanup will be skipped for that id.
    This is an inherent limitation of the SDK-first pattern; treat leaked cost centers
    as test-environment noise and clean them up manually if they accumulate.
    """
    from codemie_test_harness.tests.utils.cost_center_utils import (
        get_random_cost_center_name,
    )

    created_ids = []

    def _create_cost_center(name=None, description=None):
        if name is None:
            name = get_random_cost_center_name()
        response = cost_center_utils.create_cost_center(
            name=name,
            description=description,
        )
        cc_id = response.id
        created_ids.append(cc_id)
        return cc_id

    yield _create_cost_center

    for cc_id in created_ids:
        try:
            cost_center_utils.delete_cost_center(cc_id)
        except Exception as e:
            # A 404 means the cost center was already deleted (e.g. by a test that
            # explicitly soft-deletes it as part of its setup — such as TC-06).
            # Log at debug level only; a genuine delete failure is re-raised below.
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status == 404:
                logger.debug(
                    f"Cost center {cc_id} was already deleted before teardown (404): {e}"
                )
            else:
                logger.error(f"Failed to delete cost center {cc_id}: {e}")


@pytest.fixture(scope="function")
def cost_center_budget_projects(
    cost_center, project_utils, project_budget_groups, lite_llm_budget_utils
):
    """Creates budgeted projects linked to a cost center; removes them before the cost center.

    Usage:
        def test_example(cost_center, cost_center_budget_projects):
            cc_id = cost_center()
            budget = cost_center_budget_projects.create(cc_id, {"platform": {...}})
    """
    projects = CostCenterBudgetProjects(
        project_utils, project_budget_groups, lite_llm_budget_utils
    )
    yield projects
    projects.cleanup()


@pytest.fixture(scope="session")
def llm_utils(client):
    return LLMUtils(client)


@pytest.fixture(scope="session")
def llm_model_status_utils(client):
    return LlmModelStatusUtils(client)


@pytest.fixture
def status_test_model(llm_model_status_utils, regular_client):
    """An Enabled "(Autotest)" chat model whose status the test may change.

    Only the dedicated test models are ever changed, never a regular model. The status
    is platform-wide, so the model is put back to the status it had before the test on
    teardown and tests using it must carry ``xdist_group(name="model_status")``.
    """
    models = llm_model_status_utils.pick_autotest_models(1, regular_client)
    if not models:
        pytest.skip('No Enabled "(Autotest)" chat model on this stand')
    yield models[0]
    llm_model_status_utils.restore_statuses([(models[0].base_name, models[0].status)])


@pytest.fixture
def status_test_models(llm_model_status_utils, regular_client):
    """Two Enabled "(Autotest)" chat models whose status the test may change (see ``status_test_model``)."""
    models = llm_model_status_utils.pick_autotest_models(2, regular_client)
    if len(models) < 2:
        pytest.skip('Fewer than two Enabled "(Autotest)" chat models on this stand')
    yield models
    llm_model_status_utils.restore_statuses([(m.base_name, m.status) for m in models])


@pytest.fixture(scope="session")
def lite_llm_model_utils():
    """LiteLLM admin helper that adds and deletes disposable models."""
    return LiteLLMModelUtils()


@pytest.fixture
def disposable_chat_model(llm_model_status_utils, lite_llm_model_utils):
    """A throwaway chat model added to LiteLLM and loaded into CodeMie as Enabled.

    Named ``retire-test-<hex>`` and labelled ``Retire Test <hex>`` (no "(Autotest)"
    suffix, so no status test picks it). It has no real backend: never chat with it.
    Deleted from LiteLLM on teardown, whatever status the test left it in.
    """
    model = add_disposable_model(lite_llm_model_utils, llm_model_status_utils)
    yield model
    remove_disposable_model(lite_llm_model_utils, llm_model_status_utils, model)


@pytest.fixture
def disposable_model_factory(llm_model_status_utils, lite_llm_model_utils):
    """Factory: add a throwaway model of a type ("chat", "embedding", "audio_transcription").

    Each call adds a new randomly named model to LiteLLM and waits until CodeMie lists
    it as Enabled. `supports_image_generation=True` marks it as an image generation
    model (LiteLLM `model_info.supports_image_generation`). No real backend: never call
    the model. Every model is deleted from LiteLLM on teardown (best effort), whatever
    status the test left it in.
    """
    created = []

    def _create(model_type: str = "chat", supports_image_generation: bool = False):
        model = add_disposable_model(
            lite_llm_model_utils,
            llm_model_status_utils,
            model_type,
            supports_image_generation,
        )
        created.append(model)
        return model

    yield _create
    for model in created:
        remove_disposable_model(lite_llm_model_utils, llm_model_status_utils, model)


@pytest.fixture(scope="session")
def retired_seed_model(llm_model_status_utils, lite_llm_model_utils):
    """A Retired chat model the tests may read: the admin list entry of a disposable model.

    Retiring is irreversible, so no model the stand keeps is retired: a disposable
    model is added to LiteLLM, set to Deprecated and retired to an Enabled "(Autotest)"
    model (it has no assets, so nothing moves). One per worker; deleted from LiteLLM on
    teardown. Tests only read it.
    """
    model = add_disposable_model(lite_llm_model_utils, llm_model_status_utils)
    try:
        targets = llm_model_status_utils.pick_autotest_models(1)
        if not targets:
            pytest.skip('No Enabled "(Autotest)" chat model on this stand')
        llm_model_status_utils.apply_status(model.base_name, ModelStatus.DEPRECATED)
        llm_model_status_utils.wait_until_status_listed(
            model.base_name, ModelStatus.DEPRECATED
        )
        llm_model_status_utils.retire_model(model.base_name, targets[0].base_name)
        llm_model_status_utils.wait_until_status_listed(
            model.base_name, ModelStatus.RETIRED
        )
        seed = next(
            entry
            for entry in llm_model_status_utils.list_statuses()
            if entry.base_name == model.base_name
        )
    except BaseException:
        remove_disposable_model(lite_llm_model_utils, llm_model_status_utils, model)
        raise
    yield seed
    remove_disposable_model(lite_llm_model_utils, llm_model_status_utils, model)


@pytest.fixture
def saved_global_default(llm_model_status_utils):
    """The saved global default model (None when there is none); put back on teardown."""
    saved = llm_model_status_utils.get_default().saved_base_name
    yield saved
    llm_model_status_utils.restore_default(saved)


@pytest.fixture(scope="session")
def conversation_utils(client):
    return ConversationUtils(client)


def _assert_seeded_turn_status(conversation_utils, conversation_id, history):
    """Read the conversation back and check the seeded failed turn is stored as failed:
    for each Assistant item seeded with ``ERROR_STATUS`` the turn holds a stored Assistant
    item that carries it (a turn may hold several variants), and no User item carries it."""
    stored = conversation_utils.get_conversation_by_id(conversation_id).history
    stored_statuses = {}
    for item in stored:
        stored_statuses.setdefault((item.role, item.historyIndex), []).append(
            item.status
        )
    for seeded in history:
        statuses = stored_statuses[(seeded.role, seeded.historyIndex)]
        if seeded.role == "Assistant" and seeded.status == ERROR_STATUS:
            assert_that(
                statuses,
                has_item(ERROR_STATUS),
                f"seeded Assistant turn {seeded.historyIndex} must be stored as failed",
            )
        elif seeded.role == "User":
            assert_that(
                statuses,
                is_not(has_item(ERROR_STATUS)),
                f"User item {seeded.historyIndex} must not be stored as failed",
            )


@pytest.fixture
def seed_conversation_history(assistant, conversation_utils):
    """Factory ``(history_builder) -> (assistant, conversation id, texts)``: a new
    conversation whose stored history is ``history_builder(texts)``, written through the
    history upsert (no LLM call), plus the assistant it belongs to.

    A history that holds a turn with status ``error`` is read back after the upsert, and
    the seed fails when that turn is not stored as failed.
    The assistant is created once, on the first call, and every conversation seeded in the
    same test belongs to it: the ``assistant`` factory deletes only the last assistant it
    created, so one per call would leak the earlier ones.
    Each conversation is deleted after the test, also when it fails.
    """
    created_ids = []
    seeded_assistant = []

    def _seed(history_builder):
        if not seeded_assistant:
            seeded_assistant.append(assistant())
        assistant_obj = seeded_assistant[0]
        texts = empty_answer_retry()
        conversation_id = f"test_conv_{get_random_name()}"
        created_ids.append(conversation_id)
        history = history_builder(texts)
        conversation_utils.upsert_history(
            conversation_id, history, assistant_id=assistant_obj.id
        )
        if any(item.status == ERROR_STATUS for item in history):
            _assert_seeded_turn_status(conversation_utils, conversation_id, history)
        return assistant_obj, conversation_id, texts

    yield _seed

    for conversation_id in created_ids:
        try:
            conversation_utils.delete_conversation(conversation_id)
        except Exception:
            logger.warning(
                "Cleanup leaked conversation %s", conversation_id, exc_info=True
            )


@pytest.fixture
def failed_empty_answer_conversation(seed_conversation_history):
    """A conversation whose only turn failed with an empty answer, plus the assistant.

    The turn is written through the history upsert (no LLM call): a User message and an
    Assistant message with the empty-answer text and status ``error``, both at history
    index 0. The conversation is deleted after the test, also when it fails.
    """
    return seed_conversation_history(failed_turn_history)


@pytest.fixture
def failed_turn_after_success_conversation(seed_conversation_history):
    """A conversation with a successful turn at history index 0 and a failed empty-answer
    turn (status ``error``) at index 1, plus the assistant. Same shape as
    ``failed_empty_answer_conversation``; the earlier turn's texts are in the third item."""
    return seed_conversation_history(failed_turn_after_success_history)


@pytest.fixture
def failed_earlier_turn_conversation(seed_conversation_history):
    """A conversation with successful turns at history indexes 0 and 2 and a failed
    empty-answer turn (status ``error``) at index 1 between them, plus the assistant. Same
    shape as ``failed_empty_answer_conversation``; the later turn's texts are
    ``later_question`` and ``later_answer``."""
    return seed_conversation_history(failed_earlier_turn_history)


@pytest.fixture
def failed_variant_after_answer_conversation(seed_conversation_history):
    """A conversation whose only turn (history index 0) has two variants of one question:
    the answer ``earlier_answer``, then a failed empty-answer variant (status ``error``),
    plus the assistant. Same shape as ``failed_empty_answer_conversation``."""
    return seed_conversation_history(failed_variant_after_answer_history)


@pytest.fixture
def failed_variant_before_answer_conversation(seed_conversation_history):
    """A conversation whose only turn (history index 0) has two variants of one question:
    a failed empty-answer variant (status ``error``), then the answer ``earlier_answer``,
    plus the assistant. Same shape as ``failed_empty_answer_conversation``."""
    return seed_conversation_history(failed_variant_before_answer_history)


# Fixed so every run overwrites one stored file: uploads cannot be deleted.
RETRY_ATTACHMENT_FILE_NAME = "autotest-retry-attachment.txt"


@pytest.fixture
def failed_attachment_only_turn_conversation(client, seed_conversation_history):
    """A conversation with successful turns at history indexes 0 and 2 and, between them,
    a failed empty-answer turn whose question is an uploaded text file and no text, plus
    the assistant and the file's name: ``(assistant, conversation id, texts, file name)``.

    The backend has no delete route for uploaded files, so the file cannot be cleaned up.
    It is uploaded under one fixed name, ``RETRY_ATTACHMENT_FILE_NAME``: the file
    reference encodes the owner and the name, so every run overwrites the same stored
    file and each test user keeps exactly one. The conversation is deleted after the
    test, also when it fails.
    """
    file_reference = upload_text_file(
        client, RETRY_ATTACHMENT_FILE_NAME, "attachment for a retried turn"
    )
    # The name the chat shows on the file chip is the one the reference carries.
    _mime_type, _owner, file_name = parse_file_token(file_reference)
    assistant_obj, conversation_id, texts = seed_conversation_history(
        lambda seeded_texts: failed_attachment_only_turn_history(
            seeded_texts, file_reference
        )
    )
    return assistant_obj, conversation_id, texts, file_name


@pytest.fixture
def empty_message_conversation(seed_conversation_history):
    """A conversation whose only turn has an Assistant message that is an empty string
    and no stored status, plus the assistant. Same shape as
    ``failed_empty_answer_conversation``."""
    return seed_conversation_history(empty_message_history)


@pytest.fixture(scope="session")
def skill_utils(client):
    """Skill utilities fixture."""
    from codemie_test_harness.tests.utils.skill_utils import SkillsUtils

    return SkillsUtils(client)


@pytest.fixture(scope="session")
def ado_field_reference_skill(skill_utils):
    """The preconfigured azure-devops-work-item-fields Skill, seeded at
    startup — fetched (never created or deleted) so ADO field-reference
    tests exercise the real shipped Skill content."""
    found = skill_utils.get_skill_by_name(ADO_FIELD_REFERENCE_SKILL_NAME)
    assert found is not None, (
        f"Preconfigured skill '{ADO_FIELD_REFERENCE_SKILL_NAME}' not found; "
        "expected to be seeded at startup"
    )
    return skill_utils.get_skill_by_id(found.id)


@pytest.fixture(scope="session")
def analytics_utils(client):
    """Analytics utility fixture."""
    from codemie_test_harness.tests.utils.analytics_utils import AnalyticsUtils

    return AnalyticsUtils(client)


@pytest.fixture(scope="session")
def webhook_utils(client):
    return WebhookUtils(client)


@pytest.fixture(scope="session")
def swagger_utils(client):
    return SwaggerUtils(client)


@pytest.fixture(scope="session")
def proxy_utils(client):
    from codemie_test_harness.tests.utils.proxy_utils import ProxyUtils

    return ProxyUtils(client)


@pytest.fixture(scope="session")
def gitlab_integration(
    integration_utils, gitlab_seed_merge_request, gitlab_seed_branches
):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.GIT,
        credential_values=CredentialsManager.gitlab_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="session")
def gitlab_repo_link():
    """URL of the seeded GitLab repository, as a Git tool takes it in `repo_link`."""
    return CredentialsManager.get_parameter("GITLAB_PROJECT")


@pytest.fixture(scope="session")
def github_repo_link():
    """URL of the GitHub test repository, as a Git tool takes it in `repo_link`."""
    return CredentialsManager.get_parameter("GITHUB_PROJECT")


@pytest.fixture(scope="session")
def gitlab_server_url():
    """Scheme and host of the GitLab server the `gitlab_integration` points at, without a trailing slash."""
    return CredentialsManager.get_parameter("GITLAB_URL").rstrip("/")


@pytest.fixture(scope="session")
def invalid_gitlab_integration(integration_utils):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.GIT,
        credential_values=CredentialsManager.invalid_gitlab_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="session")
def ms_exchange_integration(integration_utils):
    """MS Exchange integration for workflow Tool-node tests (exchange_forward, exchange_send).

    Dummy NTLM-path credentials — integration creation does not validate them live.
    """
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.MS_EXCHANGE,
        credential_values=CredentialsManager.ms_exchange_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="session")
def github_integration(integration_utils, github_seed_issue, github_seed_file):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.GIT,
        credential_values=CredentialsManager.github_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="session")
def github_pat_integration(integration_utils, github_seed_file):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.GIT,
        credential_values=CredentialsManager.github_pat_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="session")
def github_app_integration(integration_utils, github_seed_file):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.GIT,
        credential_values=CredentialsManager.github_app_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


def _seed_lock_dir(tmp_path_factory) -> Optional[Path]:
    """Directory shared by all xdist workers of this run; None without xdist."""
    if os.environ.get("PYTEST_XDIST_WORKER") is None:
        return None
    return tmp_path_factory.getbasetemp().parent


def _jira_seed(tmp_path_factory, is_cloud: bool) -> SeedIssue:
    name = "jira_seed_cloud" if is_cloud else "jira_seed_server"
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        name,
        lambda: JiraUtils(is_cloud=is_cloud).ensure_seed_issue().to_dict(),
    )
    return SeedIssue.from_dict(data)


@pytest.fixture(scope="session")
def jira_seed_issue(tmp_path_factory) -> SeedIssue:
    return _jira_seed(tmp_path_factory, is_cloud=False)


@pytest.fixture(scope="session")
def jira_cloud_seed_issue(tmp_path_factory) -> SeedIssue:
    return _jira_seed(tmp_path_factory, is_cloud=True)


def _confluence_seed(tmp_path_factory, is_cloud: bool) -> SeedPage:
    name = "confluence_seed_cloud" if is_cloud else "confluence_seed_server"
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        name,
        lambda: ConfluenceUtils(is_cloud=is_cloud).ensure_seed_page().to_dict(),
    )
    return SeedPage.from_dict(data)


@pytest.fixture(scope="session")
def confluence_seed_page(tmp_path_factory) -> SeedPage:
    return _confluence_seed(tmp_path_factory, is_cloud=False)


@pytest.fixture(scope="session")
def confluence_cloud_seed_page(tmp_path_factory) -> SeedPage:
    return _confluence_seed(tmp_path_factory, is_cloud=True)


def _ado_seed(tmp_path_factory) -> AdoSeed:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "ado_seed",
        lambda: AdoUtils().ensure_seed().to_dict(),
    )
    return AdoSeed.from_dict(data)


@pytest.fixture(scope="session")
def ado_seed(tmp_path_factory) -> AdoSeed:
    """Azure DevOps work items and wiki pages the ADO tests read from."""
    return _ado_seed(tmp_path_factory)


@pytest.fixture(scope="session")
def ado_test_plan_seed(tmp_path_factory) -> SeedTestPlan:
    """Azure DevOps test plan the ADO test plan tests read from."""
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "ado_test_plan_seed",
        lambda: AdoUtils().ensure_test_plan().to_dict(),
    )
    return SeedTestPlan.from_dict(data)


def _github_seed(tmp_path_factory) -> GitHubSeedIssue:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "github_seed_issue",
        lambda: GitHubUtils().ensure_seed_issue().to_dict(),
    )
    return GitHubSeedIssue.from_dict(data)


@pytest.fixture(scope="session")
def github_seed_issue(tmp_path_factory) -> GitHubSeedIssue:
    return _github_seed(tmp_path_factory)


def _github_seed_file(tmp_path_factory) -> GitHubSeedFile:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "github_seed_file",
        lambda: GitHubUtils().ensure_seed_file().to_dict(),
    )
    return GitHubSeedFile.from_dict(data)


@pytest.fixture(scope="session")
def github_seed_file(tmp_path_factory) -> GitHubSeedFile:
    """Marker file the harness commits to the GitHub repo's default branch."""
    return _github_seed_file(tmp_path_factory)


def _servicenow_seed(tmp_path_factory) -> SeedIncident:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "servicenow_seed_incident",
        lambda: ServiceNowUtils().ensure_seed_incident().to_dict(),
    )
    return SeedIncident.from_dict(data)


@pytest.fixture(scope="session")
def servicenow_seed_incident(tmp_path_factory) -> SeedIncident:
    """ServiceNow incident the ServiceNow tests read from."""
    return _servicenow_seed(tmp_path_factory)


def _gitlab_seed(tmp_path_factory) -> SeedMergeRequest:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "gitlab_seed_merge_request",
        lambda: GitBudUtils().ensure_seed_merge_request().to_dict(),
    )
    return SeedMergeRequest.from_dict(data)


@pytest.fixture(scope="session")
def gitlab_seed_merge_request(tmp_path_factory) -> SeedMergeRequest:
    return _gitlab_seed(tmp_path_factory)


def _gitlab_seed_branches(tmp_path_factory) -> SeedBranches:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "gitlab_seed_branches",
        lambda: GitBudUtils().ensure_seed_branches().to_dict(),
    )
    return SeedBranches.from_dict(data)


@pytest.fixture(scope="session")
def gitlab_seed_branches(tmp_path_factory) -> SeedBranches:
    """Deterministically-named branches the GitLab branch-listing tests read from."""
    return _gitlab_seed_branches(tmp_path_factory)


def _gitlab_image_upload(
    tmp_path_factory, name: str, filename: str, build_data
) -> SeedImageUpload:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        name,
        lambda: GitBudUtils().upload_image(filename, build_data()).to_dict(),
    )
    return SeedImageUpload.from_dict(data)


@pytest.fixture(scope="session")
def gitlab_image_upload(tmp_path_factory) -> SeedImageUpload:
    """A genuine PNG (test.jpg re-encoded) uploaded to the GitLab project."""
    return _gitlab_image_upload(
        tmp_path_factory,
        GITLAB_SEED_IMAGE_UPLOAD,
        SEED_IMAGE_UPLOAD_NAME,
        lambda: png_bytes_from_image((FILES_PATH / "test.jpg").read_bytes()),
    )


@pytest.fixture(scope="session")
def gitlab_fake_png_upload(tmp_path_factory) -> SeedImageUpload:
    """A plain text file served under a .png name, uploaded to the GitLab project."""
    return _gitlab_image_upload(
        tmp_path_factory,
        GITLAB_SEED_FAKE_PNG_UPLOAD,
        SEED_FAKE_PNG_UPLOAD_NAME,
        lambda: (FILES_PATH / "invalid_image.txt").read_bytes(),
    )


def _azure_devops_seed(tmp_path_factory) -> SeedPullRequest:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "azure_devops_seed_pull_request",
        lambda: AzureDevOpsUtils().ensure_seed_pull_request().to_dict(),
    )
    return SeedPullRequest.from_dict(data)


@pytest.fixture(scope="session")
def azure_devops_seed_pull_request(tmp_path_factory) -> SeedPullRequest:
    return _azure_devops_seed(tmp_path_factory)


@pytest.fixture(scope="session")
def report_portal_seed_launch(tmp_path_factory) -> SeedLaunch:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "report_portal_seed_launch",
        lambda: ReportPortalUtils().ensure_seed_launch().to_dict(),
    )
    return SeedLaunch.from_dict(data)


@pytest.fixture(scope="session")
def xwiki_seed_page(tmp_path_factory) -> XWikiSeedPage:
    """xWiki seed page with a known token, written to the configured XWIKI_SPACE."""
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "xwiki_seed_page",
        lambda: XWikiUtils().ensure_seed_page().to_dict(),
    )
    return XWikiSeedPage.from_dict(data)


@pytest.fixture(scope="session")
def influxdb_seed_point(tmp_path_factory) -> InfluxDBSeedPoint:
    """InfluxDB point written fresh into codemie_harness_seed on every run."""
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "influxdb_seed_point",
        lambda: InfluxDBUtils().ensure_seed().to_dict(),
    )
    return InfluxDBSeedPoint.from_dict(data)


@pytest.fixture(scope="session")
def report_portal_seed_dashboard(tmp_path_factory) -> SeedDashboard:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "report_portal_seed_dashboard",
        lambda: ReportPortalUtils().ensure_seed_dashboard().to_dict(),
    )
    return SeedDashboard.from_dict(data)


@pytest.fixture(scope="session")
def keycloak_seed_user(tmp_path_factory) -> KeycloakSeedUser:
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "keycloak_seed_user",
        lambda: KeycloakUtils().ensure_seed().to_dict(),
    )
    return KeycloakSeedUser.from_dict(data)


@pytest.fixture(scope="session")
def aws_seed_bucket(tmp_path_factory) -> SeedAwsBucket:
    """Existing S3 bucket the AWS cloud tool tests assert on (read-only)."""
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "aws_seed_bucket",
        lambda: AwsUtils().get_seed_bucket().to_dict(),
    )
    return SeedAwsBucket.from_dict(data)


@pytest.fixture(scope="session")
def gcp_seed_bucket(tmp_path_factory) -> SeedGcpBucket:
    """Existing Cloud Storage bucket the GCP cloud tool tests assert on (read-only)."""
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "gcp_seed_bucket",
        lambda: GcpUtils().get_seed_bucket().to_dict(),
    )
    return SeedGcpBucket.from_dict(data)


@pytest.fixture(scope="session")
def kubernetes_seed_service(tmp_path_factory) -> SeedKubernetesService:
    """Existing Kubernetes service the Kubernetes cloud tool tests assert on (read-only)."""
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "kubernetes_seed_service",
        lambda: KubernetesUtils().get_seed_service().to_dict(),
    )
    return SeedKubernetesService.from_dict(data)


@pytest.fixture(scope="session")
def azure_seed_resource_group(tmp_path_factory) -> SeedAzureResourceGroup:
    """Existing Azure resource group the Azure cloud tool tests assert on (read-only)."""
    data = resolve_shared(
        _seed_lock_dir(tmp_path_factory),
        "azure_seed_resource_group",
        lambda: AzureUtils().get_seed_resource_group().to_dict(),
    )
    return SeedAzureResourceGroup.from_dict(data)


@pytest.fixture
def seeded(request):
    """Resolve Seeded test data (prompts/responses tied to seeded resources)."""
    """Resolve Seeded test data (prompts/responses tied to a Jira, Confluence, ADO or cloud seed)."""
    return lambda value: resolve_seeded(value, request.getfixturevalue)


@pytest.fixture(scope="function")
def jira_integration(integration_utils, jira_seed_issue):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.JIRA,
        credential_values=CredentialsManager.jira_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture
def jira_issue():
    """A fresh Jira issue, deleted after the test."""
    with temporary_issue() as issue:
        yield issue


@pytest.fixture(scope="function")
def jira_cloud_integration(integration_utils, jira_cloud_seed_issue):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.JIRA,
        credential_values=CredentialsManager.jira_cloud_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="function")
def confluence_integration(integration_utils, confluence_seed_page):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.CONFLUENCE,
        credential_values=CredentialsManager.confluence_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="function")
def xwiki_integration(integration_utils):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.XWIKI,
        credential_values=CredentialsManager.xwiki_basic_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="function")
def xwiki_invalid_url_integration(integration_utils):
    """xWiki integration configured with a mismatched base URL (missing /xwiki
    prefix), for base-URL-mismatch health-check testing (see xwiki_loader.py's
    _BASE_URL_HINT)."""
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.XWIKI,
        credential_values=CredentialsManager.invalid_xwiki_url_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="function")
def xwiki_basic_integration(integration_utils):
    """xWiki integration configured for Basic Auth (username/password) — the
    alternative credential path to xwiki_integration's Bearer token."""
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.XWIKI,
        credential_values=CredentialsManager.xwiki_basic_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="function")
def confluence_cloud_integration(integration_utils, confluence_cloud_seed_page):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.CONFLUENCE,
        credential_values=CredentialsManager.confluence_cloud_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="function")
def google_integration(integration_utils):
    integration = integration_utils.create_user_integration(
        credential_type=CredentialTypes.GOOGLE_OAUTH,
        credentials=CredentialsManager.google_oauth_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def filesystem_integration(integration_utils):
    """Create Filesystem integration"""
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.FILESYSTEM,
        credential_values=CredentialsManager.file_system_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def open_api_integration(client, integration_utils):
    credential_values = CredentialsManager.open_api_credentials(str(client.token))
    integration = integration_utils.create_integration(
        CredentialTypes.OPENAPI, credential_values
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def email_integration(integration_utils):
    credential_values = CredentialsManager.gmail_credentials()
    integration = integration_utils.create_integration(
        CredentialTypes.EMAIL, credential_values
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def azure_email_integration(integration_utils):
    credential_values = CredentialsManager.azure_email_credentials()
    integration = integration_utils.create_integration(
        CredentialTypes.EMAIL, credential_values
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def telegram_integration(integration_utils):
    credential_values = CredentialsManager.telegram_credentials()
    integration = integration_utils.create_integration(
        CredentialTypes.TELEGRAM, credential_values
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def service_now_integration(integration_utils):
    credential_values = CredentialsManager.servicenow_credentials()
    integration = integration_utils.create_integration(
        CredentialTypes.SERVICE_NOW, credential_values
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def keycloak_integration(integration_utils, keycloak_seed_user):
    credential_values = CredentialsManager.keycloak_credentials()
    integration = integration_utils.create_integration(
        CredentialTypes.KEYCLOAK, credential_values
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def lite_llm_integration(integration_utils):
    """Create LiteLLM integration for proxy endpoint tests."""
    credential_values = CredentialsManager.lite_llm_credentials()
    integration = integration_utils.create_integration(
        CredentialTypes.LITE_LLM, credential_values
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def report_portal_integration(
    integration_utils, report_portal_seed_launch, report_portal_seed_dashboard
):
    credential_values = CredentialsManager.report_portal_credentials()
    integration = integration_utils.create_integration(
        CredentialTypes.REPORT_PORTAL, credential_values
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="function")
def github_mcp_integration(integration_utils, github_seed_issue):
    """Create GitHub MCP Server integration."""
    credential_values = CredentialsManager.mcp_github_credentials()
    _integration = integration_utils.create_integration(
        CredentialTypes.MCP, credential_values
    )
    yield _integration
    if _integration:
        integration_utils.delete_integration(_integration)


@pytest.fixture(scope="function")
def mcp_postgres_integration(integration_utils):
    """Create PostgreSQL MCP Server integration."""
    credential_values = CredentialsManager.mcp_postgres_credentials()
    _integration = integration_utils.create_integration(
        CredentialTypes.MCP, credential_values
    )
    yield _integration
    if _integration:
        integration_utils.delete_integration(_integration)


@pytest.fixture(scope="module")
def webhook_integration(integration_utils):
    created_integrations = []

    def _create(
        webhook_id,
        resource_type,
        resource_id,
        is_enabled: bool = True,
        project_name: str = None,
        extra_credentials: dict = None,
    ):
        credential_values = [
            CredentialValues(key="url", value=CredentialsManager.AUTO_GENERATED),
            CredentialValues(key="webhook_id", value=webhook_id),
            CredentialValues(key="is_enabled", value=is_enabled),
            CredentialValues(key="resource_type", value=resource_type),
            CredentialValues(key="resource_id", value=resource_id),
        ]
        for key, value in (extra_credentials or {}).items():
            credential_values.append(CredentialValues(key=key, value=value))
        integration = integration_utils.create_integration(
            CredentialTypes.WEBHOOK, credential_values, project_name=project_name
        )
        created_integrations.append(integration)
        return integration

    yield _create

    for integration in created_integrations:
        try:
            integration_utils.delete_integration(integration)
        except HTTPError:
            pass


@pytest.fixture(scope="module")
def scheduler_integration(integration_utils):
    created_integrations = []

    def _create(
        alias,
        resource_type,
        resource_id,
        prompt: str = None,
        schedule: str = None,
        is_enabled: bool = True,
        timezone: str = None,
        project_name: str = None,
    ):
        # If schedule is not provided, calculate cron for every hour starting at current time + 1 minute
        if schedule is None:
            next_minute = (datetime.now() + timedelta(minutes=2)).minute
            schedule = f"{next_minute} * * * *"  # every hour at the specified minute

        credential_values = [
            CredentialValues(key="url", value=CredentialsManager.AUTO_GENERATED),
            CredentialValues(key="is_enabled", value=is_enabled),
            CredentialValues(key="schedule", value=schedule),
            CredentialValues(key="resource_type", value=resource_type),
            CredentialValues(key="resource_id", value=resource_id),
            CredentialValues(key="prompt", value=prompt),
        ]
        if timezone is not None:
            credential_values.append(CredentialValues(key="timezone", value=timezone))
        integration = integration_utils.create_integration(
            CredentialTypes.SCHEDULER,
            credential_values,
            integration_alias=alias,
            project_name=project_name,
        )
        created_integrations.append(integration)
        return integration

    yield _create

    for integration in created_integrations:
        try:
            integration_utils.delete_integration(integration)
        except HTTPError:
            pass


@pytest.fixture(scope="function")
def general_integration(integration_utils):
    created_integration: Optional[Integration] = None

    def _create_integration(
        integration_type: IntegrationType,
        credential_type: CredentialTypes,
        credential_values: List[CredentialValues],
        integration_alias: str = None,
        project_name: str = None,
        is_global: bool = False,
    ):
        nonlocal created_integration
        created_integration = integration_utils.create_integration(
            setting_type=integration_type,
            credential_type=credential_type,
            credential_values=credential_values,
            integration_alias=integration_alias,
            project_name=project_name,
            is_global=is_global,
        )
        return created_integration

    yield _create_integration
    if created_integration is None:
        return
    try:
        integration_utils.delete_integration(created_integration)
    except HTTPError:
        pass


@pytest.fixture(scope="session")
def code_datasource(
    datasource_utils, gitlab_integration, github_integration, default_embedding_llm
):
    git_env = CredentialsManager.get_parameter("GIT_ENV", "gitlab")
    datasource = datasource_utils.create_code_datasource(
        link=CredentialsManager.get_parameter("GITLAB_PROJECT")
        if git_env == "gitlab"
        else CredentialsManager.get_parameter("GITHUB_PROJECT"),
        branch="main",
        embeddings_model=default_embedding_llm.base_name,
        setting_id=gitlab_integration.id
        if git_env == "gitlab"
        else github_integration.id,
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="session")
def file_datasource(datasource_utils, default_embedding_llm):
    file_name = file_test_data[2][0]

    datasource = datasource_utils.create_file_datasource(
        name=get_random_name(),
        description=f"[Autotest] {file_name} with {default_embedding_llm.base_name} embedding model",
        files=[str(FILES_PATH / file_name)],
        embeddings_model=default_embedding_llm.base_name,
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="session")
def gitlab_datasource(datasource_utils, gitlab_integration, default_embedding_llm):
    datasource = datasource_utils.create_gitlab_datasource(
        setting_id=gitlab_integration.id,
        embeddings_model=default_embedding_llm.base_name,
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="session")
def invalid_gitlab_datasource(
    datasource_utils, invalid_gitlab_integration, default_embedding_llm, client
):
    datasource_name = get_random_name()
    try:
        datasource = datasource_utils.create_gitlab_datasource(
            name=datasource_name,
            setting_id=invalid_gitlab_integration.id,
            embeddings_model=default_embedding_llm.base_name,
            keep_on_failure=True,
        )
    except Exception as e:
        logger.warning(f"Datasource creation failed as expected: {e}")
        datasource = wait_for_entity(
            lambda: client.datasources.list(per_page=200),
            entity_name=datasource_name,
        )
    yield datasource

    if datasource:
        try:
            datasource_utils.delete_datasource(datasource)
        except Exception as e:
            logger.warning(f"Failed to delete invalid GitLab datasource: {e}")


@pytest.fixture(scope="session")
def github_datasource(datasource_utils, github_integration, default_embedding_llm):
    datasource = datasource_utils.create_github_datasource(
        setting_id=github_integration.id,
        embeddings_model=default_embedding_llm.base_name,
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="session")
def code_context():
    """Create code context"""

    def _create_code_context(datasource: DataSource):
        return Context(name=datasource.name, context_type=ContextType.CODE)

    return _create_code_context


@pytest.fixture(scope="session")
def kb_context():
    """Create KB context"""

    def _create_kb_context(datasource: DataSource):
        return Context(name=datasource.name, context_type=ContextType.KNOWLEDGE_BASE)

    return _create_kb_context


@pytest.fixture(scope="session")
def provider_context():
    """Create provider context"""

    def _create_provider_context(datasource: DataSource):
        return Context(name=datasource.name, context_type=ContextType.PROVIDER)

    return _create_provider_context


@pytest.fixture(scope="function")
def assistant(default_llm, assistant_utils):
    """Create assistant"""
    created_assistant = None

    def _create_assistant(
        toolkit: str = None,
        *tool_names: str,
        settings=None,
        context=None,
        mcp_server=None,
        project_name: str = None,
        description: str = None,
        system_prompt=COMMON_ASSISTANT_SYSTEM_PROMPT,
        sub_assistants_ids: List[str] = None,
        categories: List[str] = None,
        conversation_starters: List[str] = None,
        assistant_name: str = None,
        tool_permissions: ToolPermissionsConfig | None = None,
    ):
        nonlocal created_assistant
        # Correctly handle empty `tool_names`
        if tool_names:  # Ensure `tool_names` is not empty
            tool_names = tool_names[0] if isinstance(tool_names, tuple) else tool_names
            toolkits = [
                ToolKitDetails(
                    toolkit=toolkit,
                    tools=[
                        ToolDetails(name=tool, settings=settings) for tool in tool_names
                    ]
                    if isinstance(tool_names, tuple)
                    else [ToolDetails(name=tool_names, settings=settings)],
                    settings=settings,
                )
            ]
        else:
            toolkits = []  # Assign an empty list if no tool_names provided

        created_assistant = assistant_utils.create_assistant(
            llm_model_type=default_llm.base_name,
            toolkits=toolkits,
            context=[context] if context else [],
            mcp_servers=[mcp_server] if mcp_server else [],
            system_prompt=system_prompt,
            project_name=project_name,
            description=description,
            assistant_ids=sub_assistants_ids if sub_assistants_ids else [],
            categories=categories if categories else [],
            conversation_starters=conversation_starters
            if conversation_starters
            else [],
            assistant_name=assistant_name,
            tool_permissions=tool_permissions,
        )
        return created_assistant

    yield _create_assistant
    if created_assistant:
        assistant_utils.delete_assistant(created_assistant)


@pytest.fixture(scope="function")
def assistant_factory(assistant_utils):
    """Create assistants for tests with automatic cleanup.

    This fixture tracks all assistants created during a test and cleans them up
    automatically, including their conversations.

    Usage:
        def test_something(assistant_factory):
            assistant1 = assistant_factory.create(model_type="gpt-4", temperature=0.5)
            assistant2 = assistant_factory.create(model_type="claude-3")
            # Test logic...
            # Cleanup happens automatically after test completes
    """
    created_assistants = []

    class AssistantFactory:
        @staticmethod
        def create(*args, **kwargs):
            """Create an assistant and track it for cleanup."""
            _assistant = assistant_utils.create_assistant(*args, **kwargs)
            created_assistants.append(_assistant)
            return _assistant

    yield AssistantFactory()

    # Cleanup all created assistants (delete_assistant also cleans up their conversations)
    for assistant in created_assistants:
        try:
            assistant_utils.delete_assistant(assistant)
        except Exception as e:
            logger.error(f"Failed to delete assistant {assistant.name}: {e}")


@pytest.fixture(scope="function")
def skill(skill_utils):
    """Factory fixture for creating skills with automatic cleanup.

    All parameters are optional. Defaults are provided by skill_utils.create_skill()
    using constants from test_data.skill_test_data.
    """
    created_skills = []

    def _create_skill(
        skill_name=None,
        description=None,
        content=None,
        visibility=None,
        categories=None,
        mcp_servers=None,
    ):
        from codemie_sdk.models.skill import SkillVisibility

        created_skill = skill_utils.create_skill(
            skill_name=skill_name,
            description=description,
            content=content,
            visibility=visibility or SkillVisibility.PROJECT,
            categories=categories,
            mcp_servers=mcp_servers,
        )
        created_skills.append(created_skill)
        return created_skill

    yield _create_skill

    for created_skill in created_skills:
        try:
            skill_utils.delete_skill(created_skill)
        except Exception as e:
            logger.error(f"Failed to delete skill {created_skill.id}: {e}")


@pytest.fixture(scope="function")
def project(project_utils):
    """Factory fixture for creating projects with automatic cleanup.

    Usage:
        def test_example(project):
            # Create default project
            my_project = project()

            # Or create with custom parameters
            custom_project = project(name="custom-name", description="custom desc")
    """
    from codemie_test_harness.tests.test_data.projects_test_data import (
        get_project_create_data,
    )

    created_projects = []

    def _create_project(
        name=None, description=None, cost_center_id=None, display_name=None
    ):
        if name is None or description is None:
            project_data = get_project_create_data()
            name = name or project_data["name"]
            description = description or project_data["description"]

        project = project_utils.create_project(
            name=name,
            description=description,
            cost_center_id=cost_center_id,
            display_name=display_name,
        )
        created_projects.append(project)
        return project

    yield _create_project

    # Cleanup all created projects
    for proj in created_projects:
        try:
            project_utils.delete_project_cascade(proj.name)
        except Exception as e:
            logger.error(f"Failed to delete project {proj.name}: {e}")


@pytest.fixture
def disposable_project_name(project_utils):
    """A fresh project name for a test that creates the project itself.

    The project is removed after the test when it still exists; a test may delete it itself.
    """
    name = get_random_name()
    yield name
    project_utils.delete_project_cascade_quietly(name)


@pytest.fixture(scope="function")
def ownership_project(project, project_utils):
    """Shared project owned by the admin client, safe to hand over to another user.

    Cascade cleanup of ``project`` only works while the creator is the owner, so the
    teardown gives ownership back before the cascade runs. Request the user fixtures a
    test needs (``platform_user`` ...) before this one so those users outlive the
    project teardown and can still be unassigned from it.
    """
    created = project()
    yield created
    try:
        project_utils.transfer_ownership(created.name, created.created_by)
    except Exception as e:
        logger.warning(f"Failed to restore ownership of project {created.name}: {e}")


def _sequential_workflow_factory(
    workflow_utils, created_workflows, default_project_name=None
):
    """Factory creating a one-state SEQUENTIAL workflow through workflow_utils.

    Every workflow it creates is appended to created_workflows, for the calling fixture's
    teardown (_delete_workflows). project_name falls back to default_project_name; None
    leaves the choice to WorkflowUtils.
    """

    def _create_workflow(
        workflow_name=None,
        tool_model=None,
        assistant_model=None,
        state_model=None,
        project_name=None,
        description=None,
        headroom=None,
    ):
        workflow_name = workflow_name if workflow_name else get_random_name()

        workflow_yaml = WorkflowYamlModel(
            tools=[tool_model] if tool_model else [],
            assistants=[assistant_model] if assistant_model else [],
            states=[state_model],
        )

        yaml_dict = workflow_yaml.model_dump(exclude_none=True)
        # Top-level Headroom block of the workflow YAML (``headroom:``); the YAML model
        # has no field for it.
        if headroom is not None:
            yaml_dict["headroom"] = headroom
        yaml_content = prepare_yaml_content(yaml_dict)

        created_workflow = workflow_utils.create_workflow(
            workflow_name=workflow_name,
            workflow_type=WorkflowMode.SEQUENTIAL,
            description=description,
            shared=True,
            workflow_yaml=yaml_content,
            project_name=project_name or default_project_name,
        )
        created_workflows.append(created_workflow)
        return created_workflow

    return _create_workflow


def _delete_workflows(workflow_utils, created_workflows):
    """Delete every workflow of the list; a failure (a test may have deleted one itself) is
    logged so it cannot skip the cleanup of the others."""
    for created_workflow in created_workflows:
        try:
            workflow_utils.delete_workflow(created_workflow)
        except Exception as e:
            logger.warning(f"Failed to delete workflow {created_workflow.id}: {e}")


def _virtual_assistant_workflow_factory(create_workflow, default_llm):
    """Factory: a one-state workflow whose state runs an inline (virtual) assistant."""

    def _create_workflow(
        assistant_and_state_name,
        tool_names=None,
        integration=None,
        system_prompt=COMMON_ASSISTANT_SYSTEM_PROMPT,
        task=None,
        mcp_servers=None,
        datasource_ids=None,
        project_name=None,
        skill_ids=None,
        headroom=None,
    ):
        # Normalize tool_names to a tuple; allow None or single or tuple
        if tool_names is None:
            tool_names_tuple = ()
        elif isinstance(tool_names, tuple):
            tool_names_tuple = tool_names
        else:
            tool_names_tuple = (tool_names,)

        tools_list = [
            ToolModel(
                name=tool_enum.value,
                integration_alias=integration.alias if integration else None,
            )
            for tool_enum in tool_names_tuple
        ]

        assistant = AssistantModel(
            id=assistant_and_state_name,
            model=default_llm.base_name,
            system_prompt=system_prompt,
            datasource_ids=datasource_ids,
            skill_ids=skill_ids,
            tools=tools_list,
            mcp_servers=mcp_servers,
        )

        state = StateModel(
            id=assistant_and_state_name,
            assistant_id=assistant_and_state_name,
            task=task,
        )

        return create_workflow(
            assistant_model=assistant,
            state_model=state,
            project_name=project_name,
            headroom=headroom,
        )

    return _create_workflow


def _assistant_workflow_factory(create_workflow, default_llm):
    """Factory: a one-state workflow whose state runs an existing assistant."""

    def _create_workflow(assistant, prompt, project_name=None):
        assistant_model = AssistantModel(
            id=assistant.name,
            model=default_llm.base_name,
            assistant_id=assistant.id,
        )
        state_model = StateModel(
            id=assistant.name,
            assistant_id=assistant.name,
            task=prompt,
        )

        return create_workflow(
            assistant_model=assistant_model,
            state_model=state_model,
            project_name=project_name,
        )

    return _create_workflow


def _tool_workflow_factory(create_workflow):
    """Factory: a one-state workflow whose state calls one tool directly."""

    def _create_workflow(
        tool_and_state_name,
        tool_name,
        tool_args=None,
        integration=None,
        datasource_ids=None,
        project_name=None,
        pass_user_input=None,
    ):
        state_model = StateModel(id=tool_and_state_name, tool_id=tool_and_state_name)

        tool_model = ToolModel(
            id=tool_and_state_name,
            tool=tool_name.value,
            integration_alias=integration.alias if integration else None,
            tool_args=tool_args,
            datasource_ids=datasource_ids,
            pass_user_input=pass_user_input,
        )

        return create_workflow(
            tool_model=tool_model, state_model=state_model, project_name=project_name
        )

    return _create_workflow


@pytest.fixture(scope="function")
def workflow(workflow_utils):
    created_workflows: list[Workflow] = []
    yield _sequential_workflow_factory(workflow_utils, created_workflows)
    _delete_workflows(workflow_utils, created_workflows)


@pytest.fixture(scope="function")
def workflow_with_virtual_assistant(workflow, default_llm):
    """Create workflow with virtual assistant"""
    return _virtual_assistant_workflow_factory(workflow, default_llm)


@pytest.fixture(scope="function")
def workflow_with_assistant(workflow, default_llm):
    """Create workflow with specific assistant id"""
    return _assistant_workflow_factory(workflow, default_llm)


@pytest.fixture(scope="function")
def workflow_with_tool(workflow):
    """Create workflow with tool"""
    return _tool_workflow_factory(workflow)


@pytest.fixture(scope="function")
def jira_datasource(datasource_utils, jira_integration, jira_seed_issue):
    datasource = datasource_utils.create_jira_datasource(
        setting_id=jira_integration.id, jql=jira_seed_issue.jql
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="function")
def google_doc_datasource(datasource_utils, google_integration):
    datasource = datasource_utils.create_google_doc_datasource(
        google_doc=get_google_doc_url(), setting_id=google_integration.id
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="function")
def confluence_datasource(datasource_utils, confluence_integration):
    datasource = datasource_utils.create_confluence_datasource(
        setting_id=confluence_integration.id
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="function")
def ado_wiki_datasource(datasource_utils, ado_integration):
    """Create an Azure DevOps Wiki datasource for testing."""
    datasource = datasource_utils.create_azure_devops_wiki_datasource(
        setting_id=ado_integration.id
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="function")
def xwiki_datasource(datasource_utils, xwiki_integration, xwiki_seed_page):
    """Create an xWiki datasource indexed against the seeded space."""
    datasource = datasource_utils.create_xwiki_datasource(
        setting_id=xwiki_integration.id,
        space=xwiki_seed_page.space,
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="function")
def xwiki_basic_datasource(datasource_utils, xwiki_basic_integration, xwiki_seed_page):
    """Create an xWiki datasource authenticated with Basic Auth (username/password)
    instead of the Bearer token xwiki_datasource uses."""
    datasource = datasource_utils.create_xwiki_datasource(
        setting_id=xwiki_basic_integration.id,
        space=xwiki_seed_page.space,
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="function")
def ado_work_items_datasource(datasource_utils, ado_integration, ado_seed):
    """Azure DevOps Work Items datasource over the seed work items only."""
    datasource = datasource_utils.create_azure_devops_work_items_datasource(
        setting_id=ado_integration.id,
        wiql_query=ado_seed.work_items_wiql(),
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="function")
def git_faq_datasource(datasource_utils, gitlab_integration):
    """Indexed Git FAQ datasource on the GitLab test project, deleted in teardown."""
    datasource = datasource_utils.create_git_faq_datasource(
        link=CredentialsManager.get_parameter("GITLAB_PROJECT"),
        branch="main",
        setting_id=gitlab_integration.id,
    )
    yield datasource
    datasource_utils.safe_delete_datasource(datasource)


@pytest.fixture(scope="session")
def gmail_message_operator():
    gmail_utils = GmailUtils()
    yield gmail_utils
    gmail_utils.delete_all_messages()


@pytest.fixture(scope="session")
def azure_message_operator():
    azure_email_utils = AzureEmailUtils()
    yield azure_email_utils
    azure_email_utils.delete_all_messages()


@pytest.fixture(scope="module")
def ado_integration(integration_utils, azure_devops_seed_pull_request):
    """Create Azure DevOps integration"""
    _integration = integration_utils.create_integration(
        CredentialTypes.AZURE_DEVOPS,
        CredentialsManager.azure_devops_credentials(),
    )
    yield _integration
    if _integration:
        integration_utils.delete_integration(_integration)


@pytest.fixture(scope="function")
def integration(integration_utils):
    """Create integration with custom credentials"""

    created_integration: Optional[Integration] = None

    def _integration(
        credential_type: CredentialTypes, credential_values, integration_alias=None
    ):
        nonlocal created_integration

        created_integration = integration_utils.create_integration(
            credential_type,
            credential_values,
            integration_alias=integration_alias,
        )
        return created_integration

    yield _integration
    if created_integration:
        integration_utils.delete_integration(created_integration)


@pytest.fixture(scope="session")
def vendor_assistant_utils():
    """Create VendorUtils instance for managing vendor assistants"""
    from codemie_test_harness.tests.utils.vendor_assistant_utils import (
        VendorAssistantUtils,
    )

    return VendorAssistantUtils()


@pytest.fixture(scope="session")
def vendor_workflow_utils():
    """Create VendorWorkflowUtils instance for managing vendor workflows"""
    from codemie_test_harness.tests.utils.vendor_workflow_utils import (
        VendorWorkflowUtils,
    )

    return VendorWorkflowUtils()


@pytest.fixture(scope="session")
def vendor_knowledge_base_utils():
    """Create VendorKnowledgeBaseUtils instance for managing vendor knowledge bases"""
    from codemie_test_harness.tests.utils.vendor_knowledge_base_utils import (
        VendorKnowledgeBaseUtils,
    )

    return VendorKnowledgeBaseUtils()


@pytest.fixture(scope="session")
def vendor_guardrail_utils():
    """Create VendorGuardrailUtils instance for managing vendor guardrails"""
    from codemie_test_harness.tests.utils.vendor_guardrail_utils import (
        VendorGuardrailUtils,
    )

    return VendorGuardrailUtils()


@pytest.fixture(scope="session")
def vendor_runtime_utils():
    """Create VendorRuntimeUtils instance for managing vendor AgentCore runtimes"""
    return VendorRuntimeUtils()


@pytest.fixture
def cleanup_ado_wiki_pages(request):
    """
    Unified fixture to cleanup ADO wiki pages after test execution.

    Usage:
        # Get registration function by passing deletion callable
        register_page = cleanup_ado_wiki_pages(deleter_function)

        # Register each page immediately after creation
        register_page(page_path)
    """
    pages_to_delete = []
    deleter_function = None

    def register_page(deleter_func):
        """
        Register the deletion function and return a page registration function.
        """
        nonlocal deleter_function
        deleter_function = deleter_func

        def add_page(page_path):
            """Register a single page for cleanup."""
            pages_to_delete.append(page_path)

        return add_page

    def cleanup():
        """Cleanup function that runs after test completes."""
        if deleter_function:
            # Delete pages in reverse order (deepest first)
            for page_path in reversed(pages_to_delete):
                try:
                    deleter_function(page_path)
                except Exception as e:
                    print(f"Warning: Failed to delete page {page_path}: {e}")

    # Register cleanup to run after test
    request.addfinalizer(cleanup)

    return register_page


@pytest.fixture
def cleanup_xwiki_pages(request):
    """
    Unified fixture to cleanup xWiki pages after test execution.

    Usage:
        # Get registration function by passing deletion callable
        register_page = cleanup_xwiki_pages(deleter_function)

        # Register each page immediately after creation
        register_page(page_identifier)
    """
    pages_to_delete = []
    deleter_function = None

    def register_page(deleter_func):
        """
        Register the deletion function and return a page registration function.
        """
        nonlocal deleter_function
        deleter_function = deleter_func

        def add_page(page_identifier):
            """Register a single page for cleanup."""
            pages_to_delete.append(page_identifier)

        return add_page

    def cleanup():
        """Cleanup function that runs after test completes."""
        if deleter_function:
            # Delete pages in reverse order (deepest/child pages first)
            for page_identifier in reversed(pages_to_delete):
                try:
                    deleter_function(page_identifier)
                except Exception as e:
                    print(f"Warning: Failed to delete page {page_identifier}: {e}")

    # Register cleanup to run after test
    request.addfinalizer(cleanup)

    return register_page


@pytest.fixture(scope="session")
def guardrails_assignment_utils(client):
    """Create GuardrailsAssignmentUtils instance for assigning guardrails to entities"""
    from codemie_test_harness.tests.utils.guardrails_assignment_util import (
        GuardrailsAssignmentUtils,
    )

    return GuardrailsAssignmentUtils(client)


def pytest_sessionfinish(session):
    """Run cleanup code after all tests have finished.

    Session-scoped last-resort backstop. Per-fixture teardown
    (ProjectUtils.delete_project_cascade and friends) is the primary
    cleanup mechanism — this only catches whatever a fixture still
    missed. Every call is independently wrapped so one failure doesn't
    block the rest.

    Assistants/datasources/workflows/integrations/projects/MCP configs/budgets are all scoped
    to entities whose name contains THIS session's own random prefix
    (autotest_entity_prefix), so they can never touch another
    concurrently-running session's in-progress data — the project sweep
    additionally narrows via search="autotest-" for performance, but the
    predicate still requires the session prefix too, not "autotest-"
    alone. Skills are only scoped by created_by (matches every skill this
    TEST_USER created, across sessions — same as before this refactor,
    not narrowed further here). Providers are scoped to this session's own
    prefix as well (see delete_providers). Cost centers are scoped to this session's own
    name letters (see get_random_cost_center_name), and one still pinned to
    a project (409 on delete) gets one prefix-scoped retry: see
    delete_cost_centers' own docstring. Jira/Confluence/ADO
    cleanup is intentionally NOT done here — see test_clean_all_entities
    for that.

    OSS standalone only has integrations: assistants, skills, datasources,
    workflows and cost centers don't exist there (404/403 on every call), so
    those five are skipped outright instead of hitting the API and logging
    an error every run.
    """
    if not hasattr(session.config, "workerinput"):
        _release_marketplace_core_gates()

    if CredentialsManager.get_parameter("CLEANUP_DATA", "true").lower() != "true":
        return

    logger.info("Starting session cleanup...")
    client = get_client()
    prefix = autotest_entity_prefix
    common_filters = {"created_by": TEST_USER}
    has_full_platform = not EnvironmentResolver.is_oss_standalone()

    try:
        cleanup_utils.delete_integrations(
            client,
            IntegrationType.PROJECT,
            {**common_filters, "search": prefix},
            name_contains=prefix,
        )
    except Exception as e:
        logger.error(f"Failed to clean up project integrations: {e}")

    try:
        cleanup_utils.delete_integrations(
            client,
            IntegrationType.USER,
            {**common_filters, "search": prefix},
            name_contains=prefix,
        )
    except Exception as e:
        logger.error(f"Failed to clean up user integrations: {e}")

    if has_full_platform:
        try:
            cleanup_utils.delete_assistants(
                client, {**common_filters, "search": prefix}, name_contains=prefix
            )
        except Exception as e:
            logger.error(f"Failed to clean up assistants: {e}")

        try:
            cleanup_utils.delete_skills(
                client,
                {**common_filters, "search": prefix},
            )
        except Exception as e:
            logger.error(f"Failed to clean up skills: {e}")

        try:
            cleanup_utils.delete_datasources(
                client, {**common_filters, "name": prefix}, name_contains=prefix
            )
        except Exception as e:
            logger.error(f"Failed to clean up datasources: {e}")

        try:
            cleanup_utils.delete_workflows(
                client, {**common_filters, "name": prefix}, name_contains=prefix
            )
        except Exception as e:
            logger.error(f"Failed to clean up workflows: {e}")

    try:
        # search="autotest-" narrows the listing server-side (fast); the
        # predicate still requires THIS session's own prefix, not just
        # "autotest-" alone — matching any "autotest-"-shaped project
        # regardless of which session created it would risk deleting
        # another concurrently-running session's in-progress project on
        # this shared environment.
        ProjectUtils(client).delete_matching_projects(
            lambda n: prefix in n and n.startswith("autotest-"), search="autotest-"
        )
    except Exception as e:
        logger.error(f"Failed to clean up projects: {e}")

    if has_full_platform:
        try:
            # After the asset and project sweeps: a config an asset still links answers 409.
            cleanup_utils.delete_mcp_configs(client, prefix=prefix)
        except Exception as e:
            logger.error(f"Failed to clean up MCP configs: {e}")

        try:
            cleanup_utils.delete_providers(client, prefix=prefix)
        except Exception as e:
            logger.error(f"Failed to cleanup providers: {e}")

        try:
            cleanup_utils.delete_cost_centers(client, prefix=prefix)
        except Exception as e:
            logger.error(f"Failed to cleanup cost centers: {e}")

        try:
            cleanup_utils.delete_test_budgets(client, prefix=prefix)
        except Exception as e:
            logger.error(f"Failed to clean up budgets: {e}")

    logger.info("Session cleanup completed.")


# ---------------------------------------------------------------------------
# Marketplace admin approval gate
# ---------------------------------------------------------------------------


_CORE_GATES_RUN_ENV = "MARKETPLACE_CORE_GATES_RUN_ID"
_CORE_GATES_DIR = Path(tempfile.gettempdir()) / "marketplace-core-gates"
_core_gates_lease: Optional[FileLock] = None


def _core_gates_run_id() -> Optional[str]:
    return os.environ.get(_CORE_GATES_RUN_ENV)


def _core_gates_lease_path(run_id: str) -> Path:
    return _CORE_GATES_DIR / f"lease-{run_id}.lock"


def _core_gates_mutex() -> FileLock:
    return FileLock(str(_CORE_GATES_DIR / "state.lock"), timeout=120)


def _read_core_gates_state() -> Optional[dict]:
    try:
        return json.loads((_CORE_GATES_DIR / "state.json").read_text())
    except FileNotFoundError:
        return None


def _write_core_gates_state(state: dict) -> None:
    (_CORE_GATES_DIR / "state.json").write_text(json.dumps(state))


def _start_core_gates_lease() -> None:
    """Take the lease for this run and hold it until the process ends.

    The operating system drops the lock when the process dies, even after SIGKILL, so
    a later run can tell a finished run from a running one by trying to take the lease.
    """
    global _core_gates_lease
    run_id = uuid.uuid4().hex
    _CORE_GATES_DIR.mkdir(parents=True, exist_ok=True)
    _core_gates_lease = FileLock(str(_core_gates_lease_path(run_id)))
    _core_gates_lease.acquire()
    os.environ[_CORE_GATES_RUN_ENV] = run_id


def _core_gates_lease_is_held(run_id: str) -> bool:
    probe = FileLock(str(_core_gates_lease_path(run_id)))
    try:
        probe.acquire(timeout=0)
    except Timeout:
        return True
    probe.release()
    with contextlib.suppress(OSError):
        _core_gates_lease_path(run_id).unlink(missing_ok=True)
    return False


def _live_core_gates_runs(state: dict, exclude: str) -> List[str]:
    """Runs recorded in the state, other than `exclude`, whose process is still alive."""
    return [
        run_id
        for run_id in state["runs"]
        if run_id != exclude and _core_gates_lease_is_held(run_id)
    ]


def _release_marketplace_core_gates() -> None:
    """Give up this run's claim on the Core Gates override; runs once per run.

    Called from `pytest_sessionfinish` of the controller (or of the only process without
    xdist), after every worker has finished. The last live run puts the setting back as
    it was before the first run changed it, so a run that overlaps with another one
    never takes the thresholds away from it. A state left by a run that was killed has
    no live runs, so it is repaired here or by the next run that uses the thresholds.
    """
    run_id = _core_gates_run_id()
    if run_id is None:
        return
    try:
        with _core_gates_mutex():
            state = _read_core_gates_state()
            if state is None:
                return
            state["runs"] = _live_core_gates_runs(state, exclude=run_id)
            if state["runs"]:
                _write_core_gates_state(state)
                return
            original = state["original"]
            try:
                utils = MarketplaceManagementUtils(get_client())
                if utils.get_core_gates_setting() != original:
                    utils.restore_core_gates_setting(original)
                    logger.info(f"Marketplace core gates restored to {original}")
                (_CORE_GATES_DIR / "state.json").unlink(missing_ok=True)
            except Exception as e:
                _write_core_gates_state(state)
                logger.error(
                    f"Failed to restore the marketplace core gates (they were {original}); "
                    f"the next run will try again: {e}"
                )
    finally:
        if _core_gates_lease is not None:
            _core_gates_lease.release()
        with contextlib.suppress(OSError):
            _core_gates_lease_path(run_id).unlink(missing_ok=True)


@pytest.fixture(scope="session")
def marketplace_core_gates(client) -> CoreGates:
    """The core gate thresholds the marketplace tests build their data from.

    Production: the thresholds are only read and never changed. Any other stand: the
    run records itself and, if no earlier run left a record, the setting as it was
    (overridden or not, and its value); then the thresholds are set to CORE_GATE_MINIMUM
    if they differ. A record left by a run that was killed is kept, so its original
    value is not mistaken for the stand's own. `_release_marketplace_core_gates` puts the
    setting back once no live run needs it. Either way the result is what the stand
    reports now, so the tests need no checks of their own.
    """
    utils = MarketplaceManagementUtils(client)
    if EnvironmentResolver.is_production():
        return CoreGates.from_config(utils.get_gates_config())
    run_id = _core_gates_run_id()
    if run_id is None:
        gates = utils.ensure_core_gates(
            CORE_GATE_MINIMUM, CORE_GATE_MINIMUM, CORE_GATE_MINIMUM
        )
    else:
        with _core_gates_mutex():
            state = _read_core_gates_state() or {
                "original": utils.get_core_gates_setting(),
                "runs": [],
            }
            state["runs"] = [*_live_core_gates_runs(state, exclude=run_id), run_id]
            _write_core_gates_state(state)
            gates = utils.ensure_core_gates(
                CORE_GATE_MINIMUM, CORE_GATE_MINIMUM, CORE_GATE_MINIMUM
            )
    return CoreGates.from_config(gates)


@pytest.fixture(scope="session")
def marketplace_short_description(marketplace_core_gates) -> str:
    """A description one character below the stand's description_min, for CRITICAL findings."""
    return build_short_description(marketplace_core_gates)


@pytest.fixture(scope="session")
def marketplace_management_utils(client, marketplace_core_gates):
    """Marketplace-management endpoints called as the harness admin user."""
    return MarketplaceManagementUtils(client)


def _marketplace_persona_mode() -> bool:
    """True when the submitter is the static persona instead of a user made in Keycloak.

    Always on production (no users are created there). `MARKETPLACE_SUBMITTER_PERSONA=true`
    switches it on elsewhere, only so the persona path can be verified on a preview stand.
    """
    return (
        EnvironmentResolver.is_production()
        or str(
            CredentialsManager.get_parameter("MARKETPLACE_SUBMITTER_PERSONA", "false")
        ).lower()
        == "true"
    )


def _persona_submitter(llm_model: str) -> MarketplaceSubmitter:
    """The existing non-admin persona (AUTH_USERNAME_DEFAULT) as the submitter.

    Never falls back to the admin account: an admin's publish skips the review queue, so
    a missing or admin persona fails here with a message instead of queuing nothing.
    The assistants go to the persona's own personal project, found from its profile (the
    login name when the profile names none).
    """
    username = CredentialsManager.get_parameter("AUTH_USERNAME_DEFAULT")
    password = CredentialsManager.get_parameter("AUTH_PASSWORD_DEFAULT")
    assert_that(
        bool(username and password),
        equal_to(True),
        "AUTH_USERNAME_DEFAULT / AUTH_PASSWORD_DEFAULT are not set: the marketplace "
        "submitter persona is unavailable",
    )
    assert_that(
        username == CredentialsManager.get_parameter("AUTH_USERNAME"),
        equal_to(False),
        "AUTH_USERNAME_DEFAULT is the admin account; a submitter must be a plain user, "
        "because an admin's publish skips the review queue",
    )
    user_client = get_client(username=username, password=password)
    assert_principal_is(user_client, username, not_admin=True)
    project = personal_project_of(user_client.users.about_me()) or username
    return MarketplaceSubmitter(
        username, password, user_client, llm_model, project=project
    )


@pytest.fixture(scope="module")
def marketplace_submitter(request, default_llm, marketplace_core_gates):
    """A plain user (no admin or maintainer role) who owns and submits assistants.

    Created once per module and worker; the role is verified so that a stand that
    makes every user an admin fails here instead of passing the refusal checks.
    On production, and wherever `MARKETPLACE_SUBMITTER_PERSONA=true` (a switch that
    exists only to verify the persona path on a preview stand), the user is the static
    persona AUTH_USERNAME_DEFAULT: nothing is created or deleted in Keycloak.
    Depends on `marketplace_core_gates`, so every assistant factory built on it runs
    after the gate thresholds are set.
    """
    if _marketplace_persona_mode():
        yield _persona_submitter(default_llm.base_name)
        return
    keycloak_utils = request.getfixturevalue("keycloak_utils")
    with new_logged_in_user(
        keycloak_utils, user_email("submitter"), admin=False
    ) as user:
        assert_principal_is(user.client, user.email, not_admin=True)
        yield MarketplaceSubmitter(
            user.email, user.password, user.client, default_llm.base_name
        )


@pytest.fixture
def marketplace_assistants_to_delete(marketplace_submitter, client):
    """Collects the assistants a test creates for the submitter and deletes them on teardown."""
    created = []
    yield created
    for assistant in created:
        delete_submitter_assistant(marketplace_submitter, client, assistant.id)


@pytest.fixture
def delete_marketplace_assistant(
    marketplace_submitter, client, marketplace_assistants_to_delete
):
    """Deletes an assistant right away (for one that is public) and drops it from the teardown list."""

    def _delete(assistant) -> None:
        delete_submitter_assistant(marketplace_submitter, client, assistant.id)
        marketplace_assistants_to_delete.remove(assistant)

    return _delete


@pytest.fixture
def draft_assistant(
    marketplace_submitter, marketplace_assistants_to_delete, marketplace_core_gates
):
    """Factory: an assistant of the submitter that was never published."""

    def _create(name=None, categories=None, mcp_servers=None, assistant_ids=None):
        assistant = marketplace_submitter.create_assistant(
            build_marketplace_submission(
                marketplace_core_gates,
                name=name,
                categories=categories,
                mcp_servers=mcp_servers,
                assistant_ids=assistant_ids,
            )
        )
        marketplace_assistants_to_delete.append(assistant)
        return assistant

    return _create


@pytest.fixture
def pending_assistant(
    marketplace_submitter, marketplace_assistants_to_delete, draft_assistant
):
    """Factory: an assistant the submitter published, waiting in the review queue."""

    def _create(name=None, categories=None, mcp_servers=None):
        assistant = draft_assistant(
            name=name, categories=categories, mcp_servers=mcp_servers
        )
        marketplace_submitter.submit_for_review(assistant)
        return assistant

    return _create


@pytest.fixture
def critical_pending_assistant(
    pending_assistant,
    marketplace_submitter,
    marketplace_management_utils,
    marketplace_short_description,
):
    """Factory: a queued assistant whose live gate recompute reports a CRITICAL finding.

    The publish route refuses CRITICAL content from a plain user, but the gates are
    recomputed on every read of the queue, so shortening the description after the
    submission produces the finding while the assistant stays PENDING_REVIEW.
    """

    def _create(name=None, categories=None):
        assistant = pending_assistant(name=name, categories=categories)
        marketplace_submitter.edit_description(assistant, marketplace_short_description)
        detail = marketplace_management_utils.get_detail(assistant.id)
        assert_that(
            [
                finding.rule
                for finding in detail.gate_findings
                if finding.severity == CRITICAL
            ],
            has_item(DESCRIPTION_LENGTH_RULE),
            "the edited description must make the gate recompute report a CRITICAL finding",
        )
        assert_that(detail.marketplace_status, equal_to(PENDING_REVIEW))
        return assistant

    return _create


@pytest.fixture
def approved_assistant(
    pending_assistant, marketplace_management_utils, assistant_utils
):
    """Factory: an assistant the admin approved (APPROVED, verified, in the marketplace).

    Returns once the marketplace listing shows the assistant: indexing runs in the
    background after the approval, and the UI tests look for the card straight away.
    """

    def _create(name=None, categories=None, mcp_servers=None):
        assistant = pending_assistant(
            name=name, categories=categories, mcp_servers=mcp_servers
        )
        version = marketplace_management_utils.get_detail(
            assistant.id
        ).marketplace_version
        marketplace_management_utils.approve(assistant.id, expected_version=version)
        listed = poll_marketplace_listing(assistant_utils, assistant.id, listed=True)
        assert_that(
            listed,
            has_item(assistant.id),
            "the approved assistant did not appear in the marketplace listing in time",
        )
        return assistant

    return _create


@pytest.fixture
def rejected_assistant(pending_assistant, marketplace_management_utils):
    """Factory: an assistant the admin rejected with a reason (kept on `decision_reason`)."""

    def _create(name=None, categories=None, reason=VALID_REASON):
        assistant = pending_assistant(name=name, categories=categories)
        version = marketplace_management_utils.get_detail(
            assistant.id
        ).marketplace_version
        marketplace_management_utils.reject(
            assistant.id, reason, expected_version=version
        )
        assistant.decision_reason = reason
        return assistant

    return _create


@pytest.fixture
def assistant_in_marketplace_state(
    draft_assistant, pending_assistant, rejected_assistant, approved_assistant
):
    """Factory: one assistant of the submitter in the given state (draft, pending, rejected, verified)."""
    factories = {
        "draft": draft_assistant,
        "pending": pending_assistant,
        "rejected": rejected_assistant,
        "verified": approved_assistant,
    }

    def _create(state):
        return factories[state]()

    return _create
