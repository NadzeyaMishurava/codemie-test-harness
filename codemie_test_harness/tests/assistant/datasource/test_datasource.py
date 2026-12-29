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

import pytest
from codemie_sdk.models.datasource import DataSourceType
from hamcrest import (
    assert_that,
    instance_of,
    all_of,
    has_length,
    greater_than,
    is_in,
    has_property,
    is_not,
    equal_to,
    is_,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.datasource_embedding_model_test_data import (
    EMBEDDING_MODEL_REINDEX_REQUIRED_DETAILS,
    EMBEDDING_MODEL_REINDEX_REQUIRED_MESSAGE,
    EMBEDDING_MODEL_UPDATE_ROWS,
    FULL_REINDEX_STARTED_MESSAGE,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name


@pytest.mark.datasource
@pytest.mark.prod_regression
@pytest.mark.api
def test_list_datasources(search_utils):
    datasource_types = [DataSourceType.CODE, DataSourceType.CONFLUENCE]
    datasource_models = search_utils.list_data_sources(
        datasource_types=datasource_types
    )
    assert_that(
        datasource_models, all_of(instance_of(list), has_length(greater_than(0)))
    )
    for model in datasource_models:
        assert_that(model.type, is_in(datasource_types))


@pytest.mark.datasource
@pytest.mark.api
@pytest.mark.parametrize(
    "datasource_type",
    [
        DataSourceType.CODE,
        DataSourceType.CONFLUENCE,
        DataSourceType.FILE,
        DataSourceType.JIRA,
        DataSourceType.GOOGLE,
    ],
)
def test_get_datasource_by_id(datasource_utils, datasource_type, search_utils):
    datasources = search_utils.list_data_sources(
        datasource_types=datasource_type, per_page=50
    )
    assert_that(datasources, all_of(instance_of(list), has_length(greater_than(0))))

    original_datasource = datasources[0]
    datasource_id = original_datasource.id
    retrieved_datasource = datasource_utils.get_datasource(datasource_id)

    # Compare full objects (they should be identical)
    assert_that(
        retrieved_datasource,
        all_of(
            is_not(None),
        ),
    )
    assert_that(retrieved_datasource.id, equal_to(original_datasource.id))
    assert_that(retrieved_datasource.name, equal_to(original_datasource.name))
    assert_that(
        retrieved_datasource.project_name,
        equal_to(original_datasource.project_name),
    )
    assert_that(
        retrieved_datasource.created_by,
        equal_to(original_datasource.created_by),
    )
    assert_that(
        retrieved_datasource.shared_with_project,
        equal_to(original_datasource.shared_with_project),
    )
    assert_that(
        retrieved_datasource.created_date,
        equal_to(original_datasource.created_date),
    )
    assert_that(
        retrieved_datasource.error_message,
        equal_to(original_datasource.error_message),
    )
    assert_that(
        retrieved_datasource.processing_info.processed_documents_count,
        is_not(None),
    )

    if datasource_type == DataSourceType.CODE:
        assert_that(original_datasource.description, is_(None))
        assert_that(
            retrieved_datasource,
            all_of(
                has_property("confluence", None),
                has_property("jira", None),
                # has_property("tokens_usage", is_not(None)),
                has_property("code"),
            ),
        )
        assert_that(
            retrieved_datasource.code.link,
            equal_to(original_datasource.code.link),
        )
        assert_that(retrieved_datasource.code.branch, is_not(None))
    elif datasource_type == DataSourceType.CONFLUENCE:
        assert_that(
            retrieved_datasource,
            all_of(
                has_property("code", None),
                has_property("jira", None),
                has_property("tokens_usage", is_not(None)),
                has_property("confluence", is_not(None)),
            ),
        )
        assert_that(retrieved_datasource.confluence.cql, is_not(None))
    elif datasource_type == DataSourceType.JIRA:
        assert_that(
            retrieved_datasource,
            all_of(
                has_property("code", None),
                has_property("confluence", None),
                has_property("jira", is_not(None)),
            ),
        )
        assert_that(retrieved_datasource.jira.jql, is_not(None))
    elif datasource_type == DataSourceType.GOOGLE:
        assert_that(
            retrieved_datasource,
            all_of(
                has_property("code", None),
                has_property("confluence", None),
                has_property("jira", None),
                has_property("google_doc_link", is_not(None)),
            ),
        )


@pytest.fixture
def embedding_model_datasource(request, row):
    """The datasource of the row's type, created and deleted by its own fixture."""
    return request.getfixturevalue(row.datasource_fixture)


@pytest.fixture
def other_embedding_model(client, embedding_model_datasource):
    """An enabled embedding model other than the one the datasource was indexed with.

    A datasource without a stored model was indexed with the stand's default model;
    the test is skipped when the stand reports no default model.
    """
    embedding_models = client.llms.list_embeddings()
    current_model = embedding_model_datasource.embeddings_model
    if not current_model:
        current_model = next(
            (model.base_name for model in embedding_models if model.default), None
        )
        if current_model is None:
            pytest.skip(
                "the datasource stores no embedding model and the stand reports no default"
            )
    alternatives = [
        model.base_name
        for model in embedding_models
        if model.enabled and model.base_name != current_model
    ]
    if not alternatives:
        pytest.skip(f"the stand offers no embedding model besides '{current_model}'")
    return alternatives[0]


@pytest.mark.datasource
@pytest.mark.api
@pytest.mark.parametrize("row", EMBEDDING_MODEL_UPDATE_ROWS)
def test_update_kb_datasource_embedding_model_requires_full_reindex(
    datasource_utils, embedding_model_datasource, other_embedding_model, row
):
    """A changed embedding model is rejected without a full reindex and stored with
    one; an omitted or empty embedding_model keeps the stored model."""
    # @case add-embedding-model-to-remaining_TC_001
    datasource_id = embedding_model_datasource.id
    name = embedding_model_datasource.name
    stored_model = datasource_utils.get_datasource(datasource_id).embeddings_model

    with pytest.raises(HTTPError) as rejected:
        datasource_utils.send_knowledge_base_update(
            datasource_id, embedding_model=other_embedding_model
        )
    assert_that(
        rejected.value.response.status_code,
        equal_to(422),
        "A changed embedding model without full_reindex must be rejected",
    )
    error = rejected.value.response.json()["error"]
    assert_that(error["message"], equal_to(EMBEDDING_MODEL_REINDEX_REQUIRED_MESSAGE))
    assert_that(
        error["details"],
        equal_to(EMBEDDING_MODEL_REINDEX_REQUIRED_DETAILS.format(name=name)),
    )
    assert_that(
        datasource_utils.get_datasource(datasource_id).embeddings_model,
        equal_to(stored_model),
        "A rejected update must not change the stored embedding model",
    )

    update_date_before = datasource_utils.get_datasource(datasource_id).update_date
    response = datasource_utils.send_knowledge_base_update(
        datasource_id, embedding_model=other_embedding_model, full_reindex=True
    )
    assert_that(
        response["message"], equal_to(FULL_REINDEX_STARTED_MESSAGE.format(name=name))
    )
    reindexed = datasource_utils.wait_for_indexing_to_finish(
        datasource_id,
        timeout=row.reindex_timeout,
        initial_update_date=update_date_before,
    )
    assert_that(
        reindexed.embeddings_model,
        equal_to(other_embedding_model),
        "A full reindex must store the new embedding model",
    )

    datasource_utils.send_knowledge_base_update(
        datasource_id, description=get_random_name()
    )
    assert_that(
        datasource_utils.get_datasource(datasource_id).embeddings_model,
        equal_to(other_embedding_model),
        "An update without embedding_model must keep the stored model",
    )

    datasource_utils.send_knowledge_base_update(datasource_id, embedding_model="")
    assert_that(
        datasource_utils.get_datasource(datasource_id).embeddings_model,
        equal_to(other_embedding_model),
        "An empty embedding_model must keep the stored model",
    )
