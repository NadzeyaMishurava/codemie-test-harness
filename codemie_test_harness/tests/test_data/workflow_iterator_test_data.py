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

"""Workflow configurations for the iterator tests whose iterator source is an empty list.

``next.on_empty`` decides what an iterator does when ``iter_key`` resolves an empty list:
``continue`` (the default) skips the per-item chain and goes on to the state after it,
``fail`` fails the run with ``EmptyIteratorError``.

Every state is a transform node: no LLM is needed to produce the empty list, so the
iterator source is exact. Only the result finalizer, enabled to show that the run reached
its end, calls the default model.
"""

from typing import Optional

from codemie_test_harness.tests.test_data.workflow_runtime_contract_test_data import (
    constant,
    transform_node,
    transform_state,
)
from codemie_test_harness.tests.utils.yaml_utils import WorkflowYamlModel

EMPTY_LIST_STATE = "list_items"
EMPTY_ITEM_STATE = "per_item"
EMPTY_COLLECT_STATE = "collect"
EMPTY_ITEMS_KEY = "items"

ON_EMPTY_FAIL = "fail"

# The finalizer added when enable_summarization_node is on (backend workflows/constants.py,
# RESULT_FINALIZER_NODE); its state row carries this name.
RESULT_FINALIZER_STATE = "result_finalizer_node"
# The state row the backend adds when a run fails with an exception; its output is the
# exception message (backend workflows/workflow.py, _handle_task_exception).
RUN_ERROR_STATE = "AI/Run Thoughts"

# EmptyIteratorError message for on_empty: fail (backend workflows/iteration_routing.py).
EMPTY_ITERATOR_FAIL_MESSAGE = (
    f"Iterator in state '{EMPTY_LIST_STATE}' resolved an empty list for iter_key "
    f"'{EMPTY_ITEMS_KEY}' (on_empty: fail)"
)


def empty_iteration_workflow(on_empty: Optional[str] = None) -> WorkflowYamlModel:
    """``list_items`` writes ``items: []``, iterated into ``per_item``, then ``collect``, then the end.

    ``on_empty`` is set on the iterator transition only when given, so ``None`` leaves the
    platform default in force.
    """
    iterator_next = {"state_id": EMPTY_ITEM_STATE, "iter_key": EMPTY_ITEMS_KEY}
    if on_empty is not None:
        iterator_next["on_empty"] = on_empty
    return WorkflowYamlModel(
        enable_summarization_node=True,
        custom_nodes=[
            transform_node(f"{EMPTY_LIST_STATE}_node", [constant(EMPTY_ITEMS_KEY, [])]),
            transform_node(f"{EMPTY_ITEM_STATE}_node", [constant("seen", "yes")]),
            transform_node(
                f"{EMPTY_COLLECT_STATE}_node", [constant("collected", "yes")]
            ),
        ],
        states=[
            transform_state(EMPTY_LIST_STATE, next_state=iterator_next),
            transform_state(
                EMPTY_ITEM_STATE, next_state={"state_id": EMPTY_COLLECT_STATE}
            ),
            transform_state(EMPTY_COLLECT_STATE),
        ],
    )
