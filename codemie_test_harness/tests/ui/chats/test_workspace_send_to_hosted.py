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

"""
UI tests: sending a file, folder or the whole workspace of a chat to hosted applications.

The chats are seeded through the API (one user message, workspace files written directly), so a
test names the exact files its workspace holds and runs no model turn.

Covers:
  TC_001  The send action is offered on HTML files, folders and the workspace root only
  TC_002  A new application from an HTML file: dialog fields, refused empty description, app page
  TC_003  A folder send lists its files, marks chat uploads and stores exactly the selected files
  TC_004  A new version: only managed applications are offered and the live version stays
  TC_005  The project of the assistant is preselected for a new application, a system assistant has none
  TC_006  A page that links other files warns and offers the folder
  TC_007  A refused send shows the server's message and stays on the chat
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_application_details_page import (
    HostedApplicationDetailsPage,
)
from codemie_test_harness.tests.ui.test_data.workspace_send_test_data import (
    DESCRIPTION_REQUIRED_MESSAGE,
    LINKED_PAGE,
    LINKED_STYLE,
    NEW_APPLICATION_MODE,
    NEW_VERSION_MODE,
    OUTSIDE_FILE,
    ROOT_SEND,
    SEND_DESCRIPTION,
    SITE_FOLDER,
    SITE_NOTES,
    SITE_PAGE,
    SITE_PAGE_ALIAS,
    SITE_SCRIPT,
    UPLOAD_LIMIT_MESSAGE,
    chat_upload,
    folder_send_files,
    linking_page_files,
    mixed_site_files,
)
from codemie_test_harness.tests.ui.utils.hosted_send_verification import (
    should_have_added_a_version_and_kept_the_live_one,
    should_have_stored_zip_of_exactly,
)
from codemie_test_harness.tests.test_data.hosted_application_test_data import html_page
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.hosted_sharing_utils import SharingWorld

CAPABILITY = "features:hostedApplications"


# @case send-chat-workspace-artifact-hosted_TC_001
@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.chat
@pytest.mark.ui
def test_send_action_is_offered_on_html_files_folders_and_the_workspace_root_only(
    open_seeded_workspace_chat,
):
    chat_page = open_seeded_workspace_chat(files=mixed_site_files())

    popup = chat_page.open_workspace_browser()

    popup.should_list_workspace_root_and_folder(SITE_FOLDER)
    popup.should_list_file(SITE_NOTES)
    popup.should_offer_send_exactly_on(
        [ROOT_SEND, SITE_FOLDER, SITE_PAGE, SITE_PAGE_ALIAS]
    )


# @case send-chat-workspace-artifact-hosted_TC_002
@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_html_file_is_sent_as_a_new_application_and_opens_its_page(
    page, open_seeded_workspace_chat, ui_project, ui_new_app_name
):
    chat_page = open_seeded_workspace_chat(files={SITE_PAGE: html_page("send")})
    dialog = chat_page.open_workspace_browser().open_send_dialog(SITE_PAGE)

    dialog.should_have_mode(NEW_APPLICATION_MODE)
    dialog.should_have_name("index")
    dialog.should_require_a_description()
    dialog.confirm()
    dialog.should_show_alert(DESCRIPTION_REQUIRED_MESSAGE)
    chat_page.should_be_on_chat_page()

    dialog.fill_name(ui_new_app_name)
    dialog.fill_description(SEND_DESCRIPTION)
    dialog.choose_project(ui_project)
    dialog.confirm()

    details = HostedApplicationDetailsPage(page)
    details.should_be_on_an_application_details_route()
    details.should_show_application_name(ui_new_app_name)
    details.should_list_versions(1)
    details.should_list_version(1)
    details.should_have_no_active_version()


# @case send-chat-workspace-artifact-hosted_TC_003
@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.chat
@pytest.mark.ui
def test_folder_send_lists_files_marks_chat_uploads_and_stores_exactly_the_selected(
    page,
    open_seeded_workspace_chat,
    ui_owner_apps,
    ui_project,
    ui_new_app_name,
):
    # The chat upload lands at the workspace root, so its "(uploaded to chat)" mark shows in the
    # root checklist, not in the checklist of the folder site.
    upload_name, upload_text = chat_upload()
    chat_page = open_seeded_workspace_chat(
        files=folder_send_files(), uploads={upload_name: upload_text}
    )
    popup = chat_page.open_workspace_browser()

    folder_dialog = popup.open_send_dialog(SITE_FOLDER)
    folder_dialog.should_list_files(["index.html", "app.js"], selected=2, total=2)
    folder_dialog.should_have_files_checked([SITE_PAGE, SITE_SCRIPT])
    folder_dialog.should_not_list_file(upload_name)
    folder_dialog.should_not_list_file(OUTSIDE_FILE)
    folder_dialog.should_have_no_uploaded_mark()
    folder_dialog.cancel()

    root_dialog = popup.open_send_dialog(ROOT_SEND)
    root_dialog.should_mark_as_uploaded_and_unselected(upload_name)
    root_dialog.should_have_files_checked([SITE_PAGE, SITE_SCRIPT, OUTSIDE_FILE])
    root_dialog.cancel()

    folder_dialog = popup.open_send_dialog(SITE_FOLDER)
    folder_dialog.uncheck_files([SITE_PAGE, SITE_SCRIPT])
    folder_dialog.should_have_confirm_disabled()
    # Only index.html is selected again, so a ZIP of exactly the selection leaves app.js out.
    folder_dialog.check_files([SITE_PAGE])
    folder_dialog.should_have_confirm_enabled()
    folder_dialog.should_have_name(SITE_FOLDER)
    folder_dialog.fill_name(ui_new_app_name)
    folder_dialog.fill_description(SEND_DESCRIPTION)
    folder_dialog.choose_project(ui_project)
    folder_dialog.confirm()

    HostedApplicationDetailsPage(page).should_be_on_an_application_details_route()
    should_have_stored_zip_of_exactly(ui_owner_apps, ui_new_app_name, ["index.html"])


# @case send-chat-workspace-artifact-hosted_TC_004
@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.chat
@pytest.mark.ui
@pytest.mark.prod_regression
def test_new_version_offers_only_managed_applications_and_keeps_the_live_version(
    page,
    open_seeded_workspace_chat,
    ui_live_app,
    ui_owner_apps,
    hosted_people,
    current_user_id,
):
    # The second application belongs to another user who shared it with the signed-in account,
    # so the account can view it but not manage it.
    app, _ = ui_live_app
    view_only = SharingWorld(hosted_people, shared=False)
    view_only.creator.service.share_with_users(view_only.app_id, [current_user_id])
    chat_page = open_seeded_workspace_chat(files={SITE_PAGE: html_page("version")})
    dialog = chat_page.open_workspace_browser().open_send_dialog(SITE_PAGE)

    dialog.choose_mode(NEW_VERSION_MODE)
    dialog.open_application_picker()
    dialog.should_offer_application(app.name)
    dialog.should_not_offer_application(view_only.app_name)
    dialog.pick_offered_application(app.name)
    dialog.confirm()

    details = HostedApplicationDetailsPage(page)
    details.should_be_on_details_route(app.id)
    details.should_list_versions(2)
    details.should_list_version(2)
    details.should_have_live_version(1)
    details.should_not_have_live_version(2)
    should_have_added_a_version_and_kept_the_live_one(
        ui_owner_apps, app.id, app.active_version_id, 2
    )


# @case send-chat-workspace-artifact-hosted_TC_005
@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.chat
@pytest.mark.ui
def test_new_application_form_preselects_the_project_of_the_assistant(
    assistant_factory, open_seeded_chat_of, ui_project
):
    project_assistant = assistant_factory.create(project_name=ui_project)
    chat_page = open_seeded_chat_of(project_assistant.id)

    dialog = chat_page.open_workspace_browser().open_send_dialog(ROOT_SEND)

    dialog.should_have_mode(NEW_APPLICATION_MODE)
    dialog.should_have_project(ui_project)


# @case send-chat-workspace-artifact-hosted_TC_005
@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.chat
@pytest.mark.ui
def test_new_application_form_preselects_no_project_for_the_system_assistant(
    ai_run_chatbot, open_seeded_chat_of
):
    chat_page = open_seeded_chat_of(ai_run_chatbot.id)

    dialog = chat_page.open_workspace_browser().open_send_dialog(ROOT_SEND)

    dialog.should_have_mode(NEW_APPLICATION_MODE)
    dialog.should_have_no_project()


# @case send-chat-workspace-artifact-hosted_TC_006
@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.chat
@pytest.mark.ui
def test_page_that_links_other_files_warns_and_offers_the_folder(
    open_seeded_workspace_chat,
):
    # The page and its style sheet are written to the workspace, not uploaded to the chat: uploads
    # start unselected, and the folder checklist is then empty of selected files.
    chat_page = open_seeded_workspace_chat(files=linking_page_files())
    dialog = chat_page.open_workspace_browser().open_send_dialog(LINKED_PAGE)

    dialog.should_warn_about_references([LINKED_STYLE])
    dialog.send_the_folder_instead()

    dialog.should_list_files([LINKED_PAGE, LINKED_STYLE], selected=2, total=2)
    dialog.should_have_confirm_enabled()


# @case send-chat-workspace-artifact-hosted_TC_007
@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.ui_login_as("isolated_user")
@pytest.mark.hosted_applications
@pytest.mark.chat
@pytest.mark.ui
def test_refused_send_shows_the_server_message_and_stays_on_the_chat(
    open_isolated_seeded_chat,
    isolated_owner_apps,
    isolated_user,
    isolated_new_app_name,
):
    # Runs as its own user: four open uploads of the shared harness account would block every
    # other hosted-application test that uploads a version at the same time.
    isolated_owner_apps.reach_upload_limit(isolated_user.project_a)
    chat_page = open_isolated_seeded_chat(files=folder_send_files())
    dialog = chat_page.open_workspace_browser().open_send_dialog(SITE_FOLDER)

    dialog.fill_name(isolated_new_app_name)
    dialog.fill_description(get_random_name())
    dialog.choose_project(isolated_user.project_a)
    dialog.confirm()

    dialog.should_show_alert(UPLOAD_LIMIT_MESSAGE)
    chat_page.should_be_on_chat_page()
