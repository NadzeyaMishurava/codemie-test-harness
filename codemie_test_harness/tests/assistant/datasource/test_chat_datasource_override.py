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

"""API tests for the datasource override on a chat request and the completed-only context list.

A chat request may carry ``contextOverride``, a list of datasource ids that replace the
assistant's own datasources for that request. An id is accepted when the datasource exists
and the chatting user can read it, in any project, not only the assistant's own; any other id
is answered with HTTP 422 ``Invalid datasource: <id>``, the same for an id nobody has and for
one the user may not read, so existence is not leaked. ``GET /v1/assistants/context`` takes an optional
``completed_only`` flag that lists only the datasources that finished indexing.
"""

import logging

import pytest
from hamcrest import assert_that, empty, equal_to, has_item, is_not, not_none
from requests import HTTPError

from codemie_sdk.models.datasource import DataSourceStatus

from codemie_test_harness.tests import PROJECT
from codemie_test_harness.tests.enums.tools import Default
from codemie_test_harness.tests.test_data.chat_datasource_override_test_data import (
    INVALID_DATASOURCE_MESSAGE,
    SLOW_INDEXING_FILES,
    UNPROCESSABLE_ENTITY,
    get_override_chat_request,
    unknown_datasource_id,
)
from codemie_test_harness.tests.utils.assistant_utils import AssistantUtils
from codemie_test_harness.tests.utils.base_utils import (
    assert_tool_triggered,
    get_random_name,
    poll_until,
)
from codemie_test_harness.tests.utils.constants import FILES_PATH
from codemie_test_harness.tests.utils.datasource_utils import DataSourceUtils
from codemie_test_harness.tests.utils.marketplace_management_utils import (
    personal_project_of,
)

logger = logging.getLogger(__name__)

_TXT_FILE = "test.txt"


@pytest.fixture
def file_datasource_factory():
    """Create file datasources through a ``DataSourceUtils``; every one is deleted at teardown."""
    created = []

    def _create(datasource_utils: DataSourceUtils, **kwargs):
        kwargs.setdefault("files", [str(FILES_PATH / _TXT_FILE)])
        datasource = datasource_utils.create_file_datasource(
            name=get_random_name(), **kwargs
        )
        created.append((datasource_utils, datasource))
        return datasource

    yield _create

    for datasource_utils, datasource in created:
        datasource_utils.safe_delete_datasource(datasource)


@pytest.fixture
def user_assistant_factory():
    """Create assistants as a given user's client; every one is deleted at teardown."""
    created = []

    def _create(user_client, project_name: str):
        assistant_utils = AssistantUtils(user_client)
        assistant = assistant_utils.create_assistant(project_name=project_name)
        created.append((assistant_utils, assistant))
        return assistant_utils, assistant

    yield _create

    for assistant_utils, assistant in created:
        try:
            assistant_utils.delete_assistant(assistant)
        except Exception as e:
            logger.warning(f"Failed to delete assistant {assistant.id}: {e}")


def _assert_invalid_datasource(response, datasource_id: str):
    """The response is HTTP 422 whose error message names ``datasource_id`` as invalid."""
    assert_that(
        response.status_code,
        equal_to(UNPROCESSABLE_ENTITY),
        "A datasource id that is unknown or unreadable must be answered with 422",
    )
    assert_that(
        response.json()["error"]["message"],
        equal_to(INVALID_DATASOURCE_MESSAGE.format(datasource_id=datasource_id)),
        "Error message is not expected.",
    )


@pytest.mark.assistant
@pytest.mark.api
def test_chat_with_unknown_datasource_id_in_context_override_is_rejected(
    assistant_factory, assistant_utils
):
    # @case chat-datasource-override-request_TC_001
    test_assistant = assistant_factory.create()
    missing_id = unknown_datasource_id()

    with pytest.raises(HTTPError) as exc_info:
        assistant_utils.send_chat_request(
            test_assistant, get_override_chat_request([missing_id])
        )

    _assert_invalid_datasource(exc_info.value.response, missing_id)


@pytest.mark.assistant
@pytest.mark.datasource
@pytest.mark.api
def test_chat_with_unreadable_datasource_in_context_override_gets_same_rejection(
    admin_client,
    platform_user,
    file_datasource_factory,
    user_assistant_factory,
):
    # @case chat-datasource-override-request_TC_002
    admin_datasource = file_datasource_factory(
        DataSourceUtils(admin_client), wait_for_completion=False
    )
    personal_project = personal_project_of(platform_user.client.users.about_me())
    assert_that(
        personal_project,
        not_none(),
        "The platform user must have a personal project to create the assistant in",
    )
    user_assistant_utils, user_assistant = user_assistant_factory(
        platform_user.client, personal_project
    )

    with pytest.raises(HTTPError) as exc_info:
        user_assistant_utils.send_chat_request(
            user_assistant, get_override_chat_request([admin_datasource.id])
        )

    _assert_invalid_datasource(exc_info.value.response, admin_datasource.id)


@pytest.mark.assistant
@pytest.mark.datasource
@pytest.mark.api
def test_chat_with_readable_datasource_of_another_project_in_context_override_is_accepted(
    default_project_member, file_datasource_factory, user_assistant_factory
):
    # @case chat-datasource-override-request_TC_008
    # The datasource belongs to project B, the assistant to project A; the user can read it.
    member_datasource_utils = DataSourceUtils(default_project_member.client)
    other_project_datasource = file_datasource_factory(
        member_datasource_utils,
        project_name=default_project_member.project_b,
    )
    member_assistant_utils, member_assistant = user_assistant_factory(
        default_project_member.client, default_project_member.project_a
    )
    assert_that(
        member_datasource_utils.get_datasource(
            other_project_datasource.id
        ).project_name,
        equal_to(default_project_member.project_b),
        "The user must be able to read the datasource of the other project",
    )

    # An HTTPError here (422 Invalid datasource) fails the test: the id must be accepted.
    response = member_assistant_utils.send_chat_request(
        member_assistant, get_override_chat_request([other_project_datasource.id])
    )

    assert_that(
        response.generated,
        is_not(empty()),
        "A readable datasource of another project must be accepted and the chat answered",
    )
    # The assistant has no datasource of its own, so it can only search a knowledge base
    # when the override took effect.
    assert_tool_triggered(
        Default.SEARCH_KB, member_assistant_utils.get_triggered_tools(response)
    )


@pytest.mark.assistant
@pytest.mark.datasource
@pytest.mark.api
def test_context_list_completed_only_returns_datasource_after_indexing_finishes(
    assistant_utils, datasource_utils, file_datasource_factory
):
    # @case chat-datasource-override-request_TC_007
    datasource = file_datasource_factory(
        datasource_utils,
        files=[str(FILES_PATH / name) for name in SLOW_INDEXING_FILES],
        wait_for_completion=False,
    )
    completed_while_indexing = assistant_utils.get_assistant_context(
        PROJECT, completed_only=True
    )
    all_while_indexing = assistant_utils.get_assistant_context(PROJECT)
    if (
        datasource_utils.get_datasource(datasource.id).status
        == DataSourceStatus.COMPLETED
    ):
        pytest.skip(
            "The datasource finished indexing before the list calls were made; "
            "the exclusion cannot be observed"
        )

    assert_that(
        [context.name for context in all_while_indexing],
        has_item(datasource.name),
        "Without the flag the list must hold the datasource that is still indexing",
    )
    assert_that(
        [context.name for context in completed_while_indexing],
        is_not(has_item(datasource.name)),
        "completed_only=true must not list a datasource that is still indexing",
    )

    datasource_utils.wait_for_indexing(datasource.id)
    completed_after_indexing = poll_until(
        lambda: assistant_utils.get_assistant_context(PROJECT, completed_only=True),
        lambda contexts: datasource.name in [context.name for context in contexts],
        timeout=30,
    )

    assert_that(
        [context.name for context in completed_after_indexing],
        has_item(datasource.name),
        "completed_only=true must list the datasource once indexing has finished",
    )
