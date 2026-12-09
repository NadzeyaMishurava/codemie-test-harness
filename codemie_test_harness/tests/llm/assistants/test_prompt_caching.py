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

"""Provider-native Claude prompt caching (Bedrock), replacing the removed
per-request SmartCacheCallbackHandler.

Needs a Bedrock environment (``AWS_ENVS`` in ``llm_test_data.py``) because only
Claude models on Bedrock/Anthropic/Vertex are cache-eligible.

All ``ask_assistant`` calls below pass ``add_request_uuid=False``: the default
behaviour appends a fresh ``REQUEST_UUID`` to every prompt, which would make
each "identical, unchanged" repeated prefix actually differ by that nonce and
defeat provider cache reuse by test design rather than exercising it.

Each test instead gets a run-unique system prompt (``prompt_cache_test_data()``).
An exact repeat of an earlier run's request is answered from the platform's
response cache without reaching the provider, with every token count at 0, so
the prefix must be unique per run and stable within the test.
"""

import uuid

import pytest
from codemie_sdk.models.assistant import ToolDetails, ToolKitDetails
from hamcrest import (
    all_of,
    assert_that,
    greater_than,
    greater_than_or_equal_to,
    has_length,
    has_properties,
    less_than,
    only_contains,
)

from codemie_test_harness.tests.enums.tools import FileManagementTool, Toolkit
from codemie_test_harness.tests.test_data.llm_test_data import AWS_ENVS
from codemie_test_harness.tests.test_data.prompt_cache_test_data import (
    PROMPT_CACHE_MODEL,
    PROVIDER_MIN_CACHE_TOKENS,
    SHORT_TURN_MESSAGE,
    prompt_cache_test_data,
)
from codemie_test_harness.tests.utils.base_utils import (
    assert_tool_triggered,
    call_until,
)
from codemie_test_harness.tests.utils.env_resolver import (
    EnvironmentResolver,
    get_environment,
)

# SHORT_TURN_MESSAGE turns sent at most while waiting for the history to cross the provider
# minimum: each adds about 220 tokens, so the crossing is expected around the fifth turn.
_MAX_SHORT_TURNS = 8

# Warm-up requests sent to make sure a cache entry is readable before a disabled request.
_MAX_WARM_UP_REQUESTS = 4

# The cache is per Bedrock region and the region a request lands in is not visible, so one
# disabled request can show 0 reads only because it reached a cold region. Every one of
# several disabled requests must show 0 reads: with about 4 in 10 requests landing cold, a
# flag that still allowed reads would pass all three about 6% of the time instead of 40%.
_DISABLED_REQUESTS = 3

_SKIP_REASON = "Needs a Bedrock environment (AWS_ENVS in llm_test_data.py)"


# claude-4-5-sonnet is served through a cross-region inference profile ("us." deployment)
# and Bedrock keeps prompt caches per region. A follow-up routed to another region misses
# the cache although the checkpoint was sent, and creates it again there: on the target
# stand about 4 in 10 single follow-ups missed. Every follow-up sends the checkpoints again,
# so a cache read is expected within a few of them.
_MAX_FOLLOW_UP_TURNS = 4


def _follow_up_until_cache_read(ask, conversation_utils, conversation_id: str):
    """Send up to ``_MAX_FOLLOW_UP_TURNS`` follow-ups with ``ask()``; return the last one's history item.

    It stops at the first turn that reads from the cache. It also stops at a turn that neither
    reads nor creates a cache entry: that request carried no checkpoint, so it is not retried and
    the caller's cache-read assertion fails on it.
    """

    def follow_up():
        ask()
        return conversation_utils.get_conversation_by_id(conversation_id).history[-1]

    return call_until(
        follow_up,
        lambda turn: bool(turn.cacheReadInputTokens)
        or not turn.cacheCreationInputTokens,
        _MAX_FOLLOW_UP_TURNS,
    )


def _short_turns_until_minimum(ask, conversation_utils, conversation_id: str) -> list:
    """Send short turns with ``ask()`` until one's input reaches the provider minimum, up to
    ``_MAX_SHORT_TURNS``; return the conversation's assistant turns.

    The crossing turn is found by its measured input tokens rather than by its position, since
    reply lengths and the deployment's prompt overhead move it. If no turn crosses within the
    cap, the last turn is still under the minimum and the caller's assertion on it fails.
    """

    def short_turn():
        ask()
        return conversation_utils.get_conversation_by_id(conversation_id).history[-1]

    call_until(
        short_turn,
        lambda turn: (turn.inputTokens or 0) >= PROVIDER_MIN_CACHE_TOKENS,
        _MAX_SHORT_TURNS,
    )
    return conversation_utils.get_conversation_by_id(conversation_id).history[1::2]


@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
@pytest.mark.llm
@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_repeated_stable_prefix_reuses_bedrock_claude_cache(
    assistant_factory, assistant_utils, conversation_utils
):
    """Repeated stable Claude prefix reuses the provider cache with
    provider-reported accounting (AC-1, AC-5).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_001
    """
    data = prompt_cache_test_data()
    created_assistant = assistant_factory.create(
        PROMPT_CACHE_MODEL, system_prompt=data.system_prompt
    )
    conversation_id = str(uuid.uuid4())
    prompt = data.stable_prefix_question

    def ask():
        assistant_utils.ask_assistant(
            created_assistant,
            prompt,
            conversation_id=conversation_id,
            add_request_uuid=False,
        )

    ask()
    first_assistant_turn = conversation_utils.get_conversation_by_id(
        conversation_id
    ).history[1]
    assert_that(
        first_assistant_turn.cacheCreationInputTokens,
        greater_than(0),
        "the first request over a large, stable prefix must create a provider "
        "cache checkpoint (cacheCreationInputTokens)",
    )

    follow_up = _follow_up_until_cache_read(ask, conversation_utils, conversation_id)
    # A read at least as large as the first turn's write covers the whole stable prefix
    # that turn cached, not only some later, shorter checkpoint.
    assert_that(
        follow_up.cacheReadInputTokens,
        greater_than_or_equal_to(first_assistant_turn.cacheCreationInputTokens),
        "resending the same, unchanged stable prefix must read the whole prefix the "
        "first request cached (cacheReadInputTokens)",
    )


@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
@pytest.mark.llm
@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_cumulative_short_turns_exceeding_minimum_get_cached(
    assistant_factory, assistant_utils, conversation_utils
):
    """Cumulative short-message prefix meets the provider minimum and still gets
    cached — eligibility has no per-message or cumulative token-count gate (AC-3).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_002
    """
    created_assistant = assistant_factory.create(
        PROMPT_CACHE_MODEL, system_prompt=prompt_cache_test_data().system_prompt
    )
    conversation_id = str(uuid.uuid4())

    def ask_short_turn():
        return assistant_utils.ask_assistant(
            created_assistant,
            SHORT_TURN_MESSAGE,
            conversation_id=conversation_id,
            add_request_uuid=False,
        )

    assistant_turns = _short_turns_until_minimum(
        ask_short_turn, conversation_utils, conversation_id
    )
    assert_that(
        assistant_turns,
        only_contains(has_properties(message=has_length(greater_than(0)))),
        "a turn under the provider's per-message minimum must not be "
        "rejected or skipped for caching eligibility purely for being short",
    )
    # Every turn before the last stayed under the minimum; the run must have had at least
    # one, so both sides of the threshold are exercised.
    assert_that(
        assistant_turns[:-1],
        all_of(
            has_length(greater_than(0)),
            only_contains(
                has_properties(
                    inputTokens=less_than(PROVIDER_MIN_CACHE_TOKENS),
                    cacheCreationInputTokens=0,
                    cacheReadInputTokens=0,
                )
            ),
        ),
        "a prefix under the provider minimum must report no cache write or read",
    )
    assert_that(
        assistant_turns[-1],
        has_properties(
            inputTokens=greater_than_or_equal_to(PROVIDER_MIN_CACHE_TOKENS),
            cacheCreationInputTokens=greater_than(0),
        ),
        "the first short turn that takes the prefix over the minimum must be cached",
    )

    # More short turns, reusing the accumulated history built up above.
    follow_up = _follow_up_until_cache_read(
        ask_short_turn, conversation_utils, conversation_id
    )
    assert_that(
        follow_up.cacheReadInputTokens,
        greater_than(0),
        "once the cumulative short-message prefix clears the provider minimum, "
        "the accumulated history must be read from cache — the cumulative "
        "prefix, not any single message, is what gets evaluated",
    )


@pytest.mark.parametrize("stream", [False, True], ids=["non_streaming", "streaming"])
@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
@pytest.mark.llm
@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_cache_control_applied_identically_for_stream_and_non_stream(
    assistant_factory, assistant_utils, conversation_utils, stream
):
    """Streaming and non-streaming requests apply the same cache control (AC-4).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_003
    """
    data = prompt_cache_test_data()
    created_assistant = assistant_factory.create(
        PROMPT_CACHE_MODEL, system_prompt=data.system_prompt
    )
    conversation_id = str(uuid.uuid4())
    prompt = data.stable_prefix_question

    assistant_utils.ask_assistant(
        created_assistant,
        prompt,
        conversation_id=conversation_id,
        stream=stream,
        add_request_uuid=False,
    )

    history = conversation_utils.get_conversation_by_id(conversation_id).history
    assistant_turn = history[1]

    assert_that(
        assistant_turn.cacheCreationInputTokens,
        greater_than(0),
        f"a request large enough to clear the provider cache minimum must carry "
        f"the same cache_control whether stream={stream}",
    )


@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
# The Code Executor tool needs the sandbox runtime, which sandbox environments do not have.
@pytest.mark.skipif(
    EnvironmentResolver.is_sandbox(),
    reason="Skipping this tests on sandbox environments",
)
@pytest.mark.code_executor
@pytest.mark.llm
@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_tool_loop_turns_create_and_reuse_the_cache(
    assistant_factory, assistant_utils, conversation_utils
):
    """A turn that runs a tool loop creates a cache checkpoint, and a later turn
    of the conversation reads it (AC-4, tool-loop requests).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_011
    """
    data = prompt_cache_test_data()
    code_executor = [
        ToolKitDetails(
            toolkit=Toolkit.FILE_MANAGEMENT,
            tools=[ToolDetails(name=FileManagementTool.CODE_EXECUTOR)],
        )
    ]
    created_assistant = assistant_factory.create(
        PROMPT_CACHE_MODEL,
        toolkits=code_executor,
        system_prompt=(
            "You MUST call the code_executor tool to compute any arithmetic, "
            f"then answer with the number only.\n\n{data.cacheable_system_prompt}"
        ),
    )
    conversation_id = str(uuid.uuid4())

    def ask_with_tool():
        _, triggered_tools = assistant_utils.ask_assistant(
            created_assistant,
            "Compute 1234 * 5678 with the code_executor tool.",
            conversation_id=conversation_id,
            minimal_response=False,
            add_request_uuid=False,
        )
        assert_tool_triggered(FileManagementTool.CODE_EXECUTOR, triggered_tools)

    ask_with_tool()
    first_assistant_turn = conversation_utils.get_conversation_by_id(
        conversation_id
    ).history[1]
    assert_that(
        first_assistant_turn.cacheCreationInputTokens,
        greater_than(0),
        "the LLM calls of a tool-loop turn must place cache checkpoints like a plain turn",
    )

    follow_up = _follow_up_until_cache_read(
        ask_with_tool, conversation_utils, conversation_id
    )
    assert_that(
        follow_up.cacheReadInputTokens,
        greater_than(0),
        "a later tool-loop turn must read the checkpoints the earlier turns created",
    )


def _chat_turn(assistant_utils, conversation_utils, assistant, disable_cache: bool):
    """One chat request in a new conversation, with a unique question; returns its assistant turn.

    The assistant's system prompt is the shared prefix; the unique question keeps the
    platform's response cache from answering the request.
    """
    conversation_id = str(uuid.uuid4())
    assistant_utils.ask_assistant_with_disable_cache(
        assistant,
        f"Reply with one word: OK. Request {uuid.uuid4()}.",
        conversation_id=conversation_id,
        disable_cache=disable_cache,
    )
    return conversation_utils.get_conversation_by_id(conversation_id).history[1]


def _disabled_chat_turns(assistant_utils, conversation_utils, assistant) -> list:
    """Send ``_DISABLED_REQUESTS`` chat requests with ``disable_cache=true``; return their turns."""
    return [
        _chat_turn(assistant_utils, conversation_utils, assistant, disable_cache=True)
        for _ in range(_DISABLED_REQUESTS)
    ]


@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
@pytest.mark.llm
@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_chat_request_with_disable_cache_true_neither_reads_nor_writes_the_cache(
    assistant_factory, assistant_utils, conversation_utils
):
    """With ``disable_cache=true`` a chat request does not read a warm cache entry of
    its prefix and does not write one (AC-6, chat).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_010
    """
    created_assistant = assistant_factory.create(
        PROMPT_CACHE_MODEL,
        system_prompt=prompt_cache_test_data().cacheable_system_prompt,
    )

    warm_up = call_until(
        lambda: _chat_turn(
            assistant_utils, conversation_utils, created_assistant, disable_cache=False
        ),
        lambda turn: bool(turn.cacheReadInputTokens),
        _MAX_WARM_UP_REQUESTS,
    )
    assert_that(
        warm_up.cacheReadInputTokens,
        greater_than(0),
        "control: with caching on, a request must read the prefix from the cache",
    )

    disabled_turns = _disabled_chat_turns(
        assistant_utils, conversation_utils, created_assistant
    )
    # inputTokens > 0 shows each request reached the provider rather than a response cache.
    assert_that(
        disabled_turns,
        only_contains(
            has_properties(
                inputTokens=greater_than(0),
                cacheCreationInputTokens=0,
                cacheReadInputTokens=0,
            )
        ),
        "disable_cache=true must neither read the warm cache entry nor write one",
    )


@pytest.mark.skipif(get_environment() not in AWS_ENVS, reason=_SKIP_REASON)
@pytest.mark.llm
@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_chat_request_with_disable_cache_false_writes_the_cache(
    assistant_factory, assistant_utils, conversation_utils
):
    """With ``disable_cache=false`` a chat request caches a prefix over the minimum (AC-6, chat).

    # @case claude-prompt-cache-callback-removes-checkpoints_TC_010
    """
    created_assistant = assistant_factory.create(
        PROMPT_CACHE_MODEL,
        system_prompt=prompt_cache_test_data().cacheable_system_prompt,
    )

    enabled_turn = _chat_turn(
        assistant_utils, conversation_utils, created_assistant, disable_cache=False
    )
    assert_that(
        enabled_turn,
        has_properties(
            inputTokens=greater_than(0), cacheCreationInputTokens=greater_than(0)
        ),
        "disable_cache=false keeps caching on: a prefix over the minimum is cached",
    )
