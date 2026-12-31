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

"""UI tests: the viewer address follows the page a hosted application shows.

The address names the page inside the application, so it can be reloaded, stepped through with the
browser's Back and Forward, copied and opened again.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable

import pytest

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    ABOUT_PAGE,
    FALLBACK_PAGES,
    GUIDE_PAGE,
    HOME_INDEX_LINK,
    NOTE_FIELD,
    OPEN_NAMED_WINDOW_BUTTON,
    OPEN_WINDOW_BUTTON,
    REPORTS_ROUTE,
    START_PAGE,
    HostedSite,
    SitePage,
    multi_page_site,
    single_page_site,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_application_details_page import (
    HostedApplicationDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_application_viewer_page import (
    HostedApplicationViewerPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_applications_page import (
    HostedApplicationsPage,
)
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
from codemie_test_harness.tests.ui.test_data.hosted_application_page_address_test_data import (
    ABOUT_BY_BUTTON,
    ABOUT_BY_LINK,
    MISSING_PAGE,
    NOTE_TEXT,
    PUSHED_PAGES,
    SIGNED_OUT_PAGES,
    SITE_WALKS,
    STATIC_EXTENSIONLESS_PAGE,
)
from codemie_test_harness.tests.ui.test_data.hosted_application_ui_test_data import (
    SHARE_LINK_ROUTE,
)
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager

CAPABILITY = "features:hostedApplications"


class PreconditionFailed(Exception):
    """The state a known-defect test starts from was not reached; never the defect itself."""


@contextmanager
def precondition():
    """Report a failed check as ``PreconditionFailed``, which an expected failure does not cover."""
    try:
        yield
    except AssertionError as error:
        raise PreconditionFailed(str(error)) from error


def open_from_my_apps(page, app) -> HostedApplicationViewerPage:
    HostedApplicationsPage(page).open_my_apps().click_card(app.name)
    return HostedApplicationViewerPage(page)


def open_from_details(page, app) -> HostedApplicationViewerPage:
    HostedApplicationDetailsPage(page).open(app.id).click_open()
    return HostedApplicationViewerPage(page)


def should_be_back_on_my_apps(page, app) -> None:
    applications = HostedApplicationsPage(page)
    applications.should_be_on_applications_route()
    applications.should_name_card_for_opening(app.name)


def should_be_back_on_details(page, app) -> None:
    details = HostedApplicationDetailsPage(page)
    details.should_be_on_details_route(app.id)
    details.should_offer_open()


@dataclass(frozen=True)
class Origin:
    """A CodeMie page an application is opened from, and the check that it is shown again."""

    id: str
    open_app: Callable[[object, object], HostedApplicationViewerPage]
    should_be_shown: Callable[[object, object], None]


ORIGINS = [
    Origin("my-apps-card", open_from_my_apps, should_be_back_on_my_apps),
    Origin("details-page", open_from_details, should_be_back_on_details),
]


@dataclass(frozen=True)
class LinkEntry:
    """A link an application is opened from, and the page it opens. ``address`` takes the owner's helper."""

    id: str
    address: Callable[[object, str], str]
    page: SitePage


LINK_ENTRIES = [
    LinkEntry(
        "page-address",
        lambda apps, app_id: f"/apps/{app_id}/view{ABOUT_PAGE.address}",
        ABOUT_PAGE,
    ),
    LinkEntry(
        "share-link",
        lambda apps, app_id: (
            SHARE_LINK_ROUTE + apps.service.create_share_link(app_id).link.token
        ),
        START_PAGE,
    ),
]


@dataclass(frozen=True)
class ReloadCase:
    """A page of a site and a control that reloads it."""

    id: str
    build: Callable[[], HostedSite]
    page: SitePage
    reload: Callable[[HostedApplicationViewerPage], object]


RELOADS = [
    ReloadCase(
        "browser-reload-on-html-page",
        multi_page_site,
        ABOUT_PAGE,
        lambda viewer: viewer.reload_in_browser(),
    ),
    ReloadCase(
        "browser-reload-on-single-page-route",
        single_page_site,
        REPORTS_ROUTE,
        lambda viewer: viewer.reload_in_browser(),
    ),
    ReloadCase(
        "viewer-menu-reload-on-html-page",
        multi_page_site,
        ABOUT_PAGE,
        lambda viewer: viewer.reload_from_menu(),
    ),
]
HTML_PAGE_RELOADS = [case for case in RELOADS if case.page is ABOUT_PAGE]


@pytest.fixture
def ui_site_app(ui_owner_apps, ui_project):
    """An application of the UI user whose live version is the multi-page site.

    Yields ``(application, site)``.
    """
    site = multi_page_site()
    return ui_owner_apps.create_live_site(ui_project, site), site


@pytest.fixture
def start_page_by_index_link(page, ui_owner_apps, ui_project):
    """The viewer on the start page, reached from another page by a link to index.html.

    Yields ``(viewer, application)``. A check that fails on the way raises ``PreconditionFailed``.
    """
    with precondition():
        site = multi_page_site()
        app = ui_owner_apps.create_live_site(ui_project, site)
        viewer = HostedApplicationViewerPage(page).open(app.id)
        viewer.should_show_page(app, site, START_PAGE)
        viewer.move_to(app, site, ABOUT_PAGE)
        viewer.click_in_content(app.name, HOME_INDEX_LINK)
        viewer.should_show_content(app.name, site.heading(START_PAGE.heading))
    return viewer, app


@pytest.fixture
def reloaded_about_page(request, page, ui_owner_apps, ui_project):
    """The viewer on the about page, reached from the start page and then reloaded.

    Parametrize it indirectly with a ``ReloadCase``. Yields ``(viewer, application, site)``.
    A check that fails on the way raises ``PreconditionFailed``.
    """
    with precondition():
        site = multi_page_site()
        app = ui_owner_apps.create_live_site(ui_project, site)
        viewer = open_from_my_apps(page, app)
        viewer.should_show_page(app, site, START_PAGE)
        viewer.move_to(app, site, ABOUT_PAGE)
        mark = viewer.read_load_mark(app.name)
        request.param.reload(viewer)
        viewer.should_have_new_load_mark(app.name, mark)
        viewer.should_show_page(app, site, ABOUT_PAGE)
    return viewer, app, site


@pytest.fixture
def signed_out_page(new_context, client):
    """A page of a new browser context in which nobody is signed in."""
    context = new_context()
    # The conftest grants this to the default context only.
    context.grant_permissions(["local-network-access"])
    new_page = context.new_page()
    LoginPage(new_page).apply_onboarding_overrides(
        client.users.about_me().user_id,
        CredentialsManager.get_parameter("FRONTEND_URL"),
    )
    return new_page


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "target", [ABOUT_BY_LINK, ABOUT_BY_BUTTON], ids=["link", "button"]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_moving_to_another_html_page_names_it_in_the_address(page, ui_site_app, target):
    # @case hosted-app-page-addresses_TC_001
    app, site = ui_site_app
    viewer = open_from_my_apps(page, app)
    viewer.should_show_content(app.name, site.heading(START_PAGE.heading))

    viewer.click_in_content(app.name, target.control)

    viewer.should_show_content(app.name, site.heading(target.heading))
    viewer.should_be_on_page(app.id, target.address)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_single_page_route_change_names_the_route_and_keeps_the_app_running(
    page, ui_owner_apps, ui_project
):
    # @case hosted-app-page-addresses_TC_001
    site = single_page_site()
    app = ui_owner_apps.create_live_site(ui_project, site)
    viewer = open_from_my_apps(page, app)
    viewer.should_show_content(app.name, site.heading(START_PAGE.heading))
    viewer.type_in_content(app.name, NOTE_FIELD, NOTE_TEXT)
    viewer.should_hold_in_field(app.name, NOTE_FIELD, NOTE_TEXT)
    mark = viewer.read_load_mark(app.name)

    viewer.click_in_content(app.name, REPORTS_ROUTE.control)

    viewer.should_show_page(app, site, REPORTS_ROUTE)
    viewer.should_hold_in_field(app.name, NOTE_FIELD, NOTE_TEXT)
    viewer.should_keep_load_mark(app.name, mark)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("walk", SITE_WALKS, ids=[item.id for item in SITE_WALKS])
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_browser_back_and_forward_step_through_pages_one_press_at_a_time(
    page, ui_owner_apps, ui_project, walk
):
    # @case hosted-app-page-addresses_TC_003
    site = walk.build()
    app = ui_owner_apps.create_live_site(ui_project, site)
    viewer = HostedApplicationViewerPage(page).open(app.id)
    viewer.should_show_page(app, site, START_PAGE)
    viewer.move_to(app, site, walk.second)
    viewer.move_to(app, site, walk.third)

    viewer.press_browser_back()
    viewer.should_show_page(app, site, walk.second)

    viewer.press_browser_back()
    viewer.should_show_page(app, site, START_PAGE)

    viewer.press_browser_forward()
    viewer.should_show_page(app, site, walk.second)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_browser_back_on_the_first_page_returns_to_my_apps(page, ui_site_app):
    # @case hosted-app-page-addresses_TC_004
    app, site = ui_site_app
    viewer = open_from_my_apps(page, app)
    viewer.should_show_page(app, site, START_PAGE)

    viewer.press_browser_back()

    should_be_back_on_my_apps(page, app)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("origin", ORIGINS, ids=[item.id for item in ORIGINS])
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_header_back_returns_to_the_origin_and_browser_back_reopens_the_last_page(
    page, ui_site_app, origin
):
    # @case hosted-app-page-addresses_TC_005
    app, site = ui_site_app
    viewer = origin.open_app(page, app)
    viewer.should_show_page(app, site, START_PAGE)
    viewer.move_to(app, site, ABOUT_PAGE)
    viewer.move_to(app, site, GUIDE_PAGE)

    viewer.click_header_back()
    origin.should_be_shown(page, app)

    viewer.press_browser_back()
    viewer.should_show_page(app, site, GUIDE_PAGE)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("entry", LINK_ENTRIES, ids=[item.id for item in LINK_ENTRIES])
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_header_back_opens_the_catalog_when_the_app_was_opened_from_a_link(
    page, ui_site_app, ui_owner_apps, entry
):
    # @case hosted-app-page-addresses_TC_006
    app, site = ui_site_app
    viewer = HostedApplicationViewerPage(page)
    viewer.open_address(entry.address(ui_owner_apps, app.id))
    viewer.should_show_page(app, site, entry.page)
    viewer.move_to(app, site, GUIDE_PAGE)

    viewer.click_header_back()

    should_be_back_on_my_apps(page, app)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("case", RELOADS, ids=[item.id for item in RELOADS])
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_reload_keeps_the_current_page(page, ui_owner_apps, ui_project, case):
    # @case hosted-app-page-addresses_TC_007
    site = case.build()
    app = ui_owner_apps.create_live_site(ui_project, site)
    viewer = HostedApplicationViewerPage(page).open(app.id)
    viewer.should_show_page(app, site, START_PAGE)
    viewer.move_to(app, site, case.page)
    mark = viewer.read_load_mark(app.name)

    case.reload(viewer)

    viewer.should_have_new_load_mark(app.name, mark)
    viewer.should_show_page(app, site, case.page)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "reloaded_about_page",
    HTML_PAGE_RELOADS,
    ids=[item.id for item in HTML_PAGE_RELOADS],
    indirect=True,
)
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="known bug: after a reload the first browser Back changes nothing and the next one "
    "leaves the application, so the page before the reload is skipped",
)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_browser_back_after_a_reload_shows_the_previous_page(reloaded_about_page):
    # @case hosted-app-page-addresses_TC_028
    viewer, app, site = reloaded_about_page

    viewer.press_browser_back()

    viewer.should_show_page(app, site, START_PAGE)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_start_page_has_the_plain_address(page, ui_site_app):
    # @case hosted-app-page-addresses_TC_008
    app, site = ui_site_app
    viewer = open_from_my_apps(page, app)
    viewer.should_show_page(app, site, START_PAGE)

    viewer.move_to(app, site, ABOUT_PAGE)
    viewer.click_in_content(app.name, START_PAGE.control)

    viewer.should_show_page(app, site, START_PAGE)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="known bug: a link to index.html leaves /index.html in the viewer address of the "
    "start page instead of the plain address",
)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_home_link_to_index_html_gives_the_plain_address(start_page_by_index_link):
    # @case hosted-app-page-addresses_TC_009
    viewer, app = start_page_by_index_link

    viewer.should_be_on_page(app.id, START_PAGE.address)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "address",
    [MISSING_PAGE, STATIC_EXTENSIONLESS_PAGE],
    ids=["missing-html-page", "extensionless-route-of-a-static-app"],
)
@pytest.mark.hosted_applications
@pytest.mark.ui
@pytest.mark.prod_regression
def test_address_of_a_page_the_app_does_not_serve_opens_the_start_page(
    page, ui_site_app, address
):
    # @case hosted-app-page-addresses_TC_011
    app, site = ui_site_app

    viewer = HostedApplicationViewerPage(page).open_page(app.id, address)

    viewer.should_show_page(app, site, START_PAGE)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "shared", SIGNED_OUT_PAGES, ids=[item.id for item in SIGNED_OUT_PAGES]
)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_page_address_opened_signed_out_shows_that_page_after_sign_in(
    signed_out_page, ui_owner_apps, ui_project, shared
):
    # @case hosted-app-page-addresses_TC_029
    site = shared.build()
    app = ui_owner_apps.create_live_site(ui_project, site)
    viewer = HostedApplicationViewerPage(signed_out_page)
    login_page = LoginPage(signed_out_page)

    viewer.open_page(app.id, shared.page.address)
    login_page.expand_email_password_form()
    login_page.should_have_email_password_form_visible()
    viewer.should_not_show_application()

    login_page.login(
        CredentialsManager.get_parameter("AUTH_USERNAME"),
        CredentialsManager.get_parameter("AUTH_PASSWORD"),
    )

    viewer.should_show_page(app, site, shared.page)
    viewer.should_show_own_address(app.name, shared.own_address)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("case", PUSHED_PAGES, ids=[item.id for item in PUSHED_PAGES])
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_app_keeps_working_after_a_page_at_the_limits_of_the_address(
    page, ui_site_app, case
):
    # @case hosted-app-page-addresses_TC_012
    app, site = ui_site_app
    viewer = HostedApplicationViewerPage(page).open(app.id)
    viewer.should_show_page(app, site, START_PAGE)
    viewer.move_to(app, site, ABOUT_PAGE)
    addresses = viewer.record_addresses()

    viewer.click_in_content(app.name, case.control)
    viewer.should_show_own_address(app.name, case.pushed)
    viewer.should_be_on_page(app.id, case.named)

    viewer.move_to(app, site, GUIDE_PAGE)
    # A page the address cannot carry never got into it, not even for a moment.
    viewer.should_have_shown_only(addresses, app.id, case.named_from_about_to_guide)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_address_of_an_opened_window_works_after_the_app_is_published_again(
    page, ui_site_app, ui_owner_apps
):
    # @case hosted-app-page-addresses_TC_013
    app, site = ui_site_app
    viewer = HostedApplicationViewerPage(page).open(app.id)
    viewer.should_show_page(app, site, START_PAGE)

    window = viewer.click_to_open_window(app.name, OPEN_WINDOW_BUTTON)
    window.should_show_page(app, site, ABOUT_PAGE)
    copied_address = window.page.url

    second_site = multi_page_site()
    ui_owner_apps.go_live(app.id, second_site)

    new_tab = viewer.open_in_new_tab(copied_address)
    new_tab.should_show_page(app, second_site, ABOUT_PAGE)

    window.reload_from_menu()
    window.should_show_page(app, second_site, ABOUT_PAGE)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "target",
    FALLBACK_PAGES,
    ids=[
        "start-page-with-query",
        "start-page-with-fragment",
        "hash-route",
        "query-named-version",
        "query-named-path",
        "query-named-opener",
    ],
)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_page_the_path_form_cannot_carry_uses_the_path_parameter_and_opens_from_it(
    page, ui_site_app, target
):
    # @case hosted-app-page-addresses_TC_014
    app, site = ui_site_app
    viewer = HostedApplicationViewerPage(page).open(app.id)
    viewer.should_show_page(app, site, START_PAGE)

    viewer.click_in_content(app.name, target.control)

    viewer.should_show_own_address(app.name, target.address)
    viewer.should_show_content(app.name, site.heading(target.heading))
    viewer.should_be_on_fallback_page(app.id, target.address)

    new_tab = viewer.open_in_new_tab(page.url)

    new_tab.should_show_own_address(app.name, target.address)
    new_tab.should_show_content(app.name, site.heading(target.heading))


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_preview_address_follows_the_app_and_survives_a_reload(
    page, ui_owner_apps, ui_project
):
    # @case hosted-app-page-addresses_TC_016
    site = multi_page_site()
    app = ui_owner_apps.create_app(ui_project)
    version = ui_owner_apps.upload_accepted_version(app.id, site)
    viewer = HostedApplicationViewerPage(page).open_preview(app.id, version.id)
    viewer.should_show_content(app.name, site.heading(START_PAGE.heading))

    viewer.click_in_content(app.name, ABOUT_PAGE.control)
    viewer.should_show_content(app.name, site.heading(ABOUT_PAGE.heading))
    viewer.should_be_on_preview_page(app.id, version.id, ABOUT_PAGE.address)
    mark = viewer.read_load_mark(app.name)

    viewer.reload_in_browser()

    viewer.should_have_new_load_mark(app.name, mark)
    viewer.should_show_content(app.name, site.heading(ABOUT_PAGE.heading))
    viewer.should_be_on_preview_page(app.id, version.id, ABOUT_PAGE.address)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_window_of_a_replaced_version_opens_the_current_one_on_the_same_page(
    page, ui_owner_apps, ui_project
):
    # @case hosted-app-page-addresses_TC_024
    app = ui_owner_apps.create_app(ui_project)
    first_version = ui_owner_apps.go_live(app.id, multi_page_site())
    second_site = multi_page_site()
    ui_owner_apps.go_live(app.id, second_site)

    viewer = HostedApplicationViewerPage(page).open_pinned_to_version(
        app.id, first_version.id, ABOUT_PAGE.address
    )
    viewer.should_say_version_was_replaced()
    viewer.click_open_current_version()

    viewer.should_show_page(app, second_site, ABOUT_PAGE)


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.ui
def test_reopening_a_named_window_keeps_the_same_window_without_a_reload(
    page, ui_site_app
):
    # @case hosted-app-page-addresses_TC_025
    app, site = ui_site_app
    viewer = HostedApplicationViewerPage(page).open(app.id)
    viewer.should_show_page(app, site, START_PAGE)
    named = viewer.click_to_open_window(app.name, OPEN_NAMED_WINDOW_BUTTON)
    named.should_show_page(app, site, ABOUT_PAGE)
    mark = named.read_load_mark(app.name)

    viewer.click_in_content(app.name, OPEN_NAMED_WINDOW_BUTTON)
    # CodeMie handles the requests in order: once this other window shows its page, a second
    # named window or a reload of the first one would have happened too.
    other = viewer.click_to_open_window(app.name, OPEN_WINDOW_BUTTON)
    other.should_show_page(app, site, ABOUT_PAGE)

    viewer.should_have_open_tabs(3)
    named.should_keep_load_mark(app.name, mark)
