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

"""Test data for the Claude prompt-cache tests (chat and workflow).

Each scenario calls ``prompt_cache_test_data()`` once: its system prompt is unique to the
scenario, so no earlier run's provider cache or the platform's response cache can answer it,
and stays the same for every request of that scenario.
"""

from dataclasses import dataclass

from codemie_test_harness.tests.enums.model_types import ModelTypes
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.yaml_utils import (
    AssistantModel,
    StateModel,
    WorkflowYamlModel,
)

# A Claude model on Bedrock, so it is cache-eligible.
PROMPT_CACHE_MODEL = ModelTypes.CLAUDE_4_5_SONNET

# The provider's minimum cacheable prefix for Claude Sonnet on Bedrock.
PROVIDER_MIN_CACHE_TOKENS = 1024

# Large enough to clear PROVIDER_MIN_CACHE_TOKENS on its own; its content is otherwise
# irrelevant.
STABLE_CONTEXT_BLOCK = (
    "Reference material for this conversation, do not summarize or alter it: "
    + "The quick brown fox jumps over the lazy dog. " * 400
)

# About 220 tokens: individually well under PROVIDER_MIN_CACHE_TOKENS, several of them
# combined across turns exceed it.
SHORT_TURN_MESSAGE = (
    "Please acknowledge this note and reply with just 'OK'. "
    + "Note: context padding. " * 40
)

WORKFLOW_AGENT_STATE = "answer"


@dataclass
class PromptCacheTestData:
    """Prompts for one prompt-cache scenario."""

    system_prompt: str
    """Short and unique to the scenario; under the provider minimum on its own."""
    cacheable_system_prompt: str
    """``system_prompt`` plus ``STABLE_CONTEXT_BLOCK``: over the provider minimum."""
    stable_prefix_question: str
    """A user message that carries ``STABLE_CONTEXT_BLOCK`` itself."""


def prompt_cache_test_data() -> PromptCacheTestData:
    """Return the prompts for one scenario, with a system prompt unique to it."""
    system_prompt = f"You are a helpful assistant. Run {get_random_name()}."
    return PromptCacheTestData(
        system_prompt=system_prompt,
        cacheable_system_prompt=f"{system_prompt}\n\n{STABLE_CONTEXT_BLOCK}",
        stable_prefix_question=(
            f"{STABLE_CONTEXT_BLOCK}\n\n"
            "Based on the reference material above, reply with one word: OK."
        ),
    )


def claude_agent_workflow(
    data: PromptCacheTestData, interrupt_before: bool = False
) -> WorkflowYamlModel:
    """One Claude agent state with the scenario's cacheable system prompt; with
    ``interrupt_before`` the run pauses before it."""
    return WorkflowYamlModel(
        enable_summarization_node=False,
        assistants=[
            AssistantModel(
                id="claude_agent",
                model=PROMPT_CACHE_MODEL.value,
                system_prompt=data.cacheable_system_prompt,
            )
        ],
        states=[
            StateModel(
                id=WORKFLOW_AGENT_STATE,
                assistant_id="claude_agent",
                task="Reply with the word OK.",
                interrupt_before=interrupt_before or None,
            )
        ],
    )
