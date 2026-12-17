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

from playwright.sync_api import Locator, expect
from reportportal_client import step


class MarketplaceUsesLabel:
    """Unique-user count shown on a global (marketplace) card.

    The product renders one shared component for assistant, workflow and hosted
    application cards: an ``<output>`` (implicit role ``status``) holding a diagram
    icon and a compact caption such as '1.2K uses'. The caption is also its accessible
    name (``aria-label``). The exact count ('1,200 total uses') is its accessible
    description, a hidden span linked by ``aria-describedby``, and the content of a
    ``react-tooltip`` shown on hover. The hidden span is part of the element's
    ``textContent``, so the visible caption is read through ``innerText``.
    """

    def __init__(self, page, label_locator: Locator):
        """
        Args:
            page: Playwright page object
            label_locator: the card's usage ``<output>`` element
        """
        self.page = page
        self.label = label_locator

    @property
    def icon(self) -> Locator:
        """Diagram icon rendered before the caption."""
        return self.label.locator("svg")

    @property
    def legacy_tooltip_targets(self) -> Locator:
        """Elements carrying the retired PrimeReact tooltip attribute, on or inside the label."""
        return self.label.locator("xpath=descendant-or-self::*[@data-pr-tooltip]")

    @property
    def tooltip(self) -> Locator:
        """Shared tooltip container, mounted after the first hover over a tooltip target."""
        return self.page.locator("#react-tooltip")

    @step
    def should_have_exact_count(self, exact_label: str):
        """The label describes ``exact_label`` (such as '1 total use') to screen readers."""
        expect(self.label).to_have_accessible_description(exact_label)
        return self

    @step
    def should_show(self, caption: str, exact_label: str):
        """The label shows ``caption`` with its icon as its accessible name, and describes ``exact_label`` for screen readers and the tooltip."""
        expect(self.label).to_be_visible()
        expect(self.label).to_have_text(caption, use_inner_text=True)
        expect(self.label).not_to_contain_text("total use", use_inner_text=True)
        expect(self.icon).to_be_visible()
        expect(self.label).to_have_accessible_name(caption)
        self.should_have_exact_count(exact_label)
        expect(self.label).to_have_attribute("data-tooltip-id", "react-tooltip")
        expect(self.label).to_have_attribute("data-tooltip-content", exact_label)
        expect(self.legacy_tooltip_targets).to_have_count(0)
        return self

    @step
    def should_show_tooltip_on_hover(self, exact_label: str):
        """Hovering the label shows a tooltip with the exact count."""
        self.label.hover()
        expect(self.tooltip).to_be_visible()
        expect(self.tooltip).to_have_text(exact_label)
        return self
