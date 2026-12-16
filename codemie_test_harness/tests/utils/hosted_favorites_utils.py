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

"""Favorites of one user, as the preferences routes serve them: write the stored document, read the lists."""

from typing import Any

from codemie_sdk import CodeMieClient
from codemie_sdk.models.user import FavoritesData, FavoritesList, UserPreferences
from requests import HTTPError

from codemie_test_harness.tests.utils.base_utils import BaseUtils

HOSTED_KIND = "hosted-applications"
NOT_FOUND = 404


class HostedFavoritesUtils(BaseUtils):
    """The favorites of one user, read and written through that user's own client.

    The platform replaces the whole favorites document on every write, so every write here reads
    the stored document first and sends the other kinds back unchanged.
    """

    def __init__(self, client: CodeMieClient, user_id: str):
        super().__init__(client)
        self.user_id = user_id

    def stored(self) -> FavoritesData:
        """The stored favorites document; empty while the user has no preferences record yet."""
        try:
            return self.client.users.get_preferences(self.user_id).favorites
        except HTTPError as error:
            if error.response.status_code != NOT_FOUND:
                raise
            return FavoritesData()

    def save(self, **kinds: list[str]) -> UserPreferences:
        """Replace the listed kinds (assistants, workflows, skills, hosted_applications), keep the others."""
        document = self.stored().model_copy(update=kinds)
        return self.client.users.update_favorites(self.user_id, document)

    def add_hosted(self, *app_ids: str) -> UserPreferences:
        """Add hosted applications to the favorites, the way the star does."""
        stored = self.stored().hosted_applications
        return self.save(
            hosted_applications=stored + [i for i in app_ids if i not in stored]
        )

    def list_hosted(
        self, page: int = 0, per_page: int = 12, **filters: Any
    ) -> FavoritesList:
        """One page of the user's hosted favorites as catalog cards."""
        return self.client.users.get_favorites(
            self.user_id, HOSTED_KIND, page, per_page, **filters
        )

    def hosted_ids(self, **filters: Any) -> list[str]:
        """Ids of the hosted favorites the first page lists (at most 100), in the list's order."""
        return [card["id"] for card in self.list_hosted(per_page=100, **filters).data]

    def list_kind(self, kind: str) -> FavoritesList:
        """The first page of the favorites of an older kind: assistants, skills or workflows."""
        return self.client.users.get_favorites(self.user_id, kind)
