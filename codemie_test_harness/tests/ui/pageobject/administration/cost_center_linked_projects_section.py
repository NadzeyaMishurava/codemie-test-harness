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

"""Page object for the 'Linked projects' section of the Cost Center Details page.

The section is a table of the projects linked to the cost center. With the budget management
feature flag (useBudgetManagementEnabled) on, it has a 'Budgets' column and every row expands
into read-only per-category budget cards followed by a 'View project budget' button. A
project's reset period is shown only in the tooltip of its Budgets cell.

The section has no data-testid: it is the <section> holding the 'Linked projects' heading, a
row is the table row with the project's name button, and the expanded content is the row that
follows it.
"""

import re

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.administration.project_details_page import (
    ProjectDetailsPage,
)
from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.utils.money import (
    assert_money_close,
    format_money,
    wait_money_close,
)

NOT_ASSIGNED_TEXT = "— not assigned —"
LOAD_ERROR_TEXT = "Failed to load project budgets. Please try again later."
EMPTY_TABLE_TEXT = "No data available"
NO_BUDGET_CELL_TEXT = "-"
TOOLTIP_SPEND_LABEL = "Spend:"
TOOLTIP_SPEND_RE = re.compile(r"Spend:\s*([^·\n]*)")

PROJECT_BUDGETS_URL = re.compile(r"/v1/admin/cost-centers/[^/]+/project-budgets")
RESET_TEXT = re.compile("reset", re.IGNORECASE)


class CostCenterLinkedProjectsSection(BasePage):
    """Cost Center Detail > 'Linked projects' section."""

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def section(self):
        """The <section> holding the 'Linked projects' heading and the projects table."""
        return self.page.locator("section").filter(
            has=self.page.get_by_text("Linked projects", exact=True)
        )

    @property
    def budgets_column_header(self):
        """'Budgets' column header of the projects table."""
        return self.section.get_by_role("columnheader", name="Budgets")

    @property
    def load_error_banner(self):
        """Banner shown when the project budgets could not be loaded."""
        return self.section.get_by_text(LOAD_ERROR_TEXT, exact=True)

    @property
    def empty_table_message(self):
        """Message of a table without rows."""
        return self.section.get_by_text(EMPTY_TABLE_TEXT, exact=True)

    @property
    def budget_tooltip(self):
        """The single tooltip popup the page shows on hover (react-tooltip, role 'tooltip')."""
        return self.page.get_by_role("tooltip")

    def project_row(self, project_name: str):
        """The table row of a project: the row holding the button with its name."""
        return self.section.get_by_role("row").filter(
            has=self.page.get_by_role("button", name=project_name, exact=True)
        )

    def expanded_row(self, project_name: str):
        """The row that follows a project's row and holds its expanded content."""
        return self.project_row(project_name).locator("xpath=following-sibling::tr[1]")

    def creator_cell(self, project_name: str):
        """The 'Created by' cell of a project's row, found by the position of its column header."""
        return self.project_row(project_name).locator(
            "xpath=td[count(ancestor::table[1]/thead//th"
            "[normalize-space()='Created by']/preceding-sibling::th) + 1]"
        )

    def budgets_cell(self, project_name: str):
        """The 'Budgets' cell of a project's row, found by the position of its column header."""
        return self.project_row(project_name).locator(
            "xpath=td[count(ancestor::table[1]/thead//th"
            "[normalize-space()='Budgets']/preceding-sibling::th) + 1]"
        )

    def budgets_cell_category(self, project_name: str, category_label: str):
        """One category line of a project's Budgets cell ('<label>  <spend> / <hard limit>')."""
        return self.budgets_cell(project_name).locator(
            "[data-tooltip-id='react-tooltip']",
            has_text=re.compile(rf"^{re.escape(category_label)}"),
        )

    def expanded_card(self, project_name: str, category_label: str):
        """The card of one category in a project's expanded row."""
        return (
            self.expanded_row(project_name)
            .get_by_text(category_label, exact=True)
            .locator("xpath=..")
        )

    def expanded_card_metric(
        self, project_name: str, category_label: str, metric_label: str
    ):
        """Value under a metric label ('Spend / hard limit', 'Soft limit') in a card."""
        return (
            self.expanded_card(project_name, category_label)
            .get_by_text(metric_label, exact=True)
            .locator("xpath=following-sibling::div[1]")
        )

    def view_project_budget_button(self, project_name: str):
        """'View project budget' button in a project's expanded row."""
        return self.expanded_row(project_name).get_by_role(
            "button", name="View project budget"
        )

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def fail_project_budgets_requests(self):
        """Abort every project-budgets request the browser makes from now on."""
        self.page.route(PROJECT_BUDGETS_URL, lambda route: route.abort())
        return self

    @step
    def expand_project(self, project_name: str):
        """Expand a project's row to show its per-category cards."""
        self.project_row(project_name).get_by_role("button", name="Expand row").click()
        expect(
            self.project_row(project_name).get_by_role("button", name="Collapse row")
        ).to_be_visible()
        return self

    @step
    def hover_budget_category(self, project_name: str, category_label: str):
        """Hover a category line of a project's Budgets cell."""
        self.budgets_cell_category(project_name, category_label).hover()
        return self

    @step
    def click_view_project_budget(self, project_name: str) -> ProjectDetailsPage:
        """Click 'View project budget' in a project's expanded row."""
        self.view_project_budget_button(project_name).click()
        return ProjectDetailsPage(self.page)

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_show_creator_name(
        self, project_name: str, creator_name: str, creator_id: str
    ):
        """Verify a project's 'Created by' cell shows the creator's name, and its row holds no
        trace of the creator's user id."""
        expect(self.creator_cell(project_name)).to_have_text(
            creator_name, timeout=15000
        )
        expect(self.project_row(project_name)).not_to_contain_text(str(creator_id))
        return self

    @step
    def should_show_budgets_column(self):
        """Verify the table has a 'Budgets' column."""
        expect(self.budgets_column_header).to_be_visible(timeout=15000)
        return self

    @step
    def should_list_project(self, project_name: str):
        """Verify a project is listed in the table."""
        expect(self.project_row(project_name)).to_be_visible(timeout=15000)
        return self

    @step
    def should_show_budget_category(
        self, project_name: str, category_label: str, hard_limit: float
    ):
        """Verify a project's Budgets cell has a category line ending in its hard limit."""
        expect(
            self.budgets_cell_category(project_name, category_label)
        ).to_contain_text(f"/ {format_money(hard_limit)}", timeout=15000)
        return self

    @step
    def should_show_no_budget_in_cell(self, project_name: str):
        """Verify a project's Budgets cell shows only '-': no category line, no total."""
        expect(self.budgets_cell(project_name)).to_have_text(
            NO_BUDGET_CELL_TEXT, timeout=15000
        )
        expect(
            self.budgets_cell(project_name).locator("[data-tooltip-id='react-tooltip']")
        ).to_have_count(0)
        return self

    @step
    def should_show_duration_in_tooltip(
        self, project_name: str, category_label: str, duration: str
    ):
        """Hover a category line of a project's Budgets cell and verify its tooltip names
        the project's reset period."""
        self.hover_budget_category(project_name, category_label)
        expect(self.budget_tooltip).to_contain_text(
            f"Duration: {duration}", timeout=15000
        )
        self._dismiss_budget_tooltip()
        return self

    @step
    def should_show_budget_category_spend(
        self, project_name: str, category_label: str, spend: float
    ):
        """Verify a project's Budgets cell line '<label> <spend> / <hard limit>' shows the
        project's own spend (the line shows '-' where the spend is hidden)."""
        line = self.budgets_cell_category(project_name, category_label)
        expect(line).to_be_visible(timeout=15000)
        wait_money_close(
            line.inner_text,
            spend,
            f"The Budgets cell of {project_name} ({category_label} line)",
        )
        return self

    @step
    def should_show_tooltip_spend(
        self, project_name: str, category_label: str, spend: float
    ):
        """Hover a category line of a project's Budgets cell and verify its tooltip
        'Spend: <amount>' shows the project's own spend."""
        self.hover_budget_category(project_name, category_label)
        expect(self.budget_tooltip).to_contain_text(TOOLTIP_SPEND_LABEL, timeout=15000)
        match = TOOLTIP_SPEND_RE.search(self.budget_tooltip.inner_text())
        shown = match.group(1).strip() if match else self.budget_tooltip.inner_text()
        self._dismiss_budget_tooltip()
        assert_money_close(
            shown,
            spend,
            f"The tooltip of the Budgets cell of {project_name} ({category_label} line)",
        )
        return self

    @step
    def should_show_expanded_category_spend(
        self, project_name: str, category_label: str, spend: float
    ):
        """Verify the 'Spend / hard limit' metric of a category card in an expanded row shows
        the project's own spend (an em dash where the spend is hidden)."""
        metric = self.expanded_card_metric(
            project_name, category_label, "Spend / hard limit"
        )
        expect(metric).to_be_visible(timeout=15000)
        wait_money_close(
            metric.inner_text,
            spend,
            f"The expanded {category_label} card of {project_name}",
        )
        return self

    def _dismiss_budget_tooltip(self):
        """Move the pointer off the cell and wait for the popup to be hidden, so it does not
        cover the next cell hovered. Relies on react-tooltip removing the popup once it has
        faded: a fading popup still counts as visible to Playwright."""
        self.page.mouse.move(0, 0)
        expect(self.budget_tooltip).to_be_hidden(timeout=15000)

    @step
    def should_show_expanded_category_budget(
        self,
        project_name: str,
        category_label: str,
        hard_limit: float,
        soft_limit: float,
    ):
        """Verify a category card of an expanded row shows its hard limit and soft limit."""
        expect(
            self.expanded_card_metric(
                project_name, category_label, "Spend / hard limit"
            )
        ).to_contain_text(f"/ {format_money(hard_limit)}", timeout=15000)
        expect(
            self.expanded_card_metric(project_name, category_label, "Soft limit")
        ).to_have_text(format_money(soft_limit), timeout=15000)
        return self

    @step
    def should_show_expanded_category_not_assigned(
        self, project_name: str, category_label: str
    ):
        """Verify a category card of an expanded row shows '— not assigned —' and no spend."""
        expect(self.expanded_card(project_name, category_label)).to_contain_text(
            NOT_ASSIGNED_TEXT, timeout=15000
        )
        expect(
            self.expanded_card(project_name, category_label).get_by_text(
                "Spend / hard limit", exact=True
            )
        ).to_have_count(0)
        return self

    @step
    def should_show_view_project_budget_button(self, project_name: str):
        """Verify a project's expanded row has the 'View project budget' button."""
        expect(self.view_project_budget_button(project_name)).to_be_visible(
            timeout=15000
        )
        return self

    @step
    def should_not_show_reset_or_period_text(self, *durations: str):
        """Verify the section shows no reset text and none of the given reset periods."""
        expect(self.section).not_to_contain_text(RESET_TEXT)
        for duration in durations:
            expect(self.section).not_to_contain_text(
                re.compile(rf"\b{re.escape(duration)}\b")
            )
        return self

    @step
    def should_show_load_error_above_table(self):
        """Verify the load-error banner is shown and the projects table follows it."""
        expect(self.load_error_banner).to_be_visible(timeout=15000)
        expect(
            self.load_error_banner.locator("xpath=following::table[1]")
        ).to_be_visible()
        return self

    @step
    def should_not_show_load_error(self):
        """Verify the load-error banner is not shown."""
        expect(self.load_error_banner).to_have_count(0)
        return self

    @step
    def should_show_empty_state(self):
        """Verify the table shows its empty message instead of rows, with no error banner."""
        expect(self.empty_table_message).to_be_visible(timeout=15000)
        return self.should_not_show_load_error()
