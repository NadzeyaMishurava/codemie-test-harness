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

"""Pytest fixtures shared by the workflow API tests."""

import logging
from types import SimpleNamespace

import pytest
from codemie_sdk.models.workflow import WorkflowCreateRequest, WorkflowMode

from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.yaml_utils import (
    WorkflowYamlModel,
    prepare_yaml_content,
)

logger = logging.getLogger(__name__)


@pytest.fixture
def yaml_workflow(workflow_utils):
    """Factory ``(WorkflowYamlModel) -> workflow``; every workflow it created is deleted after the test.

    Workflows are deleted newest first, so a parent goes before the child it runs.
    """
    created = []

    def _create(workflow_yaml: WorkflowYamlModel):
        workflow = workflow_utils.create_workflow(
            workflow_name=get_random_name(),
            workflow_type=WorkflowMode.SEQUENTIAL,
            workflow_yaml=prepare_yaml_content(
                workflow_yaml.model_dump(exclude_none=True)
            ),
        )
        created.append(workflow)
        return workflow

    yield _create
    for workflow in reversed(created):
        try:
            workflow_utils.delete_workflow(workflow)
        except Exception as e:
            logger.warning(f"Failed to delete workflow {workflow.id}: {e}")


def _delete_workflow_ids(workflow_utils, workflow_ids):
    """Delete each workflow, newest first, with its conversations, as ``yaml_workflow`` does."""
    for workflow_id in reversed(workflow_ids):
        try:
            workflow_utils.delete_workflow(SimpleNamespace(id=workflow_id))
        except Exception as e:
            logger.warning(f"Failed to delete workflow {workflow_id}: {e}")


@pytest.fixture
def save_workflow_yaml(workflow_utils):
    """Factory ``(yaml_config) -> WorkflowSaveResult``: create a workflow and return the whole save response.

    A contract rejection raises ``ContractValidationError`` and creates nothing; every workflow it did
    create is deleted after the test.
    """
    created = []

    def _save(yaml_config: str):
        result = workflow_utils.create_workflow_with_report(yaml_config)
        created.append(result["id"])
        return result

    yield _save
    _delete_workflow_ids(workflow_utils, created)


@pytest.fixture
def send_workflow_yaml(workflow_utils):
    """Factory ``(yaml_config, error_format=None) -> dict``: the raw create response, without raising on 4xx.

    Without ``error_format`` the backend answers in its default string format. A workflow the request
    created after all is deleted after the test.
    """
    created = []

    def _send(yaml_config: str, error_format: str = None):
        response = workflow_utils.send_request_to_create_workflow_endpoint(
            WorkflowCreateRequest(
                name=get_random_name(),
                description="Test Workflow",
                project=PROJECT,
                yaml_config=yaml_config,
            ),
            error_format=error_format,
        )
        # The handler may return the body or its unwrapped ``data``; an error body has neither id.
        workflow_id = (response.get("data") or {}).get("id") or response.get("id")
        if workflow_id:
            created.append(workflow_id)
        return response

    yield _send
    _delete_workflow_ids(workflow_utils, created)
