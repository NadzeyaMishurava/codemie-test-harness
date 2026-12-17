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
"""UI test data for the searchable Resource picker of the scheduler form.

Grounding (frontend): src/utils/settingsUIConfig.ts:962 (resource_id is a resourceSelect labelled
"Resource"); src/pages/integrations/components/SettingsForm/CredentialFields.tsx:348-354 (disabled
until a Resource Type is chosen, single value, "Search…" filter); hooks/useResourceOptions.ts:51-66
(each type queries only its own endpoint; label is the name, datasource repo_name; value the id);
src/pages/schedulers/NewUserSchedulerPage.tsx:38 (info toast "Scheduler created successfully");
src/store/assistants.ts:590 (12 assistant options per search).
"""

from dataclasses import dataclass, field
from typing import Optional

from codemie_sdk.models.integration import Integration

SCHEDULER_CREATED_TOAST = "Scheduler created successfully"
SCHEDULER_TIMEZONE = "UTC"
# Long enough for AC-5 (no maximum length on the search).
LONG_SEARCH_QUERY = "q" * 500
# Assistants that share one name token, more than the 200px panel shows at once.
SCROLL_RESULT_COUNT = 8
# Empty-search assistant options the form loads (assistants.ts:590 per_page default).
ASSISTANT_OPTIONS_PAGE_SIZE = 12

RESOURCE_TYPE_LABELS = {
    "assistant": "Assistant",
    "workflow": "Workflow",
    "datasource": "Datasource",
}


@dataclass(frozen=True)
class SeededResource:
    """A resource created for the test: the name the picker shows and the id it saves."""

    name: str
    id: str


@dataclass(frozen=True)
class ResourcePair:
    """Two resources of one type: the picker selects the first, then replaces it with the second."""

    resource_type: str
    first: SeededResource
    second: SeededResource

    @property
    def type_label(self) -> str:
        return RESOURCE_TYPE_LABELS[self.resource_type]


@dataclass(frozen=True)
class TokenResources:
    """One assistant, one workflow and one datasource whose names all contain the token.

    ``ids`` maps each type to the id of its seeded resource, when the fixture records it.
    """

    token: str
    names: dict
    ids: dict = field(default_factory=dict)

    def name_of(self, resource_type: str) -> str:
        return self.names[resource_type]

    def id_of(self, resource_type: str) -> str:
        return self.ids[resource_type]

    def names_other_than(self, resource_type: str) -> list:
        return [name for kind, name in self.names.items() if kind != resource_type]


def saved_resource_id(integration: Integration) -> Optional[str]:
    """The resource_id credential value of a saved scheduler."""
    return next(
        (
            value.value
            for value in integration.credential_values
            if value.key == "resource_id"
        ),
        None,
    )
