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

"""Test data for the UI tests of hosted application page addresses."""

from dataclasses import dataclass
from typing import Callable

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    ABOUT_PAGE,
    BACKSLASH_PAGE,
    GO_ABOUT_BUTTON,
    GUIDE_PAGE,
    MAX_PAGE_LENGTH,
    PUSH_BACKSLASH_BUTTON,
    REPORTS_ROUTE,
    SETTINGS_ROUTE,
    SPA_CLIENT_ROUTE,
    HostedSite,
    SitePage,
    multi_page_site,
    padded_page,
    push_button,
    single_page_site,
)

NOTE_TEXT = "typed before the move"
MISSING_PAGE = "/missing.html"
# A static site serves no page for an address without a file extension.
STATIC_EXTENSIONLESS_PAGE = "/reports/42"

# Ways a page of the multi-page site leads to its about page.
ABOUT_BY_LINK = ABOUT_PAGE
ABOUT_BY_BUTTON = SitePage(ABOUT_PAGE.address, ABOUT_PAGE.heading, GO_ABOUT_BUTTON)


@dataclass(frozen=True)
class SharedPage:
    """A page address someone else opens, or a signed-out browser, and the site it belongs to."""

    id: str
    build: Callable[[], HostedSite]
    page: SitePage


SHARED_PAGES = [
    SharedPage("html-page", multi_page_site, ABOUT_PAGE),
    SharedPage(
        "nested-page-with-query-and-fragment",
        multi_page_site,
        SitePage(f"{GUIDE_PAGE.address}?x=1#top", GUIDE_PAGE.heading),
    ),
    SharedPage(
        "single-page-route",
        single_page_site,
        SitePage(SPA_CLIENT_ROUTE, "dashboard-settings"),
    ),
]


@dataclass(frozen=True)
class SignedOutPage(SharedPage):
    """A page address opened signed out; ``own_address`` is where the application itself then is."""

    own_address: str


# Every form in which the viewer writes a page into its address.
SIGNED_OUT_PAGES = [
    SignedOutPage("html-page", multi_page_site, ABOUT_PAGE, ABOUT_PAGE.address),
    SignedOutPage(
        "single-page-route", single_page_site, REPORTS_ROUTE, REPORTS_ROUTE.address
    ),
    SignedOutPage(
        "path-parameter",
        multi_page_site,
        SitePage("?path=%2Fabout.html%23%2Froute", ABOUT_PAGE.heading),
        f"{ABOUT_PAGE.address}#/route",
    ),
]


@dataclass(frozen=True)
class SiteWalk:
    """A site and two of its pages, visited one after the other from the start page."""

    id: str
    build: Callable[[], HostedSite]
    second: SitePage
    third: SitePage


SITE_WALKS = [
    SiteWalk("html-pages", multi_page_site, ABOUT_PAGE, GUIDE_PAGE),
    SiteWalk("single-page-routes", single_page_site, REPORTS_ROUTE, SETTINGS_ROUTE),
]


@dataclass(frozen=True)
class PushedPage:
    """A page the application names with history.pushState, and the page the address then names."""

    id: str
    control: str
    pushed: str
    named: str

    @property
    def named_from_about_to_guide(self) -> tuple[str, ...]:
        """Every page the address names from the about page, over the push, to the guide."""
        return tuple(
            dict.fromkeys((ABOUT_PAGE.address, self.named, GUIDE_PAGE.address))
        )


def _padded(length: int, named: str) -> PushedPage:
    return PushedPage(
        f"{length}-characters", push_button(length), padded_page(length), named
    )


PUSHED_PAGES = [
    _padded(MAX_PAGE_LENGTH - 1, padded_page(MAX_PAGE_LENGTH - 1)),
    _padded(MAX_PAGE_LENGTH, padded_page(MAX_PAGE_LENGTH)),
    _padded(MAX_PAGE_LENGTH + 1, ABOUT_PAGE.address),
    PushedPage("backslash", PUSH_BACKSLASH_BUTTON, BACKSLASH_PAGE, ABOUT_PAGE.address),
]
