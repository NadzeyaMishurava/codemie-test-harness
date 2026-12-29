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

"""Test data for the hosted application favorites tests: the filters of the list, the ways a
favorite stops being readable, and the other favorites a user already holds."""

from dataclasses import dataclass
from typing import Any, Callable

from codemie_test_harness.tests.test_data.hosted_application_category_test_data import (
    OVERSIZED_FILTER_COUNT,
    OVERSIZED_FILTER_LENGTH,
)
from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    REVOCATIONS,
    Revocation,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.yaml_utils import (
    AssistantModel,
    StateModel,
    WorkflowYamlModel,
    prepare_yaml_content,
)

ACCESS_DENIED_MESSAGE = "Access denied"
SUSPENSION_REASON = "Security review by an automated test"
# Roles that manage an application of a SharingWorld and so still read it while it is suspended.
MANAGER_ROLES = ["creator", "project_admin", "platform_admin"]
# The catalog keeps filter text to 200 characters.
OVERLONG_FILTER_TEXT = "x" * 201


def _share_with(owner, recipient, app_id):
    return owner.service.share_with_users(app_id, [recipient.user_id])


def _delete_and_wait_until_purged(owner, recipient, app_id):
    owner.apps.delete_app(app_id)
    owner.apps.wait_until_purged(app_id)


# A reader loses access to an application they favorited: access taken away, the application made
# private again, deleted, and deleted until its files are purged.
LOST_READ_ACCESS: list[Revocation] = [
    *REVOCATIONS,
    Revocation("purge", _share_with, _delete_and_wait_until_purged),
]
# The ones that run within the production time limit of a test; waiting for the purge does not.
PROD_SAFE_LOSSES = {"unpublish", "unshare", "delete"}


@dataclass(frozen=True)
class FavoritesFilter:
    """A filter of the hosted favorites list and the application it keeps of two favorites.

    arguments builds the filter from a SimpleNamespace holding the favorites of the test:
    plain (the user's own application in their personal project, not shared) and other
    (an application of another creator, shared with the project, in a category).
    """

    id: str
    arguments: Callable[[Any], dict]
    keeps: str


FAVORITES_FILTERS = [
    FavoritesFilter("search", lambda world: {"search": world.other.name}, "other"),
    FavoritesFilter("project", lambda world: {"project": [world.project]}, "other"),
    FavoritesFilter(
        "categories", lambda world: {"categories": [world.category_id]}, "other"
    ),
    FavoritesFilter(
        "created_by", lambda world: {"created_by": world.creator_name}, "other"
    ),
    FavoritesFilter("shared", lambda world: {"shared": True}, "other"),
    FavoritesFilter("not_shared", lambda world: {"shared": False}, "plain"),
]


@dataclass(frozen=True)
class MalformedFilter:
    """A filter the favorites list refuses as invalid."""

    id: str
    arguments: Callable[[], dict]


INVALID_FAVORITE_FILTERS = [
    MalformedFilter(
        "too_many_categories",
        lambda: {
            "categories": [
                f"{get_random_name()}-{index}"
                for index in range(OVERSIZED_FILTER_COUNT)
            ]
        },
    ),
    MalformedFilter(
        "overlong_category", lambda: {"categories": ["x" * OVERSIZED_FILTER_LENGTH]}
    ),
    MalformedFilter(
        "too_many_projects",
        lambda: {
            "project": [
                f"{get_random_name()}-{index}"
                for index in range(OVERSIZED_FILTER_COUNT)
            ]
        },
    ),
    MalformedFilter("overlong_search", lambda: {"search": OVERLONG_FILTER_TEXT}),
    MalformedFilter(
        "overlong_created_by", lambda: {"created_by": OVERLONG_FILTER_TEXT}
    ),
]


def simple_workflow_yaml(model: str) -> str:
    """A workflow of one state that runs one assistant: the smallest workflow the platform accepts."""
    workflow = WorkflowYamlModel(
        assistants=[
            AssistantModel(
                id="helper", model=model, system_prompt="You are a helpful assistant"
            )
        ],
        states=[StateModel(id="helper", assistant_id="helper")],
    )
    return prepare_yaml_content(workflow.model_dump(exclude_none=True))
