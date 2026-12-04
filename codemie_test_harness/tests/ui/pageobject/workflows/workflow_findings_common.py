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

"""Locators and checks shared by the workflow page objects that show runtime contracts.

The editor, the read-only view, the version comparison and the execution view each render
the workflow graph; only the execution view may show runtime findings on it. This module
imports no page object, so any of them can use it without an import cycle.

Evidence (frontend):
- NodeFindingsCount.tsx: canvas badge ``data-testid=node-findings-count``.
- FindingsSummary.tsx: "<total> contract finding(s) on <nodes> node(s)" (button, no test id).
- ContractFields.tsx / contractModes.ts: the node and workflow 'Runtime validation' selects;
  their help is the "More information" button next to the label (Select.tsx,
  TooltipButton.tsx ``data-tooltip-content``).
"""

import re

from playwright.sync_api import Locator, Page, expect

NODE_FINDINGS_BADGE_TEST_ID = "node-findings-count"
SUMMARY_PATTERN = re.compile(r"\d+ contract findings? on \d+ nodes?")


def workflow_canvas(page: Page) -> Locator:
    """The React Flow graph of the page (editor, read-only view or execution view)."""
    return page.get_by_role("application")


def findings_summary_button(scope: Page | Locator) -> Locator:
    """Run-level findings summary button inside ``scope``."""
    return scope.get_by_role("button").filter(has_text=SUMMARY_PATTERN)


def expect_no_findings_badge(scope: Page | Locator):
    """``scope`` shows no canvas findings badge and no findings summary.

    An absence check passes on an empty page, so the caller first waits for the graph
    nodes it expects in ``scope``.
    """
    expect(scope.get_by_test_id(NODE_FINDINGS_BADGE_TEST_ID)).to_have_count(0)
    expect(findings_summary_button(scope)).to_have_count(0)


def runtime_validation_hint_button(container: Locator, select_id: str) -> Locator:
    """'More information' button next to the label of the select ``select_id``."""
    return (
        container.locator(f'label[for="{select_id}-input"]')
        .locator("..")
        .get_by_role("button", name="More information")
    )


def expect_runtime_validation_hint(container: Locator, select_id: str, hint: str):
    """The select ``select_id`` is shown in ``container`` and its help reads ``hint``."""
    expect(container.locator(f"#{select_id}")).to_be_visible()
    expect(runtime_validation_hint_button(container, select_id)).to_have_attribute(
        "data-tooltip-content", hint
    )
