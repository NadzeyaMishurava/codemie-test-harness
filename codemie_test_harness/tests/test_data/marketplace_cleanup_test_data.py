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

"""Test data for the marketplace Cleanup list tests."""

import math
from dataclasses import dataclass
from typing import Callable

# Creator the Cleanup table used to show for every assistant whose author it could not resolve.
SYSTEM_CREATOR = "System"

# Top-level keys of the Cleanup response.
CLEANUP_RESPONSE_KEYS = frozenset({"total", "page", "page_size", "items"})

# Keys of every Cleanup row; a row with no value carries the key with an explicit null.
CLEANUP_ITEM_KEYS = frozenset(
    {
        "id",
        "name",
        "creator",
        "categories",
        "unique_users_count",
        "unique_likes_count",
        "usage_tier",
        "bucket",
        "bucket_reason",
        "verdict_kind",
        "cleanup_reason",
        "canonical_id",
        "canonical_name",
        "canonical_users",
        "critical_count",
        "optional_count",
        "detail",
        "top_similar",
    }
)

# Customer-config declaration that holds the similarity thresholds of the audit (0-1 scale).
SIMILARITY_COMPONENT_ID = "marketplaceSimilarity"

# The PUT of the declaration is not partial: it must carry all four fields, or it answers 400.
SIMILARITY_FIELDS = (
    "criticalThreshold",
    "optionalThreshold",
    "reportThreshold",
    "shortlistSize",
)

# Values of ``similarity_verdict`` in the review detail of an assistant.
VERDICT_PASSED = "passed"
VERDICT_WARNING = "warning"
VERDICT_FAILED = "failed"


def threshold_text(value: float) -> str:
    """A threshold as the exact decimal string the setting takes (the shortest text that reads back as ``value``)."""
    return repr(float(value))


def at(score: float) -> float:
    return score


def just_above(score: float) -> float:
    """The next float above ``score``: the smallest threshold the score is still below."""
    return math.nextafter(score, 1.0)


def just_below(score: float) -> float:
    """The next float below ``score``: the largest threshold the score is already above."""
    return math.nextafter(score, 0.0)


def maximum(score: float) -> float:
    return 1.0


@dataclass(frozen=True)
class SimilarityThresholdRow:
    """Where the Critical and Optional thresholds sit relative to the observed score, and the verdict that gives."""

    critical: Callable[[float], float]
    optional: Callable[[float], float]
    verdict: str


# Critical is inclusive (score >= critical fails), then Optional (score >= optional warns).
# Adjacent rows expect different verdicts, so a read that still serves the previous row's
# thresholds (config cache lag) cannot satisfy the next row's poll.
SIMILARITY_THRESHOLD_ROWS = {
    "critical_at_score": SimilarityThresholdRow(at, just_below, VERDICT_FAILED),
    "critical_just_above_score": SimilarityThresholdRow(
        just_above, just_below, VERDICT_WARNING
    ),
    "optional_just_above_score": SimilarityThresholdRow(
        maximum, just_above, VERDICT_PASSED
    ),
    "optional_at_score": SimilarityThresholdRow(just_above, at, VERDICT_WARNING),
    "critical_below_score": SimilarityThresholdRow(
        just_below, just_below, VERDICT_FAILED
    ),
}
