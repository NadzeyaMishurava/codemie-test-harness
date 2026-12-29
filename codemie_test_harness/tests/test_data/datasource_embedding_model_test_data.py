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

"""Rows and messages for the knowledge-base datasource embedding-model update tests."""

from dataclasses import dataclass

import pytest

# PUT /v1/index/knowledge_base/<type> with a changed embedding_model and no full_reindex
# (backend routers/index/_common.py, _require_full_reindex_for_embedding_model).
EMBEDDING_MODEL_REINDEX_REQUIRED_MESSAGE = (
    "Changing the embedding model requires a full reindex"
)
EMBEDDING_MODEL_REINDEX_REQUIRED_DETAILS = (
    "The datasource '{name}' was indexed with a different embedding model. "
    "Pass full_reindex=true to apply the new model."
)
# Response of the same PUT with full_reindex=true (kb_atlassian.py, kb_git_faq.py,
# kb_google.py, kb_azure_devops.py).
FULL_REINDEX_STARTED_MESSAGE = (
    "Indexing of datasource {name} has been started in the background"
)


@dataclass(frozen=True)
class EmbeddingModelUpdateRow:
    """A datasource type whose update request carries ``embedding_model``."""

    datasource_fixture: str
    # Seconds a full reindex of this type may take (same budget as its create helper).
    reindex_timeout: int


EMBEDDING_MODEL_UPDATE_ROWS = [
    pytest.param(
        EmbeddingModelUpdateRow("jira_datasource", 120),
        id="jira",
        marks=pytest.mark.jira,
    ),
    pytest.param(
        EmbeddingModelUpdateRow("git_faq_datasource", 120),
        id="git_faq",
        marks=pytest.mark.gitlab,
    ),
    pytest.param(
        EmbeddingModelUpdateRow("google_doc_datasource", 120),
        id="google",
        marks=pytest.mark.google,
    ),
    pytest.param(
        EmbeddingModelUpdateRow("ado_wiki_datasource", 240),
        id="ado_wiki",
        marks=pytest.mark.ado,
    ),
    pytest.param(
        EmbeddingModelUpdateRow("ado_work_items_datasource", 180),
        id="ado_work_items",
        marks=pytest.mark.ado,
    ),
]
