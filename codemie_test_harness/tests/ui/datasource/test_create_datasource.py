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

import io
import re
import zipfile

import pytest
from hamcrest import assert_that, equal_to
from playwright.sync_api import expect

from codemie_test_harness.tests import CredentialsManager, PROJECT, TEST_USER
from codemie_test_harness.tests.test_data.google_datasource_test_data import (
    get_google_doc_url,
)
from codemie_test_harness.tests.ui.pageobject.datasources.create_edit_datasource_page import (
    CreateEditDatasourcePage,
)
from codemie_test_harness.tests.ui.pageobject.datasources.datasource_page import (
    DataSourcePage,
)
from codemie_test_harness.tests.ui.test_data.datasource_test_data import (
    DataSourceType,
    DataSourceFilterType,
    DataSourceStatus,
    GIT_REPO_LINK_PLACEHOLDER,
    MP4_BUNDLE_MP4_ENTRIES,
    MP4_BUNDLE_REJECTED_TOAST,
    MP4_BUNDLE_ZIP_NAME,
    SUBTITLE_CREATE_DATASOURCE,
    TITLE_CREATE_DATASOURCE,
    UNSUPPORTED_FILE_NAME,
    UNSUPPORTED_FILE_TYPE_TOAST,
)
from codemie_test_harness.tests.utils.base_utils import (
    get_random_mixed_case_name,
    get_random_name,
)
from codemie_test_harness.tests.utils.constants import FILES_PATH

TXT_FILE_NAME = "test.txt"


@pytest.fixture
def unsupported_file(tmp_path):
    """A few-byte file with an extension the File datasource refuses; only the name is checked."""
    path = tmp_path / UNSUPPORTED_FILE_NAME
    path.write_bytes(b"\x00\x00\x00")
    return str(path)


@pytest.fixture
def mp4_bundle_zip(tmp_path):
    """ZIP with a text file, MP4 files in two folders and a nested ZIP holding one more."""
    nested = io.BytesIO()
    with zipfile.ZipFile(nested, "w") as archive:
        archive.writestr("inner.mp4", b"\x00\x00\x00")
    path = tmp_path / MP4_BUNDLE_ZIP_NAME
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("doc.txt", "A supported text file")
        for entry in MP4_BUNDLE_MP4_ENTRIES:
            archive.writestr(entry, b"\x00\x00\x00")
        archive.writestr("nested.zip", nested.getvalue())
    return str(path)


@pytest.fixture
def txt_file_datasource(datasource_utils, default_embedding_llm):
    """File datasource holding one uploaded text file; deleted via the API in teardown."""
    datasource = datasource_utils.create_file_datasource(
        name=get_random_name(),
        description="[Autotest] File datasource with one text file",
        files=[str(FILES_PATH / TXT_FILE_NAME)],
        embeddings_model=default_embedding_llm.base_name,
    )
    yield datasource
    datasource_utils.safe_delete_datasource(datasource)


@pytest.mark.smoke
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_open_create_datasource_page_and_elements(
    page, available_embedding_model_labels
):
    """Open Create Datasource page and verify critical elements."""
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    create_page.sidebar.should_see_title_subtitle(
        TITLE_CREATE_DATASOURCE, SUBTITLE_CREATE_DATASOURCE
    )
    create_page.should_see_main_fields()

    create_page.select_datasource_type(DataSourceType.GIT)
    create_page.should_see_git_fields()
    # @case git-datasource-form-repository-link_TC_001
    create_page.should_see_repo_link_placeholder(GIT_REPO_LINK_PLACEHOLDER)
    create_page.should_see_embeddings_model_dropdown_values(
        available_embedding_model_labels
    )

    create_page.select_datasource_type(DataSourceFilterType.CONFLUENCE)
    create_page.should_see_confluence_cql_field()
    create_page.should_see_integration_input_or_button()
    create_page.should_see_embeddings_model_field()
    create_page.should_see_reindex_schedule_fields()

    create_page.select_datasource_type(DataSourceFilterType.JIRA)
    create_page.should_see_jql_field()
    create_page.should_see_integration_input_or_button()
    create_page.should_see_embeddings_model_field()
    create_page.should_see_reindex_schedule_fields()

    create_page.select_datasource_type(DataSourceFilterType.X_RAY)
    create_page.should_see_jql_field()
    create_page.should_see_integration_input_or_button()
    create_page.should_see_embeddings_model_field()
    create_page.should_see_reindex_schedule_fields()

    create_page.select_datasource_type(DataSourceFilterType.FILE)
    create_page.should_see_file_fields()
    create_page.should_see_embeddings_model_field()

    create_page.select_datasource_type(DataSourceFilterType.GOOGLE)
    create_page.should_see_google_fields()
    create_page.should_see_embeddings_model_field()
    create_page.should_see_reindex_schedule_fields()

    create_page.select_datasource_type(DataSourceFilterType.ADO_WIKI)
    create_page.should_see_ado_fields()
    create_page.should_see_embeddings_model_field()
    create_page.should_see_reindex_schedule_fields()


@pytest.mark.sanity
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_datasource_creation_validation(page):
    """Test create datasource without data and observing errors."""
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    # Verify name is empty on DS creation start (no auto-generation)
    create_page.should_have_name_empty()
    create_page.select_datasource_type(DataSourceType.GIT)
    # Verify name remains empty after selecting datasource type
    create_page.should_have_name_empty()
    create_page.click_create()
    create_page.should_see_error_for_empty_main_fields()
    create_page.should_see_error_for_empty_git_fields()

    create_page.select_datasource_type(DataSourceFilterType.CONFLUENCE).click_create()
    create_page.should_see_error_for_empty_main_fields()
    create_page.should_see_error_for_empty_confluence_fields()

    create_page.select_datasource_type(DataSourceFilterType.JIRA).click_create()
    create_page.should_see_error_for_empty_main_fields()
    create_page.should_see_error_for_empty_jql_fields()

    create_page.select_datasource_type(DataSourceFilterType.FILE).click_create()
    create_page.should_see_error_for_empty_main_fields()
    create_page.should_see_error_for_empty_file_fields()

    create_page.select_datasource_type(DataSourceFilterType.GOOGLE).click_create()
    create_page.should_see_error_for_empty_main_fields()
    create_page.should_see_error_for_empty_google_fields()

    create_page.select_datasource_type(DataSourceFilterType.X_RAY).click_create()
    create_page.should_see_error_for_empty_main_fields()
    create_page.should_see_error_for_empty_jql_fields()

    create_page.select_datasource_type(DataSourceFilterType.ADO_WIKI).click_create()
    create_page.should_see_error_for_empty_main_fields()


@pytest.mark.sanity
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_datasource_name_not_autogenerated_on_creation(page):
    """Verify that datasource alias (name) is NOT auto-generated on creation page.

    The datasource alias/name should remain empty until the user
    provides it explicitly. Auto-generation is only for integrations, not datasources.
    """
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    # Verify name is empty when page loads
    create_page.should_have_name_empty()

    # Verify name stays empty after selecting project
    create_page.select_project(PROJECT)
    create_page.should_have_name_empty()

    # Verify name stays empty after selecting datasource type
    create_page.select_datasource_type(DataSourceType.GIT)
    create_page.should_have_name_empty()

    # Verify name stays empty after selecting integration
    # (integration alias ≠ datasource name)
    create_page.select_datasource_type(DataSourceFilterType.CONFLUENCE)
    create_page.should_have_name_empty()


@pytest.mark.gitlab
@pytest.mark.smoke
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_create_git_datasource(page, gitlab_integration, cleanup_file_datasources):
    """Test creating a new datasource with all required fields."""
    datasource_page = DataSourcePage(page)
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    datasource = create_page.create_git_datasource(
        project_name=PROJECT,
        repo_link=CredentialsManager.get_parameter("GITLAB_PROJECT"),
        branch="main",
        integration=gitlab_integration.alias,
    )
    cleanup_file_datasources.append(datasource)

    datasource_page.should_see_table_row_with_values(
        name=datasource,
        status=DataSourceStatus.COMPLETED,
        project=PROJECT,
        type_=DataSourceFilterType.CODE,
        created_by=TEST_USER,
    )


# @case consistent-case-datasource-integration-names_TC_001
@pytest.mark.gitlab
@pytest.mark.datasource
@pytest.mark.ui
def test_git_datasource_with_mixed_case_name_is_listed_as_entered(
    page, gitlab_integration, cleanup_file_datasources
):
    """The create form sends the Git datasource name as typed; the list shows it in the same case."""
    datasource_page = DataSourcePage(page)
    create_page = CreateEditDatasourcePage(page)
    name = get_random_mixed_case_name()

    create_page.navigate_to()
    datasource = create_page.create_git_datasource(
        name=name,
        project_name=PROJECT,
        repo_link=CredentialsManager.get_parameter("GITLAB_PROJECT"),
        branch="main",
        integration=gitlab_integration.alias,
    )
    cleanup_file_datasources.append(datasource)

    datasource_page.should_see_table_row_with_values(
        name=datasource,
        status=DataSourceStatus.COMPLETED,
        project=PROJECT,
        type_=DataSourceFilterType.CODE,
        created_by=TEST_USER,
    )
    datasource_page.should_see_name_exactly(name)


# @case consistent-case-datasource-integration-names_TC_002
@pytest.mark.gitlab
@pytest.mark.datasource
@pytest.mark.ui
def test_git_faq_datasource_with_mixed_case_name_is_listed_as_entered(
    page, gitlab_integration, cleanup_file_datasources
):
    """A Git FAQ datasource (Git type, Content Processing Strategy FAQ) keeps its mixed-case name in the list."""
    datasource_page = DataSourcePage(page)
    create_page = CreateEditDatasourcePage(page)
    name = get_random_mixed_case_name()

    create_page.navigate_to()
    datasource = create_page.create_git_faq_datasource(
        name=name,
        project_name=PROJECT,
        repo_link=CredentialsManager.get_parameter("GITLAB_PROJECT"),
        branch="main",
        integration=gitlab_integration.alias,
    )
    cleanup_file_datasources.append(datasource)

    datasource_page.should_see_table_row_with_values(
        name=datasource,
        status=DataSourceStatus.COMPLETED,
        project=PROJECT,
        created_by=TEST_USER,
    )
    datasource_page.should_see_name_exactly(name)


@pytest.mark.confluence
@pytest.mark.smoke
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_create_confluence_datasource(
    page,
    confluence_integration,
    confluence_seed_page,
    cleanup_file_datasources,
):
    """Test creating a new datasource with all required fields."""
    datasource_page = DataSourcePage(page)
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    datasource = create_page.create_confluence_datasource(
        project_name=PROJECT,
        cql_query=confluence_seed_page.cql,
        integration=confluence_integration.alias,
    )
    cleanup_file_datasources.append(datasource)

    datasource_page.should_see_table_row_with_values(
        name=datasource,
        status=DataSourceStatus.COMPLETED,
        project=PROJECT,
        type_=DataSourceFilterType.CONFLUENCE,
        created_by=TEST_USER,
    )


@pytest.mark.jira
@pytest.mark.smoke
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_create_jira_datasource(
    page, jira_integration, jira_seed_issue, cleanup_file_datasources
):
    """Test creating a new datasource with all required fields."""
    datasource_page = DataSourcePage(page)
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    datasource = create_page.create_jira_datasource(
        project_name=PROJECT,
        jql_query=jira_seed_issue.jql,
        integration=jira_integration.alias,
    )
    cleanup_file_datasources.append(datasource)

    datasource_page.should_see_table_row_with_values(
        name=datasource,
        status=DataSourceStatus.COMPLETED,
        project=PROJECT,
        type_=DataSourceFilterType.JIRA,
        created_by=TEST_USER,
    )


@pytest.mark.sanity
@pytest.mark.smoke
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_create_file_datasource(page, cleanup_file_datasources):
    """Test creating a new datasource with all required fields."""
    datasource_page = DataSourcePage(page)
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    datasource = create_page.create_file_datasource(
        project_name=PROJECT,
        file_path=[str(FILES_PATH / "test.txt")],
    )
    cleanup_file_datasources.append(datasource)

    datasource_page.should_see_table_row_with_values(
        name=datasource,
        status=DataSourceStatus.COMPLETED,
        project=PROJECT,
        type_=DataSourceFilterType.FILE,
        created_by=TEST_USER,
    )


@pytest.mark.smoke
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_create_google_datasource(page, google_integration, cleanup_file_datasources):
    """Test creating a new datasource with all required fields."""
    datasource_page = DataSourcePage(page)
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    datasource = create_page.create_google_datasource(
        project_name=PROJECT,
        google_doc_link=get_google_doc_url(),
        integration=google_integration.alias,
    )
    cleanup_file_datasources.append(datasource)

    datasource_page.should_see_table_row_with_values(
        name=datasource,
        status=DataSourceStatus.COMPLETED,
        project=PROJECT,
        type_=DataSourceFilterType.GOOGLE,
        created_by=TEST_USER,
    )


@pytest.mark.smoke
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_google_datasource_add_user_integration_dialog(page):
    """Test the 'Add User Integration' flow on the Google Docs datasource create page."""
    create_page = CreateEditDatasourcePage(page)
    dialog = create_page.create_user_integration_dialog

    create_page.navigate_to()
    create_page.select_datasource_type(DataSourceFilterType.GOOGLE)
    create_page.should_see_add_integration_button()

    create_page.click_add_integration_button()
    dialog.should_be_visible()
    dialog.should_have_all_expected_elements()

    popup = dialog.click_sign_in_with_google_and_get_popup()
    expect(popup).to_have_url(re.compile(r"^https://accounts\.google\.com/v3/signin"))
    popup.close()


@pytest.mark.ado
@pytest.mark.smoke
@pytest.mark.datasource
@pytest.mark.ui
@pytest.mark.prod_regression
def test_create_ado_wiki_datasource(page, ado_integration, cleanup_file_datasources):
    """Test creating a new datasource with all required fields."""
    datasource_page = DataSourcePage(page)
    create_page = CreateEditDatasourcePage(page)

    create_page.navigate_to()
    datasource = create_page.create_ado_wiki_datasource(
        project_name=PROJECT,
        wiki_name=CredentialsManager.azure_devops_wiki_name(),
        integration=ado_integration.alias,
    )
    cleanup_file_datasources.append(datasource)

    datasource_page.should_see_table_row_with_values(
        name=datasource,
        status=DataSourceStatus.COMPLETED,
        project=PROJECT,
        type_=DataSourceFilterType.ADO_WIKI,
        created_by=TEST_USER,
    )


# @case datasource-creation-allows-unsupported-mp4_TC_001
@pytest.mark.datasource
@pytest.mark.ui
def test_file_datasource_form_rejects_unsupported_file_type(
    page,
    datasource_utils,
    unsupported_file,
    txt_file_datasource,
    cleanup_file_datasources,
):
    """Selecting an MP4 on the create and on the edit File datasource page is refused.

    Create: an error toast names the file, no chip is added, and Save reports the missing
    file and creates nothing. Edit: the same toast, and the previously uploaded file stays
    the only one listed.
    """
    create_page = CreateEditDatasourcePage(page)
    name = get_random_name()
    cleanup_file_datasources.append(name)

    create_page.navigate_to()
    create_page.dismiss_guided_tour_if_shown()
    create_page.select_project(PROJECT)
    create_page.select_datasource_type(DataSourceFilterType.FILE)
    create_page.should_see_file_fields()
    create_page.select_file(unsupported_file)
    create_page.should_see_unsupported_file_rejected(
        UNSUPPORTED_FILE_NAME, UNSUPPORTED_FILE_TYPE_TOAST
    )

    create_page.fill_name(name)
    create_page.fill_description("[Autotest] File datasource with an unsupported file")
    create_page.click_create()
    create_page.should_see_error_for_empty_file_fields()
    create_page.should_stay_on_create_page()
    assert_that(
        datasource_utils.count_datasources_by_name(name, PROJECT),
        equal_to(0),
        "A File datasource is created although its only file was refused",
    )

    create_page.navigate_to_edit(txt_file_datasource.id)
    create_page.dismiss_guided_tour_if_shown()
    create_page.should_see_uploaded_file_by_name(TXT_FILE_NAME)
    create_page.select_file(unsupported_file)
    create_page.should_see_unsupported_file_rejected(
        UNSUPPORTED_FILE_NAME, UNSUPPORTED_FILE_TYPE_TOAST
    )
    create_page.should_see_uploaded_file_by_name(TXT_FILE_NAME)


# @case file-datasource-accepts-unsupported-files_TC_001
@pytest.mark.datasource
@pytest.mark.ui
def test_file_datasource_rejects_zip_holding_unsupported_files(
    page,
    datasource_utils,
    mp4_bundle_zip,
    txt_file_datasource,
    cleanup_file_datasources,
):
    """A ZIP holding MP4 files is refused on File datasource create and update.

    The error toast names every MP4 entry with its path inside the archive, the MP4 in the
    nested ZIP is not listed, nothing is created and the existing datasource keeps its files.
    """
    create_page = CreateEditDatasourcePage(page)
    name = get_random_name()
    cleanup_file_datasources.append(name)

    # Steps:
    # 1. Open the create page and select the File datasource type
    # 2. Fill the required fields and stage a text file and the ZIP holding MP4 files
    # 3. Save: the create request answers 422 and the toast names every MP4 entry
    # 4. No datasource with this name exists
    # 5. Read the existing File datasource
    # 6. Open its edit page and stage the same ZIP
    # 7. Save: the update request answers 422 with the same toast
    # 8. The existing datasource keeps its files

    # Step 1: open the create page
    create_page.navigate_to()
    create_page.dismiss_guided_tour_if_shown()
    create_page.select_project(PROJECT)
    create_page.select_datasource_type(DataSourceFilterType.FILE)
    create_page.should_see_file_fields()

    # Step 2: fill the form and stage both files
    create_page.fill_name(name)
    create_page.fill_description("[Autotest] File datasource from a ZIP holding MP4")
    create_page.select_file(str(FILES_PATH / TXT_FILE_NAME))
    create_page.should_see_uploaded_file_by_name(TXT_FILE_NAME)
    create_page.select_file(mp4_bundle_zip)
    create_page.should_see_uploaded_file_by_name(MP4_BUNDLE_ZIP_NAME)

    # Step 3: save the new datasource
    create_status = create_page.click_create_and_get_file_upload_status()
    assert_that(create_status, equal_to(422), "The ZIP holding MP4 files is accepted")
    create_page.should_see_upload_rejected(MP4_BUNDLE_REJECTED_TOAST)
    create_page.should_stay_on_create_page()

    # Step 4: nothing is created
    assert_that(
        datasource_utils.count_datasources_by_name(name, PROJECT),
        equal_to(0),
        "A File datasource is created although its ZIP was refused",
    )

    # Step 5: read the existing datasource
    before = datasource_utils.get_datasource(txt_file_datasource.id)
    assert_that(
        before.processing_info.processed_documents_count,
        equal_to(1),
        "The existing datasource does not hold exactly its one text file",
    )

    # Step 6: stage the ZIP on the edit page
    create_page.navigate_to_edit(txt_file_datasource.id)
    create_page.dismiss_guided_tour_if_shown()
    create_page.should_see_uploaded_file_by_name(TXT_FILE_NAME)
    create_page.select_file(mp4_bundle_zip)
    create_page.should_see_uploaded_file_by_name(MP4_BUNDLE_ZIP_NAME)

    # Step 7: save the existing datasource
    update_status = create_page.click_save_and_get_file_upload_status()
    assert_that(update_status, equal_to(422), "The ZIP holding MP4 files is accepted")
    create_page.should_see_upload_rejected(MP4_BUNDLE_REJECTED_TOAST)

    # Step 8: the existing datasource is unchanged
    after = datasource_utils.get_datasource(txt_file_datasource.id)
    assert_that(
        after.processed_documents,
        equal_to(before.processed_documents),
        "A rejected update changed the datasource's files",
    )
    assert_that(
        after.processing_info.processed_documents_count,
        equal_to(before.processing_info.processed_documents_count),
        "A rejected update changed the number of indexed documents",
    )
