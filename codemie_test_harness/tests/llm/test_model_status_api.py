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

"""API tests for platform-wide model status management.

An administrator sets a model to Enabled, Disabled or Deprecated; the status is
stored once for the whole platform and every catalog reads it. Tests that change
a status or the global default restore them in a fixture teardown. The status and the
default are platform-wide, so those tests cannot overlap each other.
They carry ``xdist_group(name="model_status")``, so they run one after another on one worker.
"""

import pytest
from hamcrest import (
    assert_that,
    contains_inanyorder,
    contains_string,
    equal_to,
    has_entries,
    has_item,
    has_key,
    is_,
    is_not,
    none,
    not_none,
)
from requests import HTTPError

from codemie_sdk.models.llm import ModelStatus

from codemie_test_harness.tests.test_data.llm_model_status_test_data import (
    ADMIN_STATUS_ROUTES,
    CATALOG_STATUS_BY_STATUS,
    DEFAULT_REFUSAL_REASON,
    INVALID_BULK_REQUESTS,
    NON_RETIRED_STATUSES,
    NON_SELECTABLE_STATUSES,
    NOT_SELECTABLE_MESSAGE,
    RETIRE_REJECTIONS,
    RETIRED_NOT_SETTABLE_MESSAGE,
    STATUS_TRANSITION_IDS,
    STATUS_TRANSITIONS,
    UNAVAILABLE_REASON,
    allowed_model_disabled_message,
    default_model_disabled_message,
    not_selectable_details,
    retire_request_names,
    retired_status_locked_message,
    unknown_model_name,
)
from codemie_test_harness.tests.utils.user_model_override_utils import (
    UserModelOverrideUtils,
)


# @case platform-model-management_TC_001
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
@pytest.mark.parametrize(
    "initial_status, status", STATUS_TRANSITIONS, ids=STATUS_TRANSITION_IDS
)
def test_admin_sets_model_status_and_it_persists(
    llm_model_status_utils, status_test_model, initial_status, status
):
    base_name = status_test_model.base_name
    llm_model_status_utils.set_status(base_name, initial_status)
    llm_model_status_utils.wait_until_status_listed(base_name, initial_status)

    updated = llm_model_status_utils.set_status(base_name, status)

    assert_that(updated.base_name, equal_to(base_name))
    assert_that(
        updated.status,
        equal_to(status),
        "the PUT response must carry the requested status",
    )
    llm_model_status_utils.wait_until_status_listed(base_name, status)


# @case platform-model-management_TC_002
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
@pytest.mark.parametrize(
    "initial_status, status", STATUS_TRANSITIONS, ids=STATUS_TRANSITION_IDS
)
def test_regular_user_catalog_reflects_persisted_status(
    llm_model_status_utils, status_test_model, regular_client, initial_status, status
):
    base_name = status_test_model.base_name
    llm_model_status_utils.apply_status(base_name, initial_status)
    llm_model_status_utils.apply_status(base_name, status, regular_client)

    catalog = llm_model_status_utils.catalog_of(regular_client)

    assert_that(
        getattr(catalog.get(base_name), "status", None),
        equal_to(CATALOG_STATUS_BY_STATUS[status]),
        f"status the regular user's catalog shows for a {status.value} model "
        "(None: the model is not listed)",
    )


# @case platform-model-management_TC_003
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
def test_bulk_status_update_reports_per_item_results(
    llm_model_status_utils, status_test_models
):
    first, second = (model.base_name for model in status_test_models)
    unknown = unknown_model_name()

    summary = llm_model_status_utils.bulk_set_statuses(
        [
            (first, ModelStatus.DEPRECATED),
            (second, ModelStatus.DEPRECATED),
            (unknown, ModelStatus.DEPRECATED),
        ]
    )

    assert_that(summary.total, equal_to(3), "total items")
    assert_that(summary.succeeded, equal_to(2), "succeeded items")
    assert_that(summary.failed, equal_to(1), "failed items")
    results = {item.base_name: item for item in summary.results}
    assert_that(results[first].success, is_(True), f"result of {first}")
    assert_that(results[second].success, is_(True), f"result of {second}")
    assert_that(results[unknown].success, is_(False), "result of the unknown model")
    assert_that(
        results[unknown].error,
        contains_string(unknown),
        "the failed item must say which model was not found",
    )
    llm_model_status_utils.wait_until_status_listed(first, ModelStatus.DEPRECATED)
    llm_model_status_utils.wait_until_status_listed(second, ModelStatus.DEPRECATED)
    stored = {m.base_name: m.status for m in llm_model_status_utils.list_statuses()}
    assert_that(
        stored,
        has_entries({first: ModelStatus.DEPRECATED, second: ModelStatus.DEPRECATED}),
        "the valid items must be stored although another item failed",
    )
    assert_that(stored, is_not(has_key(unknown)))


# @case platform-model-management_TC_003
@pytest.mark.llm
@pytest.mark.api
def test_admin_status_update_of_unknown_model_is_rejected(llm_model_status_utils):
    unknown = unknown_model_name()

    with pytest.raises(HTTPError) as exc_info:
        llm_model_status_utils.set_status(unknown, ModelStatus.DISABLED)

    assert_that(
        exc_info.value.response.status_code,
        equal_to(404),
        "a model that is in no catalog must be reported as not found",
    )
    assert_that(
        llm_model_status_utils.status_of(unknown),
        is_(none()),
        "the unknown model must not appear in the admin list",
    )


# @case platform-model-management_TC_004
@pytest.mark.llm
@pytest.mark.api
@pytest.mark.parametrize(
    "call", list(ADMIN_STATUS_ROUTES.values()), ids=list(ADMIN_STATUS_ROUTES)
)
def test_non_admin_is_refused_on_model_status_routes(regular_client, call):
    # An unknown model name: were the route open, it would answer 404, never change data.
    with pytest.raises(HTTPError) as exc_info:
        call(regular_client.admin, unknown_model_name())

    assert_that(
        exc_info.value.response.status_code,
        equal_to(403),
        "a regular user must be forbidden on the model status routes",
    )


# @case platform-model-management_TC_016
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
@pytest.mark.parametrize("status", NON_SELECTABLE_STATUSES, ids=lambda s: s.value)
def test_global_default_rejects_non_selectable_model(
    llm_model_status_utils, status_test_model, saved_global_default, status
):
    base_name = status_test_model.base_name
    before = llm_model_status_utils.get_default()
    llm_model_status_utils.apply_status(base_name, status)

    with pytest.raises(HTTPError) as exc_info:
        llm_model_status_utils.set_default(base_name)

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    assert_that(response.text, contains_string(DEFAULT_REFUSAL_REASON[status]))
    after = llm_model_status_utils.get_default()
    assert_that(
        after.saved_base_name,
        equal_to(before.saved_base_name),
        "a refused default must not change the saved default",
    )
    assert_that(
        after.effective_base_name,
        equal_to(before.effective_base_name),
        "a refused default must not change the effective default",
    )


# @case platform-model-management_TC_016
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
def test_global_default_rejects_unknown_model(
    llm_model_status_utils, saved_global_default
):
    unknown = unknown_model_name()
    before = llm_model_status_utils.get_default()

    with pytest.raises(HTTPError) as exc_info:
        llm_model_status_utils.set_default(unknown)

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    assert_that(response.text, contains_string(unknown))
    after = llm_model_status_utils.get_default()
    assert_that(after.saved_base_name, equal_to(before.saved_base_name))
    assert_that(after.effective_base_name, equal_to(before.effective_base_name))


# @case platform-model-management_TC_017
@pytest.mark.llm
@pytest.mark.api
@pytest.mark.parametrize(
    "build_items, expected_text",
    list(INVALID_BULK_REQUESTS.values()),
    ids=list(INVALID_BULK_REQUESTS),
)
def test_bulk_status_request_rejects_invalid_input(
    llm_model_status_utils, build_items, expected_text
):
    with pytest.raises(HTTPError) as exc_info:
        llm_model_status_utils.bulk_set_statuses(build_items())

    response = exc_info.value.response
    assert_that(response.status_code, equal_to(422), response.text)
    assert_that(response.json()["error"]["message"], contains_string(expected_text))


def _refusal_message(call) -> str:
    """Run a call the platform must refuse with 400 and return the message it answers."""
    with pytest.raises(HTTPError) as exc_info:
        call()
    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    return response.json()["error"]["message"]


# @case disabled-models-project-level_TC_001
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
def test_disabled_model_is_refused_in_project_model_settings_and_returns_when_reenabled(
    client, llm_model_status_utils, project_utils, project, status_test_models
):
    override_utils = UserModelOverrideUtils(client)
    disabled, other = (model.base_name for model in status_test_models)
    llm_model_status_utils.apply_status(disabled, ModelStatus.DISABLED)

    # A project created while a model is disabled starts on an available default and
    # keeps every model allowed.
    all_models_project = project().name
    explicit_list_project = project().name
    created = project_utils.get_project_detail(all_models_project)
    assert_that(created.allowed_models, is_(none()), "a new project allows all models")
    assert_that(created.default_model, is_(not_none()))
    available = {
        name
        for model in llm_model_status_utils.catalog_of(client).values()
        for name in (model.base_name, model.deployment_name)
    }
    assert_that(
        available,
        has_item(created.default_model),
        "the default of a new project must be an available model",
    )
    assert_that(
        created.default_model,
        is_not(equal_to(disabled)),
        "a new project must not start on a disabled model",
    )
    stored_default = created.default_model

    # A disabled model can be neither added to the allowed models nor chosen as default.
    assert_that(
        _refusal_message(
            lambda: project_utils.restrict_models(
                all_models_project, [other, disabled], other
            )
        ),
        equal_to(allowed_model_disabled_message(disabled)),
        "adding a disabled model to the allowed models must be refused by name",
    )
    assert_that(
        _refusal_message(
            lambda: project_utils.set_default_model(all_models_project, disabled)
        ),
        equal_to(default_model_disabled_message(disabled)),
        "a disabled model must be refused as the project default",
    )
    unchanged = project_utils.get_project_detail(all_models_project)
    assert_that(
        unchanged.allowed_models, is_(none()), "a refused save must change nothing"
    )
    assert_that(unchanged.default_model, equal_to(stored_default))

    # A project limited to an available list, while the other model is still disabled.
    project_utils.restrict_models(explicit_list_project, [other], other)

    # The model list of the project that allows all models leaves the disabled model out;
    # every project keeps the available one.
    override_utils.wait_until_project_lists(all_models_project, disabled, listed=False)
    assert_that(
        override_utils.base_names_listed(client, all_models_project),
        has_item(other),
        f"an available model must stay listed for project {all_models_project}",
    )
    assert_that(
        override_utils.base_names_listed(client, explicit_list_project),
        has_item(other),
        f"an available model must stay listed for project {explicit_list_project}",
    )

    # A stored default that was disabled afterwards is refused when the save names no new default.
    llm_model_status_utils.apply_status(other, ModelStatus.DISABLED)
    assert_that(
        _refusal_message(
            lambda: project_utils.save_model_settings(explicit_list_project)
        ),
        equal_to(default_model_disabled_message(other)),
        "saving over a disabled stored default must be refused by name",
    )

    # After the models are enabled again, the project that allowed all models lists them
    # again, still allows all models, and the explicit list gains nothing.
    llm_model_status_utils.apply_status(disabled, ModelStatus.ENABLED)
    llm_model_status_utils.apply_status(other, ModelStatus.ENABLED)
    override_utils.wait_until_project_lists(all_models_project, disabled, listed=True)
    override_utils.wait_until_project_lists(explicit_list_project, other, listed=True)
    assert_that(
        project_utils.get_project_detail(all_models_project).allowed_models,
        is_(none()),
        "re-enabling must not turn an all-models project into an explicit list",
    )
    explicit_listed = override_utils.base_names_listed(client, explicit_list_project)
    assert_that(explicit_listed, has_item(other))
    assert_that(
        explicit_listed,
        is_not(has_item(disabled)),
        "a project limited to an explicit list must not gain the re-enabled model",
    )

    # A save with an available default and an available list is accepted unchanged.
    saved = project_utils.restrict_models(
        explicit_list_project, [other, disabled], other
    )
    assert_that(saved.allowed_models, contains_inanyorder(other, disabled))
    assert_that(saved.default_model, equal_to(other))
    stored = project_utils.get_project_detail(explicit_list_project)
    assert_that(stored.allowed_models, contains_inanyorder(other, disabled))
    assert_that(stored.default_model, equal_to(other))


def _error_of(call):
    """Run a call the platform must refuse and return (status code, error message)."""
    with pytest.raises(HTTPError) as exc_info:
        call()
    response = exc_info.value.response
    return response.status_code, response.json()["error"]["message"]


# @case model-retirement-with-asset-migration_TC_006
# PUT /v1/admin/llm/{base_name}/status on a retired model -> 409 (admin.py:539).
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
@pytest.mark.parametrize("status", NON_RETIRED_STATUSES, ids=lambda s: s.value)
def test_status_change_of_a_retired_model_is_rejected_and_it_stays_retired(
    llm_model_status_utils, retired_seed_model, status
):
    base_name = retired_seed_model.base_name

    code, message = _error_of(
        lambda: llm_model_status_utils.set_status(base_name, status)
    )

    assert_that(code, equal_to(409), "a retired model's status cannot be changed")
    assert_that(message, equal_to(retired_status_locked_message(base_name)))
    llm_model_status_utils.wait_until_status_listed(base_name, ModelStatus.RETIRED)


# @case model-retirement-with-asset-migration_TC_006
# A bulk item for a retired model fails on its own with the same text (admin.py:638).
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
def test_bulk_status_item_of_a_retired_model_fails_and_it_stays_retired(
    llm_model_status_utils, retired_seed_model
):
    base_name = retired_seed_model.base_name

    summary = llm_model_status_utils.bulk_set_statuses(
        [(base_name, ModelStatus.ENABLED)]
    )

    assert_that(summary.failed, equal_to(1), "failed items")
    result = summary.results[0]
    assert_that(result.base_name, equal_to(base_name))
    assert_that(result.success, is_(False), "the retired model's item must fail")
    assert_that(result.error, equal_to(retired_status_locked_message(base_name)))
    llm_model_status_utils.wait_until_status_listed(base_name, ModelStatus.RETIRED)


# @case model-retirement-with-asset-migration_TC_006
# Retiring a retired model again -> 409 'is retired' (llm_retirement_service.py:332).
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
def test_retiring_a_retired_model_again_is_rejected(
    llm_model_status_utils, retired_seed_model, status_test_model
):
    base_name = retired_seed_model.base_name

    code, message = _error_of(
        lambda: llm_model_status_utils.retire_model(
            base_name, status_test_model.base_name
        )
    )

    assert_that(code, equal_to(409), "a retired model cannot be retired again")
    assert_that(message, equal_to(retired_status_locked_message(base_name)))
    llm_model_status_utils.wait_until_status_listed(base_name, ModelStatus.RETIRED)
    llm_model_status_utils.wait_until_status_listed(
        status_test_model.base_name, ModelStatus.ENABLED
    )


# @case model-retirement-with-asset-migration_TC_007
# Status 'retired' is refused before the model is looked up (admin.py:527), so an
# unknown model is used: a pool model must never risk being retired.
@pytest.mark.llm
@pytest.mark.api
def test_status_endpoint_refuses_the_retired_status(llm_model_status_utils):
    unknown = unknown_model_name()

    code, message = _error_of(
        lambda: llm_model_status_utils.set_status(unknown, ModelStatus.RETIRED)
    )

    assert_that(
        code, equal_to(400), "'retired' cannot be set through the status endpoint"
    )
    assert_that(message, equal_to(RETIRED_NOT_SETTABLE_MESSAGE))


# @case model-retirement-with-asset-migration_TC_007
# A bulk request with any 'retired' item is rejected whole before anything applies
# (admin.py:606). The 'retired' item names an unknown model, never a pool model.
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
def test_bulk_status_request_with_a_retired_item_applies_nothing(
    llm_model_status_utils, status_test_model
):
    other = status_test_model.base_name

    code, message = _error_of(
        lambda: llm_model_status_utils.bulk_set_statuses(
            [
                (unknown_model_name(), ModelStatus.RETIRED),
                (other, ModelStatus.DEPRECATED),
            ]
        )
    )

    assert_that(code, equal_to(400), "a bulk request with a 'retired' item is refused")
    assert_that(message, equal_to(RETIRED_NOT_SETTABLE_MESSAGE))
    llm_model_status_utils.wait_until_status_listed(other, ModelStatus.ENABLED)


# @case model-retirement-with-asset-migration_TC_008
# Validation of POST /v1/admin/llm/{base_name}/retire (llm_retirement_service.py:332,
# :339, :379, :388, :402): every refusal happens before any asset or status changes.
# "first" (the chat source, or the valid side of a bad target) is a disposable model,
# and so is an embedding or speech-to-text source (a disposable LiteLLM model of that
# mode, set to Deprecated like "first"), so a regression that wrongly accepts the
# retire burns no model the stand keeps.
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
@pytest.mark.parametrize(
    "rejection", list(RETIRE_REJECTIONS.values()), ids=list(RETIRE_REJECTIONS)
)
def test_retire_rejects_an_invalid_source_or_target_and_changes_nothing(
    llm_model_status_utils,
    disposable_chat_model,
    disposable_model_factory,
    status_test_model,
    assistant_utils,
    assistant_factory,
    project,
    rejection,
):
    first = disposable_chat_model.base_name
    second = status_test_model.base_name
    typed = {
        kind: disposable_model_factory(kind).base_name for kind in rejection.disposable
    }
    created = assistant_factory.create(
        llm_model_type=first, project_name=project().name
    )
    # Each model is waited for in the catalog of its own type: a typed source never
    # shows in the chat catalog (see `wait_until_catalog_shows`).
    first_status_models = (("chat", first), *typed.items())
    for kind, name in first_status_models:
        llm_model_status_utils.apply_status(
            name, rejection.first_status, model_type=kind
        )
    llm_model_status_utils.apply_status(second, rejection.second_status)
    for kind, name in first_status_models:
        llm_model_status_utils.wait_until_status_listed(
            name, rejection.first_status, kind
        )
    llm_model_status_utils.wait_until_status_listed(second, rejection.second_status)
    source, target = retire_request_names(
        llm_model_status_utils.list_statuses(),
        first,
        second,
        rejection.source,
        rejection.target,
        disposable=typed,
    )

    code, message = _error_of(
        lambda: llm_model_status_utils.retire_model(source, target)
    )

    assert_that(code, equal_to(rejection.status_code), f"retire {source} -> {target}")
    assert_that(message, equal_to(rejection.message))
    for kind, name in first_status_models:
        llm_model_status_utils.wait_until_status_listed(
            name, rejection.first_status, kind
        )
    llm_model_status_utils.wait_until_status_listed(second, rejection.second_status)
    assert_that(
        assistant_utils.get_assistant_by_id(created.id).llm_model_type,
        equal_to(first),
        "a refused retire must not move the assistant to another model",
    )


# @case model-retirement-with-asset-migration_TC_004
# Retire rewrites image_generation_model on the assistant and its latest configuration:
# the target when it supports image generation, else NULL (llm_retirement_service.py:154,
# :157, :177); a row is counted once (:160). The initial configuration (version 1) carries
# the image model (assistant_version_service.py:75). Source and targets are disposable
# LiteLLM models: the source is image-capable and Enabled when the assistant is created
# (the image model must be selectable, management.py:238), then set to Deprecated. The
# assistant's main model is an Enabled "(Autotest)" model and must not change.
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
@pytest.mark.parametrize(
    "target_has_image_generation", [True, False], ids=["moved", "cleared"]
)
def test_retire_moves_or_clears_the_assistant_image_generation_model(
    llm_model_status_utils,
    disposable_model_factory,
    status_test_model,
    assistant_utils,
    assistant_factory,
    project,
    target_has_image_generation,
):
    source = disposable_model_factory(supports_image_generation=True).base_name
    target = disposable_model_factory(
        supports_image_generation=target_has_image_generation
    ).base_name
    main_model = status_test_model.base_name
    created = assistant_factory.create(
        llm_model_type=main_model,
        image_generation_model=source,
        project_name=project().name,
    )
    assistant = assistant_utils.get_assistant_by_id(created.id)
    assert_that(
        assistant.image_generation_model,
        equal_to(source),
        "precondition: the assistant stores the source as its image generation model",
    )
    latest_version = assistant.version_count
    llm_model_status_utils.apply_status(source, ModelStatus.DEPRECATED)
    llm_model_status_utils.wait_until_status_listed(source, ModelStatus.DEPRECATED)

    result = llm_model_status_utils.retire_model(source, target)

    assert_that(result.assistants_updated, equal_to(1), "the assistant is counted once")
    assert_that(
        result.assistant_configurations_updated,
        equal_to(1),
        "only the latest configuration of the assistant is rewritten",
    )
    llm_model_status_utils.wait_until_status_listed(source, ModelStatus.RETIRED)
    expected_image_model = target if target_has_image_generation else None
    migrated = assistant_utils.get_assistant_by_id(created.id)
    assert_that(
        migrated.image_generation_model,
        equal_to(expected_image_model),
        "image generation model after the retire",
    )
    assert_that(
        migrated.llm_model_type,
        equal_to(main_model),
        "the main model of the assistant must not change",
    )
    configuration = assistant_utils.get_assistant_version(created.id, latest_version)
    assert_that(
        configuration.image_generation_model,
        equal_to(expected_image_model),
        "image generation model of the latest configuration after the retire",
    )
    assert_that(
        configuration.llm_model_type,
        equal_to(main_model),
        "the main model of the latest configuration must not change",
    )


# @case model-retirement-with-asset-migration_TC_010
# Catalog omits retired models, also with include_all (llm_service.py:1262); choosing one
# is refused as 'model is not available' (llm_service.py:1533); the admin list keeps it
# as 'retired' (admin.py:504). The assistant is created as the admin in a fresh project:
# the refusal depends on the model, not on the caller.
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.api
def test_retired_model_is_hidden_from_users_refused_for_assistants_and_listed_for_admin(
    llm_model_status_utils,
    assistant_utils,
    project,
    regular_client,
    retired_seed_model,
):
    base_name = retired_seed_model.base_name

    assert_that(
        llm_model_status_utils.catalog_of(regular_client),
        is_not(has_key(base_name)),
        "the regular user's catalog must not list a retired model",
    )
    assert_that(
        [model.base_name for model in regular_client.llms.list(include_all=True)],
        is_not(has_item(base_name)),
        "include_all must not bring a retired model back",
    )
    with pytest.raises(HTTPError) as exc_info:
        assistant_utils.send_create_assistant_request(
            llm_model_type=base_name, project_name=project().name
        )
    response = exc_info.value.response
    assert_that(response.status_code, equal_to(400), response.text)
    error = response.json()["error"]
    assert_that(error["message"], equal_to(NOT_SELECTABLE_MESSAGE))
    assert_that(
        error["details"],
        equal_to(not_selectable_details(base_name, UNAVAILABLE_REASON)),
        "the refusal must name the model and say that it is not available",
    )
    assert_that(
        llm_model_status_utils.status_of(base_name),
        equal_to(ModelStatus.RETIRED),
        "the admin list must keep the retired model with status 'retired'",
    )
