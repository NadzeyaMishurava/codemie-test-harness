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

"""CLI session data for the CLI Insights tab, sent the way the CLI sends it.

The tab reads two metric documents the CLI posts to ``POST /v1/metrics``:
``codemie_cli_session_total`` (sessions, status, duration) and ``codemie_cli_tool_usage_total``
(prompts, lines, files, tools, model). With the ``X-CodeMie-Client`` header the backend keeps the
metric name as sent and stores the header as the Coding Agent. The repository, branch and project
headers become the documents' repository, branch and project. The user is the caller.
"""

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from urllib.parse import quote
from uuid import uuid4


from codemie_test_harness.tests.test_data.analytics_insights_test_data import (
    CLI_VERSION_HEADER,
    CLI_VERSION_HEADER_VALUE,
)

SESSION_METRIC = "codemie_cli_session_total"
TOOL_USAGE_METRIC = "codemie_cli_tool_usage_total"
CLIENT_HEADER = "X-CodeMie-Client"
REPOSITORY_HEADER = "X-CodeMie-Repository"
BRANCH_HEADER = "X-CodeMie-Branch"
PROJECT_HEADER = "X-CodeMie-Project"
# Statuses whose session duration enters Avg Session.
COMPLETED_STATUSES = ("completed", "failed", "interrupted")
# Clients the repositories table of the user detail shows as "CLI".
CLI_CLIENT_LABELS = frozenset(
    {"CLI", "codemie-daemon", "codemie-claude", "codemie-claude-acp", "codemie-code"}
)
# Session Depth buckets by prompts per session, in the order the page lists them.
SESSION_DEPTH_BUCKETS = (
    ("1", 0, 1),
    ("2-5", 2, 5),
    ("6-10", 6, 10),
    ("11-20", 11, 20),
    ("21-50", 21, 50),
    ("51-100", 51, 100),
    ("100+", 101, None),
)


@dataclass(frozen=True)
class CliInsightsSession:
    """One CLI session as the Insights tab sees it."""

    client: str = "codemie-claude"
    project: str | None = None
    repository: str | None = None
    branch: str | None = None
    status: str = "completed"
    duration_ms: int = 60_000
    prompts: int = 1
    lines_added: int = 0
    lines_removed: int = 0
    files_created: int = 0
    files_modified: int = 0
    files_deleted: int = 0
    tools: dict[str, int] = field(default_factory=dict)
    model: str | None = None
    session_id: str = field(default_factory=lambda: str(uuid4()))
    sent_at: datetime | None = None

    @property
    def tool_calls(self) -> int:
        """Tool calls of the session: the sum of its tool counts."""
        return sum(self.tools.values())

    def session_attributes(self) -> dict:
        """Attributes of the ``codemie_cli_session_total`` document."""
        return {
            "session_id": self.session_id,
            "status": self.status,
            "session_duration_ms": self.duration_ms,
        }

    def tool_usage_attributes(self) -> dict:
        """Attributes of the ``codemie_cli_tool_usage_total`` document."""
        attributes = {
            "session_id": self.session_id,
            "total_user_prompts": self.prompts,
            "total_tool_calls": self.tool_calls,
            "total_lines_added": self.lines_added,
            "total_lines_removed": self.lines_removed,
            "files_created": self.files_created,
            "files_modified": self.files_modified,
            "files_deleted": self.files_deleted,
            "tool_names": list(self.tools),
            "tool_counts": dict(self.tools),
        }
        if self.model:
            attributes["llm_model"] = self.model
        return attributes


def post_cli_metric(
    client,
    name: str,
    attributes: dict,
    *,
    project: str | None = None,
    repository: str | None = None,
    branch: str | None = None,
    client_name: str = "codemie-claude",
) -> None:
    """Post one metric as the user of ``client``, with the headers the CLI sends."""
    headers = {CLIENT_HEADER: client_name, CLI_VERSION_HEADER: CLI_VERSION_HEADER_VALUE}
    for header, value in (
        (PROJECT_HEADER, project),
        (REPOSITORY_HEADER, repository),
        (BRANCH_HEADER, branch),
    ):
        if value:
            headers[header] = value
    answer = client.analytics.send_metric(name, attributes, headers=headers)
    if not answer.success:
        raise AssertionError(f"The backend did not accept the metric {name}: {answer}")


def ingest_cli_session(client, session: CliInsightsSession) -> CliInsightsSession:
    """Send the session and tool usage documents of ``session`` as the user of ``client``.

    Returns the session stamped with the UTC time it was sent at, which ``expected_cli_insights``
    uses for the active days.
    """
    for name, attributes in (
        (SESSION_METRIC, session.session_attributes()),
        (TOOL_USAGE_METRIC, session.tool_usage_attributes()),
    ):
        post_cli_metric(
            client,
            name,
            attributes,
            project=session.project,
            repository=session.repository,
            branch=session.branch,
            client_name=session.client,
        )
    return replace(session, sent_at=datetime.now(UTC))


# Tool-name fragments by kind, tried in this order (the backend classifies by substring) and the
# weight each kind adds to each intent.
TOOL_KINDS = (
    ("code", ("edit", "write", "notebookedit", "replace")),
    ("terminal", ("bash", "run_shell_command")),
    ("read", ("read", "grep", "glob", "find", "search", "webfetch", "websearch")),
    (
        "planning",
        ("task", "askuserquestion", "ask_user", "enterplanmode", "exitplanmode"),
    ),
    ("agents", ("agent", "skill")),
)
INTENT_WEIGHTS = {
    "Active Development": {"code": 1.4, "terminal": 0.8},
    "Code Exploration": {"read": 1.2, "other": 0.2},
    "Planning Architecture": {"planning": 1.5, "agents": 0.5},
    "Advanced Integrations": {"agents": 1.3, "terminal": 0.3},
    "Debugging Loops": {"terminal": 0.9, "read": 0.6},
}


def _tool_kind(name: str) -> str:
    lowered = name.lower()
    for kind, fragments in TOOL_KINDS:
        if any(fragment in lowered for fragment in fragments):
            return kind
    return "other"


def expected_workflow_intent(tools: dict[str, int]) -> tuple[str, float]:
    """The primary intent of the dialog and its signal strength (a share, 0 to 1) for the tool
    usage counts: the largest weighted score over the sum of all scores; 'Unknown' without tools."""
    kinds = Counter()
    for name, count in tools.items():
        kinds[_tool_kind(name)] += count
    scores = {
        intent: sum(weight * kinds[kind] for kind, weight in weights.items())
        for intent, weights in INTENT_WEIGHTS.items()
    }
    total = sum(scores.values())
    if not total:
        return "Unknown", 0.0
    intent = max(scores, key=scores.get)
    return intent, round(scores[intent] / total, 4)


def _depth_bucket(prompts: int) -> str:
    for label, low, high in SESSION_DEPTH_BUCKETS:
        if prompts >= low and (high is None or prompts <= high):
            return label
    return SESSION_DEPTH_BUCKETS[0][0]


def expected_cli_insights(sessions: list[CliInsightsSession]) -> dict:
    """What the CLI Insights endpoints must report for the sessions of one user.

    Keys: ``sessions``, ``repositories``, ``projects``, ``lines_added``, ``lines_removed``,
    ``net_lines``, ``tools`` (usage counts, the user detail), ``tool_sessions`` (documents per
    tool, Most Used Tools), ``agents``, ``models`` (documents per model, Requests by Model),
    ``session_depth`` (sessions per bucket), ``activity_total`` (weekday and hour totals),
    ``repository_rows`` and ``key_metrics`` (the user detail cards).
    """
    prompts_by_session = Counter()
    for session in sessions:
        prompts_by_session[session.session_id] += session.prompts
    depth = dict.fromkeys((label for label, _, _ in SESSION_DEPTH_BUCKETS), 0)
    for prompts in prompts_by_session.values():
        depth[_depth_bucket(prompts)] += 1

    tools = Counter()
    tool_sessions = Counter()
    for session in sessions:
        tools.update(session.tools)
        tool_sessions.update(session.tools.keys())

    repository_rows: dict[tuple[str, str, str], dict] = {}
    for session in sessions:
        if not session.repository:
            continue
        client = "CLI" if session.client in CLI_CLIENT_LABELS else session.client
        key = (session.repository, session.branch or "", client)
        row = repository_rows.setdefault(
            key,
            {
                "repository": session.repository,
                "branch": session.branch or "",
                "client": client,
                "session_ids": set(),
                "net_lines": 0,
            },
        )
        row["session_ids"].add(session.session_id)
        row["net_lines"] += session.lines_added - session.lines_removed

    lines_added = sum(s.lines_added for s in sessions)
    lines_removed = sum(s.lines_removed for s in sessions)
    session_count = len({s.session_id for s in sessions})
    prompts = sum(s.prompts for s in sessions)
    completed = [s.duration_ms for s in sessions if s.status in COMPLETED_STATUSES]
    days = {(s.sent_at or datetime.now(UTC)).date() for s in sessions}

    return {
        "sessions": session_count,
        "repositories": len({s.repository for s in sessions if s.repository}),
        "projects": len({s.project for s in sessions if s.project}),
        "lines_added": lines_added,
        "lines_removed": lines_removed,
        "net_lines": lines_added - lines_removed,
        "tools": dict(tools),
        "intent": expected_workflow_intent(dict(tools)),
        "tool_sessions": dict(tool_sessions),
        "agents": dict(Counter(s.client for s in sessions)),
        "models": dict(Counter(s.model for s in sessions if s.model)),
        "session_depth": depth,
        "activity_total": len(sessions),
        "repository_rows": [
            {
                "repository": row["repository"],
                "branch": row["branch"],
                "client": row["client"],
                "sessions": len(row["session_ids"]),
                "net_lines": row["net_lines"],
            }
            for row in repository_rows.values()
        ],
        "key_metrics": {
            "sessions": session_count,
            "prompts": prompts,
            "commands": sum(s.tool_calls for s in sessions),
            "net_lines": lines_added - lines_removed,
            "files_created": sum(s.files_created for s in sessions),
            "files_modified": sum(s.files_modified for s in sessions),
            "files_deleted": sum(s.files_deleted for s in sessions),
            "active_days": len(days),
            "avg_session_duration_min": (
                round(sum(completed) / len(completed) / 60000, 2) if completed else 0.0
            ),
            "prompts_per_session": (
                round(prompts / session_count, 2) if session_count else 0.0
            ),
        },
    }


# ── The shared data of the CLI Insights session tests ─────────────────────────

WORLD_REPOSITORY_ONE = "autotest-org/cli-insights-one"
WORLD_REPOSITORY_TWO = "autotest-org/cli-insights-two"


@dataclass(frozen=True)
class CliInsightsWorld:
    """Two fresh users that sent CLI sessions to one project: what the session tests read.

    ``sessions`` maps ``first`` and ``second`` to the sessions of that user, stamped with the
    time they were sent. The first user has three sessions that land in different Session Depth
    buckets, in two repositories (one without a branch), with two clients, two tools and two
    models of the stand; the second user has one.
    """

    project: str
    users: dict
    sessions: dict[str, list[CliInsightsSession]]


def world_sessions(
    project: str, models: tuple[str, str]
) -> dict[str, list[CliInsightsSession]]:
    """The sessions of the two users of the world, not sent yet, on two models of the stand."""
    model_one, model_two = models
    return {
        "first": [
            CliInsightsSession(
                client="codemie-claude",
                project=project,
                repository=WORLD_REPOSITORY_ONE,
                branch="main",
                prompts=1,
                lines_added=10,
                lines_removed=2,
                files_created=1,
                files_modified=2,
                tools={"read": 3, "bash": 2},
                model=model_one,
                duration_ms=60_000,
            ),
            CliInsightsSession(
                client="codemie-claude",
                project=project,
                repository=WORLD_REPOSITORY_ONE,
                branch="feature",
                prompts=3,
                lines_added=5,
                lines_removed=5,
                files_modified=1,
                tools={"read": 1, "edit": 4},
                model=model_one,
                duration_ms=180_000,
            ),
            CliInsightsSession(
                client="codemie-pi",
                project=project,
                repository=WORLD_REPOSITORY_TWO,
                status="failed",
                prompts=12,
                lines_added=20,
                lines_removed=3,
                tools={"bash": 6},
                model=model_two,
                duration_ms=120_000,
            ),
        ],
        "second": [
            CliInsightsSession(
                client="codemie-claude",
                project=project,
                repository=WORLD_REPOSITORY_ONE,
                branch="main",
                prompts=2,
                lines_added=7,
                lines_removed=1,
                tools={"read": 2},
                model=model_one,
                duration_ms=90_000,
            ),
        ],
    }


def seed_cli_insights_world(
    users: dict, project: str, models: tuple[str, str]
) -> CliInsightsWorld:
    """Send the sessions of the world, each as its own user; the rollup is not awaited."""
    sent = {
        role: [ingest_cli_session(users[role].client, s) for s in sessions]
        for role, sessions in world_sessions(project, models).items()
    }
    return CliInsightsWorld(project, users, sent)


class KnownDefectSymptom(AssertionError):
    """The exact symptom of a known defect, raised by a test when it sees the known wrong value.

    The test carries ``@pytest.mark.xfail(raises=KnownDefectSymptom, strict=True, reason=...)``,
    so only this symptom is an expected failure, any other failure stays a real failure, and a
    fixed defect is reported as an unexpected pass.
    """


def cli_session_proxy_headers(session: CliInsightsSession, model: str) -> dict:
    """The headers the CLI adds to a proxy request of ``session``, beyond the two that make it a
    CLI request: the client (the coding agent), the session and request ids, the model and the
    repository and branch of the session."""
    headers = {
        "X-CodeMie-Client": session.client,
        "X-CodeMie-Session-ID": session.session_id,
        "X-CodeMie-Request-ID": str(uuid4()),
        "X-CodeMie-CLI-Model": model,
    }
    if session.repository:
        headers["X-CodeMie-Repository"] = quote(session.repository, safe="")
    if session.branch:
        headers["X-CodeMie-Branch"] = quote(session.branch, safe="")
    return headers
