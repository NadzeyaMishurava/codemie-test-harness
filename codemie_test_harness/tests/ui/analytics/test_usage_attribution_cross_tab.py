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

"""UI coverage that the Usage Attribution tab agrees with the other Analytics tabs and with itself.

The tests generate no spend: they read the stand's own data for the period of
``CROSS_TAB_TIME_PERIOD`` as the harness admin sees it, and compare the figures the tabs show.
Money that two tabs read from the ledger at different moments is compared within
``CROSS_TAB_RELATIVE_TOLERANCE`` (with a floor of a few cents). Figures of one analysis are
compared within the rounding of their cents, and figures the page writes in whole dollars
within half a dollar each. The constants are in ``tests/test_data/usage_attribution_test_data.py``.

Covers:
    TC_001  Total Spend, Web Platform and CLI equal the Insights cards
    TC_002  CLI equals the CLI Insights Total Cost
    TC_003  Total Spend is Web Platform plus CLI
    TC_004  Where the Money Goes lists the amounts and the shares of the summary tiles
    TC_005  The unclassified slice and the CLI Unclassified tile follow from the other slices
    TC_006  Who Pays adds up to Total Spend and its Charged back is the Charged Back tile
    TC_007  CLI Spend by Category adds up to the CLI tile and to the category tiles
    TC_008  The People table lists every person once and adds up to no more than Total Spend
    TC_009  Each of the biggest spenders of People spends what a spender of Insights does
    TC_010  How It Works adds up its Not in Total tile and the repositories of its rules
"""

import logging

import pytest
from hamcrest import assert_that, equal_to, greater_than, less_than_or_equal_to

from codemie_test_harness.tests.test_data.usage_attribution_test_data import (
    CROSS_TAB_CENT_ROUNDING,
    CROSS_TAB_TIME_PERIOD,
    WHOLE_DOLLAR_ROUNDING,
)
from codemie_test_harness.tests.ui.test_data.usage_attribution_test_data import (
    CATEGORY_PRODUCTION,
    CATEGORY_UNCLASSIFIED,
    CLI_INSIGHTS_CARD_COST,
    EXPERIMENT_CATEGORIES,
    INSIGHTS_CARD_CLI,
    INSIGHTS_CARD_PLATFORM,
    INSIGHTS_CARD_TOTAL,
    PAYER_CHARGED_BACK,
    PEOPLE_PAGE_SIZE,
    PEOPLE_TABLE,
    SHARE_ROUNDING,
    SLICE_EXPERIMENTS,
    SLICE_LIKELY_PRODUCTION,
    SLICE_PRODUCTION,
    SLICE_UNCLASSIFIED,
    SLICE_WEB,
    SUMMARY_WIDGET,
    THIS_ANALYSIS_WIDGET,
    TILE_CHARGED_BACK,
    TILE_CLI,
    TILE_EXPERIMENTS,
    TILE_NOT_IN_TOTAL,
    TILE_PRODUCTION,
    TILE_TOTAL,
    TILE_UNCLASSIFIED,
    TILE_WEB,
    TOP_SPENDERS_COMPARED,
    SubTab,
)
from codemie_test_harness.tests.utils.analytics_utils import (
    allowed_cross_tab_difference,
    assert_figures_agree,
    assert_figures_close_to,
    pair_with_nearest_amounts,
    top_amounts,
)

logger = logging.getLogger(__name__)


# @case analytics-usage-attribution-cross-tab-tests_TC_001
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(300)
@pytest.mark.ui
def test_usage_attribution_totals_equal_the_insights_cards(
    usage_attribution_tab, insights_tab
):
    # Steps:
    # 1. UI: read Total Spend, Web Platform and CLI of Usage Attribution for the period.
    # 2. UI: read Total Money Spent, Platform LLM Cost and CLI Cost of Insights for the period.
    # 3. Each Usage Attribution tile is within the tolerance of its Insights card.

    # Step 1: Usage Attribution.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    tiles = usage_attribution_tab.read_tile_amounts(
        SUMMARY_WIDGET, [TILE_TOTAL, TILE_WEB, TILE_CLI]
    )
    assert_that(
        tiles[TILE_TOTAL], greater_than(0), "The period must have spend to compare"
    )

    # Step 2: Insights.
    insights_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    cards = insights_tab.read_money_cards(
        [INSIGHTS_CARD_TOTAL, INSIGHTS_CARD_PLATFORM, INSIGHTS_CARD_CLI]
    )

    # Step 3: the comparison.
    assert_figures_agree(
        tiles,
        {
            TILE_TOTAL: cards[INSIGHTS_CARD_TOTAL],
            TILE_WEB: cards[INSIGHTS_CARD_PLATFORM],
            TILE_CLI: cards[INSIGHTS_CARD_CLI],
        },
        "Usage Attribution must show the money of the Insights cards of the same period",
    )


# @case analytics-usage-attribution-cross-tab-tests_TC_002
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(300)
@pytest.mark.ui
def test_usage_attribution_cli_equals_the_cli_insights_total_cost(
    usage_attribution_tab, cli_insights_tab
):
    # Steps:
    # 1. UI: read the CLI tile of Usage Attribution for the period.
    # 2. UI: read Total Cost of CLI Insights for the period.
    # 3. The CLI tile is within the tolerance of Total Cost.

    # Step 1: Usage Attribution.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    tiles = usage_attribution_tab.read_tile_amounts(SUMMARY_WIDGET, [TILE_CLI])
    assert_that(tiles[TILE_CLI], greater_than(0), "The period must have CLI spend")

    # Step 2: CLI Insights.
    cli_insights_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    cards = cli_insights_tab.read_money_cards([CLI_INSIGHTS_CARD_COST])

    # Step 3: the comparison.
    assert_figures_agree(
        tiles,
        {TILE_CLI: cards[CLI_INSIGHTS_CARD_COST]},
        "Usage Attribution must show the CLI money of the CLI Insights Total Cost",
    )


# @case analytics-usage-attribution-cross-tab-tests_TC_003
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(300)
@pytest.mark.ui
def test_usage_attribution_total_spend_is_web_platform_plus_cli(usage_attribution_tab):
    # Steps:
    # 1. UI: read Total Spend, Web Platform and CLI of the Summary.
    # 2. Total Spend equals Web Platform plus CLI, to the rounding of cents.

    # Step 1: the tiles.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    tiles = usage_attribution_tab.read_tile_amounts(
        SUMMARY_WIDGET, [TILE_TOTAL, TILE_WEB, TILE_CLI]
    )

    # Step 2: the sum.
    assert_figures_close_to(
        {TILE_TOTAL: tiles[TILE_TOTAL]},
        {TILE_TOTAL: tiles[TILE_WEB] + tiles[TILE_CLI]},
        "Total Spend must be Web Platform plus CLI",
        tolerance=CROSS_TAB_CENT_ROUNDING,
    )


# @case analytics-usage-attribution-cross-tab-tests_TC_004
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(300)
@pytest.mark.ui
def test_where_the_money_goes_lists_the_amounts_and_the_shares_of_the_summary(
    usage_attribution_tab,
):
    # Steps:
    # 1. UI: read Total Spend, Web Platform, CLI Production and CLI Experiments of the Summary.
    # 2. UI: read the legend of Where the Money Goes: the amount and the share of every slice.
    # 3. The Web Platform, Production and Experiments slices equal their tiles, the slices add
    #    up to Total Spend, and each share is its amount over Total Spend.

    # Step 1: the tiles.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    tiles = usage_attribution_tab.read_tile_amounts(
        SUMMARY_WIDGET, [TILE_TOTAL, TILE_WEB, TILE_PRODUCTION, TILE_EXPERIMENTS]
    )
    assert_that(
        tiles[TILE_TOTAL], greater_than(0), "The period must have spend to compare"
    )

    # Step 2: the legend.
    slices = usage_attribution_tab.read_money_split()

    # Step 3: the comparison.
    amounts = {label: part.amount for label, part in slices.items()}
    assert_figures_close_to(
        {
            SLICE_WEB: amounts[SLICE_WEB],
            SLICE_PRODUCTION: amounts[SLICE_PRODUCTION],
            SLICE_EXPERIMENTS: amounts[SLICE_EXPERIMENTS],
            TILE_TOTAL: sum(amounts.values()),
        },
        {
            SLICE_WEB: tiles[TILE_WEB],
            SLICE_PRODUCTION: tiles[TILE_PRODUCTION],
            SLICE_EXPERIMENTS: tiles[TILE_EXPERIMENTS],
            TILE_TOTAL: tiles[TILE_TOTAL],
        },
        "The slices of Where the Money Goes must be the tiles of the Summary and add up to Total Spend",
        tolerance=CROSS_TAB_CENT_ROUNDING,
    )
    assert_figures_close_to(
        {label: part.share for label, part in slices.items()},
        {label: amount / tiles[TILE_TOTAL] * 100 for label, amount in amounts.items()},
        "Each share must be the slice over Total Spend, in percent",
        tolerance=SHARE_ROUNDING,
    )


# @case analytics-usage-attribution-cross-tab-tests_TC_005
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(300)
@pytest.mark.ui
def test_unclassified_slice_and_tile_follow_from_the_other_cli_slices(
    usage_attribution_tab,
):
    # Steps:
    # 1. UI: read the CLI and CLI Unclassified tiles of the Summary.
    # 2. UI: read the slices of Where the Money Goes.
    # 3. Unclassified, other is CLI less Production, Likely production and Experiments, and
    #    the CLI Unclassified tile is Unclassified, other plus Likely production.

    # Step 1: the tiles.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    tiles = usage_attribution_tab.read_tile_amounts(
        SUMMARY_WIDGET, [TILE_CLI, TILE_UNCLASSIFIED]
    )

    # Step 2: the slices.
    slices = usage_attribution_tab.read_money_split()
    unclassified = slices[SLICE_UNCLASSIFIED].amount
    likely = slices[SLICE_LIKELY_PRODUCTION].amount

    # Step 3: the comparison.
    assert_figures_close_to(
        {SLICE_UNCLASSIFIED: unclassified, TILE_UNCLASSIFIED: tiles[TILE_UNCLASSIFIED]},
        {
            SLICE_UNCLASSIFIED: tiles[TILE_CLI]
            - slices[SLICE_PRODUCTION].amount
            - likely
            - slices[SLICE_EXPERIMENTS].amount,
            TILE_UNCLASSIFIED: unclassified + likely,
        },
        "The CLI slices must add up to the CLI tile, and CLI Unclassified hold the unclassified and the likely production",
        tolerance=CROSS_TAB_CENT_ROUNDING,
    )


# @case analytics-usage-attribution-cross-tab-tests_TC_006
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(300)
@pytest.mark.ui
def test_who_pays_adds_up_to_total_spend_and_its_charged_back_is_the_tile(
    usage_attribution_tab,
):
    # Steps:
    # 1. UI: read Total Spend and Charged Back of the Summary.
    # 2. UI: read the four payers of Who Pays, which the page writes in whole dollars.
    # 3. The payers add up to Total Spend, and Charged back is the Charged Back tile, each
    #    within half a dollar for every payer that is written in whole dollars.

    # Step 1: the tiles.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    tiles = usage_attribution_tab.read_tile_amounts(
        SUMMARY_WIDGET, [TILE_TOTAL, TILE_CHARGED_BACK]
    )

    # Step 2: the payers.
    payers = usage_attribution_tab.read_who_pays()

    # Step 3: the comparison.
    assert_figures_close_to(
        {TILE_TOTAL: sum(payers.values())},
        {TILE_TOTAL: tiles[TILE_TOTAL]},
        "The payers of Who Pays must add up to Total Spend",
        tolerance=WHOLE_DOLLAR_ROUNDING * len(payers) + CROSS_TAB_CENT_ROUNDING,
    )
    assert_figures_close_to(
        {PAYER_CHARGED_BACK: payers[PAYER_CHARGED_BACK]},
        {PAYER_CHARGED_BACK: tiles[TILE_CHARGED_BACK]},
        "Charged back of Who Pays must be the Charged Back tile",
        tolerance=WHOLE_DOLLAR_ROUNDING + CROSS_TAB_CENT_ROUNDING,
    )


# @case analytics-usage-attribution-cross-tab-tests_TC_007
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(300)
@pytest.mark.ui
def test_cli_spend_by_category_adds_up_to_the_cli_tile_and_the_category_tiles(
    usage_attribution_tab,
):
    # Steps:
    # 1. UI: read the CLI, CLI Production, CLI Experiments and CLI Unclassified tiles.
    # 2. UI: read the rows and the Total row of CLI Spend by Category.
    # 3. The rows add up to the Total row and to the CLI tile, the Production row, the
    #    experiment rows and the Unclassified row are their tiles, and the payers of the Total
    #    row add up to its spend.

    # Step 1: the tiles.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    tiles = usage_attribution_tab.read_tile_amounts(
        SUMMARY_WIDGET, [TILE_CLI, TILE_PRODUCTION, TILE_EXPERIMENTS, TILE_UNCLASSIFIED]
    )

    # Step 2: the table.
    rows, total = usage_attribution_tab.read_category_table()

    # Step 3: the comparison.
    assert_figures_close_to(
        {
            "sum of the rows": sum(row.spend for row in rows.values()),
            "Total row": total.spend,
            CATEGORY_PRODUCTION: rows[CATEGORY_PRODUCTION].spend,
            "experiment rows": sum(rows[name].spend for name in EXPERIMENT_CATEGORIES),
            CATEGORY_UNCLASSIFIED: rows[CATEGORY_UNCLASSIFIED].spend,
            "payers of the Total row": total.charged_back
            + total.shared_no_budget
            + total.personal,
        },
        {
            "sum of the rows": tiles[TILE_CLI],
            "Total row": tiles[TILE_CLI],
            CATEGORY_PRODUCTION: tiles[TILE_PRODUCTION],
            "experiment rows": tiles[TILE_EXPERIMENTS],
            CATEGORY_UNCLASSIFIED: tiles[TILE_UNCLASSIFIED],
            "payers of the Total row": total.spend,
        },
        "CLI Spend by Category must add up to the CLI tile and agree with the category tiles",
        tolerance=CROSS_TAB_CENT_ROUNDING,
    )


# @case analytics-usage-attribution-cross-tab-tests_TC_008
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(600)
@pytest.mark.ui
def test_people_lists_every_person_once_and_adds_up_to_no_more_than_total_spend(
    usage_attribution_tab,
):
    # Steps:
    # 1. UI: read Total Spend and Charged Back of the Summary.
    # 2. UI: open People, list all people, 100 to a page, and read every page.
    # 3. The table lists as many people as the filter says, each once.
    # 4. The people spend no more than Total Spend, and the Charged Back of the people is the
    #    Charged Back tile.

    # Step 1: the tiles.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    tiles = usage_attribution_tab.read_tile_amounts(
        SUMMARY_WIDGET, [TILE_TOTAL, TILE_CHARGED_BACK]
    )

    # Step 2: every page of the table.
    people_table = usage_attribution_tab.open_table(PEOPLE_TABLE)
    people_table.show_all_rows()
    listed = people_table.listed_count()
    people_table.show_rows_per_page(PEOPLE_PAGE_SIZE, listed)
    people = people_table.read_all_people(listed)
    logger.info("People lists %d people, the filter says %d", len(people), listed)

    # Step 3: each person once.
    assert_that(
        len(people), equal_to(listed), "The table must list as many people as it says"
    )
    assert_that(
        len({person.identity for person in people}),
        equal_to(len(people)),
        "No person may be listed twice",
    )

    # Step 4: the money.
    assert_that(
        sum(person.total_spend for person in people),
        less_than_or_equal_to(
            tiles[TILE_TOTAL] + allowed_cross_tab_difference(tiles[TILE_TOTAL])
        ),
        "The people must not spend more than Total Spend",
    )
    assert_figures_agree(
        {TILE_CHARGED_BACK: sum(person.charged_back for person in people)},
        {TILE_CHARGED_BACK: tiles[TILE_CHARGED_BACK]},
        "The Charged Back of the people must be the Charged Back tile",
    )


# @case analytics-usage-attribution-cross-tab-tests_TC_009
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(600)
@pytest.mark.ui
def test_each_of_the_biggest_spenders_of_people_matches_a_spender_of_insights(
    usage_attribution_tab, analytics_utils
):
    # Steps:
    # 1. UI: open People, list all people, 100 to a page, and read every page.
    # 2. API: read Total Spent by User of Insights for the period.
    # 3. Each of the ten biggest amounts of People is the amount of a different spender of
    #    Insights. The People table names an enriched person by name and job and not by e-mail,
    #    so the amounts are matched, not the names. Insights may list spenders People leaves out.

    # Step 1: the people.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    people_table = usage_attribution_tab.open_table(PEOPLE_TABLE)
    people_table.show_all_rows()
    listed = people_table.listed_count()
    people_table.show_rows_per_page(PEOPLE_PAGE_SIZE, listed)
    people = people_table.read_all_people(listed)
    people_amounts = top_amounts(
        [person.total_spend for person in people], TOP_SPENDERS_COMPARED
    )

    # Step 2: Insights.
    insights_amounts = analytics_utils.get_biggest_user_costs(CROSS_TAB_TIME_PERIOD)

    # Step 3: the comparison.
    partners = pair_with_nearest_amounts(people_amounts, insights_amounts)
    assert_figures_agree(
        {f"#{rank}": amount for rank, amount in enumerate(people_amounts, 1)},
        {f"#{rank}": amount for rank, amount in enumerate(partners, 1)},
        "Each of the biggest spenders of People must spend what a different spender of Insights does",
    )


# @case analytics-usage-attribution-cross-tab-tests_TC_010
@pytest.mark.analytics
@pytest.mark.enterprise
@pytest.mark.timeout(300)
@pytest.mark.ui
def test_how_it_works_adds_up_not_in_total_and_the_repositories_of_its_rules(
    usage_attribution_tab,
):
    # Steps:
    # 1. UI: read the time of the analysis the Overview states.
    # 2. UI: open How It Works and read the time it was computed at, the Not in Total tile and
    #    its parts, the repositories of every identification rule and the repositories of the
    #    analysis.
    # 3. The analysis is the same, the parts add up to the tile in whole dollars, and the rules
    #    cover the repositories of the analysis.

    # Step 1: the Overview.
    usage_attribution_tab.open_for_period(CROSS_TAB_TIME_PERIOD)
    overview_time = usage_attribution_tab.read_analysis_time()

    # Step 2: How It Works.
    usage_attribution_tab.open_sub_tab(SubTab.HOW_IT_WORKS)
    computed_time = usage_attribution_tab.read_computed_time()
    not_in_total = usage_attribution_tab.read_tile_amounts(
        THIS_ANALYSIS_WIDGET, [TILE_NOT_IN_TOTAL]
    )
    parts = usage_attribution_tab.read_not_in_total_parts()
    rule_repositories = usage_attribution_tab.read_rule_repository_counts()
    analysed_repositories = usage_attribution_tab.read_analysed_repositories()

    # Step 3: the comparison.
    assert_that(
        computed_time,
        equal_to(overview_time),
        "How It Works must describe the analysis the Overview states",
    )
    assert_figures_close_to(
        {TILE_NOT_IN_TOTAL: sum(parts)},
        {TILE_NOT_IN_TOTAL: not_in_total[TILE_NOT_IN_TOTAL]},
        "The parts of Not in Total must add up to the tile",
        tolerance=WHOLE_DOLLAR_ROUNDING * len(parts) + CROSS_TAB_CENT_ROUNDING,
    )
    assert_that(
        sum(rule_repositories),
        equal_to(analysed_repositories),
        "The identification rules must cover the repositories of the analysis",
    )
