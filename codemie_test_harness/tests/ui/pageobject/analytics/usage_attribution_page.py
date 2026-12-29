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

"""Page object for the Analytics > Usage Attribution tab.

URL: /analytics?tab=usageAttribution

The tab is shown to admins, maintainers and auditors when ``features:usageAttribution`` is on.
It has the sub-tabs Overview | People | How It Works (a PrimeReact ``SelectButton``: buttons with
``aria-pressed``). Locators follow the codemie-ui ``UsageAttributionTab``, ``OverviewView``,
``HowItWorksView``, ``SummaryTiles``, ``Tile`` and ``AnalyticsWidget`` components: a widget is a
box whose title is a level-3 heading, a tile label is a paragraph followed by its value.
"""

import re
from dataclasses import dataclass

from playwright.sync_api import Locator, expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.analytics.usage_attribution_table import (
    UsageAttributionTable,
)
from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.test_data.usage_attribution_test_data import (
    BREAKDOWN_WIDGETS,
    CATEGORIES,
    CATEGORY_TABLE_COLUMNS,
    CATEGORY_TABLE_LABEL,
    HOW_IT_WORKS_SECTIONS,
    HOW_IT_WORKS_TILES,
    IDENTITY_RULES_COLUMNS,
    IDENTITY_RULES_TABLE_LABEL,
    MONEY_WIDGETS,
    PAYER_UNCLASSIFIED,
    PAYERS_SHOWN,
    PIE_SLICES,
    SLICE_UNCLASSIFIED,
    SUMMARY_TILES,
    SubTab,
    TableSpec,
    THIS_ANALYSIS_WIDGET,
    TILE_NOT_IN_TOTAL,
    WHERE_THE_MONEY_GOES_WIDGET,
    WHO_PAYS_WIDGET,
)
from codemie_test_harness.tests.ui.utils.money import parse_money, require_money


@dataclass(frozen=True)
class PieSlice:
    """One entry of the Where the Money Goes legend: its amount and its share of the total, in %."""

    amount: float
    share: float


@dataclass(frozen=True)
class CategoryRow:
    """The money of a row of CLI Spend by Category, and of the Total row."""

    spend: float
    charged_back: float
    shared_no_budget: float
    personal: float


class UsageAttributionPage(BasePage):
    """Usage Attribution tab: sub-tabs, Overview, People and How It Works views."""

    PATH = "/analytics?tab=usageAttribution"
    # Widgets read the shared analysis, which a cold cache computes in up to two minutes.
    ANALYSIS_TIMEOUT = 180_000
    # A money amount as the tab formats it: $1,234, or $0.45 under one dollar, with a leading minus.
    MONEY_AMOUNT = re.compile(r"^-?\$[\d,]+(\.\d{2})?$")
    COMPUTED_LINE = re.compile(r"^Computed .+ in .+")
    ANALYSIS_TIME = re.compile(r"analysis from (\d{2}:\d{2}) UTC")
    COMPUTED_TIME = re.compile(r"^Computed (\d{2}:\d{2}) UTC")
    WHOLE_DOLLARS = re.compile(r"\$([\d,]+)")
    ANALYSED_REPOSITORIES = re.compile(r"This analysis: (\d+) repositories")

    # ── Locators ─────────────────────────────────────────────────────────────────

    @property
    def sub_tab_bar(self) -> Locator:
        """The sub-tab group: a PrimeReact SelectButton, a nameless role=group around its buttons.

        Table headers and selects elsewhere on the tab are buttons too ('People' is also a column),
        so the sub-tab buttons are looked up inside the innermost group that holds all three.
        """
        bar = self.page.get_by_role("group")
        for sub_tab in SubTab:
            bar = bar.filter(
                has=self.page.get_by_role("button", name=sub_tab, exact=True)
            )
        return bar.filter(has_not=self.page.get_by_role("group"))

    def sub_tab_button(self, sub_tab: SubTab) -> Locator:
        """Sub-tab button (role=button, aria-label, aria-pressed) by its exact label."""
        return self.sub_tab_bar.get_by_role("button", name=sub_tab, exact=True)

    def widget(self, title: str) -> Locator:
        """The box of a widget: the third ancestor of its title (title block, header, box)."""
        return self.widget_heading(title).locator("xpath=ancestor::div[3]")

    def widget_heading(self, title: str) -> Locator:
        """Title of a widget by its exact text (a level-3 heading)."""
        return self.page.get_by_role("heading", name=title, exact=True, level=3)

    def tile_label(self, widget_title: str, label: str) -> Locator:
        """Label of a metric tile inside the widget with the given title (the label is a paragraph)."""
        return (
            self.widget(widget_title)
            .locator("p")
            .filter(has_text=re.compile(rf"^{re.escape(label)}$"))
        )

    def tile_value(self, widget_title: str, label: str) -> Locator:
        """Value of a metric tile: the paragraph right after its label.

        A tile that is pending or failed shows another element instead, so this finds nothing then.
        """
        return self.tile_label(widget_title, label).locator(
            "xpath=following-sibling::p"
        )

    @property
    def computed_line(self) -> Locator:
        """'Computed <time> in <duration>' pill of the 'This Analysis' widget."""
        return self.widget("This Analysis").get_by_text(self.COMPUTED_LINE)

    @property
    def category_table(self) -> Locator:
        """The CLI Spend by Category table, found by its aria-label."""
        return self.page.get_by_role("table", name=CATEGORY_TABLE_LABEL, exact=True)

    @property
    def analysis_status(self) -> Locator:
        """The text that says when the analysis of the period was computed ('analysis from HH:MM UTC')."""
        return self.page.get_by_text(self.ANALYSIS_TIME)

    @property
    def analysed_repositories_text(self) -> Locator:
        """'This analysis: N repositories, ...' of How Repositories Are Grouped."""
        return self.page.get_by_text(self.ANALYSED_REPOSITORIES)

    @property
    def identity_rules_table(self) -> Locator:
        """The table of How Repositories Are Identified, found by its aria-label."""
        return self.page.get_by_role(
            "table", name=IDENTITY_RULES_TABLE_LABEL, exact=True
        )

    # ── Actions ──────────────────────────────────────────────────────────────────

    @step
    def open_for_period(self, time_period: str):
        """Open the Overview of the tab for a period (e.g. ``last_7_days``)."""
        self.page.goto(f"{self.PATH}&time_period={time_period}")
        return self.should_have_sub_tabs()

    @step
    def read_tile_amounts(
        self, widget_title: str, labels: tuple[str, ...] | list[str]
    ) -> dict[str, float]:
        """The amounts of the tiles of a widget, once each tile shows an amount."""
        amounts = {}
        for label in labels:
            value = self.tile_value(widget_title, label)
            expect(value, f"Tile '{label}' should show an amount").to_have_text(
                self.MONEY_AMOUNT, timeout=self.ANALYSIS_TIMEOUT
            )
            amounts[label] = parse_money(value.inner_text())
        return amounts

    @step
    def read_tile_note(self, widget_title: str, label: str) -> str:
        """The line under the amount of a tile."""
        value = self.tile_value(widget_title, label)
        expect(value, f"Tile '{label}' should be shown").to_be_visible(
            timeout=self.ANALYSIS_TIMEOUT
        )
        return value.locator("xpath=following-sibling::*[1]").inner_text()

    def _legend_lines(self, widget_title: str, last_entry: str) -> list[str]:
        """The text lines of a chart widget once its legend, whose last entry is given, is drawn."""
        widget = self.widget(widget_title)
        expect(
            widget, f"The legend of '{widget_title}' should list '{last_entry}'"
        ).to_contain_text(last_entry, timeout=self.ANALYSIS_TIMEOUT)
        return [
            line.strip() for line in widget.inner_text().splitlines() if line.strip()
        ]

    @step
    def read_money_split(self) -> dict[str, PieSlice]:
        """The legend of Where the Money Goes: the amount and the share of each slice.

        A slice the legend does not list has no money. A share under a tenth of a percent is
        written '<0.1%' and read as 0.1.
        """
        lines = self._legend_lines(WHERE_THE_MONEY_GOES_WIDGET, SLICE_UNCLASSIFIED)
        slices = {}
        for label in PIE_SLICES:
            if label not in lines:
                slices[label] = PieSlice(amount=0.0, share=0.0)
                continue
            at = lines.index(label)
            slices[label] = PieSlice(
                amount=require_money(lines[at + 1], f"Slice '{label}'"),
                share=float(lines[at + 2].removeprefix("<").removesuffix("%")),
            )
        return slices

    @step
    def read_who_pays(self) -> dict[str, float]:
        """The legend of Who Pays: the amount of each payer, in whole dollars (0 for one not listed)."""
        lines = self._legend_lines(WHO_PAYS_WIDGET, PAYER_UNCLASSIFIED)
        return {
            label: (
                require_money(lines[lines.index(label) + 1], f"Payer '{label}'")
                if label in lines
                else 0.0
            )
            for label in PAYERS_SHOWN
        }

    @step
    def read_category_table(self) -> tuple[dict[str, CategoryRow], CategoryRow]:
        """The money of CLI Spend by Category by category name (0 for a category not listed), and of its Total row."""
        footer = self.category_table.locator("tfoot tr")
        expect(footer, "CLI Spend by Category should show its Total row").to_be_visible(
            timeout=self.ANALYSIS_TIMEOUT
        )
        spend, charged_back, shared, personal = (
            CATEGORY_TABLE_COLUMNS.index(column)
            for column in (
                "CLI Spend",
                "Charged Back",
                "Shared Project, No Budget",
                "Personal Project",
            )
        )

        def parse(cells: list[str]) -> CategoryRow:
            return CategoryRow(
                spend=require_money(cells[spend], "CLI Spend"),
                charged_back=require_money(cells[charged_back], "Charged Back"),
                shared_no_budget=require_money(cells[shared], "Shared Project"),
                personal=require_money(cells[personal], "Personal Project"),
            )

        rows = {name: CategoryRow(0.0, 0.0, 0.0, 0.0) for name in CATEGORIES}
        for row in self.category_table.locator("tbody tr").all():
            cells = [text.strip() for text in row.locator("td").all_inner_texts()]
            rows[cells[0]] = parse(cells)
        total_cells = [text.strip() for text in footer.locator("td").all_inner_texts()]
        return rows, parse(total_cells)

    @step
    def read_analysis_time(self) -> str:
        """The 'HH:MM' (UTC) the analysis was computed at, as the view states it."""
        expect(
            self.analysis_status.first,
            "The view should say when the analysis was computed",
        ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        text = self.analysis_status.first.inner_text()
        return self.ANALYSIS_TIME.search(text).group(1)

    @step
    def read_computed_time(self) -> str:
        """The 'HH:MM' (UTC) the 'This Analysis' widget of How It Works says it was computed at."""
        expect(
            self.computed_line, "How It Works should say when it was computed"
        ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        return self.COMPUTED_TIME.search(self.computed_line.inner_text()).group(1)

    @step
    def read_not_in_total_parts(self) -> list[float]:
        """The whole-dollar amounts the Not in Total tile of How It Works lists as its parts."""
        note = self.read_tile_note(THIS_ANALYSIS_WIDGET, TILE_NOT_IN_TOTAL)
        return [
            float(amount.replace(",", ""))
            for amount in self.WHOLE_DOLLARS.findall(note)
        ]

    @step
    def read_analysed_repositories(self) -> int:
        """N of 'This analysis: N repositories' on How It Works."""
        expect(
            self.analysed_repositories_text,
            "How It Works should say how many repositories the analysis holds",
        ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        text = self.analysed_repositories_text.inner_text()
        return int(self.ANALYSED_REPOSITORIES.search(text).group(1))

    @step
    def read_rule_repository_counts(self) -> list[int]:
        """The repositories each identification rule of How It Works covers."""
        rows = self.identity_rules_table.locator("tbody tr")
        expect(
            rows.first, "How It Works should list how repositories are identified"
        ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        column = IDENTITY_RULES_COLUMNS.index("Repositories")
        return [
            int(row.get_by_role("cell").nth(column).inner_text().replace(",", ""))
            for row in rows.all()
        ]

    @step
    def open_sub_tab(self, sub_tab: SubTab):
        """Open a sub-tab and wait until it is the pressed one."""
        button = self.sub_tab_button(sub_tab)
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true", timeout=15_000)
        return self

    @step
    def open_table(self, spec: TableSpec) -> UsageAttributionTable:
        """Open the sub-tab that holds a table and return the table's page object."""
        self.open_sub_tab(spec.sub_tab)
        return UsageAttributionTable(self.page, spec)

    # ── Assertions ───────────────────────────────────────────────────────────────

    @step
    def should_have_sub_tabs(self):
        """Assert the sub-tabs are shown and Overview is the one open by default."""
        for sub_tab in SubTab:
            expect(
                self.sub_tab_button(sub_tab),
                f"Sub-tab '{sub_tab}' should be visible",
            ).to_be_visible(timeout=15_000)
        expect(
            self.sub_tab_button(SubTab.OVERVIEW),
            "Overview should be the sub-tab open by default",
        ).to_have_attribute("aria-pressed", "true")
        return self

    @step
    def should_show_summary_tiles(self):
        """Assert the eight Summary tiles of the Overview are shown with their shipped labels."""
        for label in SUMMARY_TILES:
            expect(
                self.tile_label("Summary", label),
                f"Summary tile '{label}' should be visible",
            ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        return self

    @step
    def should_show_summary_amounts(self):
        """Assert every Summary tile resolved to a money amount (not pending, not an error)."""
        for label in SUMMARY_TILES:
            expect(
                self.tile_value("Summary", label),
                f"Summary tile '{label}' should show an amount",
            ).to_have_text(self.MONEY_AMOUNT, timeout=self.ANALYSIS_TIMEOUT)
        return self

    @step
    def should_show_money_widgets(self):
        """Assert the money widgets of the Overview are shown."""
        for title in MONEY_WIDGETS:
            expect(
                self.widget_heading(title), f"Widget '{title}' should be visible"
            ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        return self

    @step
    def should_show_breakdown_widgets(self):
        """Assert the personal-budget spend widgets by country and by job title group are shown."""
        for title in BREAKDOWN_WIDGETS:
            expect(
                self.widget_heading(title), f"Widget '{title}' should be visible"
            ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        return self

    @step
    def should_show_how_it_works(self):
        """Assert the How It Works tiles and sections, and the computed time and duration."""
        self.open_sub_tab(SubTab.HOW_IT_WORKS)
        for label in HOW_IT_WORKS_TILES:
            expect(
                self.tile_label("This Analysis", label),
                f"How It Works tile '{label}' should be visible",
            ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        for title in HOW_IT_WORKS_SECTIONS:
            expect(
                self.widget_heading(title),
                f"How It Works section '{title}' should be visible",
            ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        expect(
            self.computed_line,
            "The computed time and duration of the analysis should be shown",
        ).to_be_visible(timeout=self.ANALYSIS_TIMEOUT)
        return self
