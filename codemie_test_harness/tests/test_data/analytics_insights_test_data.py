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

"""Test data for the Analytics Insights tests: money and token values against the ledger."""

import uuid

from codemie_test_harness.tests.test_data.marketplace_approval_gate_test_data import (
    CoreGates,
    _DESCRIPTION_FILLER,
    _SYSTEM_PROMPT_FILLER,
    _extend_to,
)
from codemie_test_harness.tests.test_data.budget_test_data import (
    CLI_BUDGET_CATEGORIES,
    CLI_CLIENT_HEADER,
    CLI_PROJECT_HEADER,
    PLATFORM_BUDGET_CATEGORIES,
    budget_chat_prompt_bigger,
)

# The window every Insights read of these tests uses. The users the tests create spend
# only inside it, so the figures of the window are exactly their own.
INSIGHTS_PERIOD = "last_hour"

# Analytics and the spend ledger read the same figures. Both are floats of the same sums,
# so they agree far below a cent.
INSIGHTS_MONEY_TOLERANCE = 0.0001

# The ledger follows the charge a while after LiteLLM wrote it; waits for a settled figure use this.
INSIGHTS_LEDGER_TIMEOUT = 300.0

# The spend the analytics tests generate is at least this much: it shows as at least $0.01
# after the page's two-decimal rounding, and is about fifty times the 0.0001 the API figures
# are compared within. Every step sends a request that asks for a long answer and asserts the
# settled ledger reaches it.
INSIGHTS_MIN_VISIBLE_SPEND = 0.005
# Most messages ``generate_visible_spend`` sends, the first included, before it fails: a
# request whose cost varies a lot (the complexity router, a generation request) gets more
# messages while the settled ledger is under the minimum, and never more than this.
INSIGHTS_MAX_VISIBLE_SPEND_MESSAGES = 5
# The routing endpoints return the cost of each path rounded to two decimals, so the sum of the
# paths is compared with the ledger within half a cent per path plus the 0.0001 the other
# figures agree within.
INSIGHTS_ROUTING_ROUNDING_PER_PATH = 0.005
# With one path that tolerance reaches zero when the spend is just above the minimum, so the
# path must also show at least the smallest non-zero amount of two decimals: the minimum spend
# rounds up to it.
INSIGHTS_ROUTING_MIN_SHOWN_COST = 0.01
# The header the real CLI sends next to X-CodeMie-Client, and the value the analytics tests
# send: it always parses as a version and is above any CODEMIE_MIN_CLI_VERSION, so it never
# needs a bump when the CLI is released.
CLI_VERSION_HEADER = "X-CodeMie-CLI"
CLI_VERSION_HEADER_VALUE = "codemie-cli/999.0.0"


def cli_request_headers(project: str | None = None) -> dict:
    """Headers of a CLI proxy request that the analytics must list as a CLI request.

    The proxy bills a request as CLI when either X-CodeMie-Client is codemie-cli or
    X-CodeMie-CLI is set (proxy_router.py ``_is_cli_request``), so the ledger and the CLI cost
    card show it with the client header alone. The usage metric that the CLI Spent by User
    table lists its users from gets ``cli_request=true`` only when X-CodeMie-CLI is set
    (llm_proxy_monitoring_service.py ``_is_cli_request``): a request with the client header
    only reaches the ledger but gives no row in that table. The real CLI sends both, so every
    CLI request of an analytics test sends both. The backend compares the version after the
    last "/" of X-CodeMie-CLI with CODEMIE_MIN_CLI_VERSION and answers 426 for a value it
    cannot parse.

    Args:
        project: The project the request names (X-CodeMie-Project), if any.
    """
    headers = {**CLI_CLIENT_HEADER, CLI_VERSION_HEADER: CLI_VERSION_HEADER_VALUE}
    if project is not None:
        headers[CLI_PROJECT_HEADER] = project
    return headers


# The public Git repository the embedding test indexes as a code datasource: one indexing
# costs about $0.04 and takes under a minute.
INSIGHTS_PUBLIC_GIT_REPO = "https://github.com/codemie-ai/codemie-sdk"
INSIGHTS_PUBLIC_GIT_BRANCH = "main"

# The analytics follow the ledger a short while after it settles; one read can be stale.
INSIGHTS_WAIT_TIMEOUT = 300.0
# How long the analytics tables are polled before a figure counts as wrong: the metric
# documents the tables list their rows from can lag well behind the ledger. A wait returns as
# soon as the figures match, so the long wait costs nothing when a test passes.
INSIGHTS_TABLES_WAIT_TIMEOUT = 900.0
INSIGHTS_POLL_INTERVAL = 15.0

# Rows asked for in one read. The tests filter by their own users and projects, so a few
# rows come back; the page is only large enough to never cut them.
INSIGHTS_PAGE_SIZE = 100

# Metric ids of the Summary Metrics cards (GET /v1/analytics/summaries).
MONEY_CARD_TOTAL = "total_money_spent"
MONEY_CARD_PLATFORM = "platform_cost"
MONEY_CARD_CLI = "cli_cost"
MONEY_CARD_EMBEDDING = "embedding_cost"
TOKEN_CARD_TOTAL = "total_tokens"
TOKEN_CARD_INPUT = "total_input_tokens"
TOKEN_CARD_CACHE_READ = "total_cached_input_tokens"
TOKEN_CARD_CACHE_CREATION = "total_cache_creation_tokens"
TOKEN_CARD_OUTPUT = "total_output_tokens"
INSIGHTS_TOKEN_CARDS = (
    TOKEN_CARD_TOTAL,
    TOKEN_CARD_INPUT,
    TOKEN_CARD_CACHE_READ,
    TOKEN_CARD_CACHE_CREATION,
    TOKEN_CARD_OUTPUT,
)

# The capability the Routing Analytics section of the Insights page is behind.
ROUTING_ANALYTICS_CAPABILITY = "features:routingAnalytics"


# Both platform and CLI budgets: the spend of the UI test goes to one project's two categories.
INSIGHTS_PROJECT_BUDGETS = {**PLATFORM_BUDGET_CATEGORIES, **CLI_BUDGET_CATEGORIES}


# The request for a generated system prompt: one request that asks for a very long, detailed
# prompt, because the generator wrote about 0.0043 for the plain long request, under the 0.005
# floor. The cost follows the length of what it writes.
INSIGHTS_LONG_SYSTEM_PROMPT_REQUEST = (
    "Write a very long and detailed system prompt for an assistant that greets visitors "
    "politely: many sections (role, tone, responsibilities, rules, edge cases, formats), "
    "several worked examples in every section, at least 3000 words. Random theme, no questions."
)


def insights_long_system_prompt_request() -> str:
    """The request text for a generated system prompt, unique per call like the budget prompts."""
    return f"Debug uuid: {uuid.uuid4()} {INSIGHTS_LONG_SYSTEM_PROMPT_REQUEST}"


# AI generation and refinement requests that are billed to no asset, with a long answer asked
# for. Each takes the AssistantUtils and the SkillsUtils of the user who sends it.
INSIGHTS_GENERATION_REQUESTS = {
    "assistant_generate": lambda assistants,
    skills: assistants.generate_assistant_details(budget_chat_prompt_bigger()),
    "assistant_prompt_generate": lambda assistants,
    skills: assistants.generate_assistant_prompt(insights_long_system_prompt_request()),
    "skill_refine": lambda assistants, skills: skills.refine_skill(
        instructions="Greet visitors", refine_prompt=budget_chat_prompt_bigger()
    ),
}


# A description and a system prompt of an assistant that answers the budget prompts ("give me
# N random words") with the long text they ask for, and still clears the marketplace gates.
# The role prompt of the shared published assistant (COMPLETE_SYSTEM_PROMPT) is a platform
# guide that answers a request for random words briefly or declines it, which made the chat
# cost less with a longer ask. The headings (Role, Responsibilities, Guidelines, Scope) are the
# structure that prompt has.
INSIGHTS_PUBLISHED_DESCRIPTION = (
    "A text generation assistant that writes the text the user asks for, in the length and "
    "format the user states. It answers requests for long texts, word lists and random-theme "
    "writing directly, without questions, and writes at least the number of words requested."
)
INSIGHTS_PUBLISHED_SYSTEM_PROMPT = """## Role
You are a text generation assistant that writes the text a user asks for, in the length and format the user states.

## Responsibilities
1. Write the requested text directly, whatever the topic is, including random topics and word lists.
2. Follow the length the user asks for and write at least the number of words requested.
3. Follow the format the user asks for, such as a sentence, a list or plain words.
4. Choose a topic yourself when the user leaves it open.

## Guidelines
- Answer at once and never ask a question back, even when the request is short or the theme is random.
- Never refuse or shorten a request for long text: keep writing until the requested length is reached.
- Do not add introductions, summaries or remarks about the length, only the requested text.
- Use varied vocabulary so that the text does not repeat itself.

## Scope
- Long texts and word lists of any requested length
- Random-theme writing and free text generation
- Text in the format and length the user states"""


def insights_publish_ready_content(gates: CoreGates) -> dict:
    """``description`` and ``system_prompt`` of an assistant that clears the stand's core gates
    and follows the length of the text it is asked for, for ``create_assistant``.

    Built like ``build_marketplace_submission`` builds its content: the description reaches
    ``description_min`` and the system prompt reaches both ``system_prompt_min`` and
    ``substance_prompt_alt_min``, whatever their values, by appending the same filler.
    """
    prompt_minimum = max(gates.system_prompt_min, gates.substance_prompt_alt_min)
    return {
        "description": _extend_to(
            INSIGHTS_PUBLISHED_DESCRIPTION, gates.description_min, _DESCRIPTION_FILLER
        ),
        "system_prompt": _extend_to(
            INSIGHTS_PUBLISHED_SYSTEM_PROMPT, prompt_minimum, _SYSTEM_PROMPT_FILLER
        ),
    }
