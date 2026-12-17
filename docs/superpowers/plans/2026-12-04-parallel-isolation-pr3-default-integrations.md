# Parallel isolation PR3: the default-integration family

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let 74 more test items run under `-n`: run every default-integration test as `isolated_user` in its own two projects, stop the deployment-wide `IntegrationUtils.delete_integrations_by_type` cleanup that deletes the session `jira_integration`, `gitlab_integration`, `ado_integration` and `github_integration` of tests on other workers, and sign the public-Git UI tests in as `platform_user`.

**Decision (overrides Task 11 and open question 2 below):** the public-Git UI tests sign in as `platform_user`, not `isolated_user`. `platform_user` grants no platform role, so the tests keep `prod_regression`.

**Architecture:** `IsolatedUser` gains `integration_utils` and `datasource_utils` bound to its client. The root `tests/conftest.py` gains function-scoped factories that create as `isolated_user` and delete after the test: `isolated_integration`, `isolated_datasources`, `isolated_tool_assistant`, `isolated_workflow`, `isolated_workflow_with_assistant`, `isolated_workflow_with_tool`; `isolated_workflow_with_virtual_assistant` takes the full argument list of `workflow_with_virtual_assistant`. The workflow factories share one implementation with the harness-account fixtures (`workflow`, `workflow_with_*`) through module-level builders. Each converted test maps the shared `test_project_name` to `isolated_user.project_a` and the "other project" `PROJECT` to `isolated_user.project_b`, so every precedence case keeps its meaning. Each converted module sets one `xdist_group`, so it runs on one worker against one user. With no caller left, `delete_integrations_by_type` is deleted. The guided-tour dismissal moves into `BasePage`, because a fresh user sees every first-visit tour. The `pytest_collection_modifyitems` hook stays until PR4.

**Tech Stack:** pytest 8, pytest-xdist (`--dist=loadgroup`), pytest-playwright, `codemie-sdk-python`, Poetry.

**Spec:** `docs/superpowers/specs/2026-12-04-parallel-isolation-design.md` (sections "Default-integration family", "UI datasource login", "Delivery" item 3, "Verification", PR3 line).

**Branch:** `test/parallel-isolation-integrations`, stacked on PR2 (`test/parallel-isolation-user`). Stay on it.

## Global Constraints

- The repository is public. Do not put a ticket key, internal host, personal e-mail, customer name or personal home path in any tracked file, commit message, branch name or PR text. Write every command relative to the repository root (or to `codemie_test_harness/tests` where a step says so), never as an absolute `/Users/...` path. Put temporary files under `"${TMPDIR:-/tmp}"`.
- Commit and PR title format: `<type>(test-harness): <subject>`. Every commit message ends with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Stage files by name. Never use `git add -A` or `git add .`. `poetry.lock` and `docs/codemie/` have unrelated local changes: never stage them.
- Run every command from the repository root, unless a step says otherwise.
- A collect-only run still runs the session cleanup against the stand configured in `codemie_test_harness/.env`. That stand must be a non-prod stand (the preview stand). Never print a value from `.env` or a credential.
- No prod runs.
- Do not reorder existing markers. Change only the lines this plan names.
- Line numbers refer to the file as it is before the task edits it. When one task changes several blocks of one file, locate each block by the text the step quotes (or apply the replacements bottom-up), because an earlier replacement shifts the lines below it.
- If a feature a test needs is disabled on the stand (retrieval, an integration's settings, a credential type), STOP and report it to the controller. Never skip, deselect or mark around it.
- A test that fails after its change keeps (or gets back) its `not_for_parallel_run` marker and is reported with its failure output. Never mark it `xfail` without the controller's decision. A failure the controller confirms as a product defect gets an `@pytest.mark.xfail(strict=True, reason="<one-line defect description, no ticket key>")` test, never only a note in a report.
- zsh: never put a file list in an unquoted string variable (zsh does not split it). Write the paths out, or use an array (`files=(a.py b.py)` then `"${files[@]}"`).
- Cleanup goes in fixture teardown, never at the end of a test body. New code follows `.ai-run/guides/testing/strategy.md`, "Code rules": SDK calls through `client.<service>` or a `*_utils` wrapper, no `os.getenv()`, every new `.py` file carries the licence header from `scripts/license_template.txt`.
- `isolated_user` calls `update_admin_user(is_admin=True)` as the harness account. A test that takes it, directly or through any `isolated_*` factory, must never carry `prod_regression`.
- UI page objects (`strategy.md`, "E2E UI"): tests call page-object methods only; no locator and no `expect()` in a test body; elements are `@property` locators with a docstring; public methods carry `@step`; checks live in `should_*` methods using `expect()`.
- The `# @case <slug>_TC_<n>` comments and docstrings are ticket-free IDs: keep them as they are.

## Precedence mapping (every default-integration task uses it)

The old tests create in two shared projects: `test_project_name` (the assistant's or workflow's project) and `PROJECT` (an "other" project). The new tests use `isolated_user.project_a` for the first and `isolated_user.project_b` for the second.

| Old call | New call |
|---|---|
| `for integration_type in IntegrationType: integration_utils.delete_integrations_by_type(...)` | delete the loop; a fresh user has nothing to clear |
| `integration_utils.create_user_integration(T, C, test_project_name)` | `isolated_integration(IntegrationType.USER, T, C)` |
| `integration_utils.create_user_integration(T, C, PROJECT)` | `isolated_integration(IntegrationType.USER, T, C, project_name=isolated_user.project_b)` |
| `integration_utils.create_global_integration(T, C, test_project_name)` | `isolated_integration(IntegrationType.USER, T, C, is_global=True)` |
| `integration_utils.create_global_integration(T, C, PROJECT)` | `isolated_integration(IntegrationType.USER, T, C, project_name=isolated_user.project_b, is_global=True)` |
| `integration_utils.create_project_integration(T, C, test_project_name)` | `isolated_integration(IntegrationType.PROJECT, T, C)` |
| `general_integration(integration_type=X, credential_type=T, credential_values=C, project_name=test_project_name)` | `isolated_integration(integration_type=X, credential_type=T, credential_values=C)` |
| `assistant(toolkit, tool, project_name=test_project_name)` | `isolated_tool_assistant(toolkit, tool)` |
| `assistant(toolkit, tool, context=ctx, project_name=test_project_name)` | `isolated_tool_assistant(toolkit, tool, context=ctx)` |
| `assistant_utils.ask_assistant(...)` | `isolated_user.assistant_utils.ask_assistant(...)` |
| `datasource_utils.create_gitlab_datasource(..., project_name=test_project_name)` | `isolated_user.datasource_utils.create_gitlab_datasource(..., project_name=isolated_user.project_a)` |
| `created_datasources.append(ds)` | `isolated_datasources.append(ds)` |
| the delete loop *after* a datasource was created with `_git_integration` | `isolated_user.integration_utils.delete_integration(<the integration the datasource was created with>)`, then go on with the next create |
| `workflow_with_assistant(a, prompt)` (no project: the old default `PROJECT`) | `isolated_workflow_with_assistant(a, prompt, project_name=isolated_user.project_b)` |
| `workflow_with_virtual_assistant(name, tool[, datasource_ids=...], project_name=test_project_name)` | `isolated_workflow_with_virtual_assistant(name, tool[, datasource_ids=...])` |
| `workflow_with_tool(name, tool, project_name=test_project_name)` | `isolated_workflow_with_tool(name, tool)` |
| `workflow_utils.<method>(...)` | `isolated_user.workflow_utils.<method>(...)` |

`T` is the `CredentialTypes` member, `C` the credentials. Drop every fixture the body no longer uses from the signature (`integration_utils`, `assistant`, `assistant_utils`, `datasource_utils`, `created_datasources`, `general_integration`, `workflow_with_*`, `workflow_utils`, and the unused `gitlab_datasource`); keep `similarity_check`, `seeded`, `code_context`, `default_embedding_llm` and the parametrize arguments. Remove the imports that become unused (`PROJECT`, `test_project_name`); `poetry run ruff check` flags any left.

## Baseline counts

Measured on 2026-12-04 with `poetry run pytest --collect-only -q -n 2 <paths>`, run from `codemie_test_harness/tests`:

| Path set | Before | After this PR |
|---|---|---|
| `assistant/default_integrations` (Task 4) | `no tests collected (21 deselected)` | `21 tests collected` |
| `workflow/assistant_tools/default_integrations` (Task 5) | `no tests collected (21 deselected)` | `21 tests collected` |
| `workflow/virtual_assistant_tools/default_integrations` (Task 6) | `no tests collected (21 deselected)` | `21 tests collected` |
| `workflow/direct_tools_calling/default_integrations` (Task 7) | `no tests collected (14 deselected)` | `14 tests collected` |
| `integrations/project/test_default_integrations.py integrations/project/test_ms_teams_integration.py` (Task 8) | `5/17 tests collected (12 deselected)` | `17 tests collected` |
| `integrations/user/test_default_integrations.py assistant/integrations/test_integration_validation.py` (Task 9) | `no tests collected (13 deselected)` | `13 tests collected` |
| `ui/datasource/test_public_git_datasource.py` (Task 11) | `no tests collected (2 deselected)` | `2 tests collected` |

Repository-wide, `grep -rh "@pytest.mark.not_for_parallel_run" codemie_test_harness/tests --include='*.py' | wc -l` prints `78` before this PR and `4` after it (left for PR4: `skill/test_skill_content_length_limit.py`, `ui/budgets/test_project_models_tab_model_status.py`, `workspace_scripts/test_script_tool_calling_switch.py`, `workspace_scripts/test_skill_files_gating.py`).

## Risks and open questions

1. **Does a GLOBAL integration of one user reach other users' tools?** The integration form says a global integration "will become versatile" across projects, which reads as "across the owner's projects". But PR2 found that the USER-scope list returns global integrations other users own (`_remove_integrations` filters on `user_id` for that reason). If default resolution also uses another user's global integration, an invalid global Jira, ADO or Git integration that one module creates (the `USER-global-*` cases) can break the "global" cases of a module on another worker, and the `integrations/project` and `integrations/user` Jira, ADO and Git cases. Task 2, Step 5 settles it with a probe before any test moves. If the probe shows the reach, STOP: the containment the controller then decides on is one `xdist_group` per credential type (`default_integrations_jira`, `default_integrations_ado`, `default_integrations_git`) across the converted modules, instead of one per module. Old behaviour was worse either way: the harness account created those global integrations itself and every harness-account test of the type resolved them.
2. **The public-Git UI tests lose `prod_regression`.** `isolated_user` grants a platform role through the harness account, which production lacks. A prod-safe alternative would be `platform_user` (no role grant), if a plain user may create a datasource in its personal project and sees no Git integration there. The spec names `isolated_user`; the plan follows it. Controller: confirm, or switch Task 11 to `platform_user`.
3. **Spec classification of `integrations/user/test_default_integrations.py` and `test_integration_validation.py`.** The spec puts them under "own project only". The plan runs them as `isolated_user` instead: in a fresh project of the harness account, the harness account's own USER and global integrations (for example the global ones `ui/datasource/conftest.py::managed_integration` creates) would still compete in the precedence.
4. **Workflow project in `workflow/assistant_tools`.** The old tests created the workflow in the default `PROJECT` and the assistant in `test_project_name`. The plan keeps that split (`project_b` for the workflow, `project_a` for the assistant). Not settled from the code: whether resolution follows the workflow's or the assistant's project; keeping the split preserves whatever the old tests proved.
5. **`xdist_group` names.** The spec suggests the module stem, but `test_default_integrations_for_tool` and its siblings repeat in four directories, and `test_default_integrations` in two; one stem as the group name would pin unrelated modules to one worker. The plan uses unique names (`default_integrations_<area>_<kind>`).
6. **Keycloak load.** 13 grouped modules plus the UI module and the Task 2 probe add 15 admin users per run of this set, one per module.
7. **Run time.** Each module runs its 5 to 12 LLM-backed tests on one worker; the four directories still spread over workers.

---

### Task 1: One guided-tour helper in `BasePage`

A fresh user sees every first-visit "Guided Tour Available" dialog. Three page objects carry their own copy of the dismissal; the datasource list page has none. Move it into `BasePage`, so every page object has it.

**Files:**
- Modify: `codemie_test_harness/tests/ui/pageobject/base_page.py` (imports at lines 19-20; add after `close_onboarding_popup`, ending at line ~277)
- Modify: `codemie_test_harness/tests/ui/pageobject/assistants/create_edit_assistant_page.py:55-56,128-135,1379-1395`
- Modify: `codemie_test_harness/tests/ui/pageobject/datasources/create_edit_datasource_page.py:19,65-66,332-339,930-945`
- Modify: `codemie_test_harness/tests/ui/pageobject/integrations/integration_form_page.py:26,84-87,123,126-133,139`
- Modify: `.ai-run/guides/testing/strategy.md` (section "Execution traps", the "First-visit guided tour" bullet)

**Interfaces:**
- Produces: `BasePage.GUIDED_TOUR_WAIT_MS = 3000`; `BasePage.guided_tour_dismiss_button -> Locator` (property); `BasePage.dismiss_guided_tour_if_shown() -> self` (`@step`). Removed: `IntegrationFormPage.maybe_later_button`, `IntegrationFormPage.dismiss_guided_tour()`.
- Callers that keep working unchanged: `CreateEditAssistantPage.save_when_unmasked`, `ui/datasource/test_edit_confluence_embedding_model.py:93,101`.

- [ ] **Step 1: Confirm the callers**

```bash
grep -rn "dismiss_guided_tour\|maybe_later_button\|guided_tour_dismiss_button\|GUIDED_TOUR_WAIT_MS" codemie_test_harness/tests --include='*.py'
```

Expected: hits only in the three page objects and `ui/datasource/test_edit_confluence_embedding_model.py`. Any other hit: rename it to `dismiss_guided_tour_if_shown()` in Step 4 too.

- [ ] **Step 2: Add the helper to `BasePage`**

Replace the imports at lines 19-20

```python
from playwright.sync_api import expect, Locator
from reportportal_client import step
```

with

```python
from playwright.sync_api import expect, Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from reportportal_client import step
```

Add a class constant directly under the class docstring of `BasePage` (before `def __init__`):

```python
    # How long to wait for the one-time 'Guided Tour Available' dialog.
    GUIDED_TOUR_WAIT_MS = 3000
```

Add after the `close_onboarding_popup` method:

```python
    @property
    def guided_tour_dismiss_button(self) -> Locator:
        """'Maybe Later' button of the 'Guided Tour Available' dialog.

        The app shows the dialog once per user on the first visit to a form or list, and
        stores the seen tours server-side; it blocks every click until dismissed. A fresh
        user (isolated_user) sees every tour.
        """
        return self.page.get_by_role("button", name="Maybe Later")

    @step
    def dismiss_guided_tour_if_shown(self):
        """Dismiss the 'Guided Tour Available' dialog when it shows up.

        The dialog appears asynchronously once the page has loaded, and only on the
        user's first visit, so wait a bounded time for it; when it never shows up there
        is nothing to dismiss.
        """
        try:
            self.guided_tour_dismiss_button.wait_for(
                state="visible", timeout=self.GUIDED_TOUR_WAIT_MS
            )
        except PlaywrightTimeoutError:
            return self
        self.guided_tour_dismiss_button.click()
        expect(self.guided_tour_dismiss_button).to_be_hidden()
        return self
```

- [ ] **Step 3: Delete the copies in the assistant and datasource pages**

In `create_edit_assistant_page.py` delete lines 55-56:

```python
    # How long to wait for the one-time 'Guided Tour Available' dialog on the form.
    GUIDED_TOUR_WAIT_MS = 3000
```

the `guided_tour_dismiss_button` property (lines 128-135) and the `dismiss_guided_tour_if_shown` method (lines 1379-1395, from its `@step` to its `return self`). Keep `SAVE_CLICK_WAIT_MS`, `dialog_mask`, `save_when_unmasked` and the `PlaywrightTimeoutError` import (lines 763, 838 and 1413 still use it).

In `create_edit_datasource_page.py` delete lines 65-66 (the comment and `GUIDED_TOUR_WAIT_MS = 3000`), the `guided_tour_dismiss_button` property (lines 332-339) and the `dismiss_guided_tour_if_shown` method (lines 930-945). Line 941 was the only user of `PlaywrightTimeoutError`, so replace line 19

```python
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, expect
```

with

```python
from playwright.sync_api import expect
```

- [ ] **Step 4: Point `IntegrationFormPage` at the helper**

In `integration_form_page.py` delete the `maybe_later_button` property (lines 84-87) and the `dismiss_guided_tour` method (lines 126-133, `@step` through `return self`). Replace the two calls `self.dismiss_guided_tour()` (in `navigate_to`, line 123, and in `wait_until_open`, line 139) with `self.dismiss_guided_tour_if_shown()`. Line 131 was the only user of `PlaywrightTimeoutError`: delete the import at line 26.

- [ ] **Step 5: Update the tour trap in `strategy.md`**

Replace

```
- **First-visit guided tour.** A "Guided Tour Available" dialog appears once per user on the first visit to a form, and seen tours are stored server-side, so a localStorage override at login does not suppress it for the shared UI account. Page objects dismiss it with `dismiss_guided_tour_if_shown()` (`CreateEditAssistantPage.dismiss_guided_tour_if_shown()`, `CreateEditDatasourcePage.dismiss_guided_tour_if_shown()` and `IntegrationFormPage.dismiss_guided_tour()`); call it before interacting with a form that shows the tour.
```

with

```
- **First-visit guided tour.** A "Guided Tour Available" dialog appears once per user on the first visit to a form or list, and seen tours are stored server-side, so a localStorage override at login does not suppress it, neither for the shared UI account nor for a fresh user such as `isolated_user`, who sees every tour. Every page object inherits `BasePage.dismiss_guided_tour_if_shown()`; call it before interacting with a page that can show the tour. It waits up to 3 s when no tour comes, so call it only where one can appear.
```

- [ ] **Step 6: Check and run the UI tests that dismiss the tour**

```bash
poetry run ruff check codemie_test_harness/tests/ui/pageobject && poetry run ruff format --check codemie_test_harness/tests/ui/pageobject
grep -rn "dismiss_guided_tour()\|maybe_later_button\|GUIDED_TOUR_WAIT_MS" codemie_test_harness/tests --include='*.py'
```

Expected: ruff passes; the grep prints only `base_page.py` (the constant and its use).

Then on the stand:

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 --ui-headless \
  codemie_test_harness/tests/ui/datasource/test_edit_confluence_embedding_model.py \
  codemie_test_harness/tests/ui/assistants/test_assistant_marketplace_clone.py \
  codemie_test_harness/tests/ui/integrations/test_integrations_list.py
```

Expected: no failures (the same result as on the branch before this task; a failure that also fails before the change is reported, not fixed here).

- [ ] **Step 7: Commit**

```bash
git add codemie_test_harness/tests/ui/pageobject/base_page.py \
  codemie_test_harness/tests/ui/pageobject/assistants/create_edit_assistant_page.py \
  codemie_test_harness/tests/ui/pageobject/datasources/create_edit_datasource_page.py \
  codemie_test_harness/tests/ui/pageobject/integrations/integration_form_page.py \
  .ai-run/guides/testing/strategy.md
git commit -m "refactor(test-harness): dismiss the first-visit tour through one BasePage helper

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Integrations, datasources and tool assistants of `isolated_user`

**Files:**
- Modify: `codemie_test_harness/tests/utils/isolated_user.py` (imports, `IsolatedUser`, the `yield IsolatedUser(...)` call)
- Modify: `codemie_test_harness/tests/conftest.py`: add fixtures after `isolated_assistant` (ends at line 1450)
- Temporary, never staged: `codemie_test_harness/tests/test_zz_probe_global_reach.py`

**Interfaces:**
- Consumes: `IntegrationUtils.create_integration(credential_type, credential_values, setting_type=None, project_name=None, integration_alias=None, is_global=False)`, `IntegrationUtils.delete_integration_if_exists(integration)`, `DataSourceUtils.safe_delete_datasource(datasource)`, fixtures `isolated_user`, `isolated_assistant`.
- Produces:
  - `IsolatedUser.integration_utils: IntegrationUtils`, `IsolatedUser.datasource_utils: DataSourceUtils`, both bound to `IsolatedUser.client`.
  - Fixture `isolated_integration` (function scope) -> factory `(integration_type, credential_type, credential_values, integration_alias=None, project_name=None, is_global=False) -> Integration`; `project_name` defaults to `isolated_user.project_a`; every integration is deleted after the test (a 404 is ignored, so a test may delete one itself).
  - Fixture `isolated_datasources` (function scope) -> `list`; append a datasource `isolated_user` created; deleted after the test.
  - Fixture `isolated_tool_assistant` (function scope) -> factory `(toolkit, tool_name, context=None, project_name=None) -> Assistant`: one tool, no integration attached, system prompt `COMMON_ASSISTANT_SYSTEM_PROMPT`, project `isolated_user.project_a` unless given.

- [ ] **Step 1: Bind the two helpers to the user's client**

In `isolated_user.py` add the import (alphabetical, after `conversation_utils`):

```python
from codemie_test_harness.tests.utils.datasource_utils import DataSourceUtils
```

In `IsolatedUser`, after `analytics_utils: AnalyticsUtils`, add:

```python
    integration_utils: IntegrationUtils
    datasource_utils: DataSourceUtils
```

and extend the docstring's last sentence: `The password lets a UI test sign in as this user; integration_utils and datasource_utils act as this user, for the integrations a tool or datasource of this user resolves.`

In `isolated_user_session`, in the `yield IsolatedUser(...)` call, after `analytics_utils=AnalyticsUtils(user_client),` add:

```python
                integration_utils=IntegrationUtils(user_client),
                datasource_utils=DataSourceUtils(user_client),
```

- [ ] **Step 2: Add the three factories to `tests/conftest.py`**

Insert after `isolated_assistant` (after line 1450, before `isolated_workflow_with_virtual_assistant`):

```python
@pytest.fixture
def isolated_integration(isolated_user):
    """Factory: an integration of isolated_user; every one is deleted after the test.

    Takes the arguments of general_integration. The project defaults to
    isolated_user.project_a. A test may delete an integration itself; its teardown then
    ignores the 404.
    """
    created = []

    def _create(
        integration_type: IntegrationType,
        credential_type: CredentialTypes,
        credential_values: List[CredentialValues],
        integration_alias: str = None,
        project_name: str = None,
        is_global: bool = False,
    ):
        integration = isolated_user.integration_utils.create_integration(
            setting_type=integration_type,
            credential_type=credential_type,
            credential_values=credential_values,
            integration_alias=integration_alias,
            project_name=project_name or isolated_user.project_a,
            is_global=is_global,
        )
        created.append(integration)
        return integration

    yield _create
    for integration in created:
        try:
            isolated_user.integration_utils.delete_integration_if_exists(integration)
        except Exception as e:
            logger.warning(f"Failed to delete integration {integration.id}: {e}")


@pytest.fixture
def isolated_datasources(isolated_user):
    """List collecting datasources isolated_user creates in a test body; deleted after the test, also when it fails."""
    datasources = []
    yield datasources
    for datasource in reversed(datasources):
        isolated_user.datasource_utils.safe_delete_datasource(datasource)


@pytest.fixture
def isolated_tool_assistant(isolated_assistant):
    """Factory: an assistant of isolated_user with one tool and no integration attached.

    The tool resolves its integration in the platform's default order (user, global,
    project), which the default-integration tests check. context is one Context, for
    example code_context(datasource). The project defaults to isolated_user.project_a.
    """

    def _create(toolkit, tool_name, context=None, project_name=None):
        kwargs = {
            "toolkits": [
                ToolKitDetails(toolkit=toolkit, tools=[ToolDetails(name=tool_name)])
            ],
            "context": [context] if context else [],
            "system_prompt": COMMON_ASSISTANT_SYSTEM_PROMPT,
        }
        if project_name:
            kwargs["project_name"] = project_name
        return isolated_assistant(**kwargs)

    return _create
```

`IntegrationType`, `CredentialTypes`, `CredentialValues`, `List`, `ToolKitDetails`, `ToolDetails`, `COMMON_ASSISTANT_SYSTEM_PROMPT` and `logger` are already imported in `tests/conftest.py`; check with `poetry run ruff check codemie_test_harness/tests/conftest.py`.

- [ ] **Step 3: Check**

```bash
poetry run ruff check codemie_test_harness/tests/conftest.py codemie_test_harness/tests/utils/isolated_user.py
poetry run ruff format --check codemie_test_harness/tests/conftest.py codemie_test_harness/tests/utils/isolated_user.py
```

Expected: both pass.

- [ ] **Step 4: Write the probe (never staged)**

Create `codemie_test_harness/tests/test_zz_probe_global_reach.py`:

```python
"""Temporary probe: does a global integration of one user reach another user's tool? Never commit."""

import pytest
from codemie_sdk.models.integration import CredentialTypes, IntegrationType

from codemie_test_harness.tests.enums.tools import ProjectManagementTool, Toolkit
from codemie_test_harness.tests.test_data.pm_tools_test_data import JIRA_TOOL_PROMPT
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.isolated_user import isolated_user_session


@pytest.mark.api
def test_probe_global_integration_reach(
    isolated_user,
    isolated_integration,
    isolated_tool_assistant,
    keycloak_utils,
    user_utils,
    project_utils,
    default_llm,
    seeded,
):
    own = isolated_tool_assistant(Toolkit.PROJECT_MANAGEMENT, ProjectManagementTool.JIRA)
    owner_global = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.JIRA,
        CredentialsManager.jira_credentials(),
        project_name=isolated_user.project_b,
        is_global=True,
    )
    _, own_tools = isolated_user.assistant_utils.ask_assistant(
        own, seeded(JIRA_TOOL_PROMPT), minimal_response=False
    )
    print("OWNER triggered tools:", own_tools)
    with isolated_user_session(keycloak_utils, user_utils, project_utils) as other:
        listed = other.integration_utils.list_integrations(
            IntegrationType.USER, per_page=200
        )
        print("OTHER lists the owner's global:", owner_global.id in [i.id for i in listed])
        other_assistant = other.assistant_utils.create_assistant(
            llm_model_type=default_llm.base_name,
            toolkits=own.toolkits,
            project_name=other.project_a,
        )
        response, other_tools = other.assistant_utils.ask_assistant(
            other_assistant, seeded(JIRA_TOOL_PROMPT), minimal_response=False
        )
        print("OTHER triggered tools:", other_tools)
        print("OTHER response:", str(response)[:600])
```

The second user's assistant and both projects go with that user's teardown.

- [ ] **Step 5: Run the probe, report, delete it**

From `codemie_test_harness/tests`:

```bash
poetry run pytest -s -v --reruns 0 test_zz_probe_global_reach.py 2>&1 | grep -E "OWNER|OTHER|passed|failed|error"
rm test_zz_probe_global_reach.py
```

Read the output:
- The owner's tool call works (its own global integration in `project_b` serves its assistant in `project_a`): the fixtures work. If it does not, STOP and report: the factories or the precedence assumption are wrong.
- The other user's response shows the seeded Jira issue data (the call succeeded): a global integration reaches other users. STOP and report to the controller with the printed lines ("Risks and open questions", item 1). Do not go on with Task 4.
- The other user's response says no Jira integration is configured or the call failed for lack of credentials: global integrations stay with their owner. Report "no cross-user reach" and the "OTHER lists" line, then go on.

Confirm the probe file is gone: `git status --short` must not list it.

- [ ] **Step 6: Commit**

```bash
git add codemie_test_harness/tests/utils/isolated_user.py codemie_test_harness/tests/conftest.py
git commit -m "test(test-harness): give isolated_user integration, datasource and tool-assistant factories

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Workflow factories for `isolated_user`, sharing one implementation

The workflow tasks need `isolated_user` counterparts of `workflow_with_assistant`, `workflow_with_virtual_assistant` (with tools and datasources) and `workflow_with_tool`. Move the bodies of the harness-account fixtures into module-level builders that take the create function, so both sets use one implementation.

**Files:**
- Modify: `codemie_test_harness/tests/conftest.py:1453-1500` (`isolated_workflow_with_virtual_assistant`) and `:2694-2853` (`workflow`, `workflow_with_virtual_assistant`, `workflow_with_assistant`, `workflow_with_tool`)

**Interfaces:**
- Consumes: `isolated_user.workflow_utils`, `isolated_user.project_a`, `WorkflowUtils.create_workflow(...)`, `WorkflowUtils.delete_workflow(workflow)`.
- Produces (module-level in `tests/conftest.py`):
  - `_sequential_workflow_factory(workflow_utils, created_workflows: list, default_project_name: str | None = None) -> Callable[..., Workflow]` with the arguments of `workflow` (`workflow_name, tool_model, assistant_model, state_model, project_name, description, headroom`).
  - `_delete_workflows(workflow_utils, created_workflows) -> None`.
  - `_virtual_assistant_workflow_factory(create_workflow, default_llm)`, `_assistant_workflow_factory(create_workflow, default_llm)`, `_tool_workflow_factory(create_workflow)`: return the factories `workflow_with_virtual_assistant`, `workflow_with_assistant`, `workflow_with_tool` returned before, unchanged in arguments and behaviour.
- Fixtures (function scope): `isolated_workflow` (create in `isolated_user.project_a` unless `project_name` is given; deleted after the test), `isolated_workflow_with_virtual_assistant(assistant_and_state_name, tool_names=None, integration=None, system_prompt=COMMON_ASSISTANT_SYSTEM_PROMPT, task=None, mcp_servers=None, datasource_ids=None, project_name=None, skill_ids=None, headroom=None)`, `isolated_workflow_with_assistant(assistant, prompt, project_name=None)`, `isolated_workflow_with_tool(tool_and_state_name, tool_name, tool_args=None, integration=None, datasource_ids=None, project_name=None)`.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q 2>&1 | tail -1
```

Note the count (no `-n`: every test is collected).

- [ ] **Step 2: Replace the harness-account workflow fixtures with builders**

Replace the whole block from `@pytest.fixture(scope="function")` / `def workflow(workflow_utils):` (line 2694) through the end of `workflow_with_tool` (`return _create_workflow`, line 2853) with:

```python
def _sequential_workflow_factory(
    workflow_utils, created_workflows, default_project_name=None
):
    """Factory creating a one-state SEQUENTIAL workflow through workflow_utils.

    Every workflow it creates is appended to created_workflows, for the calling fixture's
    teardown (_delete_workflows). project_name falls back to default_project_name; None
    leaves the choice to WorkflowUtils.
    """

    def _create_workflow(
        workflow_name=None,
        tool_model=None,
        assistant_model=None,
        state_model=None,
        project_name=None,
        description=None,
        headroom=None,
    ):
        workflow_name = workflow_name if workflow_name else get_random_name()

        workflow_yaml = WorkflowYamlModel(
            tools=[tool_model] if tool_model else [],
            assistants=[assistant_model] if assistant_model else [],
            states=[state_model],
        )

        yaml_dict = workflow_yaml.model_dump(exclude_none=True)
        # Top-level Headroom block of the workflow YAML (``headroom:``); the YAML model
        # has no field for it.
        if headroom is not None:
            yaml_dict["headroom"] = headroom
        yaml_content = prepare_yaml_content(yaml_dict)

        created_workflow = workflow_utils.create_workflow(
            workflow_name=workflow_name,
            workflow_type=WorkflowMode.SEQUENTIAL,
            description=description,
            shared=True,
            workflow_yaml=yaml_content,
            project_name=project_name or default_project_name,
        )
        created_workflows.append(created_workflow)
        return created_workflow

    return _create_workflow


def _delete_workflows(workflow_utils, created_workflows):
    """Delete every workflow of the list; a failure (a test may have deleted one itself) is
    logged so it cannot skip the cleanup of the others."""
    for created_workflow in created_workflows:
        try:
            workflow_utils.delete_workflow(created_workflow)
        except Exception as e:
            logger.warning(f"Failed to delete workflow {created_workflow.id}: {e}")


def _virtual_assistant_workflow_factory(create_workflow, default_llm):
    """Factory: a one-state workflow whose state runs an inline (virtual) assistant."""

    def _create_workflow(
        assistant_and_state_name,
        tool_names=None,
        integration=None,
        system_prompt=COMMON_ASSISTANT_SYSTEM_PROMPT,
        task=None,
        mcp_servers=None,
        datasource_ids=None,
        project_name=None,
        skill_ids=None,
        headroom=None,
    ):
        # Normalize tool_names to a tuple; allow None or single or tuple
        if tool_names is None:
            tool_names_tuple = ()
        elif isinstance(tool_names, tuple):
            tool_names_tuple = tool_names
        else:
            tool_names_tuple = (tool_names,)

        tools_list = [
            ToolModel(
                name=tool_enum.value,
                integration_alias=integration.alias if integration else None,
            )
            for tool_enum in tool_names_tuple
        ]

        assistant = AssistantModel(
            id=assistant_and_state_name,
            model=default_llm.base_name,
            system_prompt=system_prompt,
            datasource_ids=datasource_ids,
            skill_ids=skill_ids,
            tools=tools_list,
            mcp_servers=mcp_servers,
        )

        state = StateModel(
            id=assistant_and_state_name,
            assistant_id=assistant_and_state_name,
            task=task,
        )

        return create_workflow(
            assistant_model=assistant,
            state_model=state,
            project_name=project_name,
            headroom=headroom,
        )

    return _create_workflow


def _assistant_workflow_factory(create_workflow, default_llm):
    """Factory: a one-state workflow whose state runs an existing assistant."""

    def _create_workflow(assistant, prompt, project_name=None):
        assistant_model = AssistantModel(
            id=assistant.name,
            model=default_llm.base_name,
            assistant_id=assistant.id,
        )
        state_model = StateModel(
            id=assistant.name,
            assistant_id=assistant.name,
            task=prompt,
        )

        return create_workflow(
            assistant_model=assistant_model,
            state_model=state_model,
            project_name=project_name,
        )

    return _create_workflow


def _tool_workflow_factory(create_workflow):
    """Factory: a one-state workflow whose state calls one tool directly."""

    def _create_workflow(
        tool_and_state_name,
        tool_name,
        tool_args=None,
        integration=None,
        datasource_ids=None,
        project_name=None,
    ):
        state_model = StateModel(id=tool_and_state_name, tool_id=tool_and_state_name)

        tool_model = ToolModel(
            id=tool_and_state_name,
            tool=tool_name.value,
            integration_alias=integration.alias if integration else None,
            tool_args=tool_args,
            datasource_ids=datasource_ids,
        )

        return create_workflow(
            tool_model=tool_model, state_model=state_model, project_name=project_name
        )

    return _create_workflow


@pytest.fixture(scope="function")
def workflow(workflow_utils):
    created_workflows: list[Workflow] = []
    yield _sequential_workflow_factory(workflow_utils, created_workflows)
    _delete_workflows(workflow_utils, created_workflows)


@pytest.fixture(scope="function")
def workflow_with_virtual_assistant(workflow, default_llm):
    """Create workflow with virtual assistant"""
    return _virtual_assistant_workflow_factory(workflow, default_llm)


@pytest.fixture(scope="function")
def workflow_with_assistant(workflow, default_llm):
    """Create workflow with specific assistant id"""
    return _assistant_workflow_factory(workflow, default_llm)


@pytest.fixture(scope="function")
def workflow_with_tool(workflow):
    """Create workflow with tool"""
    return _tool_workflow_factory(workflow)
```

Before replacing, diff the old bodies against the builders above (`git diff` after the edit): the only change inside a body is `workflow(` → `create_workflow(` and `project_name=project_name` → `project_name=project_name or default_project_name`.

- [ ] **Step 3: Replace `isolated_workflow_with_virtual_assistant` and add the other isolated factories**

Replace the whole `isolated_workflow_with_virtual_assistant` fixture (lines 1453-1500) with:

```python
@pytest.fixture
def isolated_workflow(isolated_user):
    """Factory: a one-state workflow of isolated_user, the counterpart of workflow.

    Created in isolated_user.project_a unless project_name is given; every workflow is
    deleted after the test.
    """
    created_workflows = []
    yield _sequential_workflow_factory(
        isolated_user.workflow_utils, created_workflows, isolated_user.project_a
    )
    _delete_workflows(isolated_user.workflow_utils, created_workflows)


@pytest.fixture
def isolated_workflow_with_virtual_assistant(isolated_workflow, default_llm):
    """Factory: workflow_with_virtual_assistant as isolated_user, in its project_a by default."""
    return _virtual_assistant_workflow_factory(isolated_workflow, default_llm)


@pytest.fixture
def isolated_workflow_with_assistant(isolated_workflow, default_llm):
    """Factory: workflow_with_assistant as isolated_user, in its project_a by default."""
    return _assistant_workflow_factory(isolated_workflow, default_llm)


@pytest.fixture
def isolated_workflow_with_tool(isolated_workflow):
    """Factory: workflow_with_tool as isolated_user, in its project_a by default."""
    return _tool_workflow_factory(isolated_workflow)
```

The old `isolated_workflow_with_virtual_assistant(assistant_and_state_name, task=None, headroom=None)` call in `headroom/test_headroom_compression.py:165` passes `task` and `headroom` by keyword, so it keeps working.

- [ ] **Step 4: Check**

```bash
poetry run ruff check codemie_test_harness/tests/conftest.py && poetry run ruff format --check codemie_test_harness/tests/conftest.py
```

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q 2>&1 | tail -1
```

Expected: ruff passes; the count equals Step 1's.

- [ ] **Step 5: Run tests of each factory on the stand**

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 \
  codemie_test_harness/tests/headroom/test_headroom_compression.py \
  codemie_test_harness/tests/conversations/test_conversation_workflow_execution_status.py \
  codemie_test_harness/tests/workflow/direct_tools_calling/test_workflow_with_access_management_tool.py \
  codemie_test_harness/tests/workflow/test_workflows.py
```

Expected: no failures (Headroom is opt-in per entity on the preview stand; the tests opt in themselves). A failure that also fails on the commit before this task is reported, not fixed here.

- [ ] **Step 6: Commit**

```bash
git add codemie_test_harness/tests/conftest.py
git commit -m "refactor(test-harness): build the workflow factories once for the harness account and isolated_user

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Assistant default-integration tests as `isolated_user`

**Files:**
- Modify: `codemie_test_harness/tests/assistant/default_integrations/test_default_integrations_for_tool.py` (Jira)
- Modify: `codemie_test_harness/tests/assistant/default_integrations/test_default_integrations_for_tool_kit.py` (Azure DevOps wiki)
- Modify: `codemie_test_harness/tests/assistant/default_integrations/test_default_integrations_for_tool_with_datasource.py` (GitLab with a code datasource)

**Interfaces:**
- Consumes: `isolated_user` (`.project_a`, `.project_b`, `.assistant_utils`, `.integration_utils`, `.datasource_utils`), `isolated_integration`, `isolated_datasources`, `isolated_tool_assistant` (Task 2).

Each file has five tests with the same five setups. After the conversion (`a` = `project_a`, `b` = `project_b`; valid/invalid credentials: Jira `jira_credentials()` / `invalid_jira_credentials()`, ADO `azure_devops_credentials()` / `invalid_ado_credentials()`, Git `gitlab_credentials()` / `invalid_git_credentials()`):

| Test | Integrations it creates | Datasource file only |
|---|---|---|
| `test_assistant_should_use_user_integration_by_default` (3 cases) | USER valid in a; GLOBAL invalid in a if `is_global`; PROJECT invalid in a if `project_integration` | the datasource uses the USER valid integration |
| `test_assistant_with_global_and_project_integration` | GLOBAL valid in b; PROJECT invalid in a | first GLOBAL valid in a → datasource → delete that integration |
| `test_assistant_with_project_integration_only` | PROJECT valid in a | the datasource uses the PROJECT valid integration |
| `test_assistant_with_global_valid_and_user_invalid_integration` | GLOBAL valid in b; USER invalid in b | first GLOBAL valid in a → datasource → delete that integration |
| `test_assistant_with_project_valid_and_user_invalid_integration` | PROJECT valid in a; USER invalid in b | first GLOBAL valid in a → datasource → delete that integration |

The assistant is always in `project_a`. This is the same order the old code created, with the "Precedence mapping" applied.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 assistant/default_integrations 2>&1 | grep collected
```

Expected: `no tests collected (21 deselected)`

- [ ] **Step 2: Convert `test_default_integrations_for_tool.py`**

Remove the imports `from codemie_test_harness.tests import PROJECT` and `from codemie_test_harness.tests.utils.constants import test_project_name`. Add after the imports:

```python
# Each test sets up its own precedence on the module's isolated_user; one worker, one user.
pytestmark = pytest.mark.xdist_group("default_integrations_assistant_tool")
```

Delete `@pytest.mark.not_for_parallel_run` from all five tests. Convert every body with the "Precedence mapping". The first test becomes:

```python
@pytest.mark.jira
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
@pytest.mark.parametrize(
    "user_integration, is_global, project_integration",
    integrations,
    ids=[
        f"{row[0].value}-{'global' if row[1] else 'None'}-{row[2].value if row[2] else 'None'}"
        for row in integrations
    ],
)
def test_assistant_should_use_user_integration_by_default(
    isolated_user,
    isolated_integration,
    isolated_tool_assistant,
    similarity_check,
    user_integration,
    is_global,
    project_integration,
    seeded,
):
    """
    Test to verify that an assistant should use USER integration by default
    if integration of all types [USER, GLOBAL, PROJECT] are available.
    """
    isolated_integration(
        IntegrationType.USER, CredentialTypes.JIRA, CredentialsManager.jira_credentials()
    )

    if is_global:
        isolated_integration(
            IntegrationType.USER,
            CredentialTypes.JIRA,
            CredentialsManager.invalid_jira_credentials(),
            is_global=True,
        )

    if project_integration:
        isolated_integration(
            IntegrationType.PROJECT,
            CredentialTypes.JIRA,
            CredentialsManager.invalid_jira_credentials(),
        )

    jira_assistant = isolated_tool_assistant(
        Toolkit.PROJECT_MANAGEMENT, ProjectManagementTool.JIRA
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        jira_assistant, seeded(JIRA_TOOL_PROMPT), minimal_response=False
    )

    assert_tool_triggered(ProjectManagementTool.JIRA, triggered_tools)
    similarity_check.check_similarity(response, seeded(RESPONSE_FOR_JIRA_TOOL))
```

and `test_assistant_with_global_valid_and_user_invalid_integration` becomes:

```python
@pytest.mark.jira
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_with_global_valid_and_user_invalid_integration(
    isolated_user, isolated_integration, isolated_tool_assistant, similarity_check, seeded
):
    """
    Test to verify that an assistant should use GLOBAL integration if USER integration is not valid,
    and both GLOBAL and USER integrations exist.
    GLOBAL integration has valid credentials, USER has invalid.
    """
    # Global valid integration, created in the user's other project.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.JIRA,
        CredentialsManager.jira_credentials(),
        project_name=isolated_user.project_b,
        is_global=True,
    )

    # User invalid integration, in the user's other project.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.JIRA,
        CredentialsManager.invalid_jira_credentials(),
        project_name=isolated_user.project_b,
    )

    jira_assistant = isolated_tool_assistant(
        Toolkit.PROJECT_MANAGEMENT, ProjectManagementTool.JIRA
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        jira_assistant, seeded(JIRA_TOOL_PROMPT), minimal_response=False
    )

    assert_tool_triggered(ProjectManagementTool.JIRA, triggered_tools)
    similarity_check.check_similarity(response, seeded(RESPONSE_FOR_JIRA_TOOL))
```

Keep each test's docstring and assertion lines as they are. Update the comment "Global integration is created in project which is different from the project of the assistant." to "The global integration is in the user's other project, not the assistant's."

- [ ] **Step 3: Convert `test_default_integrations_for_tool_kit.py`**

The same as Step 2 with `CredentialTypes.AZURE_DEVOPS`, `CredentialsManager.azure_devops_credentials()` / `invalid_ado_credentials()`, the assistant `isolated_tool_assistant(Toolkit.AZURE_DEVOPS_WIKI, AzureDevOpsWikiTool.GET_WIKI)` and `ado_wiki_prompt` / `ado_wiki_answer`. Group name:

```python
pytestmark = pytest.mark.xdist_group("default_integrations_assistant_tool_kit")
```

- [ ] **Step 4: Convert `test_default_integrations_for_tool_with_datasource.py`**

Remove `PROJECT` and `test_project_name` imports; add

```python
pytestmark = pytest.mark.xdist_group("default_integrations_assistant_datasource")
```

Delete `@pytest.mark.not_for_parallel_run` from all five tests; keep `@pytest.mark.requires_capability("retrieval")`. Drop `gitlab_datasource` from the first test's signature (it was never used). `test_assistant_with_global_and_project_integration` becomes:

```python
@pytest.mark.gitlab
@pytest.mark.requires_capability("retrieval")
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_with_global_and_project_integration(
    isolated_user,
    isolated_integration,
    isolated_datasources,
    isolated_tool_assistant,
    default_embedding_llm,
    code_context,
    similarity_check,
):
    """
    Test to verify that an assistant should use GLOBAL integration if USER integration is not available,
    and both GLOBAL and PROJECT integrations exist.
    GLOBAL integration has valid credentials, PROJECT has invalid.
    """
    # Create datasource
    datasource_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
        is_global=True,
    )
    git_datasource = isolated_user.datasource_utils.create_gitlab_datasource(
        setting_id=datasource_integration.id,
        embeddings_model=default_embedding_llm.base_name,
        project_name=isolated_user.project_a,
    )
    isolated_datasources.append(git_datasource)

    # Delete the datasource's integration, so the tool has to resolve one by default.
    isolated_user.integration_utils.delete_integration(datasource_integration)

    # Create only global (valid) and project (invalid) integrations.
    # The global integration is in the user's other project, not the assistant's.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
        project_name=isolated_user.project_b,
        is_global=True,
    )
    isolated_integration(
        IntegrationType.PROJECT,
        CredentialTypes.GIT,
        CredentialsManager.invalid_git_credentials(),
    )

    git_assistant = isolated_tool_assistant(
        Toolkit.GIT,
        GitTool.LIST_BRANCHES_IN_REPO,
        context=code_context(git_datasource),
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        git_assistant, git_tool_prompt, minimal_response=False
    )

    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)
    similarity_check.check_similarity(response, git_tool_answer)
```

Convert the other four with the table at the top of this task: in `..._global_valid_and_user_invalid_...` and `..._project_valid_and_user_invalid_...` the first three statements and the delete are the same as above; `..._user_integration_by_default` and `..._project_integration_only` create the datasource with the USER valid, respectively PROJECT valid, integration and delete nothing.

- [ ] **Step 5: Check and collect**

```bash
poetry run ruff check codemie_test_harness/tests/assistant/default_integrations && poetry run ruff format --check codemie_test_harness/tests/assistant/default_integrations
grep -rn "not_for_parallel_run\|delete_integrations_by_type\|test_project_name\|import PROJECT\|, PROJECT" codemie_test_harness/tests/assistant/default_integrations --include='*.py'
```

Expected: ruff passes; the grep prints nothing. From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 assistant/default_integrations 2>&1 | grep collected
```

Expected: `21 tests collected`

- [ ] **Step 6: Run on the stand**

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 codemie_test_harness/tests/assistant/default_integrations
```

Expected: `21 passed`. Check the log for `isolated_user teardown:` warnings (`... 2>&1 | grep "isolated_user teardown"`): there must be none. A failing test gets its marker back and is reported (Global Constraints).

- [ ] **Step 7: Commit**

```bash
git add codemie_test_harness/tests/assistant/default_integrations/test_default_integrations_for_tool.py \
  codemie_test_harness/tests/assistant/default_integrations/test_default_integrations_for_tool_kit.py \
  codemie_test_harness/tests/assistant/default_integrations/test_default_integrations_for_tool_with_datasource.py
git commit -m "test(test-harness): check assistant integration precedence as isolated_user

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Workflow-with-assistant default-integration tests as `isolated_user`

**Files:**
- Modify: `codemie_test_harness/tests/workflow/assistant_tools/default_integrations/test_default_integrations_for_tool.py` (Jira)
- Modify: `codemie_test_harness/tests/workflow/assistant_tools/default_integrations/test_default_integrations_for_tool_kit.py` (ADO wiki)
- Modify: `codemie_test_harness/tests/workflow/assistant_tools/default_integrations/test_default_integrations_for_tool_with_datasource.py` (GitLab with a datasource)

**Interfaces:**
- Consumes: `isolated_user`, `isolated_integration`, `isolated_datasources`, `isolated_tool_assistant` (Task 2); `isolated_workflow_with_assistant(assistant, prompt, project_name=None)` (Task 3); `isolated_user.workflow_utils.execute_workflow(workflow_id, state_name, ...)`, `isolated_user.workflow_utils.extract_triggered_tools_from_execution(workflow)`.

The five setups are the table of Task 4 (assistant in `project_a`). The workflow is created in `project_b`, as the old tests created it in the default `PROJECT` ("Risks and open questions", item 4). Test names start with `test_assistant_in_workflow_`.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`: `poetry run pytest --collect-only -q -n 2 workflow/assistant_tools/default_integrations 2>&1 | grep collected` → `no tests collected (21 deselected)`.

- [ ] **Step 2: Convert `test_default_integrations_for_tool.py`**

Remove the `PROJECT` and `test_project_name` imports; add

```python
# Each test sets up its own precedence on the module's isolated_user; one worker, one user.
pytestmark = pytest.mark.xdist_group("default_integrations_workflow_assistant_tool")
```

Delete `@pytest.mark.not_for_parallel_run` from all five tests and convert with the "Precedence mapping". `test_assistant_in_workflow_with_project_valid_and_user_invalid_integration` becomes:

```python
@pytest.mark.jira
@pytest.mark.workflow
@pytest.mark.workflow_with_assistant
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_in_workflow_with_project_valid_and_user_invalid_integration(
    isolated_user,
    isolated_integration,
    isolated_tool_assistant,
    isolated_workflow_with_assistant,
    similarity_check,
    seeded,
):
    """
    Test to verify that an assistant should use PROJECT integration if USER integration is not valid,
    and both PROJECT and USER integrations exist.
    PROJECT integration has valid credentials, USER has invalid.
    """
    # Project valid integration.
    isolated_integration(
        IntegrationType.PROJECT,
        CredentialTypes.JIRA,
        CredentialsManager.jira_credentials(),
    )

    # User invalid integration, in the user's other project.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.JIRA,
        CredentialsManager.invalid_jira_credentials(),
        project_name=isolated_user.project_b,
    )

    jira_assistant = isolated_tool_assistant(
        Toolkit.PROJECT_MANAGEMENT, ProjectManagementTool.JIRA
    )

    test_workflow = isolated_workflow_with_assistant(
        jira_assistant, seeded(JIRA_TOOL_PROMPT), project_name=isolated_user.project_b
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, jira_assistant.name
    )

    triggered_tools = isolated_user.workflow_utils.extract_triggered_tools_from_execution(
        test_workflow
    )
    assert_tool_triggered(ProjectManagementTool.JIRA, triggered_tools)

    similarity_check.check_similarity(response, seeded(RESPONSE_FOR_JIRA_TOOL))
```

The old tests rebound the fixture name (`workflow_with_assistant = workflow_with_assistant(...)`); use a new local name (`test_workflow`) as above. Keep the docstring and assertion lines of each test.

- [ ] **Step 3: Convert `test_default_integrations_for_tool_kit.py`**

As Step 2 with ADO (`CredentialTypes.AZURE_DEVOPS`, `azure_devops_credentials()` / `invalid_ado_credentials()`, `isolated_tool_assistant(Toolkit.AZURE_DEVOPS_WIKI, AzureDevOpsWikiTool.GET_WIKI)`, `isolated_workflow_with_assistant(ado_assistant, ado_wiki_prompt, project_name=isolated_user.project_b)`, `execute_workflow(test_workflow.id, ado_assistant.name)`). Group:

```python
pytestmark = pytest.mark.xdist_group("default_integrations_workflow_assistant_tool_kit")
```

- [ ] **Step 4: Convert `test_default_integrations_for_tool_with_datasource.py`**

As Task 4, Step 4 for the integrations and the datasource (`isolated_datasources`, `isolated_user.datasource_utils`, the mid-test `isolated_user.integration_utils.delete_integration(datasource_integration)`), plus the workflow of Step 2: `isolated_workflow_with_assistant(git_assistant, git_tool_prompt, project_name=isolated_user.project_b)`. Drop `gitlab_datasource` from the first test's signature. Group:

```python
pytestmark = pytest.mark.xdist_group("default_integrations_workflow_assistant_datasource")
```

In `test_assistant_in_workflow_should_use_user_integration_by_default` the pair

```python
    triggered_tools = workflow_utils.extract_triggered_tools_from_execution(
        workflow_with_assistant
    )
    assert_tool_triggered(GitTool.LIST_BRANCHES_IN_REPO, triggered_tools)
```

appears five times in a row; keep one (the other four re-read the same execution).

- [ ] **Step 5: Check and collect**

```bash
poetry run ruff check codemie_test_harness/tests/workflow/assistant_tools/default_integrations && poetry run ruff format --check codemie_test_harness/tests/workflow/assistant_tools/default_integrations
grep -rn "not_for_parallel_run\|delete_integrations_by_type\|test_project_name\|import PROJECT\|, PROJECT" codemie_test_harness/tests/workflow/assistant_tools/default_integrations --include='*.py'
```

Expected: ruff passes, the grep prints nothing. From `codemie_test_harness/tests`: `poetry run pytest --collect-only -q -n 2 workflow/assistant_tools/default_integrations 2>&1 | grep collected` → `21 tests collected`.

- [ ] **Step 6: Run on the stand**

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 codemie_test_harness/tests/workflow/assistant_tools/default_integrations 2>&1 | tee "${TMPDIR:-/tmp}/pr3_task5.log" | tail -3
grep -c "isolated_user teardown" "${TMPDIR:-/tmp}/pr3_task5.log"
```

Expected: `21 passed`; the count is `0`.

- [ ] **Step 7: Commit**

```bash
git add codemie_test_harness/tests/workflow/assistant_tools/default_integrations/test_default_integrations_for_tool.py \
  codemie_test_harness/tests/workflow/assistant_tools/default_integrations/test_default_integrations_for_tool_kit.py \
  codemie_test_harness/tests/workflow/assistant_tools/default_integrations/test_default_integrations_for_tool_with_datasource.py
git commit -m "test(test-harness): check integration precedence of workflow assistants as isolated_user

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Virtual-assistant workflow default-integration tests as `isolated_user`

**Files:**
- Modify: `codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations/test_default_integrations_for_tool.py` (Jira)
- Modify: `codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations/test_default_integrations_for_tool_kit.py` (ADO wiki)
- Modify: `codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations/test_default_integrations_for_tool_with_datasource.py` (GitLab with a datasource)

**Interfaces:**
- Consumes: `isolated_user`, `isolated_integration`, `isolated_datasources` (Task 2); `isolated_workflow_with_virtual_assistant(assistant_and_state_name, tool_names=None, ..., datasource_ids=None, project_name=None, ...)` (Task 3).

The five setups are the table of Task 4. The workflow was in `test_project_name`, so it goes to `project_a` (the factory's default); no assistant entity exists.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`: `poetry run pytest --collect-only -q -n 2 workflow/virtual_assistant_tools/default_integrations 2>&1 | grep collected` → `no tests collected (21 deselected)`.

- [ ] **Step 2: Convert `test_default_integrations_for_tool.py`**

Remove the `PROJECT` and `test_project_name` imports; add

```python
# Each test sets up its own precedence on the module's isolated_user; one worker, one user.
pytestmark = pytest.mark.xdist_group("default_integrations_virtual_assistant_tool")
```

Delete `@pytest.mark.not_for_parallel_run` from all five tests and convert with the "Precedence mapping". `test_assistant_in_workflow_should_use_user_integration_by_default` becomes:

```python
@pytest.mark.jira
@pytest.mark.workflow
@pytest.mark.virtual_workflow
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
@pytest.mark.parametrize(
    "user_integration, is_global, project_integration",
    integrations,
    ids=[
        f"{row[0].value}-{'global' if row[1] else 'None'}-{row[2].value if row[2] else 'None'}"
        for row in integrations
    ],
)
def test_assistant_in_workflow_should_use_user_integration_by_default(
    isolated_user,
    isolated_integration,
    isolated_workflow_with_virtual_assistant,
    similarity_check,
    user_integration,
    is_global,
    project_integration,
    seeded,
):
    """
    Test to verify that an assistant should use USER integration by default
    if integration of all types [USER, GLOBAL, PROJECT] are available.
    """
    isolated_integration(
        IntegrationType.USER, CredentialTypes.JIRA, CredentialsManager.jira_credentials()
    )

    if is_global:
        isolated_integration(
            IntegrationType.USER,
            CredentialTypes.JIRA,
            CredentialsManager.invalid_jira_credentials(),
            is_global=True,
        )

    if project_integration:
        isolated_integration(
            IntegrationType.PROJECT,
            CredentialTypes.JIRA,
            CredentialsManager.invalid_jira_credentials(),
        )

    assistant_and_state_name = get_random_name()
    test_workflow = isolated_workflow_with_virtual_assistant(
        assistant_and_state_name, ProjectManagementTool.JIRA
    )
    response = isolated_user.workflow_utils.execute_workflow(
        test_workflow.id, assistant_and_state_name, user_input=seeded(JIRA_TOOL_PROMPT)
    )

    triggered_tools = isolated_user.workflow_utils.extract_triggered_tools_from_execution(
        test_workflow
    )
    assert_tool_triggered(ProjectManagementTool.JIRA, triggered_tools)

    similarity_check.check_similarity(response, seeded(RESPONSE_FOR_JIRA_TOOL))
```

Copy each test's existing markers exactly (the block above shows the expected stack; if the file's stack differs, keep the file's and only drop `not_for_parallel_run`).

- [ ] **Step 3: Convert `test_default_integrations_for_tool_kit.py`**

As Step 2 with ADO credentials and the file's ADO wiki tool, prompt and answer (unchanged from the file). Group:

```python
pytestmark = pytest.mark.xdist_group("default_integrations_virtual_assistant_tool_kit")
```

- [ ] **Step 4: Convert `test_default_integrations_for_tool_with_datasource.py`**

As Task 4, Step 4 for the integrations and the datasource; the workflow is `isolated_workflow_with_virtual_assistant(assistant_and_state_name, GitTool.LIST_BRANCHES_IN_REPO, datasource_ids=[git_datasource.id])`. Drop `gitlab_datasource` from the first test's signature. Group:

```python
pytestmark = pytest.mark.xdist_group("default_integrations_virtual_assistant_datasource")
```

- [ ] **Step 5: Check and collect**

```bash
poetry run ruff check codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations && poetry run ruff format --check codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations
grep -rn "not_for_parallel_run\|delete_integrations_by_type\|test_project_name\|import PROJECT\|, PROJECT" codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations --include='*.py'
```

Expected: ruff passes, the grep prints nothing. From `codemie_test_harness/tests`: collect → `21 tests collected`.

- [ ] **Step 6: Run on the stand**

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations 2>&1 | tee "${TMPDIR:-/tmp}/pr3_task6.log" | tail -3
grep -c "isolated_user teardown" "${TMPDIR:-/tmp}/pr3_task6.log"
```

Expected: `21 passed`; the count is `0`.

- [ ] **Step 7: Commit**

```bash
git add codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations/test_default_integrations_for_tool.py \
  codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations/test_default_integrations_for_tool_kit.py \
  codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations/test_default_integrations_for_tool_with_datasource.py
git commit -m "test(test-harness): check integration precedence of virtual workflow assistants as isolated_user

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Direct tool-call workflow default-integration tests as `isolated_user`

**Files:**
- Modify: `codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations/test_default_integrations_for_tool.py` (Jira)
- Modify: `codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations/test_default_integrations_for_tool_kit.py` (ADO wiki)

**Interfaces:**
- Consumes: `isolated_user`, `isolated_integration` (Task 2); `isolated_workflow_with_tool(tool_and_state_name, tool_name, tool_args=None, integration=None, datasource_ids=None, project_name=None)` (Task 3); `isolated_user.workflow_utils.execute_workflow_without_prompt_modification(workflow_id, state_name, user_input=...)`.

The five setups are the table of Task 4 (no datasource). The workflow was in `test_project_name`, so it goes to `project_a`. Test names start with `test_tool_in_workflow_`.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`: `poetry run pytest --collect-only -q -n 2 workflow/direct_tools_calling/default_integrations 2>&1 | grep collected` → `no tests collected (14 deselected)`.

- [ ] **Step 2: Convert `test_default_integrations_for_tool.py`**

Remove the `PROJECT` and `test_project_name` imports; add

```python
# Each test sets up its own precedence on the module's isolated_user; one worker, one user.
pytestmark = pytest.mark.xdist_group("default_integrations_direct_tool")
```

Delete `@pytest.mark.not_for_parallel_run` from all five tests and convert with the "Precedence mapping". `test_tool_in_workflow_with_global_and_project_integration` becomes:

```python
@pytest.mark.jira
@pytest.mark.workflow
@pytest.mark.integration
@pytest.mark.default_integration
@pytest.mark.api
def test_tool_in_workflow_with_global_and_project_integration(
    isolated_user,
    isolated_integration,
    isolated_workflow_with_tool,
    similarity_check,
    seeded,
):
    """
    Test to verify that an assistant should use GLOBAL integration if USER integration is not available,
    and both GLOBAL and PROJECT integrations exist.
    GLOBAL integration has valid credentials, PROJECT has invalid.
    """
    # Create only global (valid) and project (invalid) integrations.
    # The global integration is in the user's other project, not the workflow's.
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.JIRA,
        CredentialsManager.jira_credentials(),
        project_name=isolated_user.project_b,
        is_global=True,
    )
    isolated_integration(
        IntegrationType.PROJECT,
        CredentialTypes.JIRA,
        CredentialsManager.invalid_jira_credentials(),
    )

    assistant_and_state_name = get_random_name()

    test_workflow = isolated_workflow_with_tool(
        assistant_and_state_name, ProjectManagementTool.JIRA
    )

    response = isolated_user.workflow_utils.execute_workflow_without_prompt_modification(
        test_workflow.id,
        assistant_and_state_name,
        user_input=json.dumps(seeded(jira_tool_prompt)),
    )
    similarity_check.check_similarity(response, seeded(jira_tool_response), 95)
```

Keep each test's existing marker stack, docstring and assertion lines (only `not_for_parallel_run` goes).

- [ ] **Step 3: Convert `test_default_integrations_for_tool_kit.py`**

As Step 2 with ADO credentials, `AzureDevOpsWikiTool.GET_WIKI_PAGE_COMMENTS_BY_ID`, `ado_wiki_prompt` / `ado_wiki_answer` and the file's `similarity_rank=95`. Group:

```python
pytestmark = pytest.mark.xdist_group("default_integrations_direct_tool_kit")
```

- [ ] **Step 4: Check and collect**

```bash
poetry run ruff check codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations && poetry run ruff format --check codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations
grep -rn "not_for_parallel_run\|delete_integrations_by_type\|test_project_name\|import PROJECT\|, PROJECT" codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations --include='*.py'
```

Expected: ruff passes, the grep prints nothing. From `codemie_test_harness/tests`: collect → `14 tests collected`.

- [ ] **Step 5: Run on the stand**

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations 2>&1 | tee "${TMPDIR:-/tmp}/pr3_task7.log" | tail -3
grep -c "isolated_user teardown" "${TMPDIR:-/tmp}/pr3_task7.log"
```

Expected: `14 passed`; the count is `0`.

- [ ] **Step 6: Commit**

```bash
git add codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations/test_default_integrations_for_tool.py \
  codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations/test_default_integrations_for_tool_kit.py
git commit -m "test(test-harness): check integration precedence of direct workflow tool calls as isolated_user

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Project default-integration tests as `isolated_user`; MS Teams in a fresh project

The eight tests in `integrations/project/test_default_integrations.py` each create one PROJECT integration of a credential type and check the assistant resolves it. The ADO case cleared every ADO project integration on the deployment (the session `ado_integration` included). The MS Teams module's autouse pre-clean deletes every MS Teams project integration on the deployment and every global one the harness account sees; its tests create the per-project singleton in the shared `PROJECT`. A fresh project per test removes the need for the pre-clean.

**Files:**
- Modify: `codemie_test_harness/tests/integrations/project/test_default_integrations.py`
- Modify: `codemie_test_harness/tests/integrations/project/test_ms_teams_integration.py:67-90` (pre-clean), `:99-128` (TC_002), `:138-198` (TC_003/TC_004), `:207-247` (TC_005)

**Interfaces:**
- Consumes: `isolated_user`, `isolated_integration`, `isolated_datasources`, `isolated_tool_assistant` (Task 2); root fixtures `project` (factory `() -> Project`, cascaded after the test), `assistant(project_name=...)`, `assistant_factory.create(**kwargs)`.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 integrations/project/test_default_integrations.py integrations/project/test_ms_teams_integration.py 2>&1 | grep collected
```

Expected: `5/17 tests collected (12 deselected)`

- [ ] **Step 2: Convert `test_default_integrations.py`**

Remove the `test_project_name` import; add after the imports:

```python
# Each test creates its integration on the module's isolated_user; one worker, one user.
pytestmark = pytest.mark.xdist_group("default_integrations_project")
```

Delete `@pytest.mark.not_for_parallel_run` from all eight tests and convert with the "Precedence mapping" (`general_integration` → `isolated_integration`, with no `project_name`). `test_assistant_with_default_integration_ado` becomes:

```python
@pytest.mark.assistant
@pytest.mark.ado
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_with_default_integration_ado(
    seeded,
    isolated_user,
    isolated_integration,
    isolated_tool_assistant,
    similarity_check,
):
    # Test data
    toolkit = ado_test_plan_get_test_data[0][0]
    tool_name = ado_test_plan_get_test_data[0][1]
    prompt = ado_test_plan_get_test_data[0][2]
    expected_response = ado_test_plan_get_test_data[0][3]
    prompt = seeded(prompt)
    expected_response = seeded(expected_response)
    # create a new integration
    isolated_integration(
        integration_type=IntegrationType.PROJECT,
        credential_type=CredentialTypes.AZURE_DEVOPS,
        credential_values=CredentialsManager.azure_devops_credentials(),
    )
    # create an assistant
    ado_assistant = isolated_tool_assistant(toolkit, tool_name)

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        ado_assistant, prompt, minimal_response=False
    )

    assert_tool_triggered(tool_name, triggered_tools)

    similarity_check.check_similarity(response, expected_response)
```

In `test_assistant_with_default_integration_git`: `_git_integration = isolated_integration(...)` (PROJECT, GIT, `gitlab_credentials()`), the datasource through `isolated_user.datasource_utils.create_gitlab_datasource(..., project_name=isolated_user.project_a)` appended to `isolated_datasources`, the assistant `isolated_tool_assistant(toolkit, tool_name, context=code_context(git_datasource))`. In `test_assistant_with_default_integration_codebase` the assistant is `isolated_tool_assistant(toolkit, CodeBaseTool.SONAR)`. Delete each "delete existing integrations of the same type" comment with its loop.

- [ ] **Step 3: Give each MS Teams test a fresh project and drop the pre-clean**

In `test_ms_teams_integration.py` delete the comment block and fixture from

```python
# ---------------------------------------------------------------------------
# Module-scoped pre-clean: remove any stale MSTeams integration from the
```

through the end of `cleanup_stale_ms_teams_integration` (the second `integration_utils.delete_integrations_by_type(...)` call). Add to the module docstring, after the TC list:

```
Each test that creates the per-project singleton does so in a project of its own (the
`project` fixture), so tests on other xdist workers and rows left by an interrupted run
cannot collide with it.
```

TC_002 becomes:

```python
@pytest.mark.integration
@pytest.mark.project_integration
@pytest.mark.api
def test_create_ms_teams_integration_succeeds(project, assistant, integration_utils):
    """POST /v1/settings/project with credential_type='MSTeams' returns HTTP 200."""
    target_project = project()
    assistant_obj = assistant(project_name=target_project.name)
    alias = get_random_name()
    request = _ms_teams_request(
        project_name=target_project.name,
        alias=alias,
        assistant_ids=[assistant_obj.id],
    )
```

(the rest of the body unchanged). In TC_003/TC_004 (`test_update_ms_teams_integration_succeeds`) add `project` as the first argument, start the body with `target_project = project()`, create both assistants with `assistant_factory.create(llm_model_type=default_llm.base_name, project_name=target_project.name)`, and replace both `project_name=PROJECT` with `project_name=target_project.name`. In TC_005 (`test_create_ms_teams_integration_duplicate_returns_409`) add `project` as the first argument, start with `target_project = project()`, create the assistant with `assistant(project_name=target_project.name)`, and replace both `project_name=PROJECT` with `project_name=target_project.name`. TC_006 is unchanged (it creates nothing when it passes); `PROJECT` stays imported for it.

- [ ] **Step 4: Check and collect**

```bash
poetry run ruff check codemie_test_harness/tests/integrations/project && poetry run ruff format --check codemie_test_harness/tests/integrations/project
grep -n "not_for_parallel_run\|delete_integrations_by_type\|test_project_name\|general_integration" codemie_test_harness/tests/integrations/project/test_default_integrations.py codemie_test_harness/tests/integrations/project/test_ms_teams_integration.py
```

Expected: ruff passes, the grep prints nothing. From `codemie_test_harness/tests`: collect (Step 1 command) → `17 tests collected`.

- [ ] **Step 5: Run on the stand**

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 \
  codemie_test_harness/tests/integrations/project/test_default_integrations.py \
  codemie_test_harness/tests/integrations/project/test_ms_teams_integration.py \
  codemie_test_harness/tests/integrations/test_integration_project_change.py 2>&1 | tee "${TMPDIR:-/tmp}/pr3_task8.log" | tail -3
grep -c "isolated_user teardown" "${TMPDIR:-/tmp}/pr3_task8.log"
```

`test_integration_project_change.py` also creates MS Teams integrations; it runs alongside to show no collision. Expected: no failures (cases skipped by an existing `skipif`, such as the e-mail case on some environments, stay skipped); the count is `0`.

- [ ] **Step 6: Commit**

```bash
git add codemie_test_harness/tests/integrations/project/test_default_integrations.py \
  codemie_test_harness/tests/integrations/project/test_ms_teams_integration.py
git commit -m "test(test-harness): resolve project default integrations as isolated_user and give MS Teams tests their own project

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: User default-integration tests and the integration-validation test as `isolated_user`

**Files:**
- Modify: `codemie_test_harness/tests/integrations/user/test_default_integrations.py`
- Modify: `codemie_test_harness/tests/assistant/integrations/test_integration_validation.py`

**Interfaces:**
- Consumes: `isolated_user`, `isolated_integration`, `isolated_datasources`, `isolated_tool_assistant`, `isolated_assistant(**create_assistant_kwargs)` (Task 2, PR2); `AssistantUtils.get_assistant_by_name(name)`.

`integrations/user/test_default_integrations.py` is the project file of Task 8 with `IntegrationType.USER` instead of `IntegrationType.PROJECT` (same eight tests, same test data). `test_integration_validation.py` creates a valid and an invalid USER Git integration and checks an assistant with the valid one attached is created.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 integrations/user/test_default_integrations.py assistant/integrations/test_integration_validation.py 2>&1 | grep collected
```

Expected: `no tests collected (13 deselected)`

- [ ] **Step 2: Convert `integrations/user/test_default_integrations.py`**

Exactly as Task 8, Step 2, with `integration_type=IntegrationType.USER` in every `isolated_integration` call and the group

```python
pytestmark = pytest.mark.xdist_group("default_integrations_user")
```

`test_assistant_with_default_integration_jira` becomes:

```python
@pytest.mark.assistant
@pytest.mark.jira
@pytest.mark.project_management
@pytest.mark.integration
@pytest.mark.user_integration
@pytest.mark.default_integration
@pytest.mark.api
def test_assistant_with_default_integration_jira(
    isolated_user,
    isolated_integration,
    isolated_tool_assistant,
    similarity_check,
    seeded,
):
    # create a new integration
    isolated_integration(
        integration_type=IntegrationType.USER,
        credential_type=CredentialTypes.JIRA,
        credential_values=CredentialsManager.jira_credentials(),
    )
    # create an assistant
    jira_assistant = isolated_tool_assistant(
        Toolkit.PROJECT_MANAGEMENT, ProjectManagementTool.JIRA
    )

    response, triggered_tools = isolated_user.assistant_utils.ask_assistant(
        jira_assistant, seeded(JIRA_TOOL_PROMPT), minimal_response=False
    )

    assert_tool_triggered(ProjectManagementTool.JIRA, triggered_tools)

    similarity_check.check_similarity(response, seeded(RESPONSE_FOR_JIRA_TOOL))
```

Keep the file's own marker stack for each test (it may name `user_integration` or another feature marker; only `not_for_parallel_run` goes).

- [ ] **Step 3: Convert `test_integration_validation.py`**

Replace the imports

```python
from codemie_sdk.models.integration import IntegrationType, CredentialTypes
from hamcrest import assert_that, not_none

from codemie_test_harness.tests.enums.tools import Toolkit, GitTool
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.constants import test_project_name
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
```

with

```python
from codemie_sdk.models.integration import IntegrationType, CredentialTypes
from hamcrest import assert_that, not_none

from codemie_test_harness.tests.enums.tools import Toolkit, GitTool
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
```

and the test with:

```python
@pytest.mark.assistant
@pytest.mark.gitlab
@pytest.mark.integration
@pytest.mark.api
def test_assistant_creation_with_valid_integration_among_multiple_git_integrations(
    isolated_user, isolated_integration, isolated_assistant
):
    """
    Test that assistant can be created with a valid Git integration
    when user has both valid and invalid Git integrations.

    This test verifies the fix where integration validation
    failed during Assistant creation when user had multiple Git integrations
    (some valid, some invalid). The fix ensures validation only checks the
    selected integration, not all user integrations.

    Runs as isolated_user, whose project_a holds exactly these two Git integrations.

    Steps:
    1. Create a valid Git integration
    2. Create an invalid Git integration (empty token)
    3. Create an Assistant with Git tool and valid integration attached
    4. Verify assistant is created without errors
    """
    # Step 1: Create a valid Git integration
    valid_git_integration = isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.gitlab_credentials(),
    )

    # Step 2: Create an invalid Git integration (wrong token)
    isolated_integration(
        IntegrationType.USER,
        CredentialTypes.GIT,
        CredentialsManager.invalid_gitlab_credentials(),
    )

    # Step 3: Create an Assistant with Git tool and valid integration attached
    assistant_name = get_random_name()
    isolated_assistant(
        assistant_name=assistant_name,
        toolkits=[
            ToolKitDetails(
                toolkit=Toolkit.GIT,
                tools=[
                    ToolDetails(
                        name=GitTool.LIST_BRANCHES_IN_REPO,
                        settings=valid_git_integration,
                    ),
                ],
            )
        ],
    )

    # Step 4: Verify assistant is created without errors
    git_assistant = isolated_user.assistant_utils.get_assistant_by_name(assistant_name)
    assert_that(git_assistant, not_none())
```

The `try`/`finally` cleanup goes: `isolated_assistant` and `isolated_integration` delete in teardown. The old test did not pass `llm_model_type`; `isolated_assistant` sets `default_llm`, which the create call needs anyway.

- [ ] **Step 4: Check and collect**

```bash
poetry run ruff check codemie_test_harness/tests/integrations/user codemie_test_harness/tests/assistant/integrations && poetry run ruff format --check codemie_test_harness/tests/integrations/user codemie_test_harness/tests/assistant/integrations
grep -n "not_for_parallel_run\|delete_integrations_by_type\|test_project_name\|general_integration" codemie_test_harness/tests/integrations/user/test_default_integrations.py codemie_test_harness/tests/assistant/integrations/test_integration_validation.py
```

Expected: ruff passes, the grep prints nothing. From `codemie_test_harness/tests`: collect (Step 1 command) → `13 tests collected`.

- [ ] **Step 5: Run on the stand**

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 \
  codemie_test_harness/tests/integrations/user/test_default_integrations.py \
  codemie_test_harness/tests/assistant/integrations/test_integration_validation.py 2>&1 | tee "${TMPDIR:-/tmp}/pr3_task9.log" | tail -3
grep -c "isolated_user teardown" "${TMPDIR:-/tmp}/pr3_task9.log"
```

Expected: no failures (existing `skipif` cases stay skipped); the count is `0`.

- [ ] **Step 6: Commit**

```bash
git add codemie_test_harness/tests/integrations/user/test_default_integrations.py \
  codemie_test_harness/tests/assistant/integrations/test_integration_validation.py
git commit -m "test(test-harness): resolve user default integrations and validate Git integrations as isolated_user

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Delete `IntegrationUtils.delete_integrations_by_type`

With Tasks 4-9 done nothing calls it. The spec allows a project filter or deletion; no caller is left to filter for, so it goes.

**Files:**
- Modify: `codemie_test_harness/tests/utils/integration_utils.py:28` (import), `:169-199` (method)

**Interfaces:**
- Removes: `IntegrationUtils.delete_integrations_by_type(integration_type, credential_type, project=None)`.

- [ ] **Step 1: Confirm there is no caller**

```bash
grep -rn "delete_integrations_by_type" codemie_test_harness .ai-run AGENTS.md
```

Expected: only `codemie_test_harness/tests/utils/integration_utils.py:169`. Any other hit: STOP and report it (a task above missed a file).

- [ ] **Step 2: Delete the method and its import**

Delete the method from `    def delete_integrations_by_type(` (line 169) through its last line (`setting_id=integration.id, setting_type=integration_type` / `)` at line 199) and the blank line after it. Delete line 28:

```python
from codemie_test_harness.tests.utils.constants import test_project_name
```

`PROJECT` (line 27) stays: `create_integration` uses it.

- [ ] **Step 3: Check**

```bash
poetry run ruff check codemie_test_harness/tests/utils/integration_utils.py && poetry run ruff format --check codemie_test_harness/tests/utils/integration_utils.py
```

From `codemie_test_harness/tests`: `poetry run pytest --collect-only -q 2>&1 | tail -1`. Expected: ruff passes; collection has no error.

- [ ] **Step 4: Commit**

```bash
git add codemie_test_harness/tests/utils/integration_utils.py
git commit -m "refactor(test-harness): delete the deployment-wide delete_integrations_by_type

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Sign the public-Git UI tests in as `isolated_user`

The create form selects a Git integration by itself when the user has exactly one eligible; the shared UI account's set changes with tests on other workers. As `isolated_user`, who has none, the form must leave the integration empty.

**Files:**
- Modify: `codemie_test_harness/tests/ui/datasource/conftest.py` (module docstring if any, imports, add the login fixtures, refactor `cleanup_file_datasources` at lines 151-172)
- Modify: `codemie_test_harness/tests/ui/datasource/test_public_git_datasource.py`
- Modify: `pyproject.toml:134`, `codemie_test_harness/pytest.ini:25` (the `ui_login_as` marker description)

**Interfaces:**
- Consumes: `isolated_user` (`.email`, `.password`, `.user_id`, `.client`, `.project_a`); `LoginPage.login_suppressing_popups(username, password, user_id, frontend_url)`; `BasePage.dismiss_guided_tour_if_shown()` (Task 1).
- Produces (in `ui/datasource/conftest.py`): `UI_LOGIN_USERS = {"isolated_user": "isolated_user"}`; fixtures `ui_login_user`, `login` (autouse override, harness account when no marker), `cleanup_isolated_user_datasources` (list of names, deleted as `isolated_user` after the test).

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`: `poetry run pytest --collect-only -q -n 2 ui/datasource/test_public_git_datasource.py 2>&1 | grep collected` → `no tests collected (2 deselected)`.

- [ ] **Step 2: Add the login override to `ui/datasource/conftest.py`**

Add the import (after the `provider_toolkit_test_data` import block):

```python
from codemie_test_harness.tests.ui.pageobject.login_page import LoginPage
```

Add after `_TXT_FILE = ...`:

```python
# Role of the ui_login_as marker -> fixture of the user the browser signs in as.
UI_LOGIN_USERS = {
    "isolated_user": "isolated_user",
}


@pytest.fixture
def ui_login_user(request):
    """The user the browser signs in as: the one of the `ui_login_as` marker, else None."""
    marker = request.node.get_closest_marker("ui_login_as")
    if marker is None:
        return None
    role = marker.args[0]
    if role not in UI_LOGIN_USERS:
        raise ValueError(
            f"Unknown ui_login_as role {role!r}; expected one of {sorted(UI_LOGIN_USERS)}"
        )
    return request.getfixturevalue(UI_LOGIN_USERS[role])


@pytest.fixture(autouse=True)
def login(page, ui_login_user):
    """Override tests/ui/conftest.py login: sign in as `ui_login_user`, else as the harness account."""
    frontend_url = CredentialsManager.get_parameter("FRONTEND_URL", "")
    if ui_login_user is None:
        LoginPage(page).login_suppressing_popups(
            CredentialsManager.get_parameter("AUTH_USERNAME"),
            CredentialsManager.get_parameter("AUTH_PASSWORD"),
            get_client().users.about_me().user_id,
            frontend_url,
        )
        return
    LoginPage(page).login_suppressing_popups(
        ui_login_user.email,
        ui_login_user.password,
        ui_login_user.user_id,
        frontend_url,
    )
```

This is the fixture pair of `ui/integrations/conftest.py` (lines 32-77) with this directory's role table.

- [ ] **Step 3: Clean up the UI-created datasource as the user who created it**

Replace `cleanup_file_datasources` (lines 151-172) with:

```python
def _delete_datasources_named(client, names):
    """Delete each listed datasource whose name is in names; logs and never raises per row."""
    utils = DataSourceUtils(client)
    existing = {d.name: d for d in client.datasources.list(per_page=200)}
    for name in names:
        datasource = existing.get(name)
        if datasource is not None:
            utils.safe_delete_datasource(datasource)


@pytest.fixture
def cleanup_file_datasources():
    """Track datasource names created during a test and delete them in teardown.

    UI-created datasources return only their name, so the entity is looked up to
    resolve its id. Best-effort — teardown never raises, so it cannot mask the
    test outcome. Append created names to the yielded list inside the test.
    """
    names = []
    yield names
    _delete_datasources_named(get_client(), names)


@pytest.fixture
def cleanup_isolated_user_datasources(isolated_user):
    """cleanup_file_datasources for datasources isolated_user created through the UI."""
    names = []
    yield names
    _delete_datasources_named(isolated_user.client, names)
```

- [ ] **Step 4: Convert the two tests**

In `test_public_git_datasource.py` replace

```python
from codemie_test_harness.tests import PROJECT, TEST_USER
```

with nothing (delete the line), and add after the imports:

```python
# Both tests sign in as the module's isolated_user, who has no Git integration.
pytestmark = pytest.mark.xdist_group("ui_public_git_datasource")
```

Update the module docstring's first paragraph with: `Both tests sign in as isolated_user, who has no Git integration, so the form has nothing it could select by itself.`

The first test becomes:

```python
@pytest.mark.datasource
@pytest.mark.git
@pytest.mark.ui
@pytest.mark.ui_login_as("isolated_user")
def test_create_public_git_datasource_without_integration_ui(
    page, isolated_user, cleanup_isolated_user_datasources
):
    """Public repo without an integration: datasource reaches COMPLETED status.

    Steps:
        1. Navigate to create datasource form.
        2. Create datasource with public repo URL, no integration.
        3. Verify datasource row appears with COMPLETED status (AC-1, AC-4, AC-5).
        4. Teardown: delete datasource via API.
    """
    create_page = CreateEditDatasourcePage(page)
    datasource_page = DataSourcePage(page)

    create_page.navigate_to()
    create_page.dismiss_guided_tour_if_shown()

    datasource_name = create_page.create_git_datasource(
        project_name=isolated_user.project_a,
        repo_link=CredentialsManager.get_parameter("GITHUB_PUBLIC_PROJECT"),
        branch="main",
        # no integration — public repo, no credentials needed; the Git form
        # must leave the integration empty once its settings have loaded
        # @case git-datasource-creation-integration-field_TC_001
        expect_empty_integration=True,
    )
    cleanup_isolated_user_datasources.append(datasource_name)

    # AC-1, AC-4, AC-5: Datasource created successfully, indexing completes
    datasource_page.dismiss_guided_tour_if_shown()
    datasource_page.should_see_table_row_with_values(
        name=datasource_name,
        status=DataSourceStatus.COMPLETED,
        project=isolated_user.project_a,
        type_=DataSourceFilterType.CODE,
        created_by=isolated_user.client.users.about_me().name,
    )
```

The second test drops `@pytest.mark.not_for_parallel_run` and `@pytest.mark.prod_regression`, adds `@pytest.mark.ui_login_as("isolated_user")` as its last marker, takes `(page, isolated_user)`, calls `create_page.dismiss_guided_tour_if_shown()` after `create_page.navigate_to()`, and passes `project_name=isolated_user.project_a`. Its assertion is unchanged.

Both tests lose `prod_regression` ("Risks and open questions", item 2).

- [ ] **Step 5: Widen the marker description in both pytest configs**

In `pyproject.toml:134` replace

```
    "ui_login_as(role): Integrations UI tests that sign in as a fresh user of the given role instead of the harness account",
```

with

```
    "ui_login_as(role): Integrations and Data Sources UI tests that sign in as a fresh user of the given role instead of the harness account",
```

In `codemie_test_harness/pytest.ini:25` replace

```
    ui_login_as(role): Integrations UI tests that sign in as a fresh user of the given role instead of the harness account
```

with

```
    ui_login_as(role): Integrations and Data Sources UI tests that sign in as a fresh user of the given role instead of the harness account
```

- [ ] **Step 6: Check and collect**

```bash
poetry run ruff check codemie_test_harness/tests/ui/datasource && poetry run ruff format --check codemie_test_harness/tests/ui/datasource
grep -n "not_for_parallel_run\|prod_regression\|PROJECT\|TEST_USER" codemie_test_harness/tests/ui/datasource/test_public_git_datasource.py
```

Expected: ruff passes, the grep prints nothing. From `codemie_test_harness/tests`: collect (Step 1 command) → `2 tests collected`.

- [ ] **Step 7: Run on the stand, with the other datasource UI tests**

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 --ui-headless codemie_test_harness/tests/ui/datasource 2>&1 | tee "${TMPDIR:-/tmp}/pr3_task11.log" | tail -3
```

Expected: `test_public_git_datasource.py` passes both tests, and no other test of the directory fails. The other tests now sign in through the new `login` override as the harness account; if one fails, run it alone on the commit before this task (`git worktree add "${TMPDIR:-/tmp}/pr3_before" HEAD~1`, then remove the worktree): a failure there too is not caused by this task and is reported, one that passes there is fixed here. If a public-git test fails on a tour or dialog the helper does not cover, collect the screenshot (`test_screenshots/`) and report; the stand may be driven in a live browser to see the dialog.

- [ ] **Step 8: Commit**

```bash
git add codemie_test_harness/tests/ui/datasource/conftest.py \
  codemie_test_harness/tests/ui/datasource/test_public_git_datasource.py \
  pyproject.toml codemie_test_harness/pytest.ini
git commit -m "test(test-harness): sign the public Git datasource UI tests in as isolated_user

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Describe the new factories in the testing strategy

**Files:**
- Modify: `.ai-run/guides/testing/strategy.md`: section "E2E UI" ("Setup style" bullet), section "User fixtures" (the `isolated_user` row), section "Prod suite" (the "Never marked, role-granting fixtures" bullet)

**Interfaces:** none.

- [ ] **Step 1: Name the UI sign-in override**

In the E2E UI "Setup style" bullet, replace

```
Tests never log in themselves.
```

with

```
Tests never log in themselves; in `ui/integrations/` and `ui/datasource/` a test marked `@pytest.mark.ui_login_as("<role>")` is signed in as the fresh user of that role (`UI_LOGIN_USERS` in that directory's `conftest.py`, for example `isolated_user`).
```

- [ ] **Step 2: Extend the `isolated_user` row**

In the "User fixtures" table, in the `isolated_user` row, replace

```
and `assistant_utils`, `workflow_utils`, `conversation_utils`, `analytics_utils` bound to its client. The factories `isolated_assistant` and `isolated_workflow_with_virtual_assistant` create in `project_a` and delete after the test.
```

with

```
and `assistant_utils`, `workflow_utils`, `conversation_utils`, `analytics_utils`, `integration_utils`, `datasource_utils` bound to its client. The factories `isolated_assistant`, `isolated_tool_assistant` (one tool, no integration attached), `isolated_integration` (the arguments of `general_integration`), `isolated_datasources` (a list to append to), `isolated_workflow`, `isolated_workflow_with_assistant`, `isolated_workflow_with_virtual_assistant` and `isolated_workflow_with_tool` create in `project_a` unless given a project, and delete after the test. The default-integration tests map the shared `test_project_name` to `project_a` and an "other project" to `project_b`.
```

and at the end of the same row replace

```
`isolated_assistant` and `isolated_workflow_with_virtual_assistant` belong to `isolated_user` |
```

with

```
every `isolated_*` factory belongs to `isolated_user` |
```

- [ ] **Step 3: Extend the prod exclusion**

In the "Never marked, role-granting fixtures" bullet, replace

```
`isolated_user` (also through `isolated_assistant` or `isolated_workflow_with_virtual_assistant`)
```

with

```
`isolated_user` (also through any `isolated_*` factory, such as `isolated_assistant`, `isolated_integration` or `isolated_workflow_with_virtual_assistant`)
```

- [ ] **Step 4: Check and commit**

```bash
grep -n "isolated_integration\|ui_login_as" .ai-run/guides/testing/strategy.md
git add .ai-run/guides/testing/strategy.md
git commit -m "docs(test-harness): describe the isolated_user integration and workflow factories

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Expected: the grep shows the new text in the three sections.

---

### Task 13: Combined verification and PR3

The spec's PR3 check: the default-integration files run next to the tests that use the session `jira_integration`, `gitlab_integration`, `ado_integration` and `github_integration`, to show they no longer delete each other's integrations. That can only show in a parallel run; the sequential run covers the touched files alone (a test that passes only in parallel order).

**Files:** none changed.

- [ ] **Step 1: Marker count and checks**

```bash
grep -rh "@pytest.mark.not_for_parallel_run" codemie_test_harness/tests --include='*.py' | wc -l
grep -rn "delete_integrations_by_type" codemie_test_harness | wc -l
poetry run ruff check . && poetry run ruff format --check . && make license-check
make scan-internal || true
```

Expected: `4`, then `0`, then all checks pass. `make scan-internal` exits 2 when no scan configuration is set, which is acceptable; exit 1 is a hit: remove it before pushing.

- [ ] **Step 2: Touched files sequentially**

```bash
poetry run pytest --reruns 0 \
  codemie_test_harness/tests/assistant/default_integrations \
  codemie_test_harness/tests/workflow/assistant_tools/default_integrations \
  codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations \
  codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations \
  codemie_test_harness/tests/integrations/project/test_default_integrations.py \
  codemie_test_harness/tests/integrations/project/test_ms_teams_integration.py \
  codemie_test_harness/tests/integrations/user/test_default_integrations.py \
  codemie_test_harness/tests/assistant/integrations/test_integration_validation.py 2>&1 | tee "${TMPDIR:-/tmp}/pr3_seq.log" | tail -3
poetry run pytest --reruns 0 --ui-headless codemie_test_harness/tests/ui/datasource/test_public_git_datasource.py 2>&1 | tail -3
```

Expected: no failures (existing `skipif` cases skipped).

- [ ] **Step 3: Touched files with the session-integration tests under `-n 4`**

```bash
grep -rlwE "jira_integration|gitlab_integration|ado_integration|github_integration" codemie_test_harness/tests --include='test_*.py' \
  | grep -v '/ui/' | grep -v default_integrations | sort > "${TMPDIR:-/tmp}/pr3_session_fixture_tests.txt"
wc -l < "${TMPDIR:-/tmp}/pr3_session_fixture_tests.txt"
xargs poetry run pytest -n 4 --dist=loadgroup --reruns 0 -m api \
  codemie_test_harness/tests/assistant/default_integrations \
  codemie_test_harness/tests/workflow/assistant_tools/default_integrations \
  codemie_test_harness/tests/workflow/virtual_assistant_tools/default_integrations \
  codemie_test_harness/tests/workflow/direct_tools_calling/default_integrations \
  codemie_test_harness/tests/integrations/project/test_default_integrations.py \
  codemie_test_harness/tests/integrations/project/test_ms_teams_integration.py \
  codemie_test_harness/tests/integrations/user/test_default_integrations.py \
  codemie_test_harness/tests/assistant/integrations/test_integration_validation.py \
  codemie_test_harness/tests/assistant/tool_permissions \
  codemie_test_harness/tests/workflow/user_mapping \
  < "${TMPDIR:-/tmp}/pr3_session_fixture_tests.txt" 2>&1 | tee "${TMPDIR:-/tmp}/pr3_combined.log" | tail -5
grep -c "isolated_user teardown" "${TMPDIR:-/tmp}/pr3_combined.log"
grep -iE "404|not found" "${TMPDIR:-/tmp}/pr3_combined.log" | grep -i "integration\|setting" | head
```

The list holds 27 files on 2026-12-04 (`tool_permissions` and `user_mapping` use the session fixtures through their `conftest.py`). Expected: the PR3 files all pass; no failure of a session-fixture test reads as a missing integration (404 on a setting, "integration not found", a tool call without credentials); the teardown count is `0`. A session-fixture test that fails for another reason: rerun it alone with `--reruns 0`; if it fails alone too, it is not caused by this PR: report it with its output and go on. One that passes alone but fails in the combined run: STOP and report (cross-test interference left).

- [ ] **Step 4: Ask before pushing, then open the PR stacked on PR2**

```bash
git status --short
git log --oneline test/parallel-isolation-user..HEAD
```

`git status --short` may still show `poetry.lock` and `docs/codemie/`: they are not part of this PR. The log shows this plan's commit and one commit per Task 1-12.

Ask the controller before `git push` and `gh pr create`: both publish to the public repository. Then:

```bash
git push -u origin test/parallel-isolation-integrations
gh pr create --base test/parallel-isolation-user --title "test(test-harness): run the default-integration tests in the parallel suite as isolated_user" --body "$(cat <<'EOF'
Third of four PRs that retire `not_for_parallel_run` (design: `docs/superpowers/specs/2026-12-04-parallel-isolation-design.md`). Stacked on the second one.

- Runs the default-integration family (assistant, workflow with assistant, virtual assistant, direct tool call), the project and user default-integration tests and the Git integration validation test as `isolated_user`, in its own two projects. Each module is one `xdist_group`, so it runs on one worker against one user.
- Deletes `IntegrationUtils.delete_integrations_by_type`, which deleted project integrations of a credential type across the deployment, including the session `jira_integration`, `gitlab_integration`, `ado_integration` and `github_integration` of tests on other workers. The MS Teams tests create their singleton in a fresh project instead of pre-cleaning the deployment.
- Adds `isolated_integration`, `isolated_datasources`, `isolated_tool_assistant`, `isolated_workflow`, `isolated_workflow_with_assistant` and `isolated_workflow_with_tool`; the workflow factories share one implementation with the harness-account fixtures.
- Signs the public-Git datasource UI tests in as `isolated_user` (`ui_login_as` in `ui/datasource/conftest.py`); they leave `prod_regression`, because `isolated_user` grants a platform role.
- Moves the guided-tour dismissal into `BasePage.dismiss_guided_tour_if_shown()`.

Verified on a non-prod stand: touched files sequentially and with `-n 4 --dist=loadgroup --reruns 0`, the latter next to every API test that uses the session Jira, GitLab, Azure DevOps and GitHub integrations.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
EOF
)"
```

Expected: the command prints the PR URL.
