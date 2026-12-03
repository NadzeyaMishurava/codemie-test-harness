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

"""API tests for the admin re-sync of workflow MCP rows.

``POST /v1/admin/workflows/resync-mcp-rows`` rebuilds the MCP server rows of every stored
workflow and audits them. It is admitted for admins and maintainers. Only ``dry_run=true``
is called here: it reports what a real run would rewrite and writes nothing, so it is safe
on a shared stand.
"""

import pytest
from hamcrest import assert_that, equal_to, instance_of, is_
from requests import HTTPError

from codemie_test_harness.tests.test_data.mcp_linked_usage_test_data import (
    ENTRY_LINK,
    entry_of,
)
from codemie_test_harness.tests.utils.mcp_linked_assets_utils import mcp_workflow_yaml

_COUNTERS = ("rewritten", "unchanged", "skipped", "audit_pairs", "audit_workflows")


# The re-sync holds a deployment-wide lock (a parallel run is refused with 409), so the
# tests that start it share one xdist worker under --dist=loadgroup and run one by one.
RESYNC_GROUP = "workflow_mcp_rows_resync"


def _report_types(report) -> dict:
    """Field name -> type name of every field of a re-sync report."""
    return {name: type(value).__name__ for name, value in report.model_dump().items()}


def _workflow_rows_of(client, config_id: str) -> tuple:
    """Workflows the MCP rows link to ``config_id`` (the list filter reads the rows), and
    the config's linked workflows count."""
    page = client.workflows.list_page(filters={"mcp_config_ids": [config_id]})
    count = client.mcp_configs.get(config_id).linked_workflows_count
    return [w.id for w in page.data], count


_EXPECTED_TYPES = {
    "dry_run": "bool",
    **dict.fromkeys(_COUNTERS, "int"),
    "audit_mismatches": "list",
    "ok": "bool",
}


@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.xdist_group(name=RESYNC_GROUP)
def test_admin_dry_run_reports_without_writing(
    client, admin_client, catalog_mcp_config, mcp_linked_assets
):
    # @case mcp-servers-as-rows-catalog_TC_015
    config = catalog_mcp_config()
    workflow = mcp_linked_assets.workflow(
        mcp_workflow_yaml(
            mcp_linked_assets.llm_model, [[entry_of(ENTRY_LINK, config.id)]]
        )
    )
    # The rows are read by the workflow's owner, who always sees it; the admin only runs
    # the re-sync.
    rows_before = _workflow_rows_of(client, config.id)

    report = admin_client.admin.resync_workflow_mcp_rows(dry_run=True)

    assert_that(report.dry_run, is_(True))
    assert_that(_report_types(report), equal_to(_EXPECTED_TYPES))
    assert_that(report.ok, instance_of(bool))
    # The run's own workflow keeps its MCP rows: same filtered list, same count.
    assert_that(rows_before, equal_to(([workflow.id], 1)))
    assert_that(_workflow_rows_of(client, config.id), equal_to(rows_before))


@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.xdist_group(name=RESYNC_GROUP)
def test_maintainer_dry_run_is_admitted(maintainer_client):
    # @case mcp-servers-as-rows-catalog_TC_015
    report = maintainer_client.admin.resync_workflow_mcp_rows(dry_run=True)

    assert_that(report.dry_run, is_(True))
    assert_that(_report_types(report), equal_to(_EXPECTED_TYPES))


@pytest.mark.workflow
@pytest.mark.mcp
@pytest.mark.api
@pytest.mark.xdist_group(name=RESYNC_GROUP)
def test_plain_user_dry_run_is_refused(platform_user):
    # @case mcp-servers-as-rows-catalog_TC_015
    with pytest.raises(HTTPError) as exc_info:
        platform_user.client.admin.resync_workflow_mcp_rows(dry_run=True)

    assert_that(exc_info.value.response.status_code, equal_to(403))
