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

from hamcrest import (
    assert_that,
    equal_to,
)
from requests import HTTPError
from _pytest.mark.structures import ParameterSet

from codemie_test_harness.tests.enums.tools import Default
from codemie_test_harness.tests.test_data.file_test_data import (
    file_test_data,
    MP4_FILE_UPLOAD,
    MP4_NOT_SUPPORTED_ERROR,
    RESPONSE_FOR_TWO_FILES_INDEXED,
)
from codemie_test_harness.tests.utils.base_utils import (
    get_random_mixed_case_name,
    get_random_name,
    assert_response,
    assert_tool_triggered,
)
from codemie_test_harness.tests.test_data.index_test_data import index_test_data
from codemie_test_harness.tests.utils.constants import FILES_PATH

_TXT_FILE = "test.txt"


def pytest_generate_tests(metafunc):
    if "embeddings_model" in metafunc.fixturenames:
        mark_expr = metafunc.config.option.markexpr
        if "sanity" in mark_expr:
            models = [m for m in index_test_data if "ada" in m.values[0]]
        else:
            models = index_test_data
        metafunc.parametrize("embeddings_model", models)

    # Excluding not supported extensions for now
    files_to_exclude = [
        "test.jpg",
        "test.gif",
        "test.jpeg",
        "test.png",
    ]
    if (
        "file_name" in metafunc.fixturenames
        and "expected_response" in metafunc.fixturenames
    ):
        test_data = []
        for file_data in file_test_data:
            # Handle both pytest.param objects and plain tuples
            if isinstance(file_data, ParameterSet):
                file_name = file_data.values[0]
                expected_response = file_data.values[1]
                existing_marks = list(file_data.marks)
            else:
                file_name = file_data[0]
                expected_response = file_data[1]
                existing_marks = []

            # Build skipif mark
            skipif_mark = pytest.mark.skipif(
                file_name in files_to_exclude,
                reason=f"Skip {file_name} for indexing test. Will be implemented later",
            )

            test_data.append(
                pytest.param(
                    file_name,
                    expected_response,
                    id=f"{file_name}",
                    marks=[*existing_marks, skipif_mark],
                )
            )

        metafunc.parametrize("file_name,expected_response", test_data)


@pytest.mark.datasource
@pytest.mark.file
@pytest.mark.api
def test_create_assistant_with_file_datasource(
    assistant,
    assistant_utils,
    datasource_utils,
    embeddings_model,
    similarity_check,
    kb_context,
    file_name,
    expected_response,
    created_datasources,
):
    datasource = datasource_utils.create_file_datasource(
        name=get_random_name(),
        description=f"[Autotest] {file_name} with {embeddings_model} embedding model",
        files=[str(FILES_PATH / file_name)],
        embeddings_model=embeddings_model,
    )
    created_datasources.append(datasource)

    test_assistant = assistant(context=kb_context(datasource))

    prompt = "Show KB context. Return all information available in the context. Query may be 'Show content of the KB'"
    response, triggered_tools = assistant_utils.ask_assistant(
        test_assistant, prompt, minimal_response=False
    )
    assert_tool_triggered(Default.SEARCH_KB, triggered_tools)

    similarity_check.check_similarity(
        response, expected_response, assistant_name=test_assistant.name
    )


@pytest.mark.sanity
@pytest.mark.datasource
@pytest.mark.file
@pytest.mark.api
def test_edit_description_for_file_datasource(datasource_utils, created_datasources):
    initial_description = "[Autotest] Initial CSV datasource description"

    datasource = datasource_utils.create_file_datasource(
        name=get_random_name(),
        description=initial_description,
        files=[str(FILES_PATH / "test.csv")],
    )
    created_datasources.append(datasource)

    assert_that(datasource.description, equal_to(initial_description))

    updated_description = (
        "[Autotest] Updated CSV datasource description with new details"
    )
    updated_datasource = datasource_utils.update_file_datasource(
        datasource.id, name=datasource.name, description=updated_description
    )
    assert_that(updated_datasource.description, equal_to(updated_description))


@pytest.mark.datasource
@pytest.mark.file
@pytest.mark.api
def test_create_file_datasource_with_large_files(datasource_utils, large_file_fixture):
    try:
        datasource_utils.create_file_datasource(
            name=get_random_name(),
            description="[Autotest] Test datasource with unsupported video-file.mp4",
            files=[str(large_file_fixture)],
        )
        raise AssertionError("There is no error for large files")
    except HTTPError as e:
        assert_response(e.response, 422, "File too large. Maximum size is 100 MB")


@pytest.mark.datasource
@pytest.mark.file
@pytest.mark.api
def test_create_file_datasource_with_big_number_of_files(datasource_utils):
    files = [str(FILES_PATH / "test.txt") for _ in range(11)]

    try:
        datasource_utils.create_file_datasource(
            name=get_random_name(),
            description="[Autotest] Test datasource with unsupported video-file.mp4",
            files=files,
        )
        raise AssertionError("There is no error for large files")
    except HTTPError as e:
        assert_response(e.response, 422, "Too many files. Maximum count is 10")


@pytest.mark.sanity
@pytest.mark.datasource
@pytest.mark.file
@pytest.mark.api
@pytest.mark.smoke
def test_create_file_datasource_with_two_files(
    assistant,
    assistant_utils,
    datasource_utils,
    kb_context,
    similarity_check,
    created_datasources,
):
    csv_path = FILES_PATH / "test.csv"
    json_path = FILES_PATH / "test.json"

    datasource = datasource_utils.create_file_datasource(
        name=get_random_name(),
        description="[Autotest] Test datasource with two files",
        files=[str(csv_path), str(json_path)],
    )
    created_datasources.append(datasource)

    test_assistant = assistant(context=kb_context(datasource))

    response, triggered_tools = assistant_utils.ask_assistant(
        test_assistant,
        "What types of data do we have available?",
        minimal_response=False,
    )
    assert_tool_triggered(Default.SEARCH_KB, triggered_tools)

    similarity_check.check_similarity(response, RESPONSE_FOR_TWO_FILES_INDEXED)


# @case datasource-creation-allows-unsupported-mp4_TC_002
@pytest.mark.datasource
@pytest.mark.file
@pytest.mark.api
def test_file_datasource_rejects_mp4_on_create_and_update(
    datasource_utils, created_datasources
):
    name = get_random_name()
    with pytest.raises(HTTPError) as create_error:
        datasource_utils.send_create_file_datasource_request(
            name=name,
            description="[Autotest] File datasource with an MP4 file",
            files=[MP4_FILE_UPLOAD],
        )
    assert_response(create_error.value.response, 422, MP4_NOT_SUPPORTED_ERROR)
    assert_that(
        datasource_utils.count_datasources_by_name(name),
        equal_to(0),
        "A rejected create request left a datasource behind",
    )

    datasource = datasource_utils.create_file_datasource(
        name=get_random_name(),
        description="[Autotest] File datasource updated with an MP4 file",
        files=[str(FILES_PATH / _TXT_FILE)],
    )
    created_datasources.append(datasource)
    before = datasource_utils.get_datasource(datasource.id)

    with pytest.raises(HTTPError) as update_error:
        datasource_utils.update_file_datasource(
            datasource.id, files=[MP4_FILE_UPLOAD], skip_reindex=False
        )
    assert_response(update_error.value.response, 422, MP4_NOT_SUPPORTED_ERROR)

    after = datasource_utils.get_datasource(datasource.id)
    assert_that(
        after.processed_documents,
        equal_to(before.processed_documents),
        "A rejected update changed the datasource's files",
    )
    assert_that(
        after.processing_info.processed_documents_count,
        equal_to(before.processing_info.processed_documents_count),
        "A rejected update changed the number of indexed documents",
    )
    assert_that(
        after.update_date,
        equal_to(before.update_date),
        "A rejected update wrote to the datasource or started a reindex",
    )


# @case consistent-case-datasource-integration-names_TC_005
@pytest.mark.datasource
@pytest.mark.file
@pytest.mark.api
def test_file_datasource_rejects_name_differing_only_in_case(
    datasource_utils, created_datasources
):
    """A file datasource name is unique per project regardless of letter case.

    Contract: creating a datasource whose name differs from an existing one only in letter case
    is rejected with HTTP 409 (conflict, name already exists), and nothing is stored under the
    rejected name; the first datasource stays the only one with its name.
    """
    name = get_random_mixed_case_name()
    lower_case_name = name.lower()
    datasource = datasource_utils.create_file_datasource(
        name=name,
        description="[Autotest] File datasource with a mixed-case name",
        files=[str(FILES_PATH / _TXT_FILE)],
    )
    created_datasources.append(datasource)

    with pytest.raises(HTTPError) as create_error:
        datasource_utils.send_create_file_datasource_request(
            name=lower_case_name,
            description="[Autotest] File datasource whose name differs only in case",
            files=[str(FILES_PATH / _TXT_FILE)],
        )
    assert_that(
        create_error.value.response.status_code,
        equal_to(409),
        "A name that differs only in letter case must be rejected as already existing",
    )

    assert_that(
        datasource_utils.count_datasources_by_name(name),
        equal_to(1),
        "The first datasource must still be the only one with this name",
    )
    assert_that(
        datasource_utils.count_datasources_by_name(lower_case_name),
        equal_to(0),
        "A rejected create request left a datasource behind",
    )
