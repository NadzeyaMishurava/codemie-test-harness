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

"""Tests for Confluence datasource operations - Final version."""

import logging
import os
from dataclasses import dataclass

import pytest
from hamcrest import (
    assert_that,
    contains_string,
    equal_to,
    greater_than,
    is_not,
    none,
)
from requests import HTTPError

from codemie_sdk.models.datasource import DataSourceStatus
from codemie_sdk.models.integration import CredentialTypes

from codemie_test_harness.tests.test_data.pm_tools_test_data import (
    CONFLUENCE_TOOL_PROMPT,
    RESPONSE_FOR_CONFLUENCE_TOOL,
    CONFLUENCE_CLOUD_TOOL_PROMPT,
    RESPONSE_FOR_CONFLUENCE_CLOUD_TOOL,
)
from codemie_test_harness.tests.test_data.confluence_metadata_search_test_data import (
    COVERAGE_KEY,
    KB_SEARCH_SYSTEM_PROMPT,
    LONG_PAGE_MIN_TOTAL_PARTS,
    ROUTING_MAX_PARTS,
    SearchPageSpec,
    coverage_entry,
    coverage_lines,
    coverage_total_pattern,
    filler_page_spec,
    kb_query,
    long_page_spec,
    page_ids_cql,
    sections_for_parts,
    short_page_spec,
)
from codemie_test_harness.tests.utils.confluence_utils import ConfluenceUtils
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.base_utils import (
    get_random_name,
    assert_response,
    assert_tool_triggered,
)
from codemie_test_harness.tests.enums.tools import Default

logger = logging.getLogger(__name__)


@pytest.fixture(scope="function")
def confluence_cloud_datasource(
    datasource_utils, confluence_cloud_integration, confluence_cloud_seed_page
):
    datasource = datasource_utils.create_confluence_datasource(
        setting_id=confluence_cloud_integration.id,
        cql=confluence_cloud_seed_page.cql,
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.mark.datasource
@pytest.mark.project_management
@pytest.mark.api
@pytest.mark.parametrize(
    "datasource_fixture, prompt, expected_response",
    [
        pytest.param(
            "confluence_datasource",
            CONFLUENCE_TOOL_PROMPT,
            RESPONSE_FOR_CONFLUENCE_TOOL,
            marks=pytest.mark.confluence,
            id="Confluence",
        ),
        pytest.param(
            "confluence_cloud_datasource",
            CONFLUENCE_CLOUD_TOOL_PROMPT,
            RESPONSE_FOR_CONFLUENCE_CLOUD_TOOL,
            marks=[
                pytest.mark.confluence,
                pytest.mark.confluence_cloud,
                pytest.mark.smoke,
            ],
            id="Confluence Cloud",
        ),
    ],
)
def test_create_datasource_with_confluence_and_confluence_cloud_integration(
    request,
    assistant,
    assistant_utils,
    datasource_utils,
    kb_context,
    similarity_check,
    datasource_fixture,
    prompt,
    expected_response,
    seeded,
):
    prompt = seeded(prompt)
    expected_response = seeded(expected_response)
    datasource = request.getfixturevalue(datasource_fixture)
    assistant = assistant(
        context=kb_context(datasource), system_prompt="Run tools on each user prompt"
    )

    response, triggered_tools = assistant_utils.ask_assistant(
        assistant, prompt, minimal_response=False
    )
    assert_tool_triggered(Default.SEARCH_KB, triggered_tools)
    similarity_check.check_similarity(response, expected_response)

    datasource_utils.update_confluence_datasource(
        datasource.id, full_reindex=True, skip_reindex=False
    )

    response, triggered_tools = assistant_utils.ask_assistant(
        assistant, prompt, minimal_response=False
    )
    assert_tool_triggered(Default.SEARCH_KB, triggered_tools)
    similarity_check.check_similarity(response, expected_response)


@pytest.mark.datasource
@pytest.mark.confluence
@pytest.mark.api
def test_edit_description_for_confluence_data_source(
    client, confluence_datasource, datasource_utils
):
    updated_description = get_random_name()

    datasource_utils.update_confluence_datasource(
        confluence_datasource.id, description=updated_description
    )

    updated_datasource = client.datasources.get(confluence_datasource.id)
    assert_that(updated_datasource.description, equal_to(updated_description))


@pytest.mark.datasource
@pytest.mark.confluence
@pytest.mark.api
def test_create_confluence_datasource_with_existing_name(
    datasource_utils, confluence_datasource
):
    datasource = datasource_utils.get_datasource(confluence_datasource.id)

    try:
        datasource_utils.create_confluence_datasource(
            name=datasource.name, setting_id=datasource.setting_id
        )
        raise AssertionError("There are no error message for duplicate datasource name")
    except HTTPError as e:
        assert_response(
            e.response,
            409,
            f"An index with the name '{datasource.name}' already exists in the project '{os.getenv('PROJECT_NAME')}'.",
        )


@pytest.fixture
def confluence_context_menu_reindex_setup(project, integration_utils, datasource_utils):
    """
    Isolated setup for context-menu reindex test.

    Creates a new project with 3 Confluence integrations: invalid-1, valid, invalid-2.
    The datasource is created using the valid integration.
    Verifies that reindex uses kb_index.setting_id rather than the first integration.
    """
    isolated_project = project()

    invalid_creds = CredentialsManager.invalid_confluence_credentials()
    invalid_integration_1 = integration_utils.create_integration(
        CredentialTypes.CONFLUENCE, invalid_creds, project_name=isolated_project.name
    )
    valid_integration = integration_utils.create_integration(
        CredentialTypes.CONFLUENCE,
        CredentialsManager.confluence_credentials(),
        project_name=isolated_project.name,
    )
    invalid_integration_2 = integration_utils.create_integration(
        CredentialTypes.CONFLUENCE, invalid_creds, project_name=isolated_project.name
    )

    datasource = datasource_utils.create_confluence_datasource(
        setting_id=valid_integration.id,
        project_name=isolated_project.name,
    )

    yield datasource

    datasource_utils.delete_datasource(datasource)
    for intg in [invalid_integration_1, valid_integration, invalid_integration_2]:
        try:
            integration_utils.delete_integration(intg)
        except HTTPError:
            pass


@pytest.mark.datasource
@pytest.mark.confluence
@pytest.mark.api
def test_confluence_datasource_context_menu_reindex_without_setting_id(
    datasource_utils, confluence_context_menu_reindex_setup
):
    """
    Regression test: context-menu reindex resolves integration via kb_index.setting_id.

    Verifies that a full reindex uses the stored kb_index.setting_id (the valid
    integration) rather than falling back to the first integration in the project
    (which would be an invalid-token integration, causing reindex to fail).
    """
    updated_datasource = datasource_utils.update_confluence_datasource(
        confluence_context_menu_reindex_setup.id,
        full_reindex=True,
        skip_reindex=False,
    )

    assert_that(updated_datasource.status, equal_to(DataSourceStatus.COMPLETED))


# The metadata search tests share module-scoped pages and a datasource; one group keeps
# them on one xdist worker under --dist=loadgroup, so the setup is built once.
METADATA_SEARCH_GROUP = "confluence_metadata_search"


@dataclass
class SearchPage:
    id: str
    url: str
    spec: SearchPageSpec


@dataclass
class MetadataSearchPages:
    short: SearchPage
    long: SearchPage
    filler: SearchPage
    # A second filler page, for the datasource with two filler pages.
    second_filler: SearchPage
    # Pages of exactly ROUTING_MAX_PARTS and ROUTING_MAX_PARTS + 1 parts: the last size
    # routed to the LLM and the first size excluded from routing.
    routing_limit: SearchPage
    over_routing_limit: SearchPage


@pytest.fixture(scope="module")
def confluence_server_utils():
    return ConfluenceUtils(is_cloud=False)


@pytest.fixture(scope="module")
def metadata_search_pages(confluence_server_utils):
    """Fresh short, long, filler and routing-boundary Confluence Server pages with labels.

    Every page is deleted by id at teardown.
    """
    created = []

    def _create(spec: SearchPageSpec) -> SearchPage:
        content = confluence_server_utils.create_page_content(spec.title, spec.body)
        page_id = content["id"]
        created.append(page_id)
        if spec.label_tokens:
            confluence_server_utils.add_labels(page_id, spec.label_tokens)
        return SearchPage(
            id=page_id,
            url=confluence_server_utils.page_web_url(content),
            spec=spec,
        )

    try:
        pages = MetadataSearchPages(
            short=_create(short_page_spec()),
            long=_create(long_page_spec()),
            filler=_create(filler_page_spec()),
            second_filler=_create(filler_page_spec()),
            routing_limit=_create(
                long_page_spec(sections=sections_for_parts(ROUTING_MAX_PARTS))
            ),
            over_routing_limit=_create(
                long_page_spec(sections=sections_for_parts(ROUTING_MAX_PARTS + 1))
            ),
        )
        # Datasources select these pages by the same CQL; wait until Confluence search
        # returns all of them with their labels, or indexing imports no pages.
        all_pages = [
            pages.short,
            pages.long,
            pages.filler,
            pages.second_filler,
            pages.routing_limit,
            pages.over_routing_limit,
        ]
        confluence_server_utils.wait_until_cql_finds_pages(
            page_ids_cql(
                confluence_server_utils.space_key, [page.id for page in all_pages]
            ),
            {page.id: page.spec.label_tokens for page in all_pages},
        )
        yield pages
    finally:
        for page_id in created:
            confluence_server_utils.delete_confluence_page(page_id)


@pytest.fixture(scope="module")
def metadata_search_integration(integration_utils):
    integration = integration_utils.create_integration(
        credential_type=CredentialTypes.CONFLUENCE,
        credential_values=CredentialsManager.confluence_credentials(),
    )
    yield integration
    if integration:
        integration_utils.delete_integration(integration)


@pytest.fixture(scope="module")
def metadata_search_datasource(
    datasource_utils,
    confluence_server_utils,
    metadata_search_integration,
    metadata_search_pages,
):
    """Confluence datasource over exactly the short, long and filler pages; indexing COMPLETED."""
    pages = metadata_search_pages
    datasource = datasource_utils.create_confluence_datasource(
        setting_id=metadata_search_integration.id,
        cql=page_ids_cql(
            confluence_server_utils.space_key,
            [pages.short.id, pages.long.id, pages.filler.id],
        ),
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="module")
def two_filler_datasource(
    datasource_utils,
    confluence_server_utils,
    metadata_search_integration,
    metadata_search_pages,
):
    """Confluence datasource over the short, long and both filler pages; indexing COMPLETED."""
    pages = metadata_search_pages
    datasource = datasource_utils.create_confluence_datasource(
        setting_id=metadata_search_integration.id,
        cql=page_ids_cql(
            confluence_server_utils.space_key,
            [pages.short.id, pages.long.id, pages.filler.id, pages.second_filler.id],
        ),
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture(scope="module")
def routing_boundary_datasource(
    datasource_utils,
    confluence_server_utils,
    metadata_search_integration,
    metadata_search_pages,
):
    """Confluence datasource over the two routing-boundary pages and one filler page; indexing COMPLETED."""
    pages = metadata_search_pages
    datasource = datasource_utils.create_confluence_datasource(
        setting_id=metadata_search_integration.id,
        cql=page_ids_cql(
            confluence_server_utils.space_key,
            [pages.routing_limit.id, pages.over_routing_limit.id, pages.filler.id],
        ),
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture
def reindex_datasource(
    datasource_utils,
    confluence_server_utils,
    metadata_search_integration,
    metadata_search_pages,
):
    """Confluence datasource over the short and filler pages, owned by one test; indexing COMPLETED."""
    pages = metadata_search_pages
    datasource = datasource_utils.create_confluence_datasource(
        setting_id=metadata_search_integration.id,
        cql=page_ids_cql(
            confluence_server_utils.space_key, [pages.short.id, pages.filler.id]
        ),
    )
    yield datasource
    if datasource:
        datasource_utils.delete_datasource(datasource)


@pytest.fixture
def kb_conversation(conversation_utils):
    """Factory ``(assistant) -> conversation id``; every conversation is deleted at teardown."""
    created = []

    def _create(kb_assistant) -> str:
        conversation_id = conversation_utils.create_conversation(
            initial_assistant_id=kb_assistant.id, folder=""
        ).get("id")
        created.append(conversation_id)
        return conversation_id

    yield _create
    for conversation_id in created:
        try:
            conversation_utils.delete_conversation(conversation_id)
        except Exception as e:
            logger.warning(f"Failed to delete conversation '{conversation_id}': {e}")


@pytest.fixture
def kb_search(
    assistant, assistant_utils, conversation_utils, kb_context, kb_conversation
):
    """Factory ``(datasource) -> search(query) -> search_kb output``.

    Creates one KB-search assistant over the datasource; every ``search`` call asks it the
    query in a new conversation.
    """

    def _for(datasource):
        kb_assistant = assistant(
            context=kb_context(datasource), system_prompt=KB_SEARCH_SYSTEM_PROMPT
        )

        def search(query: str) -> str:
            return search_kb_output(
                assistant_utils,
                conversation_utils,
                kb_assistant,
                kb_conversation(kb_assistant),
                query,
            )

        return search

    return _for


def search_kb_output(
    assistant_utils, conversation_utils, kb_assistant, conversation_id, query
) -> str:
    """Send the query in the conversation, check search_kb ran, return its saved tool output."""
    _, triggered_tools = assistant_utils.ask_assistant(
        kb_assistant,
        query,
        minimal_response=False,
        conversation_id=conversation_id,
        add_request_uuid=False,
    )
    assert_tool_triggered(Default.SEARCH_KB, triggered_tools)
    # Thought authors are display names: "search_kb_<index>" saved as "Search Kb <Index>"
    # (codemie agents/callbacks/utils/name_resolver.py:85, agent_streaming_callback.py:85).
    author = Default.SEARCH_KB.value.replace("_", " ")
    history = conversation_utils.get_conversation_by_id(conversation_id).history
    output = "\n".join(
        thought.message or ""
        for item in history
        for thought in item.thoughts or []
        if author in (thought.author_name or "").lower()
    )
    assert_that(
        output,
        contains_string(COVERAGE_KEY),
        "search_kb left its output, with Coverage lines, in the saved conversation",
    )
    return output


@pytest.mark.parametrize(
    "token_of",
    [
        pytest.param(lambda spec: spec.title_token, id="title"),
        pytest.param(lambda spec: spec.label_tokens[0], id="label"),
        pytest.param(lambda spec: spec.header_token, id="section header"),
    ],
)
@pytest.mark.xdist_group(name=METADATA_SEARCH_GROUP)
@pytest.mark.datasource
@pytest.mark.confluence
@pytest.mark.api
def test_search_confluence_datasource_finds_page_by_metadata_with_extra_words(
    kb_search,
    metadata_search_datasource,
    metadata_search_pages,
    token_of,
):
    # @case confluence-data-source-missed-search_TC_001
    # Grounding: search_kb output Coverage line "**Coverage:** <source>: ..." (codemie
    # search_kb.py:64, :305); source = base_url + _links.webui (langchain ConfluenceLoader).
    target = metadata_search_pages.short
    search = kb_search(metadata_search_datasource)

    output = search(kb_query(token_of(target.spec)))

    assert_that(
        output,
        contains_string(coverage_entry(target.url)),
        f"The target page is among the documents search_kb returned. "
        f"Returned sources: {coverage_lines(output)}",
    )


@pytest.mark.parametrize(
    "token_of",
    [
        pytest.param(lambda spec: spec.title_token, id="title"),
        pytest.param(lambda spec: spec.label_tokens[0], id="label"),
    ],
)
@pytest.mark.xdist_group(name=METADATA_SEARCH_GROUP)
@pytest.mark.datasource
@pytest.mark.confluence
@pytest.mark.api
def test_search_confluence_datasource_finds_long_page_by_metadata_with_extra_words(
    kb_search,
    metadata_search_datasource,
    metadata_search_pages,
    token_of,
):
    # @case confluence-data-source-missed-search_TC_001
    # Grounding: Coverage line "<count> of <total> parts included" (codemie search_kb.py:305).
    target = metadata_search_pages.long
    search = kb_search(metadata_search_datasource)

    output = search(kb_query(token_of(target.spec)))

    coverage = coverage_total_pattern(target.url).search(output)
    assert_that(
        coverage,
        is_not(none()),
        f"The long page is among the documents search_kb returned, with a verified total. "
        f"Returned sources: {coverage_lines(output)}",
    )
    assert_that(
        int(coverage.group(2)),
        greater_than(LONG_PAGE_MIN_TOTAL_PARTS),
        "The long page is indexed as more than 20 parts",
    )


@pytest.mark.xdist_group(name=METADATA_SEARCH_GROUP)
@pytest.mark.datasource
@pytest.mark.confluence
@pytest.mark.api
def test_search_confluence_datasource_finds_page_by_header_with_two_filler_pages(
    kb_search,
    two_filler_datasource,
    metadata_search_pages,
):
    """A section-header query with extra words finds the short page when two filler pages,
    whose bodies carry the extra words, share the datasource."""
    target = metadata_search_pages.short
    search = kb_search(two_filler_datasource)

    output = search(kb_query(target.spec.header_token))

    assert_that(
        output,
        contains_string(coverage_entry(target.url)),
        f"The target page is among the documents search_kb returned next to two filler "
        f"pages. Returned sources: {coverage_lines(output)}",
    )


@pytest.mark.parametrize(
    "token_of",
    [
        pytest.param(lambda spec: spec.title_token, id="title"),
        pytest.param(lambda spec: spec.label_tokens[0], id="label"),
    ],
)
@pytest.mark.xdist_group(name=METADATA_SEARCH_GROUP)
@pytest.mark.datasource
@pytest.mark.confluence
@pytest.mark.api
def test_search_confluence_datasource_finds_long_page_by_metadata_with_two_filler_pages(
    kb_search,
    two_filler_datasource,
    metadata_search_pages,
    token_of,
):
    """A title or label query with extra words finds the long page (excluded from LLM
    routing) when two filler pages, whose bodies carry the extra words, share the datasource."""
    target = metadata_search_pages.long
    search = kb_search(two_filler_datasource)

    output = search(kb_query(token_of(target.spec)))

    coverage = coverage_total_pattern(target.url).search(output)
    assert_that(
        coverage,
        is_not(none()),
        f"The long page is among the documents search_kb returned next to two filler "
        f"pages, with a verified total. Returned sources: {coverage_lines(output)}",
    )
    assert_that(
        int(coverage.group(2)),
        greater_than(LONG_PAGE_MIN_TOTAL_PARTS),
        "The long page is indexed as more than 20 parts",
    )


@pytest.mark.parametrize(
    "page_of, expected_total",
    [
        pytest.param(
            lambda pages: pages.routing_limit,
            ROUTING_MAX_PARTS,
            id="routed page",
        ),
        pytest.param(
            lambda pages: pages.over_routing_limit,
            ROUTING_MAX_PARTS + 1,
            id="page over routing limit",
        ),
    ],
)
@pytest.mark.xdist_group(name=METADATA_SEARCH_GROUP)
@pytest.mark.datasource
@pytest.mark.confluence
@pytest.mark.api
def test_search_confluence_datasource_finds_page_at_routing_boundary_by_title(
    kb_search,
    routing_boundary_datasource,
    metadata_search_pages,
    page_of,
    expected_total,
):
    """A title query with extra words finds a page of exactly 20 parts (the largest source
    routed to the LLM) and of exactly 21 parts (the smallest one excluded from routing)
    next to a filler page. The total check fails loudly if the page size drifts."""
    target = page_of(metadata_search_pages)
    search = kb_search(routing_boundary_datasource)

    output = search(kb_query(target.spec.title_token))

    coverage = coverage_total_pattern(target.url).search(output)
    assert_that(
        coverage,
        is_not(none()),
        f"The page is among the documents search_kb returned, with a verified total. "
        f"Returned sources: {coverage_lines(output)}",
    )
    assert_that(
        int(coverage.group(2)),
        equal_to(expected_total),
        f"The page is indexed as exactly {expected_total} parts; another total means the "
        f"test data no longer sits on the routing boundary",
    )


@pytest.mark.xdist_group(name=METADATA_SEARCH_GROUP)
@pytest.mark.datasource
@pytest.mark.confluence
@pytest.mark.api
def test_search_confluence_datasource_finds_page_by_label_title_and_header_after_full_reindex(
    datasource_utils,
    kb_search,
    reindex_datasource,
    metadata_search_pages,
):
    # @case confluence-data-source-missed-search_TC_002
    target = metadata_search_pages.short
    update_date_before = datasource_utils.get_datasource(
        reindex_datasource.id
    ).update_date

    datasource_utils.update_confluence_datasource(
        reindex_datasource.id, full_reindex=True, skip_reindex=False
    )
    # The datasource was COMPLETED before the update, so a COMPLETED status alone may be
    # stale: wait for the update date to move, then for indexing to complete again.
    datasource_utils.wait_for_update_date_change(
        reindex_datasource.id, initial_update_date=update_date_before
    )
    reindexed = datasource_utils.wait_for_indexing(reindex_datasource.id)
    assert_that(reindexed.status, equal_to(DataSourceStatus.COMPLETED))
    assert_that(
        reindexed.update_date,
        greater_than(update_date_before),
        "The full reindex updated the datasource",
    )

    search = kb_search(reindex_datasource)
    label_output = search(kb_query(target.spec.label_tokens[1]))
    assert_that(
        label_output,
        contains_string(coverage_entry(target.url)),
        "A label query finds the page after a full reindex",
    )

    title_output = search(kb_query(target.spec.title_token))
    assert_that(
        title_output,
        contains_string(coverage_entry(target.url)),
        "A title query finds the page after a full reindex",
    )

    # The header metadata is rebuilt by the full reindex too.
    header_output = search(kb_query(target.spec.header_token))
    assert_that(
        header_output,
        contains_string(coverage_entry(target.url)),
        f"A section-header query finds the page after a full reindex. "
        f"Returned sources: {coverage_lines(header_output)}",
    )
