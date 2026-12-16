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

"""The three places a hosted application is starred from: its catalog card, its details page and the
Favorites page. Each opens its own page for one application and offers the same removal steps."""

from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.components.favorite_star import (
    FavoriteStar,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_application_details_page import (
    HostedApplicationDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_applications_page import (
    HostedApplicationsPage,
)
from codemie_test_harness.tests.ui.pageobject.hosted_applications.hosted_favorites_page import (
    HostedFavoritesPage,
)


class HostedFavoriteOrigin:
    """One place a favorite is removed from, for one application."""

    def __init__(self, page):
        self.page = page
        self.app = None
        self._star: FavoriteStar | None = None

    def _open(self, app) -> FavoriteStar:
        raise NotImplementedError

    @step
    def open(self, app):
        """Open the page for the application; its star is shown as a favorite."""
        self.app = app
        self._star = self._open(app)
        self._star.should_be_filled()
        return self

    @step
    def request_removal(self):
        """Press the star of the favorite."""
        self._star.request_removal()
        return self

    @step
    def should_ask_to_confirm_removal(self):
        """The confirmation dialog names the application."""
        self._star.should_ask_to_confirm_removal(self.app.name)
        return self

    @step
    def confirm_removal(self):
        """Press Remove in the confirmation dialog."""
        self._star.confirm_removal()
        return self


class CardOrigin(HostedFavoriteOrigin):
    """The card of the application in its catalog collection."""

    def _open(self, app) -> FavoriteStar:
        catalog = HostedApplicationsPage(self.page).open_collection("project", app.name)
        return catalog.favorite_star(app.name)


class DetailsOrigin(HostedFavoriteOrigin):
    """The details page of the application."""

    def _open(self, app) -> FavoriteStar:
        return HostedApplicationDetailsPage(self.page).open(app.id).favorite_star


class FavoritesPageOrigin(HostedFavoriteOrigin):
    """The card of the application on the 'Applications' tab of the Favorites page."""

    def _open(self, app) -> FavoriteStar:
        favorites = HostedFavoritesPage(self.page).open_applications_favorites()
        favorites.should_list_cards([app.name])
        return favorites.favorite_star(app.name)


ORIGINS = {
    "card": CardOrigin,
    "details_page": DetailsOrigin,
    "favorites_page": FavoritesPageOrigin,
}
