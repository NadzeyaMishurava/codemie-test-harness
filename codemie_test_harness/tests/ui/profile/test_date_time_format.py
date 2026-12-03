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

"""UI tests for the Date & Time format setting of the Profile page.

Covers: the seven formats with their examples and the preselected default, the fallback to the
default for a stored value that is not one of the seven, and the warning shown when the browser
cannot store the choice. Each test runs in its own browser context, so the stored preference
starts absent and nothing needs restoring.
"""

import pytest

from codemie_test_harness.tests.ui.pageobject.profile.date_time_format_card import (
    DateTimeFormatCard,
)
from codemie_test_harness.tests.ui.test_data.date_format_test_data import (
    DEFAULT_FORMAT,
    UNKNOWN_FORMAT_ID,
    YMD_DASH,
)


# @case consistent-date-format-across-codemie_TC_001
@pytest.mark.ui
def test_profile_lists_seven_date_formats_with_default_preselected(page):
    """The Date & Time card lists exactly seven formats with examples and preselects the default."""
    card = DateTimeFormatCard(page).navigate_to()

    card.should_show_selected(DEFAULT_FORMAT)
    card.open_options()
    card.should_list_formats()


# @case consistent-date-format-across-codemie_TC_010
@pytest.mark.ui
def test_unknown_stored_date_format_falls_back_to_default(page):
    """A stored id that is not one of the seven formats leaves the app usable and shows the default."""
    card = DateTimeFormatCard(page).navigate_to()
    card.store_raw_format(UNKNOWN_FORMAT_ID)

    card.reload()

    card.should_show_selected(DEFAULT_FORMAT)
    # The unknown value is not rewritten by the fallback.
    card.should_store_format(UNKNOWN_FORMAT_ID)


# @case consistent-date-format-across-codemie_TC_011
@pytest.mark.ui
def test_unavailable_storage_applies_date_format_for_session_and_warns(page):
    """With storage writes blocked, the pick applies at once and a toast says it is not remembered."""
    card = DateTimeFormatCard(page).navigate_to()
    card.should_store_format(None)
    card.block_format_storage()

    card.select_format(YMD_DASH)

    card.should_warn_storage_unavailable()
    card.should_show_selected(YMD_DASH)
    card.should_store_format(None)
