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

"""Page object for the 'Audit' tab of the Project Details administration page.

URL: /settings/administration/projects/{project_name}/audit

Built in ProjectAuditSection.tsx of the frontend: filter controls (Area, Action, Actor,
From, To, 'Clear filters' while a filter is active) above a table 'Project audit events'
with the columns When, Who, Area, Subject, Action and Values, and a pager that reads
'of <N> items'. A Values cell shows at most three rows (field changes, then attribute
rows) and a '+N more' / 'Show less' button for the rest. The controls have no test ids;
they are located by role and label.

A row's text is read with regular expressions that tolerate the whitespace between
the nodes of a cell, so a value is matched whether the nodes are joined or separated.
"""

import re

from playwright.sync_api import expect
from reportportal_client import step

from codemie_test_harness.tests.ui.pageobject.base_page import BasePage
from codemie_test_harness.tests.ui.test_data.project_history_test_data import (
    ACTOR_ID_LABEL,
    ANY_ACTION_PLACEHOLDER,
    ANY_AREA_PLACEHOLDER,
    ANYONE_PLACEHOLDER,
    AUDIT_COLUMNS,
    BUDGET_AREA,
    BUDGET_UPDATED_ACTION,
    AUDIT_FILTER_LABELS,
    DOMAIN_FILTER_LABEL,
    EMPTY_STATE_TEXT,
    HIDDEN_VALUES_TEXT,
    RECORDING_DISABLED_TEXT,
    event_row_pattern,
    in_order,
    attribute_line,
    change_line,
    usd,
    who_pattern,
)

# Cells of a row: When, Who, Area, Subject, Action, Values
AREA_CELL_INDEX = 2
VALUES_CELL_INDEX = 5
DATE_PATTERN = re.compile(r"\d{2}/\d{2}/\d{4}")
DATE_TIME_PATTERN = r"\d{2}/\d{2}/\d{4},?\s*\d{2}:\d{2}:\d{2}"
MORE_BUTTON = re.compile(r"^\+\d+ more$")
JSON_BRACES = re.compile(r"[{}]")
ERROR_STATE_TIMEOUT = 20000
MAX_EXPANDS = 200


class ProjectAuditSection(BasePage):
    """Project Details > Audit tab."""

    # ── Locators ──────────────────────────────────────────────────────────────

    @property
    def table(self):
        """The audit events table."""
        return self.page.get_by_role("table", name="Project audit events")

    @property
    def data_rows(self):
        """Event rows of the table: the body rows that start with a date (the empty state does not)."""
        return self.table.locator("tbody tr").filter(has_text=DATE_PATTERN)

    @property
    def total_text(self):
        """'of <N> items' next to the page-size selector."""
        return self.page.get_by_text(re.compile(r"^of \d+ items?$"))

    @property
    def empty_state(self):
        """Table cell shown when no event matches the filters."""
        return self.table.get_by_text(EMPTY_STATE_TEXT)

    @property
    def recording_disabled_notice(self):
        """Notice shown in place of the table when activity recording is off."""
        return self.page.get_by_text(RECORDING_DISABLED_TEXT, exact=True)

    @property
    def clear_filters_button(self):
        """'Clear filters' button, rendered while any filter is active."""
        return self.page.get_by_role("button", name="Clear filters")

    @property
    def retry_button(self):
        """'Retry' button of the load-error state."""
        return self.page.get_by_role("button", name="Retry")

    @property
    def next_page_button(self):
        """'Next page' control of the pager."""
        return self.page.get_by_role("button", name="Next page")

    @property
    def per_page_trigger(self):
        """Clickable dropdown root that wraps the readonly 'Show: items per page' combobox.

        The readonly input is covered by its dropdown root, which takes the pointer events.
        """
        return self.page.locator("div.p-dropdown").filter(
            has=self.page.get_by_role("combobox", name="Show: items per page")
        )

    @property
    def options(self):
        """Options of the dropdown panel that is open."""
        return self.page.get_by_role("listbox").get_by_role("option")

    @property
    def more_buttons(self):
        """The '+N more' buttons of the collapsed Values cells."""
        return self.table.get_by_role("button", name=MORE_BUTTON)

    @property
    def page_heading(self):
        """Level-1 heading of the details page; clicking it closes an open dropdown."""
        return self.page.get_by_role("heading", level=1)

    def filter_combobox(self, label: str):
        """Combobox filter by its label: Area, Action or Actor (the readonly input)."""
        return self.page.get_by_role("combobox", name=label, exact=True)

    def filter_trigger(self, label: str):
        """Clickable multi-select root that wraps the readonly combobox `label`.

        The readonly input is covered by the selected-values label container, which takes
        the pointer events: a click on the root opens the panel.
        """
        return self.page.locator("div.p-multiselect").filter(
            has=self.filter_combobox(label)
        )

    def filter_textbox(self, label: str):
        """Date filter textbox by its label: From or To."""
        return self.page.get_by_role("textbox", name=label, exact=True)

    def row_with_action(self, action: str):
        """First event row whose text holds `action`."""
        return self.data_rows.filter(has_text=re.compile(re.escape(action))).first

    @staticmethod
    def values_cell(row):
        """The Values cell of an event row."""
        return row.get_by_role("cell").nth(VALUES_CELL_INDEX)

    # ── Actions ───────────────────────────────────────────────────────────────

    @step
    def close_dropdown(self):
        """Close an open dropdown panel by clicking the page heading."""
        self.page_heading.click()
        return self

    @step
    def _choose_option(self, combobox_label: str, option_label: str):
        """Tick `option_label` in a multi-select filter and close its panel."""
        self.filter_trigger(combobox_label).click()
        self.options.filter(
            has_text=re.compile(rf"^\s*{re.escape(option_label)}\s*$")
        ).first.click()
        return self.close_dropdown()

    @step
    def filter_by_area(self, area: str):
        """Tick `area` in the Area filter."""
        return self._choose_option("Area", area)

    @step
    def filter_by_action(self, action: str):
        """Tick `action` (a concise action label) in the Action filter."""
        return self._choose_option("Action", action)

    @step
    def filter_by_actor(self, email: str):
        """Search the Actor filter for `email` and choose the matching user."""
        self.filter_trigger("Actor").click()
        self.page.get_by_placeholder("Search users").fill(email)
        self.page.get_by_role("option").filter(has_text=email).first.click()
        return self.close_dropdown()

    @step
    def set_from(self, text: str):
        """Type the From date and time ('MM/DD/YYYY HH:mm') and apply it."""
        self.filter_textbox("From").fill(text)
        self.filter_textbox("From").press("Enter")
        return self.close_dropdown()

    @step
    def set_to(self, text: str):
        """Type the To date and time ('MM/DD/YYYY HH:mm') and apply it."""
        self.filter_textbox("To").fill(text)
        self.filter_textbox("To").press("Enter")
        return self.close_dropdown()

    @step
    def clear_filters(self):
        """Click 'Clear filters'."""
        self.clear_filters_button.click()
        return self

    @step
    def show_per_page(self, size: int):
        """Choose '<size> items' in the page-size selector."""
        self.per_page_trigger.click()
        self.options.filter(has_text=re.compile(rf"^\s*{size} items\s*$")).first.click()
        return self

    @step
    def go_to_next_page(self):
        """Go to the next page of events."""
        self.next_page_button.click()
        return self

    @step
    def expand_all_values(self):
        """Click every '+N more' button, so each Values cell lists all its rows."""
        expect(self.data_rows.first).to_be_visible(timeout=20000)
        # A click turns a '+N more' button into 'Show less', so the next one is always the
        # first of those left: a snapshot of nth() locators would go stale.
        for _ in range(MAX_EXPANDS):
            left = self.more_buttons.count()
            if not left:
                break
            self.more_buttons.first.click()
            expect(self.more_buttons).to_have_count(left - 1)
        expect(self.more_buttons).to_have_count(0)
        return self

    @step
    def expand_values_of(self, action: str):
        """Click the '+N more' button of the first row whose Action is `action`."""
        self.row_with_action(action).get_by_role("button", name=MORE_BUTTON).click()
        return self

    @step
    def collapse_values_of(self, action: str):
        """Click 'Show less' in the first row whose Action is `action`."""
        self.row_with_action(action).get_by_role("button", name="Show less").click()
        return self

    @step
    def retry(self):
        """Click 'Retry' of the load-error state."""
        self.retry_button.click()
        return self

    # ── Assertions ────────────────────────────────────────────────────────────

    @step
    def should_be_open(self):
        """The audit table is on the page."""
        expect(self.table).to_be_visible(timeout=20000)
        return self

    @step
    def should_show_recording_disabled_instead_of_table(self):
        """The 'recording is disabled' notice is shown and the events table is not.

        The table can render until the metadata response arrives, so the notice comes first.
        """
        expect(self.recording_disabled_notice).to_be_visible(timeout=20000)
        expect(self.table).to_have_count(0)
        return self

    @step
    def should_show_columns(self):
        """The table has the columns When, Who, Area, Subject, Action and Values."""
        for column in AUDIT_COLUMNS:
            expect(
                self.table.get_by_role("columnheader", name=column, exact=True)
            ).to_be_visible(timeout=15000)
        return self

    @step
    def should_offer_filters(self):
        """The Area, Action, Actor, From and To filters are on the page."""
        for label in AUDIT_FILTER_LABELS:
            control = self.filter_combobox(label).or_(self.filter_textbox(label))
            expect(control).to_be_visible(timeout=15000)
        return self

    @step
    def should_offer_areas(self, categories):
        """The Area dropdown offers exactly `categories` (the categories the API reports), in
        this order."""
        self.filter_trigger("Area").click()
        expect(self.options).to_have_text(list(categories), timeout=10000)
        self.close_dropdown()
        return self

    @step
    def should_not_offer_domain_filter(self):
        """There is no Domain filter."""
        expect(self.page.get_by_label(DOMAIN_FILTER_LABEL, exact=True)).to_have_count(0)
        return self

    @step
    def should_show_no_active_filter(self):
        """Every filter shows its default and 'Clear filters' is not offered."""
        for placeholder in (
            ANY_AREA_PLACEHOLDER,
            ANY_ACTION_PLACEHOLDER,
            ANYONE_PLACEHOLDER,
        ):
            expect(
                self.page.get_by_text(placeholder, exact=True).locator("visible=true")
            ).to_be_visible(timeout=15000)
        expect(self.filter_textbox("From")).to_have_value("")
        expect(self.filter_textbox("To")).to_have_value("")
        expect(self.clear_filters_button).to_have_count(0)
        return self

    @step
    def should_show_active_filters(self):
        """'Clear filters' is offered, so a filter is active."""
        expect(self.clear_filters_button).to_be_visible(timeout=10000)
        return self

    @step
    def should_show_total(self, total: int):
        """The pager reads 'of <total> items'."""
        expect(self.total_text).to_have_text(
            f"of {total} item{'' if total == 1 else 's'}", timeout=20000
        )
        return self

    @step
    def should_list_events(self, events):
        """The table lists exactly `events`, in this order, with their time, actor, area,
        subject and action."""
        expect(self.data_rows).to_have_text(
            [event_row_pattern(event) for event in events], timeout=20000
        )
        return self

    @step
    def should_show_first_event(self, event):
        """The first row of the table is `event`."""
        expect(self.data_rows.first).to_have_text(
            event_row_pattern(event), timeout=20000
        )
        return self

    @step
    def should_show_actors(self, events):
        """The Who cell of each row shows the name of the actor of the event over their e-mail."""
        patterns = [
            re.compile(
                rf"^\s*{DATE_TIME_PATTERN}\s*"
                rf"{who_pattern(event.actor_name, event.actor_email)}",
                re.DOTALL,
            )
            for event in events
        ]
        expect(self.data_rows).to_have_text(patterns, timeout=20000)
        return self

    @step
    def should_show_actor_rows(self, event, count: int):
        """Exactly `count` rows show the actor of `event` (name over e-mail) in the Who cell."""
        who = re.compile(
            rf"^\s*{DATE_TIME_PATTERN}\s*{who_pattern(event.actor_name, event.actor_email)}",
            re.DOTALL,
        )
        expect(self.data_rows.filter(has_text=who)).to_have_count(count, timeout=20000)
        return self

    @step
    def should_show_first_action(self, action: str):
        """The newest row is an event with the Action `action`."""
        expect(self.data_rows.first).to_contain_text(action, timeout=20000)
        return self

    @step
    def should_show_event(self, action: str, values=(), area=None, subject=None):
        """A row with the Action `action` shows every line of `values` (compiled patterns,
        see change_line / attribute_line / text_line), and its Area and Subject when given.

        A Values cell lists only three rows before '+N more': call expand_all_values first
        for lines further down.
        """
        rows = self.data_rows.filter(has_text=re.compile(re.escape(action)))
        if area:
            rows = rows.filter(
                has=self.page.get_by_role(
                    "cell", name=re.compile(rf"^\s*{re.escape(area)}\s*$")
                )
            )
        if subject:
            rows = rows.filter(has_text=re.compile(re.escape(subject)))
        for line in values:
            rows = rows.filter(has_text=line)
        expect(rows.first).to_be_visible(timeout=20000)
        return self

    @step
    def should_not_show_in_values(self, text, action: str):
        """The first row with the Action `action` has `text` in no line of its Values cell."""
        expect(self.values_cell(self.row_with_action(action))).not_to_contain_text(text)
        return self

    @step
    def should_show_first_event_values(self, *lines):
        """The newest row shows every line of `lines` in its Values cell."""
        for line in lines:
            expect(self.values_cell(self.data_rows.first)).to_contain_text(
                line, timeout=20000
            )
        return self

    @step
    def should_show_event_count(self, action: str, count: int):
        """Exactly `count` rows have the Action `action`."""
        expect(
            self.data_rows.filter(has_text=re.compile(re.escape(action)))
        ).to_have_count(count, timeout=20000)
        return self

    @step
    def should_show_name_only_rows(self, text: str, count: int):
        """Exactly `count` rows hold the line `text` and none of them shows a previous or new
        value: the field is reported by name only."""
        rows = self.data_rows.filter(has_text=text)
        expect(rows).to_have_count(count, timeout=20000)
        expect(
            rows.filter(has_text=re.compile(r"previous value|new value"))
        ).to_have_count(0)
        return self

    @step
    def should_show_budget_update(
        self, category: str, max_budget: tuple, soft_budget: tuple
    ):
        """A 'Budget updated' row of `category` lists the category line above the Max budget
        and Soft budget changes, each as (previous, new) amounts."""
        category_line = attribute_line("Category", category)
        max_line = change_line("Max budget", usd(max_budget[0]), usd(max_budget[1]))
        soft_line = change_line("Soft budget", usd(soft_budget[0]), usd(soft_budget[1]))
        return self.should_show_event(
            BUDGET_UPDATED_ACTION,
            [in_order(category_line, max_line, soft_line)],
            area=BUDGET_AREA,
        )

    @step
    def should_show_no_internal_values(self):
        """No Values cell shows a plumbing attribute (correlation id, currency) or a Domain row,
        including the rows behind '+N more'."""
        self.expand_all_values()
        for row in self.data_rows.all():
            expect(self.values_cell(row)).not_to_contain_text(HIDDEN_VALUES_TEXT)
        return self

    @step
    def should_show_no_raw_json(self):
        """No Values cell shows raw JSON (a '{' or '}'), including the rows behind '+N more'."""
        self.expand_all_values()
        for row in self.data_rows.all():
            expect(self.values_cell(row)).not_to_contain_text(JSON_BRACES)
        return self

    @step
    def should_show_no_actor_id(self):
        """No Values cell shows an 'Actor ID' row, including the rows behind '+N more'."""
        self.expand_all_values()
        for row in self.data_rows.all():
            expect(self.values_cell(row)).not_to_contain_text(ACTOR_ID_LABEL)
        return self

    @step
    def should_show_more_button(self, action: str, hidden_counts):
        """The Values cell of the row with the Action `action` is collapsed: a '+N more' button
        with N one of `hidden_counts`, and `aria-expanded` false."""
        alternatives = "|".join(str(count) for count in hidden_counts)
        button = self.row_with_action(action).get_by_role(
            "button", name=re.compile(rf"^\+(?:{alternatives}) more$")
        )
        expect(button).to_be_visible(timeout=20000)
        expect(button).to_have_attribute("aria-expanded", "false")
        return self

    @step
    def should_show_less_button(self, action: str):
        """The Values cell of the row with the Action `action` is expanded: a 'Show less'
        button with `aria-expanded` true."""
        button = self.row_with_action(action).get_by_role("button", name="Show less")
        expect(button).to_be_visible(timeout=10000)
        expect(button).to_have_attribute("aria-expanded", "true")
        return self

    @step
    def should_show_no_events(self):
        """The explicit empty state is shown, with no table rows."""
        expect(self.empty_state).to_be_visible(timeout=20000)
        expect(self.data_rows).to_have_count(0)
        return self

    @step
    def should_show_load_error_with_retry(self):
        """A non-empty error message and a 'Retry' action replace the table."""
        expect(self.retry_button).to_be_visible(timeout=ERROR_STATE_TIMEOUT)
        expect(self.retry_button.locator("xpath=preceding-sibling::span")).to_have_text(
            re.compile(r"\S")
        )
        expect(self.table).to_have_count(0)
        return self
