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

"""UI tests for the Model management administration page.

The browser runs as the configured account, which is an administrator. A status
changed here is platform-wide: the tests that change one restore it in a fixture
teardown through the API. Those tests cannot overlap each other, so they share one worker.
They carry ``xdist_group(name="model_status")``, so they run one after another on one worker.
"""

import pytest
from codemie_sdk.models.admin import AdminLLMModel
from codemie_sdk.models.llm import ModelStatus
from hamcrest import assert_that, equal_to

from codemie_test_harness.tests.ui.pageobject.administration.models_management_page import (
    ModelsManagementPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.project_management_page import (
    ProjectManagementPage,
)
from codemie_test_harness.tests.ui.pageobject.administration.settings_sidebar_page import (
    SettingsSidebarPage,
)
from codemie_test_harness.tests.ui.test_data.model_management_test_data import (
    ALL_STATUSES_LABEL,
    BULK_ACTION_LABELS,
    CHANGED_STATUSES,
    LIST_FILTERS,
    MODEL_TABLE_COLUMNS,
    NO_RETIRE_ROWS,
    RETIRED_STATUS_LABEL,
    STATUS_LABELS,
    target_not_enabled_pattern,
    expected_summary,
    image_warning,
    pick_filter_target,
    replacement_labels,
    model_without_image_generation,
    retire_result_lines,
    workflow_assistant_models,
)
from codemie_test_harness.tests.ui.test_data.model_management_pagination_test_data import (
    base_names,
    listed_models,
)
from codemie_test_harness.tests.utils.llm_model_status_utils import (
    AUTOTEST_MODEL_LABEL_SUFFIX,
)
from codemie_test_harness.tests.utils.yaml_utils import AssistantModel, StateModel


def _listed(llm_model_status_utils) -> list[AdminLLMModel]:
    """Models the page lists, in the order it shows them (config-disabled ones dropped)."""
    return listed_models(llm_model_status_utils.list_statuses())


def _listed_names(llm_model_status_utils) -> list[str]:
    """Base names in the order the paged list shows them."""
    return base_names(_listed(llm_model_status_utils))


# @case platform-model-management_TC_010
@pytest.mark.llm
@pytest.mark.ui
def test_admin_reaches_model_management_and_sees_the_admin_model_list(
    page, llm_model_status_utils
):
    # The Projects page renders the settings sidebar the tab is clicked in.
    ProjectManagementPage(page).navigate_to()
    SettingsSidebarPage(page).navigate_to_model_management()

    models_page = ModelsManagementPage(page)
    models_page.should_be_on_models_management_page()
    models_page.should_show_columns(MODEL_TABLE_COLUMNS)
    models_page.should_list_exactly_models(_listed_names(llm_model_status_utils))


# @case platform-model-management_TC_011
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
@pytest.mark.parametrize("status", CHANGED_STATUSES, ids=lambda s: s.value)
def test_admin_changes_a_model_status_in_the_row_select_and_applies_it(
    page, llm_model_status_utils, status_test_model, status
):
    base_name = status_test_model.base_name
    models_page = ModelsManagementPage(page)
    models_page.navigate_to()
    models_page.go_to_page_of_model(_listed_names(llm_model_status_utils), base_name)

    models_page.open_status_select(base_name)
    models_page.should_offer_status_options(STATUS_LABELS.values())
    models_page.choose_status(STATUS_LABELS[status])
    models_page.apply_changes()
    models_page.should_show_settings_updated_toast()

    llm_model_status_utils.wait_until_status_listed(base_name, status)
    models_page.navigate_to()
    models_page.go_to_page_of_model(_listed_names(llm_model_status_utils), base_name)
    models_page.should_show_row_status(base_name, STATUS_LABELS[status])


# @case platform-model-management_TC_012
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
@pytest.mark.parametrize("status", CHANGED_STATUSES, ids=lambda s: s.value)
def test_admin_changes_statuses_with_the_bulk_actions_menu(
    page, llm_model_status_utils, status_test_model, status
):
    base_name = status_test_model.base_name
    models_page = ModelsManagementPage(page)
    models_page.navigate_to()
    models_page.go_to_page_of_model(_listed_names(llm_model_status_utils), base_name)

    models_page.select_model_row(base_name)
    models_page.open_bulk_actions()
    models_page.should_offer_bulk_actions(BULK_ACTION_LABELS.values())
    models_page.choose_bulk_action(BULK_ACTION_LABELS[status])
    models_page.apply_changes()
    models_page.should_show_settings_updated_toast()

    llm_model_status_utils.wait_until_status_listed(base_name, status)
    models_page.navigate_to()
    models_page.go_to_page_of_model(_listed_names(llm_model_status_utils), base_name)
    models_page.should_show_row_status(base_name, STATUS_LABELS[status])


# @case platform-model-management_TC_019
@pytest.mark.llm
@pytest.mark.ui
@pytest.mark.parametrize(
    "list_filter", list(LIST_FILTERS.values()), ids=list(LIST_FILTERS)
)
def test_management_list_filters_narrow_the_list_and_update_the_summary(
    page, llm_model_status_utils, list_filter
):
    # The summary total counts the listed models, not the whole admin status list.
    models = _listed(llm_model_status_utils)
    target = pick_filter_target(models)
    kept = [model for model in models if list_filter.keeps(model, target)]
    models_page = ModelsManagementPage(page)
    models_page.navigate_to()
    # The provider filter reads the provider from the target's row, so open its page.
    models_page.go_to_page_of_model(base_names(models), target.base_name)

    list_filter.apply(models_page, target)

    models_page.should_list_exactly_models([model.base_name for model in kept])
    models_page.should_show_summary(expected_summary(kept, len(models)))


# @case platform-model-management_TC_019
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
@pytest.mark.parametrize("status", CHANGED_STATUSES, ids=lambda s: s.value)
def test_management_status_filter_narrows_the_list_and_clearing_restores_it(
    page, llm_model_status_utils, status_test_model, status
):
    llm_model_status_utils.set_status(status_test_model.base_name, status)
    llm_model_status_utils.wait_until_status_listed(status_test_model.base_name, status)
    models = _listed(llm_model_status_utils)
    kept = [model for model in models if model.status == status]
    models_page = ModelsManagementPage(page)
    models_page.navigate_to()

    models_page.toggle_status_filter_option(STATUS_LABELS[status])

    models_page.should_show_status_filter_value(STATUS_LABELS[status])
    models_page.should_list_exactly_models([model.base_name for model in kept])
    models_page.should_show_summary(expected_summary(kept, len(models)))

    models_page.toggle_status_filter_option(STATUS_LABELS[status])

    models_page.should_show_status_filter_value(ALL_STATUSES_LABEL)
    models_page.should_list_exactly_models([model.base_name for model in models])
    models_page.should_show_summary(expected_summary(models, len(models)))


def _deprecate(llm_model_status_utils, base_name: str) -> None:
    """Set a pool model to Deprecated and wait until the admin list shows it."""
    llm_model_status_utils.apply_status(base_name, ModelStatus.DEPRECATED)
    llm_model_status_utils.wait_until_status_listed(base_name, ModelStatus.DEPRECATED)


# @case model-retirement-with-asset-migration_TC_001
# Menu item and popup: ModelRowActions.tsx:43, RetireModelModal.tsx:89 (options), :147
# (confirm disabled without a target), :200 (warning). The source row is served with
# image generation, so the warning is the one AC-13 describes; nothing is retired.
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
def test_retire_action_on_a_deprecated_model_opens_the_replacement_popup(
    page, llm_model_status_utils, status_test_models
):
    source, other = status_test_models
    _deprecate(llm_model_status_utils, source.base_name)
    models = _listed(llm_model_status_utils)
    target = model_without_image_generation(models, other.base_name)
    models_page = ModelsManagementPage(page)
    models_page.serve_model_list_with(
        {source.base_name: {"supports_image_generation": True}}
    )
    models_page.navigate_to()
    models_page.search_models(source.base_name)

    models_page.open_row_actions(source.base_name)
    models_page.should_offer_retire_action()
    dialog = models_page.choose_retire_model()
    dialog.should_have_confirm_disabled()
    dialog.open_replacement_list()
    dialog.should_offer_exactly_replacements(
        replacement_labels(models, source.base_name)
    )
    dialog.choose_replacement(target.label)

    dialog.should_have_confirm_enabled()
    dialog.should_show_image_warning(image_warning(target.label, source.label))

    dialog.cancel()
    dialog.should_be_closed()
    models_page.should_show_row_status(
        source.base_name, STATUS_LABELS[ModelStatus.DEPRECATED]
    )
    llm_model_status_utils.wait_until_status_listed(
        source.base_name, ModelStatus.DEPRECATED
    )


# @case model-retirement-with-asset-migration_TC_002
# Only a Deprecated chat model that is not a router gets the menu (ModelRowActions.tsx:30).
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
@pytest.mark.parametrize("row", list(NO_RETIRE_ROWS.values()), ids=list(NO_RETIRE_ROWS))
def test_no_retire_action_for_models_that_cannot_be_retired(
    page, llm_model_status_utils, status_test_model, row
):
    model = row.pick(_listed(llm_model_status_utils), status_test_model)
    models_page = ModelsManagementPage(page)
    models_page.serve_model_list_with(row.served_fields(model))
    llm_model_status_utils.set_status(status_test_model.base_name, row.pool_status)
    llm_model_status_utils.wait_until_status_listed(
        status_test_model.base_name, row.pool_status
    )
    models_page.navigate_to()
    models_page.search_models(model.base_name)

    models_page.should_show_row_status(model.base_name, STATUS_LABELS[row.status])
    models_page.should_not_render_row_actions(model.base_name)


# @case model-retirement-with-asset-migration_TC_003
# Progress and result of the popup: RetireModelModal.tsx:122 ('Retiring model...'),
# :169-172 (result lines). The retire moves assistants (llm_model_type) and workflow
# YAML 'model' keys, then sets the source to 'retired' (llm_retirement_service.py:120,
# :175, :344). The source is a disposable LiteLLM model, never one the stand keeps;
# its assistant and workflow are created through the API while it is still Enabled.
# The retire request is held until the progress text is read, then let through.
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
def test_admin_retires_a_deprecated_model_and_its_assets_move_to_the_replacement(
    page,
    llm_model_status_utils,
    disposable_chat_model,
    assistant_utils,
    assistant_factory,
    workflow_utils,
    workflow,
):
    source = disposable_chat_model
    replacements = llm_model_status_utils.pick_autotest_models(1)
    if not replacements:
        pytest.skip('No Enabled "(Autotest)" chat model on this stand')
    replacement = replacements[0]
    assistant = assistant_factory.create(llm_model_type=source.base_name)
    created_workflow = workflow(
        assistant_model=AssistantModel(
            id="retire_source_assistant",
            model=source.base_name,
            system_prompt="Act as a helpful assistant",
        ),
        state_model=StateModel(
            id="retire_source_state", assistant_id="retire_source_assistant"
        ),
    )
    _deprecate(llm_model_status_utils, source.base_name)
    models_page = ModelsManagementPage(page)
    models_page.navigate_to()
    models_page.search_models(source.base_name)
    models_page.open_row_actions(source.base_name)
    dialog = models_page.choose_retire_model()
    dialog.open_replacement_list()
    dialog.choose_replacement(replacement.label)
    dialog.should_have_confirm_enabled()
    dialog.hold_retire_requests()

    dialog.confirm()

    dialog.should_show_progress()
    dialog.release_held_retire_requests()
    dialog.should_show_result(
        retire_result_lines(source.label, assistants=1, workflows=1, skipped=0)
    )
    dialog.close()
    models_page.should_show_status_badge_without_select(
        source.base_name, RETIRED_STATUS_LABEL
    )
    llm_model_status_utils.wait_until_status_listed(
        source.base_name, ModelStatus.RETIRED
    )
    assert_that(
        assistant_utils.get_assistant_by_id(assistant.id).llm_model_type,
        equal_to(replacement.base_name),
        "the assistant must name the replacement model after the retire",
    )
    assert_that(
        workflow_assistant_models(
            workflow_utils.get_workflow(created_workflow.id).yaml_config
        ),
        equal_to([replacement.base_name]),
        "the workflow assistant must name the replacement model after the retire",
    )


# @case model-retirement-with-asset-migration_TC_005
# Retired row: badge (ModelStatusBadge.tsx:21), no status select (modelsSettingsDraft.ts:26),
# no '...' (ModelRowActions.tsx:30), checkbox not selectable (ModelsManagementPage.tsx:331),
# 'Retired' filter option (ModelsManagementFilters.tsx:40). The seed is only read.
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
def test_retired_model_row_is_read_only_and_listed_by_the_retired_filter(
    page, llm_model_status_utils, retired_seed_model
):
    base_name = retired_seed_model.base_name
    retired = [
        model.base_name
        for model in _listed(llm_model_status_utils)
        if model.status == ModelStatus.RETIRED
    ]
    models_page = ModelsManagementPage(page)
    models_page.navigate_to()
    models_page.search_models(base_name)

    models_page.should_show_status_badge_without_select(base_name, RETIRED_STATUS_LABEL)
    models_page.should_not_render_row_actions(base_name)
    models_page.should_not_allow_selecting_row(base_name)

    models_page.search_models("")
    models_page.toggle_status_filter_option(RETIRED_STATUS_LABEL)

    models_page.should_show_status_filter_value(RETIRED_STATUS_LABEL)
    models_page.should_list_exactly_models(retired)


# @case model-retirement-with-asset-migration_TC_012
# The target is set to Disabled through the API after it was chosen; confirm returns
# 409 'Target model is not enabled' (llm_retirement_service.py:339), shown as an alert
# (RetireModelModal.tsx:206). The transaction keeps the source Deprecated (:318).
# The source is a disposable LiteLLM model: the test relies on the backend refusing the
# Disabled target, and a retire it wrongly accepts must not burn a kept "(Autotest)" model.
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
def test_failed_retire_shows_the_error_and_the_model_stays_deprecated(
    page, llm_model_status_utils, disposable_chat_model, status_test_model
):
    source, target = disposable_chat_model, status_test_model
    _deprecate(llm_model_status_utils, source.base_name)
    models_page = ModelsManagementPage(page)
    models_page.navigate_to()
    models_page.search_models(source.base_name)
    models_page.open_row_actions(source.base_name)
    dialog = models_page.choose_retire_model()
    dialog.open_replacement_list()
    dialog.choose_replacement(target.label)
    dialog.should_have_confirm_enabled()
    llm_model_status_utils.apply_status(target.base_name, ModelStatus.DISABLED)
    llm_model_status_utils.wait_until_status_listed(
        target.base_name, ModelStatus.DISABLED
    )

    dialog.confirm()

    dialog.should_show_error_matching(target_not_enabled_pattern(target.base_name))
    dialog.cancel()
    dialog.should_be_closed()
    models_page.should_show_row_status(
        source.base_name, STATUS_LABELS[ModelStatus.DEPRECATED]
    )
    llm_model_status_utils.wait_until_status_listed(
        source.base_name, ModelStatus.DEPRECATED
    )


# @case model-retirement-with-asset-migration_TC_014
# AC-13 scopes the image-model warning to a retiring model that has image generation;
# here neither the source nor the target has it, so no warning is expected
# (RetireModelModal.tsx:101 checks only the target: candidate defect).
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
@pytest.mark.xfail(
    strict=True,
    reason="known bug: the retire popup warns about image generation even when "
    "the retiring model has none",
)
def test_no_image_model_warning_when_the_retiring_model_has_no_image_generation(
    page, llm_model_status_utils, status_test_models
):
    source, other = status_test_models
    _deprecate(llm_model_status_utils, source.base_name)
    models = _listed(llm_model_status_utils)
    target = model_without_image_generation(models, other.base_name)
    source_model = model_without_image_generation(models, source.base_name)
    models_page = ModelsManagementPage(page)
    models_page.navigate_to()
    models_page.search_models(source_model.base_name)
    models_page.open_row_actions(source_model.base_name)
    dialog = models_page.choose_retire_model()
    dialog.open_replacement_list()

    dialog.choose_replacement(target.label)

    dialog.should_have_confirm_enabled()
    dialog.should_not_show_image_warning()


# @case model-retirement-with-asset-migration_TC_015
# The row takes its staged status (useModelsSettingsDraft.ts:63, modelsWithDraftStatuses),
# so ModelRowActions renders no trigger on a row staged away from Deprecated, and the
# per-row lock (ModelsManagementPage.tsx:220, changedModelNames) touches only that row.
# Recon: the staged row has no actions trigger; another Deprecated row keeps an enabled
# 'Retire model'. Nothing is applied or retired: the popup is cancelled.
@pytest.mark.xdist_group(name="model_status")
@pytest.mark.llm
@pytest.mark.ui
def test_row_with_a_staged_status_edit_has_no_retire_action_and_other_rows_can_retire(
    page, llm_model_status_utils, status_test_models, discard_staged_model_changes
):
    staged, other = status_test_models
    _deprecate(llm_model_status_utils, staged.base_name)
    _deprecate(llm_model_status_utils, other.base_name)
    models_page = ModelsManagementPage(page)
    models_page.navigate_to()
    models_page.search_models(AUTOTEST_MODEL_LABEL_SUFFIX)
    models_page.should_show_row_status(
        staged.base_name, STATUS_LABELS[ModelStatus.DEPRECATED]
    )
    models_page.open_status_select(staged.base_name)
    models_page.choose_status(STATUS_LABELS[ModelStatus.ENABLED])
    models_page.should_have_apply_changes_enabled()

    models_page.should_not_render_row_actions(staged.base_name)

    models_page.open_row_actions(other.base_name)
    models_page.should_offer_retire_action()
    dialog = models_page.choose_retire_model()

    dialog.cancel()
    dialog.should_be_closed()
    models_page.should_show_row_status(
        other.base_name, STATUS_LABELS[ModelStatus.DEPRECATED]
    )
    llm_model_status_utils.wait_until_status_listed(
        other.base_name, ModelStatus.DEPRECATED
    )
    models_page.should_show_row_status(
        staged.base_name, STATUS_LABELS[ModelStatus.ENABLED]
    )
    models_page.should_show_unsaved_change_marker(staged.base_name)
    models_page.should_have_apply_changes_enabled()
