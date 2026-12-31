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

"""Page object for the embedded viewer of a hosted application."""

import re
from urllib.parse import quote

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.components.options_menu import (
    OptionsMenu,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_page_base import (
    NEW_TAB_NAME,
    HostedPageBase,
)
from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    LOAD_MARK_ID,
    PROBE_RESULT_ID,
    SHOWN_ADDRESS_ID,
    HostedSite,
    SitePage,
)

CONTENT_WAIT_MS = 60000
# The address follows the application by a message from its frame, a moment after the page shows.
ADDRESS_WAIT_MS = 15000
HISTORY_WAIT_MS = 60000
# Frontend src/pages/applications/hosted/HostedApplicationViewer.tsx:96, :97 and :448.
NOT_AVAILABLE_TITLE = "This application is not available"
NOT_AVAILABLE_TEXT = "Its publisher may have unpublished it or changed who can open it."
RETURN_LINK = "Return to Applications"
# The same file, :367 and :438.
VERSION_REPLACED_TITLE = "This version is no longer available"
OPEN_CURRENT_VERSION = "Open the current version"


class HostedApplicationViewerPage(HostedPageBase):
    """The viewer: the CodeMie header around a frame that holds the application's own frame."""

    @property
    def new_tab_controls(self) -> Locator:
        """Any button of the viewer that talks about a new tab."""
        return self.page.get_by_role("button", name=NEW_TAB_NAME)

    @property
    def application_actions_button(self) -> Locator:
        """Button that opens the overflow menu of the viewer."""
        return self.page.get_by_role("button", name="Application actions")

    @property
    def menu_items(self) -> Locator:
        """Every entry of the open overflow menu."""
        return self.page.get_by_role("menuitem")

    @property
    def share_button(self) -> Locator:
        """Share button of the viewer header, beside the overflow menu, for the people who may share."""
        return self.page.get_by_role("button", name="Share", exact=True)

    @property
    def new_tab_menu_items(self) -> Locator:
        """Any entry of the open overflow menu that talks about a new tab."""
        return self.page.get_by_role("menuitem", name=NEW_TAB_NAME)

    def content(self, app_name: str):
        """The frame of the application itself, inside the viewer's container frame."""
        return self.page.frame_locator(f'iframe[title="{app_name}"]').frame_locator(
            "iframe"
        )

    def content_heading(self, app_name: str, marker: str) -> Locator:
        """The heading of the application's page that carries its marker."""
        return self.content(app_name).get_by_role("heading", name=marker)

    def probe_report(self, app_name: str) -> Locator:
        """The text a probe page writes about what it could reach."""
        return self.content(app_name).locator(f"#{PROBE_RESULT_ID}")

    @property
    def header_back_button(self) -> Locator:
        """The back arrow of the viewer header."""
        return self.page.get_by_role("button", name="Back", exact=True)

    @property
    def open_current_version_button(self) -> Locator:
        """Button of a window whose version was replaced."""
        return self.page.get_by_role("button", name=OPEN_CURRENT_VERSION, exact=True)

    @property
    def container_frames(self) -> Locator:
        """The viewer's container frame, whatever application it holds."""
        return self.page.locator("iframe[srcdoc]")

    def content_control(self, app_name: str, control: str) -> Locator:
        """A link or button of the application's page, by its exact name."""
        content = self.content(app_name)
        return content.get_by_role("link", name=control, exact=True).or_(
            content.get_by_role("button", name=control, exact=True)
        )

    def content_field(self, app_name: str, label: str) -> Locator:
        """A text field of the application's page."""
        return self.content(app_name).get_by_role("textbox", name=label, exact=True)

    def load_mark(self, app_name: str) -> Locator:
        """The value the application's page writes anew each time its document loads."""
        return self.content(app_name).locator(f"#{LOAD_MARK_ID}")

    @step
    def open(self, app_id: str):
        """Open the viewer of an application at its address."""
        self.page.goto(f"/apps/{app_id}/view")
        return self

    @step
    def open_actions_menu(self):
        """Open the Application actions menu."""
        self.application_actions_button.click()
        menu = OptionsMenu(self.page)
        menu.should_be_open()
        return menu

    @step
    def click_share(self):
        """Press Share in the viewer header."""
        self.share_button.click()
        return self

    @step
    def should_offer_share(self):
        """The viewer header offers Share."""
        expect(self.application_actions_button).to_be_visible()
        expect(self.share_button).to_be_visible()
        return self

    @step
    def should_be_on_view_route(self, app_id: str):
        """The viewer address is open."""
        expect(self.page).to_have_url(re.compile(rf"/apps/{app_id}/view/?$"))
        return self

    @step
    def should_show_content(self, app_name: str, marker: str):
        """The application's own page is shown in the viewer."""
        expect(self.content_heading(app_name, marker)).to_be_visible(
            timeout=CONTENT_WAIT_MS
        )
        return self

    @step
    def should_show_text(self, app_name: str, text: str):
        """The application's page shows this text."""
        expect(self.content(app_name).get_by_text(text)).to_be_visible(
            timeout=CONTENT_WAIT_MS
        )
        return self

    @step
    def should_report(self, app_name: str, report: str):
        """A probe page wrote exactly this report about what it reached (whitespace is normalised)."""
        expect(self.probe_report(app_name)).to_have_text(
            report, timeout=CONTENT_WAIT_MS
        )
        return self

    @step
    def should_not_offer_open_in_new_tab(self):
        """Neither the header nor the overflow menu has a control for a new tab."""
        expect(self.application_actions_button).to_be_visible()
        expect(self.new_tab_controls).to_have_count(0)
        self.application_actions_button.click()
        # The menu renders after the click: wait for it before asserting what it lacks.
        expect(self.menu_items.first).to_be_visible()
        expect(self.new_tab_menu_items).to_have_count(0)
        return self

    # ------------------------------------------------------------------
    # Pages inside the application and the address that names them
    # ------------------------------------------------------------------
    @step
    def open_page(self, app_id: str, address: str):
        """Open the viewer address of a page inside an application."""
        self.page.goto(f"/apps/{app_id}/view{address}")
        return self

    @step
    def open_address(self, address: str):
        """Open an address of the web application as it is."""
        self.page.goto(address)
        return self

    @step
    def open_preview(self, app_id: str, version_id: str):
        """Open the preview address of a version."""
        self.page.goto(f"/apps/{app_id}/preview/{version_id}")
        return self

    @step
    def open_pinned_to_version(self, app_id: str, version_id: str, address: str):
        """Open the address of a window that an application opened while this version was live."""
        self.page.goto(
            f"/apps/{app_id}/view?version={version_id}&path={quote(address, safe='')}"
        )
        return self

    @step
    def open_in_new_tab(self, address: str) -> "HostedApplicationViewerPage":
        """Open a copied address in a new tab of the same browser; return the viewer there."""
        return HostedApplicationViewerPage(self.page.context.new_page()).open_address(
            address
        )

    @step
    def click_in_content(self, app_name: str, control: str):
        """Click a link or button of the application's page."""
        self.content_control(app_name, control).click(timeout=CONTENT_WAIT_MS)
        return self

    @step
    def click_to_open_window(
        self, app_name: str, control: str
    ) -> "HostedApplicationViewerPage":
        """Click a control of the application's page that opens a window; return the viewer there."""
        with self.page.expect_popup(timeout=CONTENT_WAIT_MS) as opened:
            self.click_in_content(app_name, control)
        return HostedApplicationViewerPage(opened.value)

    @step
    def move_to(self, app, site: HostedSite, target: SitePage):
        """Follow the control that leads to a page; the page and its address show."""
        self.click_in_content(app.name, target.control)
        return self.should_show_page(app, site, target)

    @step
    def type_in_content(self, app_name: str, label: str, text: str):
        """Type into a text field of the application's page."""
        self.content_field(app_name, label).fill(text)
        return self

    @step
    def press_browser_back(self):
        """Press the browser's Back once."""
        self.page.go_back(wait_until="domcontentloaded", timeout=HISTORY_WAIT_MS)
        return self

    @step
    def press_browser_forward(self):
        """Press the browser's Forward once."""
        self.page.go_forward(wait_until="domcontentloaded", timeout=HISTORY_WAIT_MS)
        return self

    @step
    def click_header_back(self):
        """Press the back arrow of the viewer header once."""
        self.header_back_button.click()
        return self

    @step
    def reload_in_browser(self):
        """Reload the browser tab."""
        self.page.reload(wait_until="domcontentloaded")
        return self

    @step
    def reload_from_menu(self):
        """Choose Reload in the Application actions menu."""
        self.open_actions_menu().choose_item("Reload")
        return self

    @step
    def click_open_current_version(self):
        """Press Open the current version."""
        self.open_current_version_button.click()
        return self

    @step
    def read_load_mark(self, app_name: str) -> str:
        """The load mark of the document the application shows now."""
        expect(self.load_mark(app_name)).not_to_be_empty(timeout=CONTENT_WAIT_MS)
        return self.load_mark(app_name).inner_text()

    def record_addresses(self) -> list[str]:
        """Collect every address the tab has from now on, starting with the current one.

        The list grows while the test goes on; a repeated address is kept once in a row.
        """
        addresses = [self.page.url]

        def note(frame):
            if frame.parent_frame is None and frame.url != addresses[-1]:
                addresses.append(frame.url)

        self.page.on("framenavigated", note)
        return addresses

    @step
    def should_be_on_page(self, app_id: str, address: str):
        """The viewer address names this page of the application, and nothing else."""
        expect(self.page).to_have_url(
            re.compile(rf"/apps/{app_id}/view{re.escape(address)}$"),
            timeout=ADDRESS_WAIT_MS,
        )
        return self

    @step
    def should_be_on_fallback_page(self, app_id: str, address: str):
        """The viewer address carries this page, encoded, in ?path=."""
        return self.should_be_on_page(app_id, f"?path={quote(address, safe='')}")

    @step
    def should_be_on_preview_page(self, app_id: str, version_id: str, address: str):
        """The preview address names this page of the version, and nothing else."""
        expect(self.page).to_have_url(
            re.compile(rf"/apps/{app_id}/preview/{version_id}{re.escape(address)}$"),
            timeout=ADDRESS_WAIT_MS,
        )
        return self

    @step
    def should_show_page(self, app, site: HostedSite, target: SitePage):
        """The application shows this page and the viewer address names it."""
        self.should_show_content(app.name, site.heading(target.heading))
        return self.should_be_on_page(app.id, target.address)

    @step
    def should_show_own_address(self, app_name: str, address: str):
        """The application's document itself is at this path, query and fragment."""
        expect(self.content(app_name).locator(f"#{SHOWN_ADDRESS_ID}")).to_have_text(
            address, timeout=CONTENT_WAIT_MS
        )
        return self

    @step
    def should_hold_in_field(self, app_name: str, label: str, text: str):
        """A text field of the application's page still holds this text."""
        expect(self.content_field(app_name, label)).to_have_value(text)
        return self

    @step
    def should_keep_load_mark(self, app_name: str, mark: str):
        """The application shows the same document as before: it did not load again."""
        expect(self.load_mark(app_name)).to_have_text(mark)
        return self

    @step
    def should_have_new_load_mark(self, app_name: str, mark: str):
        """The application's document loaded again since ``mark`` was read."""
        expect(self.load_mark(app_name)).to_have_text(
            re.compile(rf"^(?!{re.escape(mark)}$).+"), timeout=CONTENT_WAIT_MS
        )
        return self

    @step
    def should_have_shown_only(
        self, addresses: list[str], app_id: str, pages: tuple[str, ...]
    ):
        """The recorded addresses named exactly these pages of the application, in this order."""
        shown = [url.partition(f"/apps/{app_id}/view")[2] for url in addresses]
        assert shown == list(pages), f"The viewer address named the pages {shown}"
        return self

    @step
    def should_have_open_tabs(self, count: int):
        """The browser has this many tabs and windows."""
        opened = len(self.page.context.pages)
        assert opened == count, f"The browser has {opened} tabs and windows"
        return self

    @step
    def should_not_show_application(self):
        """The page holds no application frame."""
        expect(self.container_frames).to_have_count(0)
        return self

    @step
    def should_not_be_available(self):
        """The viewer says the application is not available, links back, and shows no content."""
        expect(
            self.page.get_by_role("heading", name=NOT_AVAILABLE_TITLE, exact=True)
        ).to_be_visible(timeout=CONTENT_WAIT_MS)
        expect(self.page.get_by_text(NOT_AVAILABLE_TEXT, exact=True)).to_be_visible()
        expect(
            self.page.get_by_role("link", name=RETURN_LINK, exact=True)
        ).to_be_visible()
        expect(self.container_frames).to_have_count(0)
        return self

    @step
    def should_say_version_was_replaced(self):
        """The viewer says the window's version was replaced and offers the current one."""
        expect(
            self.page.get_by_role("heading", name=VERSION_REPLACED_TITLE, exact=True)
        ).to_be_visible(timeout=CONTENT_WAIT_MS)
        expect(self.open_current_version_button).to_be_visible()
        expect(self.container_frames).to_have_count(0)
        return self
