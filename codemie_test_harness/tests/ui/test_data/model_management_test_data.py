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

"""UI test data for the Model management administration page and the status
indicators of the model pickers and the models catalog."""

import re
from dataclasses import dataclass
from typing import Callable

import pytest
import yaml
from codemie_sdk.models.admin import AdminLLMModel
from codemie_sdk.models.llm import ModelStatus

MODELS_MANAGEMENT_PATH = "/settings/administration/models"
MODELS_MANAGEMENT_HEADING = "Global model management"
SETTINGS_UPDATED_TOAST = "Model settings updated"

# Column headers of the model table; the cost header continues with "(in / out)".
MODEL_TABLE_COLUMNS = [
    "Model",
    "Provider",
    "Capabilities",
    "Cost / 1M tokens",
    "Status",
]

# Labels exactly as the page spells them (not the acceptance-criteria wording).
STATUS_LABELS = {
    ModelStatus.ENABLED: "Enabled",
    ModelStatus.DISABLED: "Disabled",
    ModelStatus.DEPRECATED: "Deprecated",
}
BULK_ACTION_LABELS = {
    ModelStatus.ENABLED: "Enable",
    ModelStatus.DISABLED: "Disable",
    ModelStatus.DEPRECATED: "Deprecate",
}

# Value of the Status filter with nothing checked.
ALL_STATUSES_LABEL = "All statuses"

# Statuses the UI tests move a model to.
CHANGED_STATUSES = [ModelStatus.DEPRECATED, ModelStatus.DISABLED]


def expected_summary(shown: list[AdminLLMModel], total: int) -> str:
    """Start of the summary line for the models shown out of `total`, as the page words it.

    Only the shown count, the total and the premium count are given: the premium
    count follows the filtered rows, while the disabled and deprecated counts are
    not known to.
    """
    premium = sum(1 for model in shown if model.is_premium)
    return f"{len(shown)} of {total} models · {premium} premium"


@dataclass(frozen=True)
class ListFilter:
    """A filter of the model list: how to apply it and which models it keeps."""

    apply: Callable  # (ModelsManagementPage, target model) -> None
    keeps: Callable  # (model, target model) -> bool


LIST_FILTERS = {
    "search": ListFilter(
        apply=lambda page, target: page.search_models(target.label),
        keeps=lambda model, target: (
            target.label.lower() in model.label.lower()
            or target.label.lower() in model.base_name.lower()
        ),
    ),
    "provider": ListFilter(
        apply=lambda page, target: page.select_provider_of_model(target.base_name),
        keeps=lambda model, target: model.provider == target.provider,
    ),
}


def pick_filter_target(models: list[AdminLLMModel]) -> AdminLLMModel:
    """A chat model with a provider: the filters are applied with its label and provider."""
    return next(
        model
        for model in sorted(models, key=lambda m: m.base_name)
        if model.model_type == "chat" and model.router_type is None and model.provider
    )


# ── Retiring a model ──────────────────────────────────────────────────────────

# A Retired model shows this badge text instead of a status select
# (ModelStatusBadge.tsx); the Status filter offers it as an option (ModelsManagementFilters.tsx).
RETIRED_STATUS_LABEL = "Retired"

# Row actions menu of a Deprecated chat model (ModelRowActions.tsx).
RETIRE_MENU_ITEM = "Retire model"

# Retire model popup (RetireModelModal.tsx).
RETIRE_DIALOG_TEXT = "Replacement model"
REPLACEMENT_PLACEHOLDER = "Select a model"
RETIRE_CONFIRM_BUTTON = "Retire model"
IMAGE_WARNING_TEXT = "doesn't support image generation"
# The popup shows the backend refusal; for a target that stopped being Enabled the
# backend names it as one that must be Enabled ("Target model is not enabled" /
# "Model '<target>' must be Enabled to receive migrated assets.").
TARGET_NOT_ENABLED_TITLE = "Target model is not enabled"


def target_not_enabled_pattern(target_base_name: str) -> re.Pattern:
    """Exact backend refusal for a target that is not Enabled: its title or its details
    (llm_retirement_service.py, 409 'Target model is not enabled')."""
    details = f"Model '{target_base_name}' must be Enabled to receive migrated assets."
    return re.compile(f"{re.escape(TARGET_NOT_ENABLED_TITLE)}|{re.escape(details)}")


# While the retire request runs the popup footer reads this; on success the body lists
# the result lines and the footer offers Close (RetireModelModal.tsx:122, :140, :169-172).
RETIRE_PROGRESS_TEXT = "Retiring model..."
RETIRE_RESULT_TEXT = "has been retired."
RETIRE_CLOSE_BUTTON = "Close"

# POST /v1/admin/llm/{base_name}/retire, the request the Retire model button sends.
RETIRE_MODEL_URL = re.compile(r"/v1/admin/llm/[^/?]+/retire(\?.*)?$")

# GET of the admin model list the page loads; the bulk status POST shares the prefix.
ADMIN_MODEL_LIST_URL = re.compile(r"/v1/admin/llm/status(\?.*)?$")


def image_warning(target_label: str, source_label: str) -> str:
    """Warning the popup shows for a replacement without image generation (AC wording)."""
    return (
        f"{target_label} doesn't support image generation. Assistants that use "
        f"{source_label} as their image model will switch to the platform default image model."
    )


def replacement_labels(models: list[AdminLLMModel], source: str) -> list[str]:
    """Labels the Replacement model list offers: Enabled chat models, no router, not the source."""
    return [
        model.label
        for model in models
        if model.model_type == "chat"
        and model.status == ModelStatus.ENABLED
        and model.router_type is None
        and model.base_name != source
    ]


def model_without_image_generation(
    models: list[AdminLLMModel], base_name: str
) -> AdminLLMModel:
    """The listed model, which the case needs without image generation (else the test is skipped)."""
    model = next(m for m in models if m.base_name == base_name)
    if model.supports_image_generation:
        pytest.skip(
            f"{base_name} supports image generation; the case needs one without"
        )
    return model


def first_listed_of_type(models: list[AdminLLMModel], model_type: str) -> AdminLLMModel:
    """First listed model of a type; the test is skipped when the stand has none."""
    model = next((m for m in models if m.model_type == model_type), None)
    if model is None:
        pytest.skip(f"No {model_type} model on this stand")
    return model


@dataclass(frozen=True)
class NoRetireRow:
    """A row that must render no actions menu: which model, and how its status is set.

    `pick` gets (listed models, the pool model of `status_test_model`). The pool model
    is set to `pool_status` through the API. With `served` the row's status is only
    rewritten in the list the page loads (nothing changes on the platform).
    """

    pick: Callable
    status: ModelStatus
    pool_status: ModelStatus
    served: bool

    def served_fields(self, model: AdminLLMModel) -> dict[str, dict]:
        """Fields the page is served for the row (none when the status is real)."""
        return {model.base_name: {"status": self.status.value}} if self.served else {}


NO_RETIRE_ROWS = {
    "enabled_chat": NoRetireRow(
        pick=lambda models, pool: pool,
        status=ModelStatus.ENABLED,
        pool_status=ModelStatus.ENABLED,
        served=False,
    ),
    "disabled_chat": NoRetireRow(
        pick=lambda models, pool: pool,
        status=ModelStatus.DISABLED,
        pool_status=ModelStatus.DISABLED,
        served=False,
    ),
    "deprecated_embedding": NoRetireRow(
        pick=lambda models, pool: first_listed_of_type(models, "embedding"),
        status=ModelStatus.DEPRECATED,
        pool_status=ModelStatus.ENABLED,
        served=True,
    ),
    "deprecated_speech_to_text": NoRetireRow(
        pick=lambda models, pool: first_listed_of_type(models, "audio_transcription"),
        status=ModelStatus.DEPRECATED,
        pool_status=ModelStatus.ENABLED,
        served=True,
    ),
}


def retire_result_lines(
    source_label: str, assistants: int, workflows: int, skipped: int
) -> list[str]:
    """Lines of the popup body after a successful retire (RetireModelModal.tsx:169-172)."""
    return [
        f"{source_label} has been retired.",
        f"Assistants migrated: {assistants}",
        f"Workflows migrated: {workflows}",
        f"Workflows skipped: {skipped}",
    ]


def workflow_assistant_models(yaml_config: str) -> list[str]:
    """The ``model`` of every assistant in a workflow YAML, in order."""
    assistants = yaml.safe_load(yaml_config).get("assistants") or []
    return [assistant.get("model") for assistant in assistants]
