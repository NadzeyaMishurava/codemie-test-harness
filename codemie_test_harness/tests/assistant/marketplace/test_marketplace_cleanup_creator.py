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

"""API tests for the Creator column of the marketplace Cleanup list.

``GET /v1/marketplace-management/entities/assistants/cleanup`` reads the latest finished
audit run and lists only published assistants. A row's ``creator`` is the latest submitter's
display name (the Review queue's ``submitted_by``), else the author's display name; it is
never the generic "System".

The review detail of an assistant (``GET .../entities/assistants/{id}``) carries the Similarity
check of the latest audit: ``similarity_verdict`` follows the score of the top match against the
effective ``marketplaceSimilarity`` thresholds, read per request.

A module-scoped fixture publishes the Creator checks' assistants and runs one audit after
them; a second one publishes the similar pair and runs its own audit for the Similarity check
only. Each audit (minutes long, one active per deployment) is paid once per module. The tests pin to
one xdist worker for the same reason (``--dist=loadgroup``, see strategy.md).
"""

import time
from dataclasses import dataclass

import pytest
from codemie_sdk.models.assistant import (
    Context,
    ContextType,
    ToolDetails,
    ToolKitDetails,
)
from codemie_sdk.models.marketplace_management import (
    MarketplaceAuditRunStatus,
    MarketplaceCleanupBucket,
)
from hamcrest import (
    assert_that,
    equal_to,
    greater_than,
    has_item,
    has_length,
    is_,
    is_not,
    less_than,
    not_none,
)

from codemie_test_harness.tests.test_data.marketplace_approval_gate_test_data import (
    build_marketplace_submission,
)
from codemie_test_harness.tests.enums.tools import AgentWorkspaceTool, Toolkit
from codemie_test_harness.tests.test_data.marketplace_cleanup_test_data import (
    CLEANUP_ITEM_KEYS,
    CLEANUP_RESPONSE_KEYS,
    SIMILARITY_COMPONENT_ID,
    SIMILARITY_FIELDS,
    SIMILARITY_THRESHOLD_ROWS,
    SYSTEM_CREATOR,
    VERDICT_FAILED,
    VERDICT_PASSED,
    SimilarityThresholdRow,
    just_below,
    maximum,
    threshold_text,
)
from codemie_test_harness.tests.test_data.file_test_data import file_test_data
from codemie_test_harness.tests.utils.base_utils import get_random_name, poll_until
from codemie_test_harness.tests.utils.constants import FILES_PATH
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver
from codemie_test_harness.tests.utils.logger_util import setup_logger
from codemie_test_harness.tests.utils.marketplace_management_utils import (
    CLEANUP_PAGE_SIZE,
    delete_submitter_assistant,
    poll_marketplace_listing,
)

logger = setup_logger(__name__)

pytestmark = pytest.mark.skipif(
    EnvironmentResolver.is_production(),
    reason="publishes to the live marketplace and replaces the latest finished audit run, "
    "which production treats as read-only",
)


@dataclass
class CleanupAudit:
    """What the module's published assistants and the audit run after them look like."""

    approved_id: str
    approved_name: str
    submitter_name: str
    queue_submitted_by: str
    admin_published_id: str
    admin_name: str | None


@dataclass
class SimilarityMatch:
    """An audited assistant with a similar match, and the raw score the audit stored for it."""

    assistant_id: str
    assistant_name: str
    score: float


def _assert_audit_succeeded(audit) -> None:
    """The audit run finished, without an error, SUCCEEDED and not degraded."""
    assert_that(audit.is_running, equal_to(False), "the audit run must have finished")
    assert_that(
        audit.error,
        equal_to(None),
        f"the audit run must end without an error (status {audit.status})",
    )
    assert_that(
        audit.status,
        equal_to(MarketplaceAuditRunStatus.SUCCEEDED),
        f"the audit run must complete (degraded_reason: {audit.degraded_reason})",
    )
    assert_that(
        audit.degraded,
        equal_to(False),
        f"the audit run must not be degraded (degraded_reason: {audit.degraded_reason})",
    )


def _delete_admin_assistants(client, assistants: list) -> None:
    """Delete assistants the admin created, logging each failure.

    The admin client deletes them directly: the submitter would get a 401 for a non-owner
    assistant.
    """
    for assistant in assistants:
        try:
            client.assistants.delete(assistant.id)
        except Exception as e:
            logger.error(f"Failed to delete assistant {assistant.id}: {e}")


@pytest.fixture(scope="module")
def cleanup_audit(
    client,
    default_llm,
    assistant_utils,
    marketplace_submitter,
    marketplace_management_utils,
    marketplace_core_gates,
):
    """Two published assistants, then one audit run that started after both were published.

    The submitter's assistant is read in the Review queue, then approved by the admin (it
    has a submission record). The admin publishes the other one directly, which skips the
    queue (no submission record, so its creator comes from the author's name).
    """
    submitted = marketplace_submitter.create_assistant(
        build_marketplace_submission(marketplace_core_gates)
    )
    admin_submission = build_marketplace_submission(marketplace_core_gates)
    admin_assistant = None
    try:
        marketplace_submitter.submit_for_review(submitted)
        queued = [
            row
            for row in marketplace_management_utils.list_all_pending()
            if row.assistant_id == submitted.id
        ]
        assert_that(
            queued,
            has_length(1),
            "the submitted assistant must be listed once in the Review queue",
        )
        assert_that(
            bool(queued[0].submitted_by),
            equal_to(True),
            "the Review queue entry must carry submitted_by",
        )
        version = marketplace_management_utils.get_detail(
            submitted.id
        ).marketplace_version
        marketplace_management_utils.approve(submitted.id, expected_version=version)
        listed = poll_marketplace_listing(assistant_utils, submitted.id, listed=True)
        assert_that(
            listed,
            has_item(submitted.id),
            "the approved assistant did not appear in the marketplace listing in time",
        )

        admin_assistant = assistant_utils.create_assistant(
            llm_model_type=default_llm.base_name,
            assistant_name=admin_submission.name,
            description=admin_submission.description,
            system_prompt=admin_submission.system_prompt,
        )
        assistant_utils.publish_assistant_to_marketplace(
            admin_assistant.id,
            categories=admin_submission.categories,
            ignore_recommendations=True,
        )
        admin_listed = poll_marketplace_listing(
            assistant_utils, admin_assistant.id, listed=True
        )
        assert_that(
            admin_listed,
            has_item(admin_assistant.id),
            "the admin-published assistant did not appear in the marketplace listing in time",
        )

        _assert_audit_succeeded(marketplace_management_utils.run_audit())
        yield CleanupAudit(
            approved_id=submitted.id,
            approved_name=submitted.name,
            submitter_name=marketplace_submitter.display_name,
            queue_submitted_by=queued[0].submitted_by,
            admin_published_id=admin_assistant.id,
            admin_name=client.users.about_me().name,
        )
    finally:
        delete_submitter_assistant(marketplace_submitter, client, submitted.id)
        _delete_admin_assistants(client, [admin_assistant] if admin_assistant else [])


@pytest.fixture(scope="module")
def similar_pair_audit(
    client,
    default_llm,
    assistant_utils,
    datasource_utils,
    skill_utils,
    default_embedding_llm,
    marketplace_management_utils,
    marketplace_core_gates,
    customer_config_utils,
    similarity_setting,
):
    """A published similar pair, then one audit run that started after both were published.

    Before the audit, the reporting cutoff is lowered so that the pair is reported. The
    ``similarity_setting`` fixture snapshots the original setting first and restores it at teardown.

    The admin publishes two assistants with the same toolkit, datasource, skill and
    categories and different names (see ``_publish_similar_pair``). Yields their ids.
    """
    similar_pair = []
    shared_datasource = None
    shared_skill = None
    try:
        shared_datasource = datasource_utils.create_file_datasource(
            name=get_random_name(),
            description="[Autotest] shared by the similar marketplace assistants",
            files=[str(FILES_PATH / file_test_data[2][0])],
            embeddings_model=default_embedding_llm.base_name,
        )
        shared_skill = skill_utils.create_skill()
        _publish_similar_pair(
            similar_pair,
            assistant_utils,
            skill_utils,
            default_llm,
            marketplace_core_gates,
            shared_datasource,
            shared_skill,
        )
        listed_pair = poll_marketplace_listing(
            assistant_utils, similar_pair[-1].id, listed=True
        )
        assert_that(
            listed_pair,
            has_item(similar_pair[-1].id),
            "the similar assistants did not appear in the marketplace listing in time",
        )

        customer_config_utils.save_setting(
            SIMILARITY_COMPONENT_ID,
            {**similarity_setting, "reportThreshold": threshold_text(0.0)},
        )
        # Let every pod drop a cached copy of the earlier setting before the audit reads it.
        time.sleep(SIMILARITY_CACHE_WINDOW)
        _assert_audit_succeeded(marketplace_management_utils.run_audit())
        yield [assistant.id for assistant in similar_pair]
    finally:
        _delete_admin_assistants(client, similar_pair)
        if shared_skill:
            try:
                skill_utils.delete_skill(shared_skill)
            except Exception as e:
                logger.error(f"Failed to delete skill {shared_skill.id}: {e}")
        if shared_datasource:
            datasource_utils.safe_delete_datasource(shared_datasource)


def _publish_similar_pair(
    pair: list,
    assistant_utils,
    skill_utils,
    default_llm,
    gates,
    datasource,
    skill,
) -> None:
    """Publish two assistants the audit scores as similar, appending each to ``pair`` as it exists.

    They share toolkit, datasource, skill and categories; only the names differ, so the
    structural score of the pair is at or above the report threshold and still below 1. The
    audit scores a pair from name, tools, MCP servers, skills, datasources and categories;
    description and system prompt do not count, so each assistant gets its own.
    """
    toolkits = [
        ToolKitDetails(
            toolkit=Toolkit.AGENT_WORKSPACE,
            tools=[ToolDetails(name=AgentWorkspaceTool.LIST_WORKSPACE_FILES)],
        )
    ]
    context = [Context(name=datasource.name, context_type=ContextType.KNOWLEDGE_BASE)]
    for _ in range(2):
        base = build_marketplace_submission(gates)
        created = assistant_utils.create_assistant(
            llm_model_type=default_llm.base_name,
            assistant_name=base.name,
            description=base.description,
            system_prompt=base.system_prompt,
            toolkits=toolkits,
            context=context,
        )
        pair.append(created)
        skill_utils.attach_skill_to_assistant(created.id, skill.id)
        assistant_utils.publish_assistant_to_marketplace(
            created.id, categories=base.categories, ignore_recommendations=True
        )


def _row_of(rows: list, assistant_id: str):
    """The one Cleanup row of an assistant."""
    matching = [row for row in rows if row.id == assistant_id]
    assert_that(
        matching,
        has_length(1),
        f"the Cleanup list must hold one row for assistant {assistant_id}",
    )
    return matching[0]


# @case marketplace-cleanup-queue-creator_TC_001
@pytest.mark.xdist_group(name="marketplace_cleanup_audit")
@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.api
def test_cleanup_row_of_approved_assistant_shows_submitter_display_name(
    cleanup_audit, marketplace_management_utils
):
    rows = marketplace_management_utils.list_all_cleanup(
        bucket=MarketplaceCleanupBucket.ALL
    )

    row = _row_of(rows, cleanup_audit.approved_id)

    assert_that(
        row.creator,
        equal_to(cleanup_audit.submitter_name),
        "the Cleanup creator of an approved assistant must be the submitter's display name",
    )
    assert_that(
        row.creator,
        is_not(SYSTEM_CREATOR),
        "the Cleanup creator must not be the generic System",
    )


# @case marketplace-cleanup-queue-creator_TC_001
@pytest.mark.xdist_group(name="marketplace_cleanup_audit")
@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.api
def test_cleanup_row_of_admin_published_assistant_shows_author_display_name(
    cleanup_audit, marketplace_management_utils
):
    assert_that(
        bool(cleanup_audit.admin_name),
        equal_to(True),
        "the admin profile must have a display name for the author fallback to be observable",
    )
    rows = marketplace_management_utils.list_all_cleanup(
        bucket=MarketplaceCleanupBucket.ALL
    )

    row = _row_of(rows, cleanup_audit.admin_published_id)

    assert_that(
        row.creator,
        equal_to(cleanup_audit.admin_name),
        "without a submission the Cleanup creator must be the author's display name",
    )
    assert_that(
        row.creator,
        is_not(SYSTEM_CREATOR),
        "the Cleanup creator must not be the generic System",
    )


# @case marketplace-cleanup-queue-creator_TC_002
@pytest.mark.xdist_group(name="marketplace_cleanup_audit")
@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.api
def test_cleanup_creator_equals_review_queue_submitted_by(
    cleanup_audit, marketplace_management_utils
):
    rows = marketplace_management_utils.list_all_cleanup(
        bucket=MarketplaceCleanupBucket.ALL
    )

    row = _row_of(rows, cleanup_audit.approved_id)

    assert_that(
        row.creator,
        equal_to(cleanup_audit.queue_submitted_by),
        "the Cleanup creator must equal the submitted_by the Review queue showed before approval",
    )


# @case marketplace-cleanup-queue-creator_TC_003
@pytest.mark.xdist_group(name="marketplace_cleanup_audit")
@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.api
def test_cleanup_response_keeps_envelope_and_item_keys(
    cleanup_audit, marketplace_management_utils
):
    response = marketplace_management_utils.get_cleanup(
        bucket=MarketplaceCleanupBucket.ALL, page_size=CLEANUP_PAGE_SIZE
    )

    assert_that(
        response.model_fields_set,
        equal_to(CLEANUP_RESPONSE_KEYS),
        "the Cleanup response must keep the {total, page, page_size, items} shape",
    )
    assert_that(
        {frozenset(row.model_fields_set) for row in response.items},
        equal_to({CLEANUP_ITEM_KEYS}),
        "every Cleanup row must keep the same key set",
    )


# @case marketplace-cleanup-queue-creator_TC_003
@pytest.mark.xdist_group(name="marketplace_cleanup_audit")
@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.api
def test_cleanup_q_filter_narrows_to_published_assistant(
    cleanup_audit, marketplace_management_utils
):
    response = marketplace_management_utils.get_cleanup(
        bucket=MarketplaceCleanupBucket.ALL, q=cleanup_audit.approved_name
    )

    assert_that(
        [row.id for row in response.items],
        equal_to([cleanup_audit.approved_id]),
        "the q filter must narrow the Cleanup list to the published assistant",
    )
    assert_that(response.total, equal_to(1), "total must count the filtered set")


@pytest.fixture(scope="module")
def similarity_setting(customer_config_utils, marketplace_management_utils):
    """The ``marketplaceSimilarity`` setting as it stands before any test changes it.

    Yields the four fields of its effective value. Teardown puts the setting back: an override
    that existed is saved again with its old value, one that did not is removed. The test
    assistants are already deleted by then (the similar pair fixture depends on this one), so
    teardown waits for the restored setting to take effect and refreshes the latest audit,
    which replaces the one stored under the temporary reporting cutoff.
    """
    declaration = customer_config_utils.get_declaration(SIMILARITY_COMPONENT_ID)
    overridden = bool(declaration["overridden"])
    value = declaration["value"]
    assert_that(
        set(SIMILARITY_FIELDS) <= set(value),
        equal_to(True),
        f"the effective {SIMILARITY_COMPONENT_ID} value must carry {SIMILARITY_FIELDS}, got {sorted(value)}",
    )
    effective = {name: value[name] for name in SIMILARITY_FIELDS}
    try:
        yield effective
    finally:
        if overridden:
            customer_config_utils.save_setting(SIMILARITY_COMPONENT_ID, effective)
        else:
            customer_config_utils.reset_setting(SIMILARITY_COMPONENT_ID)
        # Let every pod drop a cached copy of the temporary setting before the audit reads it.
        time.sleep(SIMILARITY_CACHE_WINDOW)
        _assert_audit_succeeded(marketplace_management_utils.run_audit())


@pytest.fixture(scope="module")
def similarity_match(similar_pair_audit, marketplace_management_utils):
    """An assistant of the similar pair that the audit gave a top match, with the raw score stored.

    The score is the ``top_similar.combined`` of its Cleanup row. The audit stored it, so no
    threshold change moves it.
    """
    matches = []
    for assistant_id in similar_pair_audit:
        name = marketplace_management_utils.get_detail(assistant_id).name
        rows = marketplace_management_utils.get_cleanup(
            bucket=MarketplaceCleanupBucket.ALL, q=name
        ).items
        row = _row_of(rows, assistant_id)
        if row.top_similar is not None:
            matches.append(
                SimilarityMatch(assistant_id, name, row.top_similar.combined)
            )
    assert_that(
        matches,
        is_not(has_length(0)),
        "the audit must report a top match for at least one assistant of the similar pair "
        "(shared toolkit, datasource, skill and categories); a pair below the report threshold "
        "is dropped",
    )
    match = matches[0]
    assert_that(
        match.score,
        greater_than(0.0),
        "the stored score of the top match must be a positive number",
    )
    assert_that(
        match.score,
        less_than(1.0),
        f"the pair scored {match.score!r}: it must score below 1 so that a threshold can sit "
        "just above the score; the two assistants must differ in name",
    )
    return match


# The customer-config cache keeps a read up to CUSTOMER_CONFIG_CACHE_TTL_SECONDS (60 s) behind a
# write on another pod; the poll outlasts that window.
SIMILARITY_POLL_TIMEOUT = 75
SIMILARITY_POLL_INTERVAL = 2
# Wait this long after writing the row's thresholds before accepting any verdict, so that no pod
# still serves an earlier row's cached thresholds.
SIMILARITY_CACHE_WINDOW = 60


def _save_thresholds_and_poll_verdict(
    critical: float,
    optional: float,
    verdict: str,
    similarity_match,
    similarity_setting,
    customer_config_utils,
    marketplace_management_utils,
    settle: float = 0,
):
    """Save the Critical and Optional thresholds, then read the detail until it shows ``verdict``.

    ``settle`` seconds are waited after the write and before the first read, so a pod serving
    thresholds cached from an earlier write cannot satisfy the poll.

    Returns the last detail read, whether or not it showed ``verdict``.
    """
    customer_config_utils.save_setting(
        SIMILARITY_COMPONENT_ID,
        {
            **similarity_setting,
            "criticalThreshold": threshold_text(critical),
            "optionalThreshold": threshold_text(optional),
        },
    )
    if settle:
        time.sleep(settle)
    return poll_until(
        lambda: marketplace_management_utils.get_detail(similarity_match.assistant_id),
        lambda read: read.similarity_verdict == verdict,
        timeout=SIMILARITY_POLL_TIMEOUT,
        interval=SIMILARITY_POLL_INTERVAL,
    )


def _observe_contrast_verdict(
    row: SimilarityThresholdRow,
    score: float,
    similarity_match,
    similarity_setting,
    customer_config_utils,
    marketplace_management_utils,
):
    """Make the detail show a verdict other than ``row.verdict`` before the row's thresholds are written.

    The detail does not echo the thresholds it used, so a read that still serves older thresholds
    could show the row's verdict by chance. After this contrast, a stale read can only show the
    contrast verdict. A row expecting passed contrasts with failed (both thresholds just below the
    score); any other row contrasts with passed (both thresholds at the maximum).
    """
    if row.verdict == VERDICT_PASSED:
        contrast_threshold, contrast_verdict = just_below(score), VERDICT_FAILED
    else:
        contrast_threshold, contrast_verdict = maximum(score), VERDICT_PASSED
    detail = _save_thresholds_and_poll_verdict(
        contrast_threshold,
        contrast_threshold,
        contrast_verdict,
        similarity_match,
        similarity_setting,
        customer_config_utils,
        marketplace_management_utils,
    )
    assert_that(
        detail.similarity_verdict,
        equal_to(contrast_verdict),
        f"the contrast verdict {contrast_verdict!r} (critical and optional {contrast_threshold!r} "
        f"for score {score!r}) was never observed within {SIMILARITY_POLL_TIMEOUT} s, so the "
        f"row's verdict {row.verdict!r} could not be told apart from a stale read",
    )


# @case marketplace-cleanup-queue-shows-similarity_TC_001
@pytest.mark.xdist_group(name="marketplace_cleanup_audit")
@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.parametrize(
    "row",
    list(SIMILARITY_THRESHOLD_ROWS.values()),
    ids=list(SIMILARITY_THRESHOLD_ROWS),
)
@pytest.mark.skipif(
    not EnvironmentResolver.is_preview(),
    reason="overrides the deployment-wide marketplaceSimilarity thresholds, which only the "
    "preview environment permits (destructive testing is not allowed elsewhere)",
)
@pytest.mark.api
def test_similarity_verdict_follows_score_against_effective_thresholds(
    row: SimilarityThresholdRow,
    similarity_match,
    similarity_setting,
    customer_config_utils,
    marketplace_management_utils,
):
    score = similarity_match.score
    _observe_contrast_verdict(
        row,
        score,
        similarity_match,
        similarity_setting,
        customer_config_utils,
        marketplace_management_utils,
    )

    critical, optional = row.critical(score), row.optional(score)
    detail = _save_thresholds_and_poll_verdict(
        critical,
        optional,
        row.verdict,
        similarity_match,
        similarity_setting,
        customer_config_utils,
        marketplace_management_utils,
        settle=SIMILARITY_CACHE_WINDOW,
    )

    for field in ("similarity_verdict", "similarity_failed"):
        assert_that(
            field in detail.model_fields_set,
            equal_to(True),
            f"the detail response must carry {field}; the SDK default is not a result",
        )
    assert_that(
        detail.similarity_verdict,
        equal_to(row.verdict),
        f"the verdict for score {score!r} with critical {critical!r} and optional "
        f"{optional!r} must follow the effective thresholds",
    )
    assert_that(
        detail.similarity_failed,
        is_(row.verdict == VERDICT_FAILED),
        "similarity_failed must be true exactly when the verdict is failed",
    )
    stored = _row_of(
        marketplace_management_utils.get_cleanup(
            bucket=MarketplaceCleanupBucket.ALL, q=similarity_match.assistant_name
        ).items,
        similarity_match.assistant_id,
    ).top_similar
    assert_that(stored, not_none(), "the Cleanup row must still carry its top match")
    assert_that(
        stored.combined,
        equal_to(score),
        "changing the thresholds must not change the stored score",
    )
