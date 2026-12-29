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

"""Skill bundle files reach the conversation workspace while the workspace script bridge is off.

Placing skill files does not depend on the script bridge: with the switch off, a skill's script is
still in the workspace and runs. These tests therefore run on a stand where the bridge is off, so the
package-wide ``require_script_tool_calling`` skip is overridden for this module only. On a stand where
the bridge is on, ``script_bridge_disabled`` switches it off for the test and restores it afterwards.
"""

import uuid

import pytest
from codemie_sdk.models.skill import SkillVisibility
from hamcrest import assert_that, contains_string, has_items, is_

from codemie_test_harness.tests.test_data.skill_workspace_test_data import (
    SCRIPT_BUNDLE_PATH,
    script_bundle,
)
from codemie_test_harness.tests.test_data.workspace_script_test_data import (
    FEATURE_COMPONENT_ID,
)
from codemie_test_harness.tests.utils.skill_workspace_utils import (
    folder_paths,
    list_paths,
    send_message,
    send_message_with_chat_skills,
    send_virtual_message,
    skill_folder,
)
from codemie_test_harness.tests.utils.workspace_script_utils import random_marker

pytestmark = pytest.mark.xdist_group(name="workspace_script_bridge")


@pytest.fixture(scope="module", autouse=True)
def require_script_tool_calling():
    """Run on every stand: these tests need the bridge off, so the package skip does not apply."""


def bridge_enabled(customer_config_utils) -> bool:
    """Whether the workspace script bridge switch is on for the stand."""
    return customer_config_utils.get_declaration(FEATURE_COMPONENT_ID)["value"][
        "enabled"
    ]


def assert_skill_script_runs(client, workspace_id: str, skill, marker: str):
    """The skill's bundle script runs from its folder in the workspace and prints the marker data."""
    result = client.workspaces.execute_script(
        workspace_id, f"{skill_folder(skill)}/{SCRIPT_BUNDLE_PATH}"
    )
    assert_that(result.output, contains_string(f"RESULT-{marker}-DATA-{marker}"))


@pytest.mark.skill
@pytest.mark.workspace
@pytest.mark.api
def test_skill_script_runs_in_assistant_chat_while_script_bridge_is_switched_off(
    client,
    assistant_utils,
    customer_config_utils,
    script_bridge_disabled,
    create_skill_with_bundle,
    create_skill_assistant,
    new_conversation,
):
    """A skill attached to an assistant: its script is placed and runs although the bridge switch is off."""
    marker = random_marker()
    bundle = script_bundle(marker)
    skill = create_skill_with_bundle(bundle)
    assistant = create_skill_assistant(skills=[skill])
    conversation_id = new_conversation(assistant)
    workspace = client.workspaces.create(conversation_id)
    assert_that(bridge_enabled(customer_config_utils), is_(False))  # repro:precondition

    send_message(assistant_utils, assistant, conversation_id)

    paths = list_paths(client, workspace.id)
    assert_that(paths, has_items(*folder_paths(skill, bundle)))  # repro:symptom
    assert_skill_script_runs(client, workspace.id, skill, marker)


@pytest.mark.skill
@pytest.mark.workspace
@pytest.mark.api
def test_skill_script_runs_in_chat_without_assistant_while_script_bridge_is_switched_off(
    client,
    default_llm,
    customer_config_utils,
    script_bridge_disabled,
    create_skill_with_bundle,
):
    """A chat with no assistant record: the skill's script is placed and runs although the bridge switch is off.

    The API has no call that deletes a workspace, so the workspace of this random conversation id is left."""
    marker = random_marker()
    bundle = script_bundle(marker)
    skill = create_skill_with_bundle(bundle)
    conversation_id = str(uuid.uuid4())
    workspace = client.workspaces.create(conversation_id)
    assert_that(bridge_enabled(customer_config_utils), is_(False))  # repro:precondition

    send_virtual_message(client, default_llm.base_name, [skill], conversation_id)

    paths = list_paths(client, workspace.id)
    assert_that(paths, has_items(*folder_paths(skill, bundle)))  # repro:symptom
    assert_skill_script_runs(client, workspace.id, skill, marker)


@pytest.mark.skill
@pytest.mark.workspace
@pytest.mark.api
def test_chat_level_skill_script_runs_while_script_bridge_is_switched_off(
    client,
    customer_config_utils,
    script_bridge_disabled,
    create_skill_with_bundle,
    create_skill_assistant,
    new_conversation,
):
    """A skill added at chat level to an assistant with no skills: its script is placed and runs
    although the bridge switch is off."""
    marker = random_marker()
    bundle = script_bundle(marker)
    skill = create_skill_with_bundle(bundle)
    assistant = create_skill_assistant(skills=())
    conversation_id = new_conversation(assistant)
    workspace = client.workspaces.create(conversation_id)
    assert_that(bridge_enabled(customer_config_utils), is_(False))  # repro:precondition

    send_message_with_chat_skills(client, assistant, [skill], conversation_id)

    paths = list_paths(client, workspace.id)
    assert_that(paths, has_items(*folder_paths(skill, bundle)))  # repro:symptom
    assert_skill_script_runs(client, workspace.id, skill, marker)


@pytest.mark.skill
@pytest.mark.workspace
@pytest.mark.api
def test_imported_private_skill_script_runs_while_script_bridge_is_switched_off(
    client,
    assistant_utils,
    customer_config_utils,
    script_bridge_disabled,
    import_skill_bundle,
    create_skill_assistant,
    new_conversation,
):
    """A private skill imported from a bundle zip and attached to an assistant: its script is placed
    and runs although the bridge switch is off."""
    marker = random_marker()
    bundle = script_bundle(marker)
    skill = import_skill_bundle(bundle, visibility=SkillVisibility.PRIVATE)
    assert_that(client.skills.get(skill.id).visibility, is_(SkillVisibility.PRIVATE))
    assistant = create_skill_assistant(skills=[skill])
    conversation_id = new_conversation(assistant)
    workspace = client.workspaces.create(conversation_id)
    assert_that(bridge_enabled(customer_config_utils), is_(False))  # repro:precondition

    send_message(assistant_utils, assistant, conversation_id)

    paths = list_paths(client, workspace.id)
    assert_that(paths, has_items(*folder_paths(skill, bundle)))  # repro:symptom
    assert_skill_script_runs(client, workspace.id, skill, marker)
