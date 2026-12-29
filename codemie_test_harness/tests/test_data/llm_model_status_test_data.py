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

"""Test data for the model status API tests."""

from dataclasses import dataclass

import pytest
from codemie_sdk.models.admin import AdminLLMModel, LLMModelStatusBulkItem
from codemie_sdk.models.llm import ModelStatus

from codemie_test_harness.tests.utils.base_utils import get_random_name

# Statuses that make a model unusable as the global default.
NON_SELECTABLE_STATUSES = [ModelStatus.DEPRECATED, ModelStatus.DISABLED]

# What the platform answers when a model cannot be chosen for new work or as the default.
NOT_SELECTABLE_MESSAGE = "Model not selectable"
DEPRECATED_REASON = "model is deprecated"
UNAVAILABLE_REASON = "model is not available"

# The assistant detail explains the replacement of a Disabled model with this text.
DISABLED_FALLBACK_REASON = (
    "The configured model is disabled. An available fallback is used."
)

# A bulk status request may carry at most this many items.
BULK_UPDATE_LIMIT = 100


def not_selectable_details(base_name: str, reason: str) -> str:
    """Error details for a model that cannot be chosen."""
    return f"Model '{base_name}' is not selectable: {reason}"


def allowed_model_disabled_message(base_name: str) -> str:
    """What the platform answers when a Disabled model is added to a project's allowed models."""
    return (
        f"Model '{base_name}' is disabled and cannot be added to allowed_models; "
        "choose an available model"
    )


def default_model_disabled_message(base_name: str) -> str:
    """What the platform answers when a Disabled model is the project default being saved."""
    return f"default_model '{base_name}' is disabled; choose an available default model"


def unknown_model_name() -> str:
    """A base name that is in no catalog."""
    return f"{get_random_name()}-unknown-model"


# ── Non-admin access: route → call, parametrized by name ─────────────────────

ADMIN_STATUS_ROUTES = {
    "get_status_list": lambda admin, base_name: admin.list_llm_model_statuses(),
    "put_model_status": lambda admin, base_name: admin.set_llm_model_status(
        base_name, ModelStatus.DISABLED
    ),
    "post_bulk_status": lambda admin, base_name: admin.bulk_set_llm_model_statuses(
        [LLMModelStatusBulkItem(base_name=base_name, status=ModelStatus.DISABLED)]
    ),
    # @case model-retirement-with-asset-migration_TC_009
    "post_retire": lambda admin, base_name: admin.retire_llm_model(
        base_name, f"{base_name}-target"
    ),
}


# ── Invalid bulk requests: name → (builder of (base_name, status) items, text the refusal names) ──


def _duplicate_base_name_items() -> list[tuple[str, ModelStatus]]:
    base_name = unknown_model_name()
    return [(base_name, ModelStatus.DISABLED), (base_name, ModelStatus.DEPRECATED)]


def _over_limit_items() -> list[tuple[str, ModelStatus]]:
    prefix = unknown_model_name()
    return [
        (f"{prefix}-{index}", ModelStatus.DISABLED)
        for index in range(BULK_UPDATE_LIMIT + 1)
    ]


INVALID_BULK_REQUESTS = {
    "duplicate_base_name": (
        _duplicate_base_name_items,
        "duplicate base_name",
    ),
    "over_limit": (
        _over_limit_items,
        f"at most {BULK_UPDATE_LIMIT} items",
    ),
}

# ── Status changes: (status before, status set) ───────────────────────────────

STATUS_TRANSITIONS = [
    (ModelStatus.DISABLED, ModelStatus.ENABLED),
    (ModelStatus.ENABLED, ModelStatus.DISABLED),
    (ModelStatus.ENABLED, ModelStatus.DEPRECATED),
]
STATUS_TRANSITION_IDS = [f"{a.value}_to_{b.value}" for a, b in STATUS_TRANSITIONS]

# Status → the status the regular user's catalog shows for the model (None: not listed).
CATALOG_STATUS_BY_STATUS = {
    ModelStatus.ENABLED: ModelStatus.ENABLED,
    ModelStatus.DEPRECATED: ModelStatus.DEPRECATED,
    ModelStatus.DISABLED: None,
}

# Status → the reason the global default refusal names.
DEFAULT_REFUSAL_REASON = {
    ModelStatus.DEPRECATED: DEPRECATED_REASON,
    ModelStatus.DISABLED: UNAVAILABLE_REASON,
}


# ── Retiring a model ──────────────────────────────────────────────────────────

# The status endpoints refuse `retired`; only the retire operation sets it (admin.py).
RETIRED_NOT_SETTABLE_MESSAGE = (
    "Status 'retired' cannot be set through the status endpoints"
)

# Statuses an administrator might try to give a Retired model.
NON_RETIRED_STATUSES = [
    ModelStatus.ENABLED,
    ModelStatus.DISABLED,
    ModelStatus.DEPRECATED,
]


def retired_status_locked_message(base_name: str) -> str:
    """What the platform answers when the status of a Retired model is changed or retired again."""
    return f"Model '{base_name}' is retired; its status cannot be changed"


@dataclass(frozen=True)
class RetireRejection:
    """A retire request the platform must refuse before it changes anything.

    The two pool models are set to `first_status` and `second_status` first. `source`
    and `target` name the models of the request: "first", "second", "embedding",
    "audio_transcription", "router" or "unknown" (see `retire_request_names`).

    `disposable` lists the kinds ("embedding", "audio_transcription") the test adds as
    disposable LiteLLM models instead of taking one the stand keeps; each is set to
    `first_status` too. A source is always disposable: it is set to Deprecated, so a
    retire the platform wrongly accepts would retire it.
    """

    first_status: ModelStatus
    second_status: ModelStatus
    source: str
    target: str
    status_code: int
    message: str
    disposable: tuple[str, ...] = ()


SOURCE_NOT_DEPRECATED = "Source model is not deprecated"
TARGET_NOT_ENABLED = "Target model is not enabled"
UNSUPPORTED_MODEL_TYPE = "Unsupported model type"
MODEL_NOT_FOUND = "Model not found"
SAME_SOURCE_AND_TARGET = "Source and target are the same model"

_DEPRECATED, _ENABLED = ModelStatus.DEPRECATED, ModelStatus.ENABLED

RETIRE_REJECTIONS = {
    "source_enabled": RetireRejection(
        _ENABLED, _ENABLED, "first", "second", 409, SOURCE_NOT_DEPRECATED
    ),
    "target_deprecated": RetireRejection(
        _DEPRECATED, _DEPRECATED, "first", "second", 409, TARGET_NOT_ENABLED
    ),
    "target_disabled": RetireRejection(
        _DEPRECATED, ModelStatus.DISABLED, "first", "second", 409, TARGET_NOT_ENABLED
    ),
    "embedding_source": RetireRejection(
        _DEPRECATED,
        _ENABLED,
        "embedding",
        "second",
        400,
        UNSUPPORTED_MODEL_TYPE,
        disposable=("embedding",),
    ),
    "embedding_target": RetireRejection(
        _DEPRECATED, _ENABLED, "first", "embedding", 400, UNSUPPORTED_MODEL_TYPE
    ),
    "speech_to_text_source": RetireRejection(
        _DEPRECATED,
        _ENABLED,
        "audio_transcription",
        "second",
        400,
        UNSUPPORTED_MODEL_TYPE,
        disposable=("audio_transcription",),
    ),
    "speech_to_text_target": RetireRejection(
        _DEPRECATED,
        _ENABLED,
        "first",
        "audio_transcription",
        400,
        UNSUPPORTED_MODEL_TYPE,
    ),
    "router_target": RetireRejection(
        _DEPRECATED, _ENABLED, "first", "router", 400, UNSUPPORTED_MODEL_TYPE
    ),
    "unknown_source": RetireRejection(
        _DEPRECATED, _ENABLED, "unknown", "second", 404, MODEL_NOT_FOUND
    ),
    "same_model": RetireRejection(
        _DEPRECATED, _ENABLED, "first", "first", 400, SAME_SOURCE_AND_TARGET
    ),
}


def retire_request_names(
    models: list[AdminLLMModel],
    first: str,
    second: str,
    *keys: str,
    disposable: dict[str, str] | None = None,
) -> list[str]:
    """Base names for the keys of a `RetireRejection`, from the admin list.

    `disposable` maps a kind to the base name of the disposable model the test added
    for it; that name is used instead of a model of the stand. The test is skipped
    when the stand has no model of another needed kind.
    """
    kinds = {
        "embedding": lambda m: m.model_type == "embedding",
        "audio_transcription": lambda m: m.model_type == "audio_transcription",
        "router": lambda m: m.model_type == "chat" and m.router_type is not None,
    }
    fixed = {
        "first": first,
        "second": second,
        "unknown": unknown_model_name(),
        **(disposable or {}),
    }
    names = []
    for key in keys:
        if key in fixed:
            names.append(fixed[key])
            continue
        model = next((m for m in models if m.enabled and kinds[key](m)), None)
        if model is None:
            pytest.skip(f"No {key} model on this stand")
        names.append(model.base_name)
    return names
