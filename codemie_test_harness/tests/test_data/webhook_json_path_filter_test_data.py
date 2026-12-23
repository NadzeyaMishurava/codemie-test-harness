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

# Filter used when a test only needs a filter that the default delivery satisfies.
ROOT_PREDICATE_FILTER = "$[?(@.action=='opened')]"


def github_payload(**overrides):
    """Return a minimal GitHub pull_request delivery body, with top-level ``overrides``."""
    payload = {
        "action": "opened",
        "number": 1,
        "pull_request": {"id": 1, "title": "Test PR", "state": "open"},
        "repository": {"id": 1, "full_name": "group/test-project"},
    }
    payload.update(overrides)
    return payload


# (filter expression, payload the filter matches)
MATCHING_FILTER_CASES = [
    pytest.param("$.pull_request", github_payload(), id="existence-path"),
    pytest.param(ROOT_PREDICATE_FILTER, github_payload(), id="root-predicate"),
    pytest.param(
        "$.labels[?(@.name=='bug')]",
        github_payload(labels=[{"id": 1, "name": "bug"}, {"id": 2, "name": "docs"}]),
        id="array-predicate",
    ),
]

# (filter expression, payload the filter does not match)
NON_MATCHING_FILTER_CASES = [
    pytest.param(
        ROOT_PREDICATE_FILTER, github_payload(action="closed"), id="root-predicate"
    ),
    pytest.param(
        "$.labels[?(@.name=='bug')]",
        github_payload(labels=[{"id": 2, "name": "docs"}]),
        id="array-predicate",
    ),
]

# (filter expression, payload) where the filter never matches although the payload looks matching:
# jsonpath-ng does not support a predicate on an object-valued field.
OBJECT_FIELD_PREDICATE_FILTER = "$.pull_request[?(@.draft==false)]"

# Existence-only matching: `$.draft` matches a payload whose draft is false.
EXISTENCE_FILTER = "$.draft"

UNCOMPILABLE_FILTERS = [
    pytest.param("$[?(unterminated", id="uncompilable-expression"),
    pytest.param("$[?(@.title =~ 'fix.*')]", id="regex-operator"),
]
