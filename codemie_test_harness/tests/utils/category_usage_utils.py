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

"""Categories created for a test and the assistants, workflows and hosted apps that use them.

A category counts an item as marketplace when the item is published (``is_global`` true) and as
project otherwise. The seeder creates each kind in either state, through the existing helpers:
assistants and workflows as the session account in the shared test project, hosted apps as a
fresh plain user in their personal project.
"""

import logging
from typing import Any, Optional

from codemie_sdk.models.workflow import WorkflowMode

from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.test_data.category_usage_test_data import (
    TOTAL_FIELD,
    USAGE_COUNT_FIELDS,
)
from codemie_test_harness.tests.test_data.marketplace_test_data import (
    get_publishable_assistant_config,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.hosted_application_utils import HostedUser
from codemie_test_harness.tests.utils.yaml_utils import (
    AssistantModel,
    StateModel,
    WorkflowYamlModel,
    prepare_yaml_content,
)

logger = logging.getLogger(__name__)

# The seeder method that adds one item to each count.
_SEED_FOR_COUNT = {
    "project_assistant_count": "project_assistant",
    "marketplace_assistant_count": "marketplace_assistant",
    "project_workflow_count": "project_workflow",
    "marketplace_workflow_count": "marketplace_workflow",
    "project_hosted_app_count": "project_hosted_app",
    "marketplace_hosted_app_count": "marketplace_hosted_app",
}


def counts_of(category: Any) -> dict[str, int]:
    """The six usage counts and the total of a category response, by SDK field name."""
    return {
        field: getattr(category, field) for field in (*USAGE_COUNT_FIELDS, TOTAL_FIELD)
    }


class CategoryUsageSeeder:
    """Creates categories and the items that use them; ``cleanup`` removes them, items first.

    A category an item still carries cannot be deleted, so the items go before the categories.
    Published items are unpublished before they are deleted.
    """

    def __init__(
        self, categories_utils, assistant_utils, workflow_utils, hosted_people, llm
    ):
        self.categories_utils = categories_utils
        self.assistant_utils = assistant_utils
        self.workflow_utils = workflow_utils
        self.hosted_people = hosted_people
        self.llm = llm
        self._owner: Optional[HostedUser] = None
        self._category_ids: list[str] = []
        self._assistants: list[Any] = []
        self._published_assistant_ids: list[str] = []
        self._workflows: list[Any] = []
        self._published_workflow_ids: list[str] = []

    @property
    def hosted_owner(self) -> HostedUser:
        """The plain user who owns the hosted apps of the test, created on first use."""
        if self._owner is None:
            self._owner = self.hosted_people.user()
        return self._owner

    def category(self):
        """A new platform category; returns the create response."""
        created = self.categories_utils.create_category()
        self._category_ids.append(created.id)
        return created

    def project_assistant(self, category_ids: list[str]):
        created = self.assistant_utils.create_assistant(
            categories=category_ids, project_name=PROJECT
        )
        self._assistants.append(created)
        return created

    def marketplace_assistant(self, category_ids: list[str]):
        """An assistant whose content clears the publish gates, published under the categories."""
        config = {**get_publishable_assistant_config(), "categories": category_ids}
        created = self.assistant_utils.create_assistant(project_name=PROJECT, **config)
        self._assistants.append(created)
        self.assistant_utils.publish_assistant_to_marketplace(
            created.id, categories=category_ids, ignore_recommendations=True
        )
        self._published_assistant_ids.append(created.id)
        return created

    def project_workflow(self, category_ids: list[str]):
        name = get_random_name()
        created = self.workflow_utils.create_workflow(
            workflow_type=WorkflowMode.SEQUENTIAL,
            workflow_yaml=self._workflow_yaml(name),
            workflow_name=name,
            project_name=PROJECT,
            categories=category_ids,
        )
        self._workflows.append(created)
        return created

    def marketplace_workflow(self, category_ids: list[str]):
        created = self.project_workflow(category_ids)
        self.workflow_utils.publish_workflow_to_marketplace(created.id, category_ids)
        self._published_workflow_ids.append(created.id)
        return created

    def project_hosted_app(self, category_ids: list[str]):
        owner = self.hosted_owner
        return owner.apps.create_app(owner.personal_project, categories=category_ids)

    def marketplace_hosted_app(self, category_ids: list[str]):
        owner = self.hosted_owner
        created = owner.apps.create_app(owner.personal_project, categories=category_ids)
        owner.apps.publish(created.id, category_ids)
        return created

    def seed(self, category_id: str, counts: dict[str, int]) -> None:
        """Create, for each count, that many items using the category (others are left at 0)."""
        for field, number in counts.items():
            seed_one = getattr(self, _SEED_FOR_COUNT[field])
            for _ in range(number):
                seed_one([category_id])

    def _workflow_yaml(self, name: str) -> str:
        model = WorkflowYamlModel(
            enable_summarization_node=False,
            assistants=[
                AssistantModel(
                    id=name,
                    model=self.llm.base_name,
                    system_prompt="You are a helpful assistant.",
                )
            ],
            states=[StateModel(id=name, assistant_id=name)],
        )
        return prepare_yaml_content(model.model_dump(exclude_none=True))

    def cleanup(self) -> None:
        """Remove every item, then every category; a failure is logged and never stops the rest."""
        for assistant_id in self._published_assistant_ids:
            self._quietly(
                self.assistant_utils.unpublish_assistant_from_marketplace, assistant_id
            )
        for assistant in self._assistants:
            self._quietly(self.assistant_utils.delete_assistant, assistant)
        for workflow_id in self._published_workflow_ids:
            self._quietly(
                self.workflow_utils.unpublish_workflow_from_marketplace, workflow_id
            )
        for workflow in self._workflows:
            self._quietly(self.workflow_utils.delete_workflow, workflow)
        if self._owner is not None:
            self._quietly(self._owner.apps.cleanup)
        # A test may already have deleted its category; that delete then fails with 404.
        for category_id in self._category_ids:
            self._quietly(self.categories_utils.delete_category, category_id)

    @staticmethod
    def _quietly(call, *args) -> None:
        try:
            call(*args)
        except Exception as error:
            logger.warning(f"Category usage cleanup step failed: {error}")
