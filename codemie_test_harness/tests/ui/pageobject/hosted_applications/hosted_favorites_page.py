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

"""Page object for the favorites of hosted applications: the 'Applications' tab of the Favorites
page, and the Favorites collection of the Applications area."""

import re

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.components.favorite_star import (
    FavoriteStar,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_page_base import (
    HostedPageBase,
)

FAVORITES_ROUTE = "/favorites"
APPLICATIONS_TAB_ROUTE = f"{FAVORITES_ROUTE}/hosted-apps"
APPS_FAVORITES_ROUTE = "/apps/favorites"
APPLICATIONS_LABEL = "Applications"
# The Favorites page lists hosted applications under this title when it shows every kind (FavoritesPage.tsx).
APPLICATIONS_SECTION_TITLE = "APPLICATIONS"
# A favorites list can render slowly on a loaded stand.
LIST_READY_TIMEOUT_MS = 30000


class HostedFavoritesPage(HostedPageBase):
    """Favorites of hosted applications as catalog cards, on either page that lists them.

    Selectors of the star, the pagination and the empty states come from the application source;
    the walk on the stand saw the tab, the empty states and the star of a card that is not a favorite.
    """

    # ------------------------------------------------------------------
    # Locators
    # ------------------------------------------------------------------
    @property
    def applications_tab(self) -> Locator:
        """The 'Applications' tab of the Favorites page."""
        return self.page.get_by_role("button", name=APPLICATIONS_LABEL, exact=True)

    @property
    def applications_section_title(self) -> Locator:
        """The title of the hosted applications in the list of every kind of favorite."""
        return self.page.get_by_text(APPLICATIONS_SECTION_TITLE, exact=True)

    @property
    def hosted_apps_label(self) -> Locator:
        """Any text that calls the applications 'Hosted apps', a name the page does not use."""
        return self.page.get_by_text(re.compile(r"hosted apps?$", re.IGNORECASE))

    @property
    def cards(self) -> Locator:
        """Every application card on the page."""
        return self.page.get_by_role("article")

    def card(self, name: str) -> Locator:
        """The card of the application with this name."""
        return self.page.get_by_role("article", name=name, exact=True)

    @property
    def tab_empty_text(self) -> Locator:
        """What the 'Applications' tab says when it holds no favorite."""
        return self.page.get_by_text("No favorites found.", exact=True)

    @property
    def collection_empty_heading(self) -> Locator:
        """What the Favorites collection of the Applications area says when it holds no favorite."""
        return self.page.get_by_role("heading", name="No favorites yet", exact=True)

    @property
    def collection_empty_hint(self) -> Locator:
        """The line under the empty-state heading of the Favorites collection."""
        return self.page.get_by_text(
            "Star an application from any Applications tab to see it here.",
            exact=True,
        )

    def page_button(self, number: int) -> Locator:
        """The button of one page of the list, counted from 1."""
        return self.page.get_by_role("button", name=f"Page {number}", exact=True)

    @property
    def next_page_button(self) -> Locator:
        """The button that goes to the next page of the list."""
        return self.page.get_by_role("button", name="Next page", exact=True)

    def favorite_star(self, name: str) -> FavoriteStar:
        """The favorite star of the card of the application with this name."""
        return FavoriteStar(self.page, self.card(name))

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------
    @step
    def open_all_favorites(self):
        """Open the Favorites page with every kind of favorite."""
        self.page.goto(FAVORITES_ROUTE)
        expect(self.applications_tab).to_be_visible(timeout=LIST_READY_TIMEOUT_MS)
        return self

    @step
    def open_applications_tab(self):
        """Press the 'Applications' tab of the Favorites page."""
        self.applications_tab.click()
        expect(self.page).to_have_url(re.compile(rf"{APPLICATIONS_TAB_ROUTE}/?$"))
        return self

    @step
    def open_applications_favorites(self):
        """Open the 'Applications' tab of the Favorites page by its address."""
        self.page.goto(APPLICATIONS_TAB_ROUTE)
        expect(self.applications_tab).to_be_visible(timeout=LIST_READY_TIMEOUT_MS)
        return self

    @step
    def open_collection(self):
        """Open the Favorites collection of the Applications area."""
        self.page.goto(APPS_FAVORITES_ROUTE)
        expect(self.page).to_have_url(re.compile(rf"{APPS_FAVORITES_ROUTE}/?$"))
        return self

    @step
    def go_to_page(self, number: int):
        """Press a page of the list and wait until it is the current one."""
        self.page_button(number).click()
        expect(self.page_button(number)).to_have_attribute("aria-current", "page")
        return self

    # ------------------------------------------------------------------
    # Assertions
    # ------------------------------------------------------------------
    @step
    def should_name_applications_for_hosted_favorites(self):
        """The Favorites page calls hosted applications 'Applications' in its tab and in its title, never 'Hosted apps'."""
        expect(self.applications_tab).to_be_visible()
        expect(self.applications_section_title).to_be_visible(
            timeout=LIST_READY_TIMEOUT_MS
        )
        expect(self.hosted_apps_label).to_have_count(0)
        return self

    @step
    def should_list_cards(self, names: list[str]):
        """Each of these applications has a card on the list."""
        for name in names:
            expect(self.card(name)).to_be_visible(timeout=LIST_READY_TIMEOUT_MS)
        return self

    @step
    def should_not_list_cards(self, names: list[str]):
        """None of these applications has a card on the list."""
        for name in names:
            expect(self.card(name)).to_have_count(0)
        return self

    @step
    def should_show_favorite_on_card(self, name: str):
        """The star of the card reads 'Remove from favorites'."""
        self.favorite_star(name).should_be_filled()
        return self

    @step
    def should_have_card_count(self, count: int):
        """The list shows this many application cards."""
        expect(self.cards).to_have_count(count, timeout=LIST_READY_TIMEOUT_MS)
        return self

    def listed_names(self) -> list[str]:
        """Names of the applications on the page, from the titles of their cards.

        Read it after ``should_have_card_count`` has seen the page settle, because it reads once.
        """
        return self.cards.get_by_role("heading", level=3).all_inner_texts()

    @step
    def should_show_pagination(self, pages: int):
        """The list is paged: page 1 is the current one, and the last of the pages is offered."""
        expect(self.page_button(1)).to_have_attribute(
            "aria-current", "page", timeout=LIST_READY_TIMEOUT_MS
        )
        expect(self.page_button(pages)).to_be_visible()
        expect(self.next_page_button).to_be_visible()
        return self

    @step
    def should_show_no_favorites_on_tab(self):
        """The 'Applications' tab says it holds no favorite."""
        expect(self.tab_empty_text).to_be_visible(timeout=LIST_READY_TIMEOUT_MS)
        return self

    @step
    def should_show_empty_collection(self):
        """The Favorites collection of the Applications area shows its empty state."""
        expect(self.collection_empty_heading).to_be_visible(
            timeout=LIST_READY_TIMEOUT_MS
        )
        expect(self.collection_empty_hint).to_be_visible()
        return self

    @step
    def should_mark_suspended(self, name: str):
        """The cover of the card carries the 'Suspended' badge."""
        expect(self.card(name).get_by_text("Suspended", exact=True)).to_be_visible()
        return self
