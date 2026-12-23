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

"""Test data for Git tools that take the repository on every call (no Code data source).

Links and expected texts are templates: the seeded repository and the server of the
selected Git integration are only known at run time (settings), so a test renders a
template with `GitLinks` instead of reading settings while this module is imported.
"""

from dataclasses import asdict, dataclass
from urllib.parse import urlparse

import pytest

from codemie_test_harness.tests.enums.tools import GitTool

MISSING_REPO_PATH = "autotest-no-such-group/autotest-no-such-repo"
UNCREATED_BRANCH = "autotest-branch-that-does-not-exist"
FILE_PATH = "src/main/java/testDirectory/AutotestPerCallFile.java"
FILE_CONTENT = "// autotest per-call file, never committed"


@dataclass(frozen=True)
class GitLinks:
    """Values a link or expected-text template may name: {server}, {host}, {hostname}, {repo}, {missing}, {branch}."""

    server: str
    host: str
    hostname: str
    repo: str
    missing: str
    branch: str = UNCREATED_BRANCH

    @classmethod
    def of(cls, server_url: str, repo_link: str) -> "GitLinks":
        parsed = urlparse(server_url)
        return cls(
            server=server_url,
            host=parsed.netloc.lower(),
            hostname=(parsed.hostname or "").lower(),
            repo=repo_link,
            missing=f"{server_url}/{MISSING_REPO_PATH}",
        )

    def render(self, template: str) -> str:
        return template.format(**asdict(self))


@dataclass(frozen=True)
class RejectedLink:
    """A `repo_link` a Git tool must refuse, the text the refusal carries and values it must not repeat."""

    link: str
    expected: str
    leaked: tuple = ()


@dataclass(frozen=True)
class FailedGitCall:
    """A Git tool call that fails, the text naming the failure and a text the failure must not carry."""

    tool: GitTool
    args: dict
    expected: str
    forbidden: tuple = ()


_FILE_ARGS = {
    "file_path": FILE_PATH,
    "file_contents": FILE_CONTENT,
    "commit_message": "autotest per-call file",
}

bad_repo_link_test_data = [
    pytest.param(RejectedLink("", "repo_link is required"), id="empty"),
    pytest.param(
        RejectedLink(
            "not-a-repository-url",
            "The repository link is not a repository URL. "
            "Use an https URL of a GitHub, GitLab or Bitbucket repository.",
        ),
        id="not_a_url",
    ),
    pytest.param(
        RejectedLink(
            "https://github.com/octocat/hello-world",
            "Repository host 'github.com' does not match the host of the Git integration "
            "selected on the Git toolkit ('{host}')",
        ),
        id="other_host",
    ),
    pytest.param(
        RejectedLink(
            "https://dev.azure.com/org/project/_git/repo",
            "Azure DevOps Repos still needs a Code data source.",
        ),
        id="azure_devops",
    ),
]

unsafe_repo_link_test_data = [
    pytest.param(
        RejectedLink(
            "https://user:secret-token@{host}/org/repo",
            "The repository URL must not contain credentials.",
            leaked=("secret-token",),
        ),
        id="credentials",
    ),
    pytest.param(
        RejectedLink(
            "https://{hostname}:notaport/org/repo",
            "The repository URL has an invalid port.",
        ),
        id="invalid_port",
    ),
    pytest.param(
        RejectedLink("{server}/org/../repo", "has an invalid path"),
        id="dot_dot_segment",
    ),
    pytest.param(
        RejectedLink("{server}/org/./repo", "has an invalid path"),
        id="dot_segment",
    ),
    pytest.param(
        RejectedLink("{server}/org\\repo", "has an invalid path"),
        id="backslash",
    ),
    pytest.param(
        RejectedLink(
            "{server}/org", "must include the repository owner and repository name"
        ),
        id="owner_only",
    ),
    pytest.param(
        RejectedLink(
            "https://user:secret-token@{host}/org/repo?access=query-secret#fragment-secret",
            "The repository URL must not contain credentials.",
            leaked=("secret-token", "query-secret", "fragment-secret"),
        ),
        id="credentials_query_fragment_not_echoed",
    ),
    pytest.param(
        RejectedLink(
            "{server}/org/../repo?access=query-secret#fragment-secret",
            "'{server}/org/../repo' has an invalid path",
            leaked=("query-secret", "fragment-secret"),
        ),
        id="query_fragment_not_echoed",
    ),
]

failed_git_call_test_data = [
    pytest.param(
        FailedGitCall(
            GitTool.LIST_BRANCHES_IN_REPO,
            {"repo_link": "{missing}"},
            "Cannot access repository '{missing}'",
            forbidden=("(branch",),
        ),
        id="missing_repo_list_branches_names_no_branch",
    ),
    pytest.param(
        FailedGitCall(
            GitTool.CREATE_FILE,
            {"repo_link": "{missing}", "branch": "{branch}", **_FILE_ARGS},
            "Cannot access repository '{missing}' (branch '{branch}')",
        ),
        id="missing_repo_create_file_names_branch",
    ),
    pytest.param(
        FailedGitCall(
            GitTool.CREATE_FILE,
            {"repo_link": "{repo}", **_FILE_ARGS},
            "branch is required",
        ),
        id="seeded_repo_create_file_without_branch",
    ),
]
