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

"""A service account is never charged to its personal budget while it is in a budgeted project.

A request that would fall through to the personal charge is rejected with HTTP 403 and a message
that starts with ``Request blocked:``. A request a project pays for, or one made with the
account's own LiteLLM key, is not affected, and neither is any other user type.

Observation channel (same as the other budget tests): LiteLLM spend on the project keys
(``codemie:project:<name>:category:<category>``) and on the user's personal customers.

Covers:
    TC-001  Default project without a budget: every request kind is rejected, for a member and a
            project admin, with "Enforce member spend limits" on and off; an external user in the
            same setup is charged to its personal budget
    TC-004  Platform-only project pays web, premium and CLI requests; the personal project is rejected
    TC-005  No budgeted project keeps the personal budget; joining one blocks it, leaving restores it
    TC-007  An own-key (integration) request in a budgeted project is not blocked
    TC-009  Token counting and model listing of a blocked account are not rejected
    TC-015  Default project is the personal project: rejected with the personal-budget message
    TC-019  Only the budgeted project can pay; a project without a budget and the personal project cannot
    TC-020  Each budgeted project pays for itself; the personal project cannot
"""

import logging

import pytest
from hamcrest import (
    assert_that,
    contains_string,
    equal_to,
    greater_than,
    has_key,
    has_length,
    instance_of,
    not_none,
    starts_with,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.budget_test_data import (
    CLI_CLIENT_HEADER,
    CLI_PROJECT_HEADER,
    DEFAULT_PLATFORM_BUDGET_ID,
    PLATFORM_BUDGET_CATEGORIES,
    PREMIUM_MODEL,
    budget_chat_prompt,
    budget_generation_text,
    budget_skill_description,
    project_key_alias,
    wait_for_blocked_check_cache_expiry,
)
from codemie_test_harness.tests.test_data.service_account_personal_charge_test_data import (
    BLOCKED_PREFIX,
    ENFORCE_MEMBER_SPEND_LIMITS_PARAMS,
    PERSONAL_BUDGET_MESSAGE,
    ROLE_PARAMS,
    personal_customers,
    personal_default_details,
)
from codemie_test_harness.tests.utils.base_utils import poll_until
from codemie_test_harness.tests.utils.proxy_utils import ProxyUtils
from codemie_test_harness.tests.utils.skill_utils import SkillsUtils

logger = logging.getLogger(__name__)

FORBIDDEN = 403
OK = 200


def _cli_request(proxy_utils, model, project=None):
    """A CLI request, naming `project` in the project header when one is given."""
    headers = dict(CLI_CLIENT_HEADER)
    if project:
        headers[CLI_PROJECT_HEADER] = project
    return proxy_utils.send_messages_request(
        model=model,
        messages=[{"role": "user", "content": budget_chat_prompt()}],
        extra_headers=headers,
    )


def _send_and_find_charged(lite_llm_budget_utils, keys, customers, send):
    """Run `send`, return its result and the labels whose spend grew because of it."""
    before = lite_llm_budget_utils.get_spends(keys, customers)
    result = send()
    return result, lite_llm_budget_utils.wait_for_charged_sources(
        before, keys, customers
    )


def _rejection_message(response, leg):
    """The message of a rejection, read from ``{"error": {"message", "details", "help"}}``.

    That is the body of the web routes and of the CLI proxy alike: the guard's rejection is an
    ``ExtendedHTTPException`` that the app's one handler renders in this shape. An
    Anthropic-style error object, ``{"type": "error", "error": {"type", "message"}}``, keeps the
    message at the same place. No other body shape is accepted.
    """
    try:
        body = response.json()
    except ValueError:
        body = None
    error = body.get("error") if isinstance(body, dict) else None
    message = error.get("message") if isinstance(error, dict) else None
    assert_that(
        message,
        instance_of(str),
        f"{leg}: the rejection has no error.message: {response.text[:300]}",
    )
    return message


def _assert_blocked(response, leg):
    assert_that(
        response.status_code,
        equal_to(FORBIDDEN),
        f"{leg} must be rejected with HTTP 403: {response.text[:300]}",
    )
    assert_that(
        _rejection_message(response, leg),
        starts_with(BLOCKED_PREFIX),
        f"{leg} must be rejected with a message that starts with '{BLOCKED_PREFIX}'",
    )


# ── TC-001 ─────────────────────────────────────────────────────────────────────


# @case service-account-personal-budget-block_TC_001
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.marketplace
@pytest.mark.timeout(1800)
@pytest.mark.parametrize(
    "enforce_member_spend_limits", ENFORCE_MEMBER_SPEND_LIMITS_PARAMS
)
@pytest.mark.parametrize("is_project_admin", ROLE_PARAMS)
@pytest.mark.api
def test_service_account_is_rejected_when_default_project_has_no_budget(
    is_project_admin,
    enforce_member_spend_limits,
    budget_service_account,
    blocked_service_account_setup,
    user1_published_assistant,
    service_account_assistant_utils,
    service_account_skills_utils,
    service_account_proxy_utils,
    default_llm,
    lite_llm_budget_utils,
):
    email = budget_service_account.email
    budgeted, no_budget = blocked_service_account_setup(
        is_project_admin, enforce_member_spend_limits
    )
    marketplace_assistant = user1_published_assistant(budgeted)
    keys = {"budgeted_project": project_key_alias(budgeted)}
    customers = personal_customers(email)
    before = lite_llm_budget_utils.get_spends(keys, customers)

    logger.info(
        "Sending requests of a service account whose default project '%s' has no budget",
        no_budget,
    )
    with pytest.raises(HTTPError) as generation:
        service_account_assistant_utils.generate_assistant_details(
            budget_generation_text()
        )
    with pytest.raises(HTTPError) as skill_instructions:
        service_account_skills_utils.generate_instructions(budget_skill_description())
    with pytest.raises(HTTPError) as marketplace_chat:
        service_account_assistant_utils.ask_assistant(
            marketplace_assistant, budget_chat_prompt()
        )
    cli_response = _cli_request(service_account_proxy_utils, default_llm.base_name)

    _assert_blocked(generation.value.response, "Assistant generation")
    _assert_blocked(skill_instructions.value.response, "Skill instruction generation")
    _assert_blocked(marketplace_chat.value.response, "Marketplace assistant chat")
    _assert_blocked(cli_response, "CLI request without a project header")
    lite_llm_budget_utils.wait_for_no_charge(before, keys, customers)
    assert_that(
        lite_llm_budget_utils.get_spends(keys, customers),
        equal_to(before),
        "A rejected request must not be charged to the personal budgets or the budgeted project",
    )
    personal_customer = lite_llm_budget_utils.wait_for_customer_budget_id(
        email, DEFAULT_PLATFORM_BUDGET_ID
    )
    assert_that(
        personal_customer,
        not_none(),
        f"The personal customer {email} must still exist",
    )
    assert_that(
        personal_customer["litellm_budget_table"]["budget_id"],
        equal_to(DEFAULT_PLATFORM_BUDGET_ID),
        "The personal budget must stay assigned to the rejected service account",
    )


# @case service-account-personal-budget-block_TC_001
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1500)
@pytest.mark.api
def test_external_user_with_default_project_without_budget_is_charged_personally(
    budget_external_user,
    user_utils,
    budget_project_factory,
    default_llm,
    lite_llm_budget_utils,
):
    email = budget_external_user.email
    account_id = budget_external_user.user_id
    budgeted = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (account_id,))
    no_budget = budget_project_factory(None, (account_id,))
    user_utils.set_default_project(account_id, no_budget)
    wait_for_blocked_check_cache_expiry()
    keys = {"budgeted_project": project_key_alias(budgeted)}
    customers = personal_customers(email)
    proxy_utils = ProxyUtils(budget_external_user.client)
    skills_utils = SkillsUtils(budget_external_user.client)

    logger.info("Sending a CLI request of an external user in the same setup")
    response, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: _cli_request(proxy_utils, default_llm.base_name),
    )
    assert_that(
        response.status_code,
        equal_to(OK),
        f"Only service accounts are blocked: {response.text[:300]}",
    )
    assert_that(
        charged,
        equal_to({"personal_cli"}),
        "An external user's CLI request must be charged to its personal CLI budget",
    )

    logger.info("Generating skill instructions as the external user")
    _, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: skills_utils.generate_instructions(budget_skill_description()),
    )
    assert_that(
        charged,
        equal_to({"personal"}),
        "An external user's request not tied to a project must be charged to its personal budget",
    )


# ── TC-004 ─────────────────────────────────────────────────────────────────────


# @case service-account-personal-budget-block_TC_004
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1800)
@pytest.mark.api
def test_platform_only_project_pays_web_premium_and_cli_requests_of_service_account(
    budget_service_account,
    budget_project_factory,
    user1_shared_assistant,
    service_account_personal_assistant,
    service_account_assistant_utils,
    service_account_proxy_utils,
    default_llm,
    lite_llm_budget_utils,
):
    email = budget_service_account.email
    project = budget_project_factory(
        PLATFORM_BUDGET_CATEGORIES, (budget_service_account.user_id,)
    )
    normal_assistant = user1_shared_assistant(project)
    premium_assistant = user1_shared_assistant(project, PREMIUM_MODEL)
    wait_for_blocked_check_cache_expiry()
    keys = {"project": project_key_alias(project)}
    customers = personal_customers(email)

    logger.info("Web chat with an assistant on a normal model")
    _, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: service_account_assistant_utils.ask_assistant(
            normal_assistant, budget_chat_prompt()
        ),
    )
    assert_that(
        charged,
        equal_to({"project"}),
        "A normal-model web chat must be charged to the project's platform budget",
    )

    logger.info("Web chat with an assistant on a premium model")
    _, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: service_account_assistant_utils.ask_assistant(
            premium_assistant, budget_chat_prompt()
        ),
    )
    assert_that(
        charged,
        equal_to({"project"}),
        "A premium-model web chat must fall back to the project's platform budget",
    )

    logger.info("CLI request with the project header")
    response, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: _cli_request(
            service_account_proxy_utils, default_llm.base_name, project
        ),
    )
    assert_that(
        response.status_code,
        equal_to(OK),
        f"A CLI request naming the budgeted project must be accepted: {response.text[:300]}",
    )
    assert_that(
        charged,
        equal_to({"project"}),
        "A CLI request must fall back to the project's platform budget",
    )

    logger.info("Requests that fall to the personal project")
    before_rejected = lite_llm_budget_utils.get_spends(keys, customers)
    with pytest.raises(HTTPError) as personal_chat:
        service_account_assistant_utils.ask_assistant(
            service_account_personal_assistant, budget_chat_prompt()
        )
    personal_cli = _cli_request(
        service_account_proxy_utils, default_llm.base_name, email
    )
    _assert_blocked(
        personal_chat.value.response, "Web chat with a personal-project assistant"
    )
    _assert_blocked(personal_cli, "CLI request with the personal-project header")
    lite_llm_budget_utils.wait_for_no_charge(before_rejected, keys, customers)


# ── TC-005 ─────────────────────────────────────────────────────────────────────


# @case service-account-personal-budget-block_TC_005
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(2400)
@pytest.mark.api
def test_joining_a_budgeted_project_blocks_personal_charge_and_leaving_restores_it(
    budget_service_account,
    budget_project_factory,
    user1_project_utils,
    user1_shared_assistant,
    service_account_assistant_utils,
    service_account_proxy_utils,
    default_llm,
    lite_llm_budget_utils,
):
    email = budget_service_account.email
    account_id = budget_service_account.user_id
    project1 = budget_project_factory(None, (account_id,))
    budget_project_factory(None, (account_id,))
    budgeted = budget_project_factory(PLATFORM_BUDGET_CATEGORIES)
    assistant = user1_shared_assistant(project1)
    wait_for_blocked_check_cache_expiry()
    keys = {"budgeted_project": project_key_alias(budgeted)}
    customers = personal_customers(email)

    logger.info("Phase 1: member of two projects without budgets")
    _, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: service_account_assistant_utils.ask_assistant(
            assistant, budget_chat_prompt()
        ),
    )
    assert_that(
        charged,
        equal_to({"personal"}),
        "Without a budgeted project the web chat must be charged to the personal budget",
    )
    response, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: _cli_request(
            service_account_proxy_utils, default_llm.base_name, project1
        ),
    )
    assert_that(
        response.status_code,
        equal_to(OK),
        f"Without a budgeted project the CLI request must be accepted: {response.text[:300]}",
    )
    assert_that(
        charged,
        equal_to({"personal_cli"}),
        "Without a budgeted project the CLI request must be charged to the personal CLI budget",
    )

    logger.info("Phase 2: the account joins a budgeted project")
    user1_project_utils.assign_user_to_project(
        budgeted, account_id, is_project_admin=False
    )
    wait_for_blocked_check_cache_expiry()
    before_blocked = lite_llm_budget_utils.get_spends(keys, customers)
    _assert_blocked(
        _cli_request(service_account_proxy_utils, default_llm.base_name, project1),
        "CLI request after joining a budgeted project",
    )
    lite_llm_budget_utils.wait_for_no_charge(before_blocked, keys, customers)

    logger.info("Phase 3: the account leaves the budgeted project")
    user1_project_utils.remove_user_from_project(budgeted, account_id)
    wait_for_blocked_check_cache_expiry()
    response, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: _cli_request(
            service_account_proxy_utils, default_llm.base_name, project1
        ),
    )
    assert_that(
        response.status_code,
        equal_to(OK),
        f"After leaving the budgeted project the CLI request must be accepted: {response.text[:300]}",
    )
    assert_that(
        charged,
        equal_to({"personal_cli"}),
        "After leaving the budgeted project the personal CLI budget must pay again",
    )


# ── TC-007 ─────────────────────────────────────────────────────────────────────


# @case service-account-personal-budget-block_TC_007
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1500)
@pytest.mark.api
def test_own_key_requests_of_service_account_in_budgeted_project_are_not_blocked(
    budget_service_account,
    budget_project_factory,
    user1_shared_assistant,
    service_account_litellm_key,
    service_account_litellm_integration,
    service_account_assistant_utils,
    service_account_proxy_utils,
    default_llm,
    lite_llm_budget_utils,
):
    email = budget_service_account.email
    project = budget_project_factory(
        PLATFORM_BUDGET_CATEGORIES, (budget_service_account.user_id,)
    )
    assistant = user1_shared_assistant(project)
    wait_for_blocked_check_cache_expiry()
    keys = {"project": project_key_alias(project)}
    customers = personal_customers(email)
    before = lite_llm_budget_utils.get_spends(keys, customers)

    logger.info(
        "Web chat with the global LiteLLM-key integration (id=%s)",
        service_account_litellm_integration.id,
    )
    service_account_assistant_utils.ask_assistant(assistant, budget_chat_prompt())
    key_info = lite_llm_budget_utils.wait_for_key_spending(service_account_litellm_key)
    assert_that(key_info, not_none(), "LiteLLM key info not found")
    web_spend = float(key_info["spend"])
    assert_that(web_spend, greater_than(0), "The web chat must be charged to the key")

    logger.info("CLI request carrying the integration header")
    response = service_account_proxy_utils.send_messages_request(
        model=default_llm.base_name,
        messages=[{"role": "user", "content": budget_chat_prompt()}],
        integration_id=service_account_litellm_integration.id,
        extra_headers=CLI_CLIENT_HEADER,
    )
    assert_that(
        response.status_code,
        equal_to(OK),
        f"A request with the account's own key must not be blocked: {response.text[:300]}",
    )
    cli_spend = poll_until(
        lambda: float(
            lite_llm_budget_utils.get_key_info(service_account_litellm_key)["spend"]
        ),
        lambda spend: spend > web_spend,
        timeout=60,
        interval=2,
    )
    assert_that(
        cli_spend,
        greater_than(web_spend),
        "The CLI request must be charged to the key as well",
    )
    lite_llm_budget_utils.wait_for_no_charge(before, keys, customers)
    assert_that(
        lite_llm_budget_utils.get_spends(keys, customers),
        equal_to(before),
        "Neither the project nor the personal budgets may be charged for own-key requests",
    )


# ── TC-009 ─────────────────────────────────────────────────────────────────────


# @case service-account-personal-budget-block_TC_009
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1500)
@pytest.mark.api
def test_blocked_service_account_token_counting_and_model_listing_are_not_rejected(
    budget_service_account,
    blocked_service_account_setup,
    service_account_proxy_utils,
    default_llm,
    lite_llm_budget_utils,
):
    budgeted, _ = blocked_service_account_setup()
    keys = {"budgeted_project": project_key_alias(budgeted)}
    customers = personal_customers(budget_service_account.email)
    before = lite_llm_budget_utils.get_spends(keys, customers)

    logger.info(
        "A chat request of the blocked account, then two requests that charge nothing"
    )
    chat_response = _cli_request(service_account_proxy_utils, default_llm.base_name)
    count_tokens_response = service_account_proxy_utils.send_count_tokens_request(
        model=default_llm.base_name,
        messages=[{"role": "user", "content": budget_chat_prompt()}],
    )
    models_response = service_account_proxy_utils.send_models_request()

    _assert_blocked(chat_response, "Chat request of the account")
    assert_that(
        count_tokens_response.status_code,
        equal_to(OK),
        f"Token counting charges no budget: {count_tokens_response.text[:300]}",
    )
    count_tokens = count_tokens_response.json()
    assert_that(count_tokens, has_key("input_tokens"))
    assert_that(
        count_tokens["input_tokens"],
        greater_than(0),
        "Token counting must return the number of input tokens",
    )
    assert_that(
        models_response.status_code,
        equal_to(OK),
        f"Model listing charges no budget: {models_response.text[:300]}",
    )
    # The list is `{"data": [<model>, ...]}`; an entry is OpenAI-style (`object: model`) or
    # Anthropic-style (`type: model`, `display_name`), and both carry the model `id`.
    lite_llm_budget_utils.wait_for_no_charge(before, keys, customers)
    models = models_response.json()
    assert_that(models, has_key("data"))
    assert_that(
        models["data"], has_length(greater_than(0)), "The model list must not be empty"
    )
    assert_that(
        models["data"][0],
        has_key("id"),
        "A listed model must carry its id",
    )


# ── TC-015 ─────────────────────────────────────────────────────────────────────


# @case service-account-personal-budget-block_TC_015
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1500)
@pytest.mark.api
def test_service_account_with_personal_default_project_is_rejected_with_personal_budget_message(
    budget_service_account,
    budget_project_factory,
    user_utils,
    service_account_skills_utils,
    service_account_proxy_utils,
    default_llm,
    lite_llm_budget_utils,
):
    email = budget_service_account.email
    account_id = budget_service_account.user_id
    budgeted = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (account_id,))
    wait_for_blocked_check_cache_expiry()
    keys = {"budgeted_project": project_key_alias(budgeted)}
    customers = personal_customers(email)

    assert_that(
        user_utils.get_default_project_names(account_id),
        equal_to([email]),
        "With no stored default the personal project must be the account's default project",
    )

    logger.info(
        "CLI request without a project header, then skill instruction generation"
    )
    before = lite_llm_budget_utils.get_spends(keys, customers)
    cli_response = _cli_request(service_account_proxy_utils, default_llm.base_name)
    with pytest.raises(HTTPError) as skill_instructions:
        service_account_skills_utils.generate_instructions(budget_skill_description())
    generation_response = skill_instructions.value.response
    lite_llm_budget_utils.wait_for_no_charge(before, keys, customers)

    assert_that(cli_response.status_code, equal_to(FORBIDDEN), cli_response.text[:300])
    assert_that(
        cli_response.text,
        contains_string(PERSONAL_BUDGET_MESSAGE),
        "The CLI rejection must say the account can't use its personal budget",
    )
    assert_that(
        cli_response.text,
        contains_string(personal_default_details(email)),
        "The CLI rejection must name the personal default project",
    )
    assert_that(
        generation_response.status_code,
        equal_to(FORBIDDEN),
        generation_response.text[:300],
    )
    assert_that(
        generation_response.text,
        contains_string(PERSONAL_BUDGET_MESSAGE),
        "The generation rejection must say the account can't use its personal budget",
    )
    assert_that(
        generation_response.text,
        contains_string(personal_default_details(email)),
        "The generation rejection must name the personal default project",
    )


# ── TC-019 ─────────────────────────────────────────────────────────────────────


# @case service-account-personal-budget-block_TC_019
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1800)
@pytest.mark.api
def test_only_the_budgeted_project_can_pay_for_service_account(
    budget_service_account,
    budget_project_factory,
    user1_shared_assistant,
    service_account_personal_assistant,
    service_account_assistant_utils,
    service_account_proxy_utils,
    default_llm,
    lite_llm_budget_utils,
):
    email = budget_service_account.email
    account_id = budget_service_account.user_id
    budgeted = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (account_id,))
    no_budget = budget_project_factory(None, (account_id,))
    budgeted_assistant = user1_shared_assistant(budgeted)
    no_budget_assistant = user1_shared_assistant(no_budget)
    wait_for_blocked_check_cache_expiry()
    keys = {"budgeted_project": project_key_alias(budgeted)}
    customers = personal_customers(email)

    logger.info("Positive legs: web chat and CLI in the budgeted project")
    _, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: service_account_assistant_utils.ask_assistant(
            budgeted_assistant, budget_chat_prompt()
        ),
    )
    assert_that(
        charged,
        equal_to({"budgeted_project"}),
        "The budgeted project must pay the web chat, not the personal budget",
    )
    response, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: _cli_request(
            service_account_proxy_utils, default_llm.base_name, budgeted
        ),
    )
    assert_that(
        response.status_code,
        equal_to(OK),
        f"The CLI request naming the budgeted project must be accepted: {response.text[:300]}",
    )
    assert_that(
        charged,
        equal_to({"budgeted_project"}),
        "The budgeted project must pay the CLI request, not the personal budget",
    )

    logger.info("Negative legs: the project without a budget and the personal project")
    rejected_keys = {**keys, "no_budget_project": project_key_alias(no_budget)}
    before_rejected = lite_llm_budget_utils.get_spends(rejected_keys, customers)
    cli_no_budget = _cli_request(
        service_account_proxy_utils, default_llm.base_name, no_budget
    )
    with pytest.raises(HTTPError) as no_budget_chat:
        service_account_assistant_utils.ask_assistant(
            no_budget_assistant, budget_chat_prompt()
        )
    with pytest.raises(HTTPError) as no_budget_stream:
        service_account_assistant_utils.ask_assistant(
            no_budget_assistant, budget_chat_prompt(), stream=True
        )
    with pytest.raises(HTTPError) as personal_chat:
        service_account_assistant_utils.ask_assistant(
            service_account_personal_assistant, budget_chat_prompt()
        )
    cli_personal = _cli_request(
        service_account_proxy_utils, default_llm.base_name, email
    )

    _assert_blocked(cli_no_budget, "CLI request naming the project without a budget")
    _assert_blocked(
        no_budget_chat.value.response,
        "Web chat with an assistant of the project without a budget",
    )
    _assert_blocked(
        no_budget_stream.value.response,
        "Streaming web chat with an assistant of the project without a budget",
    )
    _assert_blocked(
        personal_chat.value.response, "Web chat with a personal-project assistant"
    )
    _assert_blocked(cli_personal, "CLI request with the personal-project header")
    lite_llm_budget_utils.wait_for_no_charge(before_rejected, rejected_keys, customers)


# ── TC-020 ─────────────────────────────────────────────────────────────────────


# @case service-account-personal-budget-block_TC_020
@pytest.mark.budget
@pytest.mark.enterprise
@pytest.mark.timeout(1800)
@pytest.mark.api
def test_each_budgeted_project_pays_for_itself_for_service_account(
    budget_service_account,
    budget_project_factory,
    user1_shared_assistant,
    service_account_personal_assistant,
    service_account_assistant_utils,
    service_account_proxy_utils,
    default_llm,
    lite_llm_budget_utils,
):
    email = budget_service_account.email
    account_id = budget_service_account.user_id
    project1 = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (account_id,))
    project2 = budget_project_factory(PLATFORM_BUDGET_CATEGORIES, (account_id,))
    assistant1 = user1_shared_assistant(project1)
    assistant2 = user1_shared_assistant(project2)
    wait_for_blocked_check_cache_expiry()
    keys = {
        "project1": project_key_alias(project1),
        "project2": project_key_alias(project2),
    }
    customers = personal_customers(email)

    logger.info("Positive legs: web chat and CLI in each budgeted project")
    _, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: service_account_assistant_utils.ask_assistant(
            assistant1, budget_chat_prompt()
        ),
    )
    assert_that(charged, equal_to({"project1"}), "Project 1 must pay its web chat")
    _, charged = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: service_account_assistant_utils.ask_assistant(
            assistant2, budget_chat_prompt()
        ),
    )
    assert_that(charged, equal_to({"project2"}), "Project 2 must pay its web chat")
    response1, charged1 = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: _cli_request(
            service_account_proxy_utils, default_llm.base_name, project1
        ),
    )
    response2, charged2 = _send_and_find_charged(
        lite_llm_budget_utils,
        keys,
        customers,
        lambda: _cli_request(
            service_account_proxy_utils, default_llm.base_name, project2
        ),
    )
    assert_that(
        (response1.status_code, response2.status_code),
        equal_to((OK, OK)),
        f"Both CLI requests must be accepted: {response1.text[:150]} {response2.text[:150]}",
    )
    assert_that(charged1, equal_to({"project1"}), "Project 1 must pay its CLI request")
    assert_that(charged2, equal_to({"project2"}), "Project 2 must pay its CLI request")

    logger.info("Negative legs: the personal project")
    before_rejected = lite_llm_budget_utils.get_spends(keys, customers)
    with pytest.raises(HTTPError) as personal_chat:
        service_account_assistant_utils.ask_assistant(
            service_account_personal_assistant, budget_chat_prompt()
        )
    cli_personal = _cli_request(
        service_account_proxy_utils, default_llm.base_name, email
    )
    _assert_blocked(
        personal_chat.value.response, "Web chat with a personal-project assistant"
    )
    _assert_blocked(cli_personal, "CLI request with the personal-project header")
    lite_llm_budget_utils.wait_for_no_charge(before_rejected, keys, customers)
