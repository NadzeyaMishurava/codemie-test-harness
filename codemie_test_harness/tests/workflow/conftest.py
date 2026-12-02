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

import pytest
from codemie_sdk.models.workflow import WorkflowMode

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
