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

import re
import uuid

from codemie_sdk import CodeMieClient
from hamcrest import assert_that, greater_than_or_equal_to, not_none

from codemie_test_harness.tests.utils.base_utils import wait_for_entity
from codemie_test_harness.tests.utils.workflow_utils import WorkflowUtils


_SIMILARITY_RANK = re.compile(r'"similarity_rank"\s*:\s*"?(\d+)')


class SimilarityCheck:
    def __init__(self, client: CodeMieClient, workflow_id: str):
        self.client = client
        self.workflow_id = workflow_id

    def check_similarity(
        self, actual: str, expected: str, similarity_rank=60, assistant_name: str = ""
    ):
        user_prompt = (
            f"REQUEST_UUID: {uuid.uuid4()}; <text1>: {actual}, <text2>: {expected}"
        )
        self.client.workflows.run(self.workflow_id, user_prompt)
        executions = self.client.workflows.executions(self.workflow_id)
        execution_id = [row for row in executions.list() if row.prompt == user_prompt][
            0
        ].execution_id
        states_service = executions.states(execution_id)
        state = wait_for_entity(
            lambda: states_service.list(),
            entity_name="similarity_analysis",
        )
        WorkflowUtils.wait_for_completion(service=states_service, _id=state.id)
        output = states_service.get_output(state_id=state.id).output
        # The judge's output can carry another JSON object before the rank (a file reference
        # echoed from the answer), so the rank is read wherever it appears.
        rank = _SIMILARITY_RANK.search(output)
        assert_that(
            rank,
            not_none(),
            f"the similarity judge returned no similarity_rank; its output: {output}",
        )
        output = int(rank.group(1))
        assert_that(
            output,
            greater_than_or_equal_to(similarity_rank),
            f"Llm answer does not match the expected answer. \nactual: {actual}, \nexpected: {expected}, \nassistant_name: {assistant_name}\n",
        )
