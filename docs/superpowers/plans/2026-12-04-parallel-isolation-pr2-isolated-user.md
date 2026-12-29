# Parallel isolation PR2: `isolated_user` and the user-scoped tests

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let 27 more test items run under `-n`: give every test that changes or reads per-user state of a shared account a fresh user of its own, and triage the two UI tests PR1 held back.

**Architecture:** A new module `codemie_test_harness/tests/utils/isolated_user.py` holds the `IsolatedUser` dataclass and the `isolated_user_session` context manager. The root `tests/conftest.py` wraps it in the module-scoped `isolated_user` fixture and two function-scoped factories, `isolated_assistant` and `isolated_workflow_with_virtual_assistant`. Tests that act as a user (chat, run workflows, delete "all my conversations", compare per-user analytics totals, create a datasource that resolves the caller's integrations) run as `isolated_user`. Tests where the shared harness admin stays the actor and only the *target* of a user-management call collides keep the actor and switch the target to the existing function-scoped `platform_user`. The budget `auditor` actor switches to the existing module-scoped fresh `verified_auditor_client`. Once a test touches only its own users, its `not_for_parallel_run` marker goes. The `pytest_collection_modifyitems` hook stays until PR4.

**Tech Stack:** pytest 8, pytest-xdist (`--dist=loadgroup`), pytest-playwright, `codemie-sdk-python`, Poetry.

**Spec:** `docs/superpowers/specs/2026-12-04-parallel-isolation-design.md` (sections "`isolated_user` fixture", "Delivery" item 2, "Verification", "Risks").

## Global Constraints

- The repository is public. Do not put a ticket key, internal host, personal e-mail, customer name or personal home path in any tracked file, commit message, branch name or PR text. Write every command relative to the repository root (or to `codemie_test_harness/tests` where a step says so), never as an absolute `/Users/...` path. Put temporary files under `"${TMPDIR:-/tmp}"`.
- Commit and PR title format: `<type>(test-harness): <subject>`. Every commit message ends with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Stage files by name. Never use `git add -A` or `git add .`. `poetry.lock` and `docs/codemie/` have unrelated local changes: never stage them.
- Run every command from the repository root, unless a step says otherwise.
- A collect-only run still runs the session cleanup against the stand configured in `codemie_test_harness/.env`. That stand must be a non-prod stand (the preview stand). Never print a value from `.env`.
- No prod runs.
- Do not reorder existing markers. Change only the lines this plan names.
- Line numbers refer to the file as it is before the task edits it. When one task changes several blocks of one file, locate each block by the text the step quotes (or apply the replacements bottom-up), because an earlier replacement shifts the lines below it.
- If a feature a test needs is disabled on the stand (Headroom, budgets, retrieval, CLI analytics, the marketplace), STOP and report it to the controller. Never skip, deselect or mark around it.
- A test that fails after its change keeps (or gets back) its `not_for_parallel_run` marker and is reported with its failure output. Never mark it `xfail` without the controller's decision.
- zsh: never put a file list in an unquoted string variable (zsh does not split it). Write the paths out, or use an array (`files=(a.py b.py)` then `"${files[@]}"`).
- Cleanup goes in fixture teardown, never at the end of a test body. New code follows `.ai-run/guides/testing/strategy.md`, "Code rules": SDK calls through `client.<service>` or a `*_utils` wrapper, no `os.getenv()`, every new `.py` file carries the licence header from `scripts/license_template.txt`.
- `isolated_user` calls `update_admin_user(is_admin=True)` as the harness account. A test that takes it, directly or through `isolated_assistant` / `isolated_workflow_with_virtual_assistant`, must never carry `prod_regression`.
- The `# @case <slug>_TC_<n>` comments and docstrings are ticket-free IDs: keep them as they are.

## Baseline counts

Measured on 2026-12-04 with `poetry run pytest --collect-only -q -n 2 <files>`, run from `codemie_test_harness/tests`:

| File set | Before | After this PR |
|---|---|---|
| `conversations/test_conversations_endpoints.py` (Task 1) | `21/22 tests collected (1 deselected)` | `22 tests collected` |
| `user/test_user_management.py user/test_platform_roles.py` (Task 2) | `22/28 tests collected (6 deselected)` | `28 tests collected` |
| `assistant/test_assistant_sharing.py` (Task 3) | `18/19 tests collected (1 deselected)` | `19 tests collected` |
| `analytics/test_headroom_analytics.py headroom/test_headroom_compression.py` (Task 4) | `6/13 tests collected (7 deselected)` | `13 tests collected` |
| `budgets/test_project_budget_member_override.py` (Task 5) | `20/28 tests collected (8 deselected)` | `28 tests collected` |
| `assistant/datasource/test_public_git_datasource.py` (Task 6) | `3/5 tests collected (2 deselected)` | `5 tests collected` |
| `ui/assistants/test_assistant_marketplace_clone.py` (Task 7) | `3/4 tests collected (1 deselected)` | `4 tests collected` once the controller decides an outcome; unchanged if the test keeps its marker |
| `ui/datasource/test_datasource_integration_refresh.py` (Task 8) | `no tests collected (1 deselected)` | `1 test collected` once the controller decides an outcome; unchanged if the test keeps its marker |

Repository-wide, `grep -rh "@pytest.mark.not_for_parallel_run" codemie_test_harness/tests --include='*.py' | wc -l` prints `94` before this PR and `78` after it (16 marker lines removed; the 8 budget items share one marker line).

---

### Task 1: Add `isolated_user` and run the delete-all-conversations test as it

`test_delete_all_conversations` calls `DELETE /v1/conversations` for the calling user. As the shared harness admin it deletes the conversations of every test that chats as that account on another worker. As `isolated_user` it deletes only its own.

**Files:**
- Create: `codemie_test_harness/tests/utils/isolated_user.py`
- Modify: `codemie_test_harness/tests/conftest.py`: import block at lines 172-176; insert fixtures after line 1410 (the end of `verified_auditor_client`)
- Modify: `codemie_test_harness/tests/conversations/test_conversations_endpoints.py:368-392` (`test_delete_all_conversations`)

**Interfaces:**
- Consumes: `new_logged_in_user(user_lifecycle, email, *, admin)`, `user_email(label)`, `UserLifecycleUtils` (`tests/utils/user_lifecycle_utils.py`); `UserUtils.update_admin_user(user_id, **kwargs)`, `UserUtils.wait_until_user_management_effective()`; `ProjectUtils.create_project(name, ...)`, `ProjectUtils.remove_all_project_integrations(project_name)`, `ProjectUtils.delete_project_cascade(project_name)`; `IntegrationUtils.list_integrations(setting_type, page=0, per_page=10, filters=None)`, `IntegrationUtils.delete_integration(integration)`; `AssistantUtils.create_assistant(**kwargs)`, `AssistantUtils.delete_assistant(assistant)`; session fixtures `keycloak_utils`, `user_utils`, `project_utils`, `default_llm`.
- Produces:
  - `IsolatedUser` (frozen dataclass): `client: CodeMieClient`, `user_id: str`, `email: str`, `project_a: str`, `project_b: str`, `assistant_utils: AssistantUtils`, `workflow_utils: WorkflowUtils`, `conversation_utils: ConversationUtils`, `analytics_utils: AnalyticsUtils`. PR3 adds `integration_utils: IntegrationUtils` and `datasource_utils: DataSourceUtils` (`tests/utils/datasource_utils.py`) when its default-integration tests need them.
  - `isolated_user_session(user_lifecycle: UserLifecycleUtils, admin_user_utils: UserUtils, admin_project_utils: ProjectUtils) -> Iterator[IsolatedUser]` (context manager).
  - Fixture `isolated_user` (module scope) -> `IsolatedUser`.
  - Fixture `isolated_assistant` (function scope) -> factory `(**create_assistant_kwargs) -> Assistant`, default `llm_model_type=default_llm.base_name`, `project_name=isolated_user.project_a`.
  - Teardown warnings start with `isolated_user teardown:`, so a run log can be grepped for them.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 conversations/test_conversations_endpoints.py 2>&1 | grep collected
```

Expected: `21/22 tests collected (1 deselected)`

- [ ] **Step 2: Create `codemie_test_harness/tests/utils/isolated_user.py`**

```python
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

"""A fresh platform admin with two projects of its own, for tests that act as a user.

A test that chats, runs workflows, deletes "all my conversations" or compares per-user
analytics totals changes or reads state that belongs to whoever runs it. As the shared
harness account it collides with every test that runs as that account on another xdist
worker; as an IsolatedUser it sees only its own traffic. isolated_user_session creates the
user and its projects, and removes them on leaving the block, also when the block raises.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

from codemie_sdk import CodeMieClient
from codemie_sdk.models.integration import IntegrationType

from codemie_test_harness.tests.utils.analytics_utils import AnalyticsUtils
from codemie_test_harness.tests.utils.assistant_utils import AssistantUtils
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.conversation_utils import ConversationUtils
from codemie_test_harness.tests.utils.integration_utils import IntegrationUtils
from codemie_test_harness.tests.utils.logger_util import setup_logger
from codemie_test_harness.tests.utils.project_utils import ProjectUtils
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    UserLifecycleUtils,
    new_logged_in_user,
    user_email,
)
from codemie_test_harness.tests.utils.user_utils import UserUtils
from codemie_test_harness.tests.utils.workflow_utils import WorkflowUtils

logger = setup_logger(__name__)

TEARDOWN = "isolated_user teardown"
PROJECT_COUNT = 2
INTEGRATIONS_PER_PAGE = 200


@dataclass(frozen=True)
class IsolatedUser:
    """A fresh platform admin and the helpers bound to its own client.

    project_a is the default project for anything a test creates; project_b is a second
    project of the same user, for "created in another project" cases.
    """

    client: CodeMieClient
    user_id: str
    email: str
    project_a: str
    project_b: str
    assistant_utils: AssistantUtils
    workflow_utils: WorkflowUtils
    conversation_utils: ConversationUtils
    analytics_utils: AnalyticsUtils


def _remove_integrations(user_client: CodeMieClient, projects: list[str]) -> None:
    """Delete the project integrations of each project, then the user's own integrations.

    delete_project_cascade leaves integrations behind, so they go first. User-scope
    integrations include the global ones (is_global=True). Runs as the user, who sees
    everything it created. A failure is logged, so the rest of the teardown still runs.
    """
    user_project_utils = ProjectUtils(user_client)
    for project in projects:
        try:
            user_project_utils.remove_all_project_integrations(project)
        except Exception as e:
            logger.warning(f"{TEARDOWN}: integrations of project {project}: {e}")
    integration_utils = IntegrationUtils(user_client)
    try:
        own_integrations = integration_utils.list_integrations(
            IntegrationType.USER, per_page=INTEGRATIONS_PER_PAGE
        )
    except Exception as e:
        logger.warning(f"{TEARDOWN}: listing user integrations: {e}")
        return
    for integration in own_integrations:
        try:
            integration_utils.delete_integration(integration)
        except Exception as e:
            logger.warning(f"{TEARDOWN}: user integration {integration.id}: {e}")


@contextmanager
def isolated_user_session(
    user_lifecycle: UserLifecycleUtils,
    admin_user_utils: UserUtils,
    admin_project_utils: ProjectUtils,
) -> Iterator[IsolatedUser]:
    """Create an IsolatedUser, yield it, then remove everything it owns and the user.

    The user is a platform admin built like admin_user in tests/conftest.py: created with
    the admin role, promoted by the harness admin (admin_user_utils), and yielded only once
    the role is active on every backend replica. It creates its two projects itself, so it
    is their creator and a member of both.

    Teardown order: the project integrations of each project, the user's own user-scope and
    global integrations, each project with everything scoped to it (as the harness admin,
    admin_project_utils), and last the user.
    """
    with new_logged_in_user(user_lifecycle, user_email("isolated"), admin=True) as user:
        admin_user_utils.update_admin_user(user.user_id, is_admin=True)
        UserUtils(user.client).wait_until_user_management_effective()
        user_project_utils = ProjectUtils(user.client)
        projects: list[str] = []
        try:
            for _ in range(PROJECT_COUNT):
                name = get_random_name()
                user_project_utils.create_project(name=name)
                projects.append(name)
            yield IsolatedUser(
                client=user.client,
                user_id=user.user_id,
                email=user.email,
                project_a=projects[0],
                project_b=projects[1],
                assistant_utils=AssistantUtils(user.client),
                workflow_utils=WorkflowUtils(user.client),
                conversation_utils=ConversationUtils(user.client),
                analytics_utils=AnalyticsUtils(user.client),
            )
        finally:
            _remove_integrations(user.client, projects)
            for project in projects:
                try:
                    admin_project_utils.delete_project_cascade(project)
                except Exception as e:
                    logger.warning(f"{TEARDOWN}: project {project}: {e}")
```

- [ ] **Step 3: Import it in `codemie_test_harness/tests/conftest.py`**

Replace

```python
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    get_user_lifecycle_utils,
    new_logged_in_user,
    user_email,
)
```

with

```python
from codemie_test_harness.tests.utils.user_lifecycle_utils import (
    get_user_lifecycle_utils,
    new_logged_in_user,
    user_email,
)
from codemie_test_harness.tests.utils.isolated_user import isolated_user_session
```

- [ ] **Step 4: Add the fixtures to `codemie_test_harness/tests/conftest.py`**

Insert after `verified_auditor_client` (after line 1410, `    return client`), keeping two blank lines on each side:

```python
@pytest.fixture(scope="module")
def isolated_user(keycloak_utils, user_utils, project_utils):
    """A fresh platform admin who created two projects of its own (tests/utils/isolated_user.py).

    For tests that act as a user and change or read that user's own state: chats, workflow
    runs, "delete all my conversations", per-user analytics totals. Shared by the tests of one
    module on one xdist worker; each worker that runs the module creates its own user. Grants
    a platform role through the harness account, so a test that takes it is never
    prod_regression.
    """
    with isolated_user_session(keycloak_utils, user_utils, project_utils) as user:
        yield user


@pytest.fixture
def isolated_assistant(isolated_user, default_llm):
    """Factory: an assistant of isolated_user; every one is deleted after the test.

    Takes the keyword arguments of AssistantUtils.create_assistant. The model defaults to
    default_llm and the project to isolated_user.project_a.
    """
    created = []

    def _create(**kwargs):
        kwargs.setdefault("llm_model_type", default_llm.base_name)
        kwargs.setdefault("project_name", isolated_user.project_a)
        created_assistant = isolated_user.assistant_utils.create_assistant(**kwargs)
        created.append(created_assistant)
        return created_assistant

    yield _create
    for created_assistant in created:
        try:
            isolated_user.assistant_utils.delete_assistant(created_assistant)
        except Exception as e:
            logger.warning(f"Failed to delete assistant {created_assistant.id}: {e}")
```

- [ ] **Step 5: Rewrite `test_delete_all_conversations`**

In `conversations/test_conversations_endpoints.py`, replace lines 368-392 (from `@pytest.mark.smoke` above `def test_delete_all_conversations` through `assert_that(conversations_after, has_length(0))`) with

```python
@pytest.mark.smoke
@pytest.mark.assistant
@pytest.mark.conversations
@pytest.mark.api
def test_delete_all_conversations(isolated_user, isolated_assistant):
    """Test deleting all conversations for the current user.

    Runs as isolated_user: delete-all removes every conversation of the calling user, so as
    the shared harness account it would delete the conversations of parallel tests.
    """
    # Create multiple conversations
    assistant1 = isolated_assistant()
    assistant2 = isolated_assistant()

    isolated_user.assistant_utils.ask_assistant(
        assistant1, f"prompt1 {get_random_name()}"
    )
    isolated_user.assistant_utils.ask_assistant(
        assistant2, f"prompt2 {get_random_name()}"
    )

    # Verify conversations exist
    conversations_before = isolated_user.conversation_utils.list_conversations()
    assert_that(conversations_before, has_length(greater_than_or_equal_to(2)))

    # Delete all conversations
    result = isolated_user.conversation_utils.delete_all_conversations()
    assert_that(result, has_property("message"))

    # Verify all conversations are deleted
    conversations_after = isolated_user.conversation_utils.list_conversations()
    assert_that(conversations_after, has_length(0))
```

- [ ] **Step 6: Check the count, lint and the licence header**

From `codemie_test_harness/tests`, run the Step 1 command again. Expected: `22 tests collected`, with no `deselected`.

From the repository root:

```bash
poetry run ruff check . && poetry run ruff format --check . && make license-check
```

Expected: `All checks passed!`, no file would be reformatted, and `make license-check` exits 0.

- [ ] **Step 7: Run on the non-prod stand, in parallel with the tests that chat as the shared admin**

The other tests in the file chat and read conversations as the shared harness admin. Before this change, delete-all could remove their conversations mid-test. Run the whole file 3 times, from the repository root:

```bash
for i in 1 2 3; do
  poetry run pytest -n 4 --dist=loadgroup --reruns 0 \
    codemie_test_harness/tests/conversations/test_conversations_endpoints.py || break
done
```

Expected: 3 runs with no failures.

Then once sequentially. The live log (`log_cli = true` in `codemie_test_harness/pytest.ini`) shows the teardown warnings:

```bash
poetry run pytest --reruns 0 \
  "codemie_test_harness/tests/conversations/test_conversations_endpoints.py::test_delete_all_conversations" \
  2>&1 | tee "${TMPDIR:-/tmp}/pr2-task1.log" | tail -3
grep -E "isolated_user teardown|Failed to delete user" "${TMPDIR:-/tmp}/pr2-task1.log"
```

Expected: `1 passed`, and the grep prints nothing. If `wait_until_user_management_effective` raises `TimeoutError`, stop and report: the role did not propagate within 120 s.

- [ ] **Step 8: Commit**

```bash
git add codemie_test_harness/tests/utils/isolated_user.py codemie_test_harness/tests/conftest.py codemie_test_harness/tests/conversations/test_conversations_endpoints.py
git commit -m "test(test-harness): add isolated_user and delete all conversations as it

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Point the user-management and platform-role tests at a fresh target user

These six tests do not need `isolated_user`. The harness admin stays the actor (the tests check what an admin, or the default user, may do). What collides is the target: they rename the shared admin, add it to and remove it from projects, or aim the denied update and deactivate calls at it. The existing function-scoped `platform_user` becomes the target.

**Files** (relative to `codemie_test_harness/tests/`):
- Modify: `user/conftest.py:42-50` (`updated_user`), `:61-66` (`temp_project_with_me`, renamed `temp_project_with_member`)
- Modify: `user/test_user_management.py:159-170`, `:192-213`, `:319-361`
- Modify: `user/test_platform_roles.py:33-60`

**Interfaces:**
- Consumes: `platform_user` (`LoggedInUser`: `.email`, `.password`, `.user_id`, `.client`), `temp_project`, `user_utils`, `default_user_utils`.
- Produces: `updated_user` -> `(user_id, new_name, CodeMieUserDetail)` of a fresh `platform_user`; `temp_project_with_member` -> `(LoggedInUser, project_name)`. `temp_project_with_me` is removed; nothing else uses it.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 user/test_user_management.py user/test_platform_roles.py 2>&1 | grep collected
```

Expected: `22/28 tests collected (6 deselected)`

- [ ] **Step 2: Rewrite the two fixtures in `user/conftest.py`**

Replace

```python
@pytest.fixture
def updated_user(user_utils):
    me = user_utils.get_about_me()
    original_name = me.name
    new_name = get_random_name()
    updated = user_utils.update_admin_user(me.user_id, name=new_name)
    yield me.user_id, new_name, updated
    if original_name is not None:
        user_utils.update_admin_user(me.user_id, name=original_name)
```

with

```python
@pytest.fixture
def updated_user(user_utils, platform_user):
    """(user_id, new_name, updated detail) of a fresh platform_user the harness admin renamed.

    Not the harness admin itself: renaming the shared account races every test that reads
    its name on another xdist worker.
    """
    new_name = get_random_name()
    updated = user_utils.update_admin_user(platform_user.user_id, name=new_name)
    return platform_user.user_id, new_name, updated
```

Replace

```python
@pytest.fixture
def temp_project_with_me(user_utils, temp_project):
    me = user_utils.get_about_me()
    user_utils.assign_user_to_project(me.user_id, temp_project)
    yield me, temp_project
    user_utils.remove_user_from_project(me.user_id, temp_project)
```

with

```python
@pytest.fixture
def temp_project_with_member(user_utils, platform_user, temp_project):
    """(platform_user, temp_project), with the fresh platform_user a member of the project.

    temp_project is set up after platform_user, so its teardown (which removes every member
    of the admin-created project, then deletes it) runs before the user is deleted.
    """
    user_utils.assign_user_to_project(platform_user.user_id, temp_project)
    return platform_user, temp_project
```

- [ ] **Step 3: Rewrite the four tests in `user/test_user_management.py`**

Apply the three replacements of this step bottom-up (lines 319-361 first, then 192-213, then 159-170), so the line numbers stay valid.

Replace lines 159-170 with

```python
@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_update_admin_user_name_persists(updated_user):
    _, new_name, updated = updated_user

    assert_that(
        updated.name,
        equal_to(new_name),
        "Updated name should be reflected in user details",
    )
```

Replace lines 192-213 with

```python
@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_assign_and_remove_user_from_project(user_utils, platform_user, temp_project):
    user_id = platform_user.user_id

    user_utils.assign_user_to_project(user_id, temp_project)
    project_names_after_assign = user_utils.get_user_project_names(user_id)
    assert_that(
        project_names_after_assign,
        has_item(temp_project),
        "User should be assigned to the project",
    )

    user_utils.remove_user_from_project(user_id, temp_project)
    project_names_after_remove = user_utils.get_user_project_names(user_id)
    assert_that(
        project_names_after_remove,
        not_(has_item(temp_project)),
        "User should no longer be in the project after removal",
    )
```

Replace lines 319-361 (both `test_list_admin_users_filter_projects_returns_assigned_user` and `test_update_user_project_role_sets_project_admin`, with their decorators) with

```python
@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_list_admin_users_filter_projects_returns_assigned_user(
    user_utils, temp_project_with_member
):
    member, project_name = temp_project_with_member

    response = user_utils.list_admin_users(
        filters=json.dumps({"projects": [project_name]})
    )

    found_emails = [item.email for item in response.data]
    assert_that(
        found_emails,
        has_item(member.email),
        "Filtering by project should include the assigned user",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_update_user_project_role_sets_project_admin(
    user_utils, platform_user, temp_project
):
    user_id = platform_user.user_id
    user_utils.assign_user_to_project(user_id, temp_project, is_project_admin=False)

    user_utils.update_user_project_role(user_id, temp_project, is_project_admin=True)

    projects = user_utils.get_user_projects(user_id)
    matched = [p for p in projects if p.project_name == temp_project]
    assert_that(
        matched, is_not(empty()), "User should still be a member of the project"
    )
    assert_that(
        matched[0].is_project_admin,
        equal_to(True),
        "User should now be a project admin",
    )
```

The old last line, `user_utils.remove_user_from_project(me.user_id, temp_project)`, was cleanup in the test body. `temp_project`'s teardown now removes the member.

- [ ] **Step 4: Rewrite the two tests in `user/test_platform_roles.py`**

Replace lines 33-60 with

```python
@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_default_user_cannot_update_user(default_user_utils, platform_user):
    status = default_user_utils.update_admin_user_status_code(
        platform_user.user_id, name="hacker"
    )

    assert_that(
        status,
        equal_to(403),
        "Default user should be denied access to update user endpoint",
    )


@pytest.mark.user
@pytest.mark.api
@pytest.mark.oss_standalone
def test_default_user_cannot_deactivate_user(default_user_utils, platform_user):
    status = default_user_utils.deactivate_user_status_code(platform_user.user_id)

    assert_that(
        status,
        equal_to(403),
        "Default user should be denied access to deactivate user endpoint",
    )
```

The target is a fresh user, so a regression that lets the call through renames or deactivates that user, not the account every other test runs as.

- [ ] **Step 5: Check the markers, the count and lint**

```bash
grep -n not_for_parallel_run codemie_test_harness/tests/user/test_user_management.py codemie_test_harness/tests/user/test_platform_roles.py
grep -rn "temp_project_with_me" codemie_test_harness/tests
```

Expected: both greps print nothing.

From `codemie_test_harness/tests`, run the Step 1 command again. Expected: `28 tests collected`, no `deselected`.

```bash
poetry run ruff check . && poetry run ruff format --check .
```

Expected: both pass.

- [ ] **Step 6: Run on the non-prod stand**

The rest of `user/` reads the harness admin's name and project memberships (for example `test_get_user_project_memberships_returns_list`, `test_get_admin_user_by_id_returns_detail`). Run the whole folder in parallel, then the two changed files sequentially. From the repository root:

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 codemie_test_harness/tests/user/
poetry run pytest --reruns 0 \
  codemie_test_harness/tests/user/test_user_management.py \
  codemie_test_harness/tests/user/test_platform_roles.py
```

Expected: no failures in either run.

- [ ] **Step 7: Commit**

```bash
git add codemie_test_harness/tests/user/conftest.py codemie_test_harness/tests/user/test_user_management.py codemie_test_harness/tests/user/test_platform_roles.py
git commit -m "test(test-harness): aim the user management tests at a fresh user

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Share with a fresh grantee in the project-wide share test

`test_project_wide_share_and_named_grant_coexist` adds the shared `regular_client` account to `PROJECT` and removes it again, which changes what every parallel test running as that account can see. A fresh `platform_user`, made a member of `PROJECT` by a fixture, takes its place. The owner stays the harness admin (`client`); the assistant is the test's own.

**Files** (relative to `codemie_test_harness/tests/`):
- Modify: `assistant/test_assistant_sharing.py`: imports (lines 46-54); new fixture after `assistant_project_admin_client` (ends line 94); lines 441-496 (`test_project_wide_share_and_named_grant_coexist`)

**Interfaces:**
- Consumes: `platform_user`, `user_utils`, `assistant_factory`, `client`, `get_client(username, password)` (`tests/utils/client_factory.py`).
- Produces: fixture `project_member_grantee` -> `LoggedInUser` whose `.client` is a login made after the user joined `PROJECT`.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 assistant/test_assistant_sharing.py 2>&1 | grep collected
```

Expected: `18/19 tests collected (1 deselected)`

- [ ] **Step 2: Add the import**

Replace

```python
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
```

with

```python
from codemie_test_harness.tests.utils.client_factory import get_client
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
```

- [ ] **Step 3: Add the fixture after `assistant_project_admin_client`**

```python
@pytest.fixture
def project_member_grantee(platform_user, user_utils):
    """A fresh plain user who is a plain member of PROJECT, logged in after joining it.

    Not regular_client: adding that shared account to PROJECT and removing it again changes
    what every parallel test running as it sees. The fresh login makes sure the client's
    token already carries the new membership.
    """
    user_utils.assign_user_to_project(platform_user.user_id, PROJECT)
    yield platform_user._replace(
        client=get_client(username=platform_user.email, password=platform_user.password)
    )
    try:
        user_utils.remove_user_from_project(platform_user.user_id, PROJECT)
    except Exception:
        pass
```

- [ ] **Step 4: Rewrite the test**

Replace lines 441-496 (from `@pytest.mark.assistant` above `def test_project_wide_share_and_named_grant_coexist` through the `finally:` block) with

```python
@pytest.mark.assistant
@pytest.mark.api
def test_project_wide_share_and_named_grant_coexist(
    assistant_factory, client, project_member_grantee
):
    """@case share-an-assistant-with-selected_TC_012"""
    assistant = assistant_factory.create(shared=True)
    grantee_id = project_member_grantee.user_id
    grantee_client = project_member_grantee.client

    client.assistants.share(assistant.id, [grantee_id])

    shared_with = client.assistants.list_shared_with(assistant.id).shared_with
    assert_that(
        [u.id for u in shared_with],
        has_item(grantee_id),
        "the named grant should be visible to the owner",
    )

    visible = grantee_client.assistants.list(
        filters={"project": [PROJECT], "search": assistant.name}, per_page=200
    )
    assert_that(
        len(visible),
        equal_to(1),
        "the two access mechanisms must not produce duplicate/conflicting entries",
    )

    client.assistants.revoke_share(assistant.id, [grantee_id])

    shared_with_after_revoke = client.assistants.list_shared_with(
        assistant.id
    ).shared_with
    assert_that(
        [u.id for u in shared_with_after_revoke],
        is_not(has_item(grantee_id)),
        "the named grant should be gone after revoke",
    )

    still_visible = grantee_client.assistants.list(
        filters={"project": [PROJECT], "search": assistant.name}, per_page=200
    )
    assert_that(
        [a.id for a in still_visible],
        has_item(assistant.id),
        "B should still see the assistant via the project-wide shared flag alone",
    )
```

The old `was_already_member` branch and `try`/`finally` existed only because the shared account might already be a member; a fresh user never is.

- [ ] **Step 5: Check the count and lint**

From `codemie_test_harness/tests`, run the Step 1 command again. Expected: `19 tests collected`.

```bash
poetry run ruff check . && poetry run ruff format --check .
```

Expected: both pass.

- [ ] **Step 6: Run on the non-prod stand**

Every other test in the file shares with `regular_client`, so running the whole file in parallel puts this test next to tests that read that account's view. From the repository root:

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 codemie_test_harness/tests/assistant/test_assistant_sharing.py
poetry run pytest --reruns 0 \
  "codemie_test_harness/tests/assistant/test_assistant_sharing.py::test_project_wide_share_and_named_grant_coexist"
```

Expected: no failures. Tests that skip because no external user exists on the stand (`_find_active_external_user`) are acceptable.

- [ ] **Step 7: Commit**

```bash
git add codemie_test_harness/tests/assistant/test_assistant_sharing.py
git commit -m "test(test-harness): share with a fresh project member in the coexist test

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Run the Headroom baseline tests as `isolated_user`

Three tests read Headroom totals for the acting user (`users=current_user_id`), chat or run a workflow, and expect the totals to grow. As the shared harness admin, any other test that chats with Headroom on another worker also moves those totals, so the "grew past the baseline" checks can pass without the test's own traffic. As `isolated_user`, only the module's own traffic counts. Tests of one module on one worker share the user but run one at a time, and each polls until its own events are counted.

Headroom has no capability gate. If Headroom is off on the stand (every Headroom test fails with no savings, including the unmarked `test_headroom_compresses_the_message_kind_its_flag_turns_on`), STOP and report.

**Files** (relative to `codemie_test_harness/tests/`):
- Modify: `conftest.py`: insert `isolated_workflow_with_virtual_assistant` after `isolated_assistant` (added in Task 1)
- Modify: `headroom/test_headroom_compression.py:65-67` (comment), `:75-142` (`test_assistant_chat_with_headroom_reports_saved_tokens`), `:145-219` (`test_workflow_run_with_headroom_block_adds_to_headroom_savings`)
- Modify: `analytics/test_headroom_analytics.py:49-76`

**Interfaces:**
- Consumes: `isolated_user`, `isolated_assistant` (Task 1); `WorkflowYamlModel`, `AssistantModel`, `StateModel`, `prepare_yaml_content` (`tests/utils/yaml_utils.py`, already imported in `tests/conftest.py`); `WorkflowMode`; `COMMON_ASSISTANT_SYSTEM_PROMPT` (`tests/conftest.py:257`); `WorkflowUtils.create_workflow(workflow_type, workflow_yaml, description=None, workflow_name=None, shared=False, project_name=None, ...)`, `WorkflowUtils.delete_workflow(workflow)`, `WorkflowUtils.execute_workflow(workflow, execution_name, user_input="", ..., modify_prompt=True)`; `AnalyticsUtils.get_headroom_summary(**kwargs)`, `AnalyticsUtils.get_headroom_by_strategy(**kwargs)`.
- Produces: fixture `isolated_workflow_with_virtual_assistant` (function scope) -> factory `(assistant_and_state_name: str, task: str | None = None, headroom: dict | None = None) -> Workflow`, created by `isolated_user` in `project_a` with `shared=True`, deleted after the test.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 analytics/test_headroom_analytics.py headroom/test_headroom_compression.py 2>&1 | grep collected
```

Expected: `6/13 tests collected (7 deselected)`

- [ ] **Step 2: Add the workflow factory to `tests/conftest.py`**

Insert directly after the `isolated_assistant` fixture, with two blank lines on each side:

```python
@pytest.fixture
def isolated_workflow_with_virtual_assistant(isolated_user, default_llm):
    """Factory: a one-state workflow of isolated_user with an inline assistant.

    The isolated_user counterpart of workflow_with_virtual_assistant, limited to the
    arguments its tests pass. Created in isolated_user.project_a; every workflow is deleted
    after the test.
    """
    created = []

    def _create(assistant_and_state_name, task=None, headroom=None):
        workflow_yaml = WorkflowYamlModel(
            assistants=[
                AssistantModel(
                    id=assistant_and_state_name,
                    model=default_llm.base_name,
                    system_prompt=COMMON_ASSISTANT_SYSTEM_PROMPT,
                    tools=[],
                )
            ],
            states=[
                StateModel(
                    id=assistant_and_state_name,
                    assistant_id=assistant_and_state_name,
                    task=task,
                )
            ],
        )
        yaml_dict = workflow_yaml.model_dump(exclude_none=True)
        # Top-level Headroom block of the workflow YAML; the YAML model has no field for it.
        if headroom is not None:
            yaml_dict["headroom"] = headroom
        created_workflow = isolated_user.workflow_utils.create_workflow(
            workflow_type=WorkflowMode.SEQUENTIAL,
            workflow_yaml=prepare_yaml_content(yaml_dict),
            workflow_name=get_random_name(),
            shared=True,
            project_name=isolated_user.project_a,
        )
        created.append(created_workflow)
        return created_workflow

    yield _create
    for created_workflow in created:
        try:
            isolated_user.workflow_utils.delete_workflow(created_workflow)
        except Exception as e:
            logger.warning(f"Failed to delete workflow {created_workflow.id}: {e}")
```

- [ ] **Step 3: Update the comment in `headroom/test_headroom_compression.py`**

Steps 3-5 edit one file: do Step 5, then Step 4, then Step 3, or locate each block by its `# @case` line and function name.

Replace lines 65-67

```python
# Analytics reads are scoped to the test user (``users=current_user_id``): on a shared
# stand another user's Headroom traffic would otherwise raise the totals and let the
# "grew past the baseline" checks pass without this test's own chat or run.
```

with

```python
# The savings tests chat and run workflows as ``isolated_user``, a fresh user of their
# own, and scope every analytics read to it (``users=isolated_user.user_id``): the totals
# then grow only with this module's own traffic, while other workers keep chatting as the
# shared harness account.
```

- [ ] **Step 4: Rewrite the chat test**

Replace lines 75-142 (from `# @case headroom-per-assistant-workflow-configuration_TC_009` through the last `)` of `test_assistant_chat_with_headroom_reports_saved_tokens`) with

```python
# @case headroom-per-assistant-workflow-configuration_TC_009
@pytest.mark.parametrize("strategy, prompt, add_request_uuid", STRATEGIES)
@pytest.mark.assistant
@pytest.mark.api
def test_assistant_chat_with_headroom_reports_saved_tokens(
    strategy, prompt, add_request_uuid, isolated_user, isolated_assistant
):
    analytics_utils = isolated_user.analytics_utils
    assistant_utils = isolated_user.assistant_utils
    user_id = isolated_user.user_id
    baseline = analytics_utils.get_headroom_by_strategy(users=user_id)
    baseline_requests = strategy_metric(baseline, strategy, "request_count")
    baseline_saved = strategy_metric(baseline, strategy, "tokens_saved")

    assistant = isolated_assistant(headroom_config=chat_headroom(strategy))
    conversation_id = str(uuid.uuid4())

    answer = assistant_utils.ask_assistant(
        assistant,
        prompt,
        conversation_id=conversation_id,
        add_request_uuid=add_request_uuid,
    )
    assert_that(answer, has_length(greater_than(0)), "Assistant gave no answer")

    metrics = poll_until(
        lambda: assistant_utils.get_conversation_metrics(conversation_id),
        lambda body: _saved_tokens(body) > 0,
        timeout=METRICS_POLL_TIMEOUT,
        interval=POLL_INTERVAL,
    )
    saved = _saved_tokens(metrics)
    assert_that(
        saved,
        greater_than(0),
        f"Conversation metrics report no Headroom savings: {metrics}",
    )
    assert_that(
        metrics.headroom_tokens_original or 0,
        greater_than(saved),
        f"Headroom original tokens are not above the saved tokens: {metrics}",
    )

    by_strategy = poll_until(
        lambda: analytics_utils.get_headroom_by_strategy(users=user_id),
        lambda response: strategy_metric(response, strategy, "request_count")
        > baseline_requests
        and strategy_metric(response, strategy, "tokens_saved") > baseline_saved,
        timeout=ANALYTICS_POLL_TIMEOUT,
        interval=POLL_INTERVAL,
    )
    assert_that(
        strategy_metric(by_strategy, strategy, "request_count"),
        greater_than(baseline_requests),
        f"Savings by strategy did not count the chat under {strategy.value}",
    )
    assert_that(
        strategy_metric(by_strategy, strategy, "tokens_saved"),
        greater_than(baseline_saved),
        f"Savings by strategy did not add the chat's saved tokens to {strategy.value}",
    )
```

- [ ] **Step 5: Rewrite the workflow test**

Replace lines 145-219 (from `# @case headroom-per-assistant-workflow-configuration_TC_010` through the last `)` of `test_workflow_run_with_headroom_block_adds_to_headroom_savings`) with

```python
# @case headroom-per-assistant-workflow-configuration_TC_010
@pytest.mark.parametrize("strategy, prompt, add_request_uuid", STRATEGIES)
@pytest.mark.workflow
@pytest.mark.api
def test_workflow_run_with_headroom_block_adds_to_headroom_savings(
    strategy,
    prompt,
    add_request_uuid,
    isolated_user,
    isolated_workflow_with_virtual_assistant,
):
    analytics_utils = isolated_user.analytics_utils
    workflow_utils = isolated_user.workflow_utils
    user_id = isolated_user.user_id
    baseline = analytics_utils.get_headroom_summary(users=user_id)
    baseline_requests = summary_metric(baseline, "request_count")
    baseline_saved = summary_metric(baseline, "tokens_saved")
    baseline_by_strategy = analytics_utils.get_headroom_by_strategy(users=user_id)
    baseline_strategy_requests = strategy_metric(
        baseline_by_strategy, strategy, "request_count"
    )
    baseline_strategy_saved = strategy_metric(
        baseline_by_strategy, strategy, "tokens_saved"
    )

    state_name = get_random_name()
    workflow = isolated_workflow_with_virtual_assistant(
        state_name, task=WORKFLOW_TASK, headroom=workflow_headroom(strategy)
    )
    # modify_prompt=False leaves a JSON array as given; the run puts it in its own
    # HumanMessage, apart from the node task (workflow.py, LangGraphAgent._get_inputs).
    output = workflow_utils.execute_workflow(
        workflow.id, state_name, user_input=prompt, modify_prompt=add_request_uuid
    )
    assert_that(output, has_length(greater_than(0)), "Workflow run gave no output")

    summary = poll_until(
        lambda: analytics_utils.get_headroom_summary(users=user_id),
        lambda response: summary_metric(response, "request_count") > baseline_requests
        and summary_metric(response, "tokens_saved") > baseline_saved,
        timeout=ANALYTICS_POLL_TIMEOUT,
        interval=POLL_INTERVAL,
    )
    assert_that(
        summary_metric(summary, "request_count"),
        greater_than(baseline_requests),
        "Headroom compacted requests did not grow after the workflow run",
    )
    assert_that(
        summary_metric(summary, "tokens_saved"),
        greater_than(baseline_saved),
        "Headroom saved tokens did not grow after the workflow run",
    )

    by_strategy = poll_until(
        lambda: analytics_utils.get_headroom_by_strategy(users=user_id),
        lambda response: strategy_metric(response, strategy, "request_count")
        > baseline_strategy_requests
        and strategy_metric(response, strategy, "tokens_saved")
        > baseline_strategy_saved,
        timeout=ANALYTICS_POLL_TIMEOUT,
        interval=POLL_INTERVAL,
    )
    assert_that(
        strategy_metric(by_strategy, strategy, "request_count"),
        greater_than(baseline_strategy_requests),
        f"Savings by strategy did not count the workflow run under {strategy.value}",
    )
    assert_that(
        strategy_metric(by_strategy, strategy, "tokens_saved"),
        greater_than(baseline_strategy_saved),
        f"Savings by strategy did not add the run's saved tokens to {strategy.value}",
    )
```

- [ ] **Step 6: Rewrite the start of the analytics summary test**

In `analytics/test_headroom_analytics.py`, replace lines 49-76 (from `# @case headroom-per-assistant-workflow-configuration_TC_001` above `test_headroom_summary_reports_savings_and_mode_after_a_compressed_chat` through the closing `)` of `response = poll_until(`) with

```python
# @case headroom-per-assistant-workflow-configuration_TC_001
@pytest.mark.analytics
@pytest.mark.api
def test_headroom_summary_reports_savings_and_mode_after_a_compressed_chat(
    isolated_user, isolated_assistant
):
    # Runs as isolated_user and scoped to it: the shared harness account's totals also move
    # with every test that chats as that account on another worker.
    analytics_utils = isolated_user.analytics_utils
    user_id = isolated_user.user_id
    baseline = analytics_utils.get_headroom_summary(users=user_id)
    baseline_requests = summary_metric(baseline, "request_count")
    baseline_saved = summary_metric(baseline, "tokens_saved")

    # One Headroom event of our own: the summary adds the mode metric only when the
    # period holds Headroom events.
    assistant = isolated_assistant(headroom_config=CHAT_HEADROOM_AGGRESSIVE)
    answer = isolated_user.assistant_utils.ask_assistant(
        assistant, repetitive_log_prompt()
    )
    assert_that(answer, has_length(greater_than(0)), "Assistant gave no answer")

    response = poll_until(
        lambda: analytics_utils.get_headroom_summary(users=user_id),
        lambda summary: summary_metric(summary, "request_count") > baseline_requests
        and summary_metric(summary, "tokens_saved") > baseline_saved,
        timeout=SUMMARY_POLL_TIMEOUT,
        interval=POLL_INTERVAL,
    )
```

The assertions from `assert_that(response, instance_of(SummariesResponse))` to the end of the function do not change.

- [ ] **Step 7: Check the markers, the count and lint**

```bash
grep -n "not_for_parallel_run\|current_user_id" codemie_test_harness/tests/headroom/test_headroom_compression.py codemie_test_harness/tests/analytics/test_headroom_analytics.py
```

Expected: no output.

From `codemie_test_harness/tests`, run the Step 1 command again. Expected: `13 tests collected`.

```bash
poetry run ruff check . && poetry run ruff format --check .
```

Expected: both pass.

- [ ] **Step 8: Run on the non-prod stand, next to tests that chat as the shared admin with Headroom**

The unmarked Headroom tests in `headroom/` and the conversation tests chat as the shared harness admin. In the same `-n 4` run they would, before this change, raise the shared admin's totals under the moved tests. From the repository root:

```bash
for i in 1 2; do
  poetry run pytest -n 4 --dist=loadgroup --reruns 0 \
    codemie_test_harness/tests/headroom/ \
    codemie_test_harness/tests/analytics/test_headroom_analytics.py \
    codemie_test_harness/tests/conversations/test_conversations_endpoints.py || break
done
poetry run pytest --reruns 0 \
  "codemie_test_harness/tests/headroom/test_headroom_compression.py::test_assistant_chat_with_headroom_reports_saved_tokens" \
  "codemie_test_harness/tests/headroom/test_headroom_compression.py::test_workflow_run_with_headroom_block_adds_to_headroom_savings" \
  "codemie_test_harness/tests/analytics/test_headroom_analytics.py::test_headroom_summary_reports_savings_and_mode_after_a_compressed_chat" \
  2>&1 | tee "${TMPDIR:-/tmp}/pr2-task4.log" | tail -3
grep -E "isolated_user teardown|Failed to delete user" "${TMPDIR:-/tmp}/pr2-task4.log"
```

Expected: both parallel runs have no failures; the sequential run reports `7 passed`; the grep prints nothing.

- [ ] **Step 9: Commit**

```bash
git add codemie_test_harness/tests/conftest.py codemie_test_harness/tests/headroom/test_headroom_compression.py codemie_test_harness/tests/analytics/test_headroom_analytics.py
git commit -m "test(test-harness): measure Headroom savings for a user of the test's own

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Use a fresh auditor in the budget member-override denial test

`test_unauthorized_actor_cannot_manage_member_allocation` carries the marker only for its `auditor` parameter: `auditor_assigned_to_project` adds the shared `auditor_client` account to the test project and removes it again, which changes the projects every parallel auditor test sees. The other three actors are already fresh users. The fresh auditor is the existing module-scoped `verified_auditor_client` (built on `auditor_user`, which sets only the auditor flag and waits until it is effective); one per module and xdist worker is enough, because the test assigns and removes it per function.

**Files** (relative to `codemie_test_harness/tests/`):
- Modify: `budgets/conftest.py:1224-1241` (`auditor_assigned_to_project`)
- Modify: `budgets/test_project_budget_member_override.py:2110` (marker line)

**Interfaces:**
- Consumes: `verified_auditor_client` (module scope, `tests/conftest.py:1404`), `member_override_project`, `admin_project_utils`.
- Produces: `auditor_assigned_to_project` -> the fresh auditor's `CodeMieClient` (same return type as before).

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 budgets/test_project_budget_member_override.py 2>&1 | grep collected
```

Expected: `20/28 tests collected (8 deselected)` (4 actors x 2 denied mutations).

- [ ] **Step 2: Rewrite the fixture**

In `budgets/conftest.py`, replace

```python
@pytest.fixture(scope="function")
def auditor_assigned_to_project(
    member_override_project, auditor_client, admin_project_utils
):
    """Assign the shared auditor account to the project as a non-admin member.

    Yields the auditor client; the assignment is removed on teardown so the
    shared account stays clean.
    """
    project_name = member_override_project[0]
    auditor_id = auditor_client.users.about_me().user_id
    admin_project_utils.assign_user_to_project(
        project_name, auditor_id, is_project_admin=False
    )
    yield auditor_client
    try:
        admin_project_utils.remove_user_from_project(project_name, auditor_id)
    except Exception:
        pass
```

with

```python
@pytest.fixture(scope="function")
def auditor_assigned_to_project(
    member_override_project, verified_auditor_client, admin_project_utils
):
    """Assign a fresh auditor (verified_auditor_client) to the project as a non-admin member.

    Not the shared auditor_client account: adding it to a project changes what every
    parallel test running as it sees. Yields the auditor client; the assignment is removed
    on teardown.
    """
    project_name = member_override_project[0]
    auditor_id = verified_auditor_client.users.about_me().user_id
    admin_project_utils.assign_user_to_project(
        project_name, auditor_id, is_project_admin=False
    )
    yield verified_auditor_client
    try:
        admin_project_utils.remove_user_from_project(project_name, auditor_id)
    except Exception:
        pass
```

- [ ] **Step 3: Remove the marker**

From `codemie_test_harness/tests`:

```bash
sed -i '' -e '2110{/@pytest.mark.not_for_parallel_run/d;}' budgets/test_project_budget_member_override.py
grep -c not_for_parallel_run budgets/test_project_budget_member_override.py
```

Expected: `0`.

- [ ] **Step 4: Check the count and lint**

Run the Step 1 command again. Expected: `28 tests collected`.

```bash
poetry run ruff check . && poetry run ruff format --check .
```

Expected: both pass.

- [ ] **Step 5: Run on the non-prod stand, next to a test of the shared auditor's projects**

`auditor/test_auditor_projects.py` reads what the shared auditor account sees. From the repository root:

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 \
  "codemie_test_harness/tests/budgets/test_project_budget_member_override.py::test_unauthorized_actor_cannot_manage_member_allocation" \
  codemie_test_harness/tests/auditor/test_auditor_projects.py
poetry run pytest --reruns 0 \
  "codemie_test_harness/tests/budgets/test_project_budget_member_override.py::test_unauthorized_actor_cannot_manage_member_allocation"
```

Expected: no failures; the sequential run reports `8 passed`. If budgets are disabled on the stand (the fixtures fail to create the budget group), STOP and report.

- [ ] **Step 6: Commit**

```bash
git add codemie_test_harness/tests/budgets/conftest.py codemie_test_harness/tests/budgets/test_project_budget_member_override.py
git commit -m "test(test-harness): deny member overrides to a fresh auditor

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Create the public-Git datasources as `isolated_user` in its own project

Both tests depend on the caller having no Git integration in the target project and no global one: with one, the backend can attach it, and the datasource no longer is "without integration" (or the private repository is no longer rejected). The shared harness admin gains such integrations whenever another test creates one (for example the personal GitLab integration in `assistant/test_assistant_sharing.py::test_sharing_rejected_when_assistant_uses_personal_integration`). `isolated_user` in `project_a` has none. The tests keep calling `client.datasources` directly, as they did; `DataSourceUtils` is not needed here.

**Files** (relative to `codemie_test_harness/tests/`):
- Modify: `assistant/datasource/test_public_git_datasource.py`: import line 41; fixture lines 55-95; marker lines 106 and 160; test lines 161-177

**Interfaces:**
- Consumes: `isolated_user` (`.client`, `.project_a`), `default_embedding_llm`.
- Produces: `public_git_datasource` keeps its return value `(create_response: dict, datasource: DataSource)`.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 assistant/datasource/test_public_git_datasource.py 2>&1 | grep collected
```

Expected: `3/5 tests collected (2 deselected)`

- [ ] **Step 2: Rewrite the fixture**

Replace lines 55-95 with

```python
@pytest.fixture
def public_git_datasource(request, isolated_user, default_embedding_llm):
    """TC-001: Create a public Git datasource without integration, as isolated_user.

    isolated_user has no Git integration in its project_a and no global one, so nothing can
    be attached to the datasource; the shared harness account may hold such integrations
    from parallel tests.

    Yields:
        tuple[dict, DataSource]: The raw create-response dict and the created
        datasource entity retrieved from the list endpoint.

    Cleanup is registered via request.addfinalizer immediately after creation so
    the datasource is always deleted even if wait_for_entity raises before yield.
    """
    user_client = isolated_user.client
    datasource_name = get_random_name()
    ds_request = CodeDataSourceRequest(
        project_name=isolated_user.project_a,
        link=CredentialsManager.get_parameter("GITHUB_PUBLIC_PROJECT"),
        branch="main",
        index_type=CodeDataSourceType.CODE,
        embeddings_model=default_embedding_llm.base_name,
        description=get_random_name(),
        name=datasource_name,
        # setting_id intentionally omitted — public repo, no integration needed
    )
    create_response = user_client.datasources.create(ds_request)

    # Register cleanup before wait_for_entity so teardown always runs.
    def _cleanup():
        try:
            datasources = user_client.datasources.list(per_page=200)
            ds = next((d for d in datasources if d.name == datasource_name), None)
            if ds:
                user_client.datasources.delete(ds.id)
        except Exception:
            pass

    request.addfinalizer(_cleanup)

    datasource = wait_for_entity(
        lambda: user_client.datasources.list(per_page=200),
        entity_name=datasource_name,
    )
    yield create_response, datasource
```

- [ ] **Step 3: Rewrite the 422 test and remove both markers**

Replace

```python
@pytest.mark.gitlab
@pytest.mark.datasource
@pytest.mark.git
@pytest.mark.api
@pytest.mark.not_for_parallel_run
def test_create_private_git_datasource_without_integration_rejected_422(
    client, default_embedding_llm
):
    """POST /v1/application/{name}/index with private URL, no setting_id → HTTP 422."""
    request = CodeDataSourceRequest(
        project_name=PROJECT,
```

with

```python
@pytest.mark.gitlab
@pytest.mark.datasource
@pytest.mark.git
@pytest.mark.api
def test_create_private_git_datasource_without_integration_rejected_422(
    isolated_user, default_embedding_llm
):
    """POST /v1/application/{name}/index with private URL, no setting_id → HTTP 422.

    Runs as isolated_user, who has no Git integration the backend could fall back to.
    """
    request = CodeDataSourceRequest(
        project_name=isolated_user.project_a,
```

and in the same test replace

```python
    with pytest.raises(HTTPError) as exc_info:
        client.datasources.create(request)
```

with

```python
    with pytest.raises(HTTPError) as exc_info:
        isolated_user.client.datasources.create(request)
```

Then delete the marker of the TC-001 test: replace

```python
@pytest.mark.api
@pytest.mark.not_for_parallel_run
def test_create_public_git_datasource_without_integration(public_git_datasource):
```

with

```python
@pytest.mark.api
def test_create_public_git_datasource_without_integration(public_git_datasource):
```

and delete the now unused `PROJECT` import. From `codemie_test_harness/tests`:

```bash
sed -i '' -e '/^from codemie_test_harness.tests import PROJECT$/d' assistant/datasource/test_public_git_datasource.py
grep -n "not_for_parallel_run\|PROJECT\b" assistant/datasource/test_public_git_datasource.py
```

Expected: the grep prints only lines that contain `GITHUB_PUBLIC_PROJECT` or `GITLAB_PROJECT`.

- [ ] **Step 4: Check the count and lint**

Run the Step 1 command again. Expected: `5 tests collected`.

```bash
poetry run ruff check . && poetry run ruff format --check .
```

Expected: both pass.

- [ ] **Step 5: Run on the non-prod stand, next to a test that gives the shared admin a Git integration**

From the repository root:

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 \
  codemie_test_harness/tests/assistant/datasource/test_public_git_datasource.py \
  "codemie_test_harness/tests/assistant/test_assistant_sharing.py::test_sharing_rejected_when_assistant_uses_personal_integration"
poetry run pytest --reruns 0 \
  "codemie_test_harness/tests/assistant/datasource/test_public_git_datasource.py::test_create_public_git_datasource_without_integration" \
  "codemie_test_harness/tests/assistant/datasource/test_public_git_datasource.py::test_create_private_git_datasource_without_integration_rejected_422" \
  2>&1 | tee "${TMPDIR:-/tmp}/pr2-task6.log" | tail -3
grep -E "isolated_user teardown|Failed to delete user" "${TMPDIR:-/tmp}/pr2-task6.log"
```

Expected: no failures, `2 passed` in the sequential run, and the grep prints nothing. A skip with `missing capability 'retrieval'` or `missing setting` means a gated run without that feature or setting: STOP and report instead of accepting it.

- [ ] **Step 6: Commit**

```bash
git add codemie_test_harness/tests/assistant/datasource/test_public_git_datasource.py
git commit -m "test(test-harness): create the public Git datasources as a user with no Git integration

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Triage `test_clone_count_badge_updates_after_ui_clone`

PR1 history: the test passes alone; once under `-n`, a `.p-dialog-mask` overlay intercepted the Save click. The cause is unknown. This task first finds the cause, then STOPS for the controller's decision, then applies it.

**Files** (relative to `codemie_test_harness/tests/`), read first:
- `ui/assistants/test_assistant_marketplace_clone.py:81-135` (the test; note it clicks `create_page.save_button` in the test body, a page-object rule break)
- `ui/pageobject/assistants/assistants_marketplace_page.py:410-422` (`clone_assistant_via_ui`)
- `ui/pageobject/assistants/create_edit_assistant_page.py:109-117` (`save_button`), `:1351-1358` (`click_save`), `:1384-1400` (the "Skip Validation & Save" validation dialog)
- `ui/pageobject/login_page.py:99-118` (`apply_onboarding_overrides`: which pop-ups the harness suppresses through localStorage, per user id)
- `ui/pageobject/chats/chat_page.py:1678-1709` (`_dismiss_release_notification_if_present`: the known "Guided Tour" `.p-dialog-mask`)

Modify only after the controller's decision: the test file (marker line 81 and lines 128-130) and, for a harness fix, `ui/pageobject/assistants/create_edit_assistant_page.py`.

**Interfaces:**
- Produces (harness-fix outcome only): `CreateEditAssistantPage.save_when_unmasked() -> CreateEditAssistantPage`.

- [ ] **Step 1: Run it alone 3 times, with a trace on failure**

From the repository root:

```bash
for i in 1 2 3; do
  poetry run pytest --reruns 0 --ui-headless --tracing retain-on-failure \
    --output "${TMPDIR:-/tmp}/pr2-clone-seq-$i" \
    "codemie_test_harness/tests/ui/assistants/test_assistant_marketplace_clone.py::test_clone_count_badge_updates_after_ui_clone" \
    2>&1 | tee "${TMPDIR:-/tmp}/pr2-clone-seq-$i.log" | tail -2
done
```

Record the pass count. If the marketplace is disabled on the stand (`marketplace_core_gates` fails), STOP and report.

- [ ] **Step 2: Run it 3 times under `-n 4`, next to the UI tests that ran with it in PR1**

`-n` deselects a marked test, so delete the marker in the working tree for this step only (it is not committed before Step 5):

```bash
sed -i '' -e '81{/@pytest.mark.not_for_parallel_run/d;}' codemie_test_harness/tests/ui/assistants/test_assistant_marketplace_clone.py
for i in 1 2 3; do
  poetry run pytest -n 4 --dist=loadgroup --reruns 0 --ui-headless --tracing retain-on-failure \
    --output "${TMPDIR:-/tmp}/pr2-clone-par-$i" \
    codemie_test_harness/tests/ui/assistants/test_assistant_marketplace_clone.py \
    codemie_test_harness/tests/ui/assistants/test_assistant_marketplace.py \
    codemie_test_harness/tests/ui/chats/test_hide_tool_outputs.py \
    2>&1 | tee "${TMPDIR:-/tmp}/pr2-clone-par-$i.log" | tail -2
done
```

- [ ] **Step 3: Read the evidence of every failure**

For each failed run:

```bash
grep -n -A8 "intercepts pointer events\|TimeoutError" "${TMPDIR:-/tmp}"/pr2-clone-*.log | head -60
ls -t test_screenshots | grep clone_count_badge_updates | head
find "${TMPDIR:-/tmp}"/pr2-clone-* -name trace.zip
```

- Playwright's call log names the element that intercepted the click (`<div class="p-dialog-mask …"> … intercepts pointer events`). Note the full element description.
- Open the newest `test_screenshots/failure_test_clone_count_badge_updates_after_ui_clone_*.png` (the autouse `screenshot_on_failure` fixture writes it) and read the dialog's title and buttons.
- Unpack the trace (`unzip -o <trace.zip> -d "${TMPDIR:-/tmp}/pr2-clone-trace"`) and search `trace.trace` for `p-dialog` to find the dialog's title text and the action just before it appeared. With a display, `poetry run playwright show-trace <trace.zip>` shows the same.
- Compare the dialog with the known ones: the release notification and the Guided Tour (`chat_page.py`), the onboarding pop-ups suppressed in `apply_onboarding_overrides`, the save-time validation dialog ("Skip Validation & Save"), the Generate-with-AI modal.

- [ ] **Step 4: Classify, then STOP and report to the controller**

| Evidence | Outcome |
|---|---|
| The mask belongs to a pop-up the harness already suppresses or dismisses elsewhere, or to a dialog that is still closing when Save is clicked, and the test passes once the click waits for the mask to go | Harness bug: Step 5a |
| The mask belongs to a dialog the product shows by mistake (it should not open on this page, or it cannot be closed), reproducible without parallel load | Product defect: Step 5b |
| The dialog appears only under `-n`, and the trace shows it is caused by another test acting on the shared harness account (for example a server-side notification or setting another worker created) | Parallel interference: Step 5c |
| 3/3 sequential and 3/3 parallel passes, no failure to read | Report "not reproduced"; the controller decides whether to remove the marker (Step 5a without the page-object change) or keep it |

Report: the pass counts of Steps 1 and 2, the intercepting element, the dialog title, the screenshot and trace paths, the proposed outcome, and the exact diff you would apply. Do not edit further until the controller answers. If the answer is "keep the marker", restore it with `git checkout -- codemie_test_harness/tests/ui/assistants/test_assistant_marketplace_clone.py` and go to Task 8.

- [ ] **Step 5a (harness bug): wait for the mask in a page-object method**

In `ui/pageobject/assistants/create_edit_assistant_page.py`, add after `click_save`:

```python
    @step
    def save_when_unmasked(self):
        """Click Save once no modal mask covers the form, then wait for the page to settle.

        A PrimeReact dialog mask (``.p-dialog-mask``) that is still open or closing
        intercepts the click, so the method waits until no mask is left first.
        """
        expect(self.page.locator(".p-dialog-mask")).to_have_count(0)
        self.save_button.click()
        self.wait_for_page_load()
        return self
```

If Step 3 showed a pop-up that must be dismissed rather than waited out, dismiss it the way the controller approved in Step 4, inside this method, before the `expect`.

In the test, replace

```python
    # Submit the form to complete the clone
    create_page.save_button.click()
    create_page.wait_for_page_load()
```

with

```python
    # Submit the form to complete the clone
    create_page.save_when_unmasked()
```

The marker stays deleted (Step 2).

- [ ] **Step 5b (product defect): mark it `xfail(strict=True)`**

In the test file (marker already deleted in Step 2), replace

```python
@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.ui
@pytest.mark.prod_regression
def test_clone_count_badge_updates_after_ui_clone(
```

with

```python
@pytest.mark.xfail(
    strict=True,
    reason="A modal mask stays over the cloned assistant form and blocks its Save button",
)
@pytest.mark.marketplace
@pytest.mark.assistant
@pytest.mark.ui
@pytest.mark.prod_regression
def test_clone_count_badge_updates_after_ui_clone(
```

Use the reason wording the controller approved (no ticket key).

- [ ] **Step 5c (parallel interference): group it with the tests that cause the dialog**

Add `@pytest.mark.xdist_group(name="<state named in the report>")` where the marker was, and the same marker on every test Step 3 identified as creating that state; the controller confirms the group name and the list in Step 4. A test may belong to one group only: if one of them already has a group, report instead of adding a second.

- [ ] **Step 6: Verify the chosen outcome**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 ui/assistants/test_assistant_marketplace_clone.py 2>&1 | grep collected
```

Expected: `4 tests collected`.

From the repository root, run the Step 2 loop again (without the `sed`), then the Step 1 command once, then lint:

```bash
poetry run ruff check . && poetry run ruff format --check .
```

Expected: 3/3 parallel and 1/1 sequential runs without failures (`xfailed` counts as no failure for 5b; an `XPASS(strict)` is a failure: report it), and lint passes.

- [ ] **Step 7: Commit**

Stage the test file, and the page object for 5a:

```bash
git add codemie_test_harness/tests/ui/assistants/test_assistant_marketplace_clone.py codemie_test_harness/tests/ui/pageobject/assistants/create_edit_assistant_page.py
```

Commit message by outcome (pick one):
- 5a: `test(test-harness): wait for the dialog mask before saving a UI clone`
- 5b: `test(test-harness): mark the clone badge UI test as a known product failure`
- 5c: `test(test-harness): group the clone badge UI test with the tests that open its dialog`

```bash
git commit -m "<the subject above>

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Triage `test_integration_appears_and_disappears_after_refresh`

PR1 history: the test fails even sequentially on the preview stand: clicking the Integration dropdown times out. So the first question is not parallelism but whether the locator, the product or the test data is wrong.

**Files** (relative to `codemie_test_harness/tests/`), read first:
- `ui/datasource/test_datasource_integration_refresh.py:28-69`
- `ui/datasource/conftest.py:303-339` (`managed_integration`: a global USER-scope integration of the harness admin)
- `ui/pageobject/datasources/create_edit_datasource_page.py:177-211` (`integration_input`, `integration_dropdown` = `.p-dropdown` / `.p-dropdown-label` under the "Integration" label, `refresh_integrations_button`), `:636-644` (`click_refresh_integrations`), `:1212-1246` (`should_see_integration_in_dropdown` / `should_not_see_integration_in_dropdown`, both `click(force=True)`)
- `ui/datasource/test_edit_datasource.py::test_code_datasource_no_error_after_project_change_and_description_edit` (line 129): another user of `integration_dropdown`, through `select_integration`

Modify only after the controller's decision: the test file (marker line 31) and, for a harness fix, the page object.

**Interfaces:** none before the decision.

- [ ] **Step 1: Run it alone, with a trace**

From the repository root:

```bash
poetry run pytest --reruns 0 --ui-headless --tracing retain-on-failure \
  --output "${TMPDIR:-/tmp}/pr2-refresh-seq" \
  codemie_test_harness/tests/ui/datasource/test_datasource_integration_refresh.py \
  2>&1 | tee "${TMPDIR:-/tmp}/pr2-refresh-seq.log" | tail -2
```

Expected today: a failure. If Confluence settings are missing (`requires_setting` / `CredentialsManager.confluence_credentials()` raises), STOP and report: the test cannot run on this stand.

- [ ] **Step 2: Check whether the dropdown locator works anywhere**

```bash
poetry run pytest --reruns 0 --ui-headless \
  "codemie_test_harness/tests/ui/datasource/test_edit_datasource.py::test_code_datasource_no_error_after_project_change_and_description_edit" \
  2>&1 | tail -2
```

If this test also fails on the Integration dropdown, the shared locator is stale (harness bug). If it passes, the locator works for Git and the problem is specific to the Confluence type or to the refresh flow.

- [ ] **Step 3: Read the evidence**

```bash
grep -n -A12 "TimeoutError\|waiting for" "${TMPDIR:-/tmp}/pr2-refresh-seq.log" | head -60
ls -t test_screenshots | grep integration_appears_and_disappears | head -1
find "${TMPDIR:-/tmp}/pr2-refresh-seq" -name trace.zip
```

- From the call log: which step timed out (the first refresh, `should_see_integration_in_dropdown`, or `should_not_see_integration_in_dropdown`), and whether Playwright found 0 elements for `.p-dropdown` (`waiting for locator(...)`) or found one it could not click.
- From the screenshot: is there an Integration field for the Confluence type at all, what it looks like, and whether the new alias is in it.
- From the trace DOM snapshot at the failing step (`unzip -o <trace.zip> -d "${TMPDIR:-/tmp}/pr2-refresh-trace"`, then search `trace.trace` for `Integration`): the element and class names the field now renders (for example `p-select` instead of `p-dropdown`), and its role and accessible name.
- From the network entries in the trace: did the Refresh click call `v1/settings/user/available`, and does the response contain the new alias.

- [ ] **Step 4: Classify, then STOP and report to the controller**

| Evidence | Outcome |
|---|---|
| The field exists but `.p-dropdown` matches nothing (renamed component or label), or the click lands before the field is enabled | Harness bug: fix the locator or the wait in the page object (Step 5a) |
| The refresh request returns the new alias but the dropdown does not show it, or the request is not sent, or the field never renders for Confluence although an integration exists | Product defect: Step 5b |
| It passes alone after all, but fails only next to tests that create or delete Confluence integrations as the harness admin | Parallel interference: Step 5c |

Report: which step failed and why, the screenshot and trace paths, the Step 2 result, the proposed outcome and the exact diff. Do not edit further until the controller answers. If the answer is "keep the marker", go to Task 9.

- [ ] **Step 5a (harness bug): fix the page object and remove the marker**

Change `integration_input` / `integration_dropdown` in `ui/pageobject/datasources/create_edit_datasource_page.py` to the element the trace shows, following the selector order of `strategy.md` (`get_by_role(...)` first, then `get_by_label(...)`, then a scoped `.locator()` with `.filter()`; no generated class names). Apply exactly the diff the controller approved in Step 4. Then, from `codemie_test_harness/tests`:

```bash
sed -i '' -e '31{/@pytest.mark.not_for_parallel_run/d;}' ui/datasource/test_datasource_integration_refresh.py
```

Run Step 2 again as well: the locator is shared with `select_integration`.

- [ ] **Step 5b (product defect): mark it `xfail(strict=True)` and remove the marker**

Replace

```python
@pytest.mark.ui
@pytest.mark.not_for_parallel_run
@pytest.mark.prod_regression
def test_integration_appears_and_disappears_after_refresh(
```

with

```python
@pytest.mark.ui
@pytest.mark.xfail(
    strict=True,
    reason="Refresh integrations does not show a new Confluence integration in the Integration dropdown",
)
@pytest.mark.prod_regression
def test_integration_appears_and_disappears_after_refresh(
```

Use the reason wording the controller approved (no ticket key).

- [ ] **Step 5c (parallel interference): give the test its own integrations**

The test logs in as the harness admin and creates a global integration of that account, so other tests' integrations of the same type appear in its dropdown. PR3 adds `ui_login_as` to `ui/datasource/conftest.py` so the UI can sign in as `isolated_user`. Report this outcome; the controller decides whether the test keeps its marker until PR3 or joins an `xdist_group` with the tests that create Confluence integrations as the harness admin.

- [ ] **Step 6: Verify the chosen outcome**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 ui/datasource/test_datasource_integration_refresh.py 2>&1 | grep collected
```

Expected: `1 test collected` (5a, 5b).

From the repository root:

```bash
for i in 1 2 3; do
  poetry run pytest -n 4 --dist=loadgroup --reruns 0 --ui-headless \
    codemie_test_harness/tests/ui/datasource/test_datasource_integration_refresh.py \
    codemie_test_harness/tests/ui/datasource/test_edit_datasource.py || break
done
poetry run pytest --reruns 0 --ui-headless codemie_test_harness/tests/ui/datasource/test_datasource_integration_refresh.py
poetry run ruff check . && poetry run ruff format --check .
```

Expected: no failures (`xfailed` counts as no failure for 5b; `XPASS(strict)` is a failure: report it), and lint passes.

- [ ] **Step 7: Commit**

```bash
git add codemie_test_harness/tests/ui/datasource/test_datasource_integration_refresh.py codemie_test_harness/tests/ui/pageobject/datasources/create_edit_datasource_page.py
```

Commit message by outcome (pick one):
- 5a: `test(test-harness): fix the integration dropdown locator of the datasource form`
- 5b: `test(test-harness): mark the integration refresh UI test as a known product failure`

```bash
git commit -m "<the subject above>

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Name `isolated_user` in the testing strategy

**Files:**
- Modify: `.ai-run/guides/testing/strategy.md`: section "Markers" (the parallel-safe bullet), section "User fixtures" (table), section "Prod suite" (the "Never marked, role-granting fixtures" bullet)

**Interfaces:** none.

- [ ] **Step 1: Rewrite the parallel-safe rule**

Replace

```
- A test that changes state other tests share is made parallel-safe, never excluded: give it its own data (a fresh user or project from the fixtures in `tests/conftest.py`), or put every test that writes or asserts on that state in one `@pytest.mark.xdist_group(name="<state>")` (examples: `cli_corporate_list`, `chat_disclaimer`, `web_search`, `marketplace_thresholds`). A test may belong to one group only. Do not add `@pytest.mark.not_for_parallel_run` to new tests; the remaining uses are being migrated and the marker will be removed.
```

with

```
- A test that changes state other tests share is made parallel-safe, never excluded: give it its own data from the fixtures in `tests/conftest.py`, or put every test that writes or asserts on that state in one `@pytest.mark.xdist_group(name="<state>")` (examples: `cli_corporate_list`, `chat_disclaimer`, `web_search`, `marketplace_thresholds`). Use `isolated_user` when the test acts as a user and changes or reads that user's own state (chats, workflow runs, "delete all my conversations", per-user analytics totals, the integrations a datasource or tool resolves); use `platform_user` or `admin_user` when the harness account stays the actor and only the user it targets must be fresh. A test may belong to one group only. Do not add `@pytest.mark.not_for_parallel_run` to new tests; the remaining uses are being migrated and the marker will be removed.
```

- [ ] **Step 2: Add the fixture to the "User fixtures" table**

After the row

```
| `second_platform_user`, `second_admin_user` | a second, distinct user of that role — take one of these instead of requesting the base fixture twice |
```

add

```
| `isolated_user` | platform admin (promoted like `admin_user`) who created two projects of its own, `project_a` and `project_b`; module-scoped, one per module and xdist worker. Yields an `IsolatedUser` (`tests/utils/isolated_user.py`): `client`, `user_id`, `email`, the two projects, and `assistant_utils`, `workflow_utils`, `conversation_utils`, `analytics_utils` bound to its client. The factories `isolated_assistant` and `isolated_workflow_with_virtual_assistant` create in `project_a` and delete after the test |
```

- [ ] **Step 3: Add it to the prod-suite exclusion**

In the bullet that starts `- **Never marked, role-granting fixtures:** tests that take`, replace

```
tests that take `admin_user`, `second_admin_user`, `admin_client`, `hosted_people.platform_admin()`,
```

with

```
tests that take `admin_user`, `second_admin_user`, `admin_client`, `isolated_user` (also through `isolated_assistant` or `isolated_workflow_with_virtual_assistant`), `hosted_people.platform_admin()`,
```

- [ ] **Step 4: Check and commit**

```bash
grep -n "isolated_user" .ai-run/guides/testing/strategy.md
```

Expected: 3 lines (Markers, User fixtures, Prod suite).

```bash
git add .ai-run/guides/testing/strategy.md
git commit -m "docs(test-harness): name isolated_user in the parallel-safe rule

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Open PR2

**Files:** none changed.

- [ ] **Step 1: Check the marker count and the whole PR2 set once more**

```bash
grep -rh "@pytest.mark.not_for_parallel_run" codemie_test_harness/tests --include='*.py' | wc -l
```

Expected: `78` when Tasks 7 and 8 both removed their marker; `79` or `80` when one or both kept it.

Run every changed API file sequentially once, from the repository root (this catches a test that passed only in parallel order):

```bash
poetry run pytest --reruns 0 \
  codemie_test_harness/tests/conversations/test_conversations_endpoints.py \
  codemie_test_harness/tests/user/test_user_management.py \
  codemie_test_harness/tests/user/test_platform_roles.py \
  codemie_test_harness/tests/assistant/test_assistant_sharing.py \
  codemie_test_harness/tests/headroom/test_headroom_compression.py \
  codemie_test_harness/tests/analytics/test_headroom_analytics.py \
  "codemie_test_harness/tests/budgets/test_project_budget_member_override.py::test_unauthorized_actor_cannot_manage_member_allocation" \
  codemie_test_harness/tests/assistant/datasource/test_public_git_datasource.py
```

Then all of them together under `-n 4`:

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 \
  codemie_test_harness/tests/conversations/test_conversations_endpoints.py \
  codemie_test_harness/tests/user/ \
  codemie_test_harness/tests/assistant/test_assistant_sharing.py \
  codemie_test_harness/tests/headroom/ \
  codemie_test_harness/tests/analytics/test_headroom_analytics.py \
  "codemie_test_harness/tests/budgets/test_project_budget_member_override.py::test_unauthorized_actor_cannot_manage_member_allocation" \
  codemie_test_harness/tests/auditor/test_auditor_projects.py \
  codemie_test_harness/tests/assistant/datasource/test_public_git_datasource.py
```

Expected: no failures in either run.

- [ ] **Step 2: Run the checks, scan, and ask before pushing**

```bash
poetry run ruff check . && poetry run ruff format --check . && make license-check
make scan-internal || true
git status --short
git log --oneline refactor/parallel-isolation..HEAD
```

`make scan-internal` exits 2 when no scan configuration is set, which is acceptable; exit 1 is a hit: remove it before pushing. `git status --short` may still show `poetry.lock` and `docs/codemie/`: they are not part of this PR. The log shows this plan's commit (if committed by the controller) and one commit per Task 1-9.

Ask the controller before `git push` and `gh pr create`: both publish to the public repository. Then:

```bash
git push -u origin test/parallel-isolation-user
```

- [ ] **Step 3: Open the PR, stacked on PR1**

Fill in the last bullet from the outcomes of Tasks 7 and 8 before running (one sentence each: harness fix, `xfail(strict=True)`, group, or marker kept and why).

```bash
gh pr create --base refactor/parallel-isolation --title "test(test-harness): run the user-scoped tests in the parallel suite with isolated_user" --body "$(cat <<'EOF'
Second of four PRs that retire `not_for_parallel_run` (design: `docs/superpowers/specs/2026-12-04-parallel-isolation-design.md`). Stacked on the first one.

- Adds `isolated_user` (`tests/utils/isolated_user.py`, fixture in `tests/conftest.py`): a module-scoped fresh platform admin with two projects of its own, plus the factories `isolated_assistant` and `isolated_workflow_with_virtual_assistant`. Teardown removes the project and user integrations, cascades both projects, then deletes the user.
- Runs as `isolated_user`: delete all conversations, the three Headroom savings tests, and the two public-Git datasource API tests.
- Uses a fresh target user (`platform_user`) in the user-management and platform-role tests, a fresh grantee in the project-wide share test, and a fresh auditor (`verified_auditor_client`) in the budget member-override denial test.
- Names `isolated_user` in the parallel-safe rule of `strategy.md`, and excludes it from `prod_regression` (it grants a platform role).
- Held back from the first PR: <outcome of the clone badge UI test>; <outcome of the datasource integration refresh UI test>.

Verified on a non-prod stand: touched files with `-n 4 --dist=loadgroup --reruns 0` and sequentially, each next to tests that act as the shared accounts (conversations and Headroom chats, the shared auditor's projects, a shared-admin Git integration).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
EOF
)"
```

Expected: the command prints the PR URL.
