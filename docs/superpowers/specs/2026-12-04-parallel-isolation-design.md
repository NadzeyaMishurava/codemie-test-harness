# Retire `not_for_parallel_run`: isolate or group every test

## Problem

`@pytest.mark.not_for_parallel_run` sits on 133 tests or classes in 44 files. When `-n` is
active, `pytest_collection_modifyitems` in `codemie_test_harness/tests/conftest.py` deselects
them, so the standard `-n 10 --dist=loadgroup` suite never runs them. Covering them takes a
second, sequential pass, which is often skipped.

The harness can now create users and projects on demand, so most of these tests can get
their own state. The rest can share one worker through `xdist_group`.

## Goal

- A single `-n` run selects every test.
- The marker and the deselect hook are deleted.
- A collection guard fails the run if the marker comes back.

## Classification

All paths below are relative to `codemie_test_harness/tests/`.

| Remedy | Count | Tests |
|---|---|---|
| Stale: the test only touches its own fresh entities | 21 | `assistant/marketplace/test_marketplace_clone_counter.py`, `budgets/test_budget_delete.py:345`, `headroom/test_headroom_compression.py:233,282`, `integrations/test_settings_transfer.py:685`, `projects/test_project_chargeback_attribution.py:281`, the `scheduler/test_scheduler_timezone.py` class `TestSchedulerTimezoneUpdate`, `ui/assistants/test_assistant_marketplace.py:254`, `ui/assistants/test_assistant_marketplace_clone.py` (1), `ui/chats/test_hide_tool_outputs.py` (2), `ui/workflows/test_workflow_execution_deletion.py`, `workflow/chat_mode/test_workflow_execution_deletion.py`, `workflow/test_generate_workflow.py` (3), `user/test_platform_roles.py:115,130,145,161`, `user/test_user_management.py:366` |
| Held back in PR1, moved to PR2 | 2 | `ui/datasource/test_datasource_integration_refresh.py` and `ui/assistants/test_assistant_marketplace_clone.py::test_clone_count_badge_updates_after_ui_clone`. They fail on the stand: clone badge, dialog overlay under `-n`; datasource refresh, fails even sequentially, triage first |
| `xdist_group` | 18 | `cli_corporate_list`: 17 analytics tests that use `classification_run`, `corporate_list` or `account_world` (`test_cli_analytics_{classification,accounts,routing,unlisted_sessions}.py`) and `test_stale_policy_version_with_a_differing_type_is_409`. New group `chat_disclaimer`: all writers of the `chatDisclaimer` customer-config key. New group `web_search`: all writers of `features:webSearch`. The existing `marketplace_thresholds` group: `ui/administration/test_marketplace_thresholds_config.py` |
| Run as a fresh user | 79 | The default-integration family (55 functions in 11 files under `assistant/default_integrations/` and `workflow/*/default_integrations/`), `integrations/project/test_default_integrations.py` (8), public git API (2) and UI (2), Headroom baseline tests (3), `conversations/test_conversations_endpoints.py:372`, `assistant/test_assistant_sharing.py:443`, `budgets/test_project_budget_member_override.py:2110`, `user/test_platform_roles.py:35,50`, `user/test_user_management.py:161,194,321,342` |
| Own project only | 9 | `integrations/user/test_default_integrations.py` (8), `assistant/integrations/test_integration_validation.py` |
| Changes behaviour for the whole deployment | 4 | `skill/test_skill_content_length_limit.py`, `ui/budgets/test_project_models_tab_model_status.py:384`, `workspace_scripts/test_script_tool_calling_switch.py`, `workspace_scripts/test_skill_files_gating.py:119`. Also (never marked, so already parallel before PR1): the `chat_disclaimer` writers switch on a non-dismissible banner that UI chat tests on other workers see; PR4 handles them with the other deployment-wide tests |

## Design

### `isolated_user` fixture

New module `tests/utils/isolated_user.py`; the fixture lives in the root `tests/conftest.py`.

- Module scope. Creates a user with `new_logged_in_user(admin=True)`, the same kind of user
  `budgets/conftest.py` already chats with.
- Creates two projects owned by that user. `project_a` is the default; `project_b` is for the
  "integration created in another project" cases.
- Returns a dataclass with `client`, `user_id`, `email`, `project_a`, `project_b`, and
  `AssistantUtils`, `WorkflowUtils`, `IntegrationUtils`, `DatasourceUtils`,
  `ConversationUtils` and `AnalyticsUtils` instances, all bound to the new client.
- Teardown order: for each project, `ProjectUtils.remove_all_project_integrations` (because
  `delete_project_cascade` does not delete integrations); then the user's own user-scope and
  global integrations; then `delete_project_cascade`; then the user.
- If the tests in one module conflict with each other, for example over integration
  precedence, the module sets `pytestmark = pytest.mark.xdist_group("<module stem>")`. The
  whole file then runs on one worker against one user.
- The fixtures in `budgets/conftest.py` stay as they are. Moving them onto `isolated_user` is
  outside this work.

### Default-integration family

The tests stop calling the broad `IntegrationUtils.delete_integrations_by_type`, which
deletes every project integration of a credential type across the deployment, including the
session `jira_integration`, `gitlab_integration` and similar fixtures. The tests create their
USER, GLOBAL and PROJECT integrations through `isolated_user.integration_utils` in
`project_a` and `project_b`. After the move, `delete_integrations_by_type` takes a required
project filter, or is deleted if nothing calls it any more.
`integrations/project/test_ms_teams_integration.py:77` is updated in the same change.

### UI datasource login

`ui/datasource/conftest.py` gets a `ui_login_as` fixture copied from
`ui/integrations/conftest.py:51`. The public-git UI tests sign in as `isolated_user`, so the
form's auto-selection of a single eligible Git integration sees only that user's
integrations.

### The four deployment-wide tests

- **Skill content limit.** Measure the largest skill content any other test creates (call
  it `M`). Rewrite the test so the limit it sets never drops below `M` plus a margin, while
  still checking the lowered-limit rules: create over the limit is rejected, create at the
  limit succeeds, and existing content stays intact after the limit is lowered. The default
  of 30000 is checked only by reading `get_config()` while no override is set. The teardown
  still deletes the key.
- **Global default model (UI).** Do not change the real global default. Use `page.route` to
  serve catalog and config responses in which the status-test model is the global default
  and is disabled, then check that "Reset to global settings" proposes the next enabled
  model. The backend rule that moves `default` off a disabled global default loses its only
  test. Restore that coverage with an API test only if it can run against a model that only
  the test owns. If no such API test can be written, the PR description states the loss.
- **Workspace script bridge.** The switch is a customer-config setting for the whole
  deployment, with no per-project override. All of `workspace_scripts/` goes into
  `xdist_group("workspace_script_bridge")`. First, grep the tree for any test outside
  `workspace_scripts/` that runs scripts. If one exists, delete the two bridge-off tests
  instead and record the check as a manual test case.

### Removing the marker

- Delete the deselect branch of `pytest_collection_modifyitems`.
- Add a collection check that raises `pytest.UsageError` when any item carries
  `not_for_parallel_run`.
- Update `.ai-run/guides/testing/strategy.md`:
  - Replace the marker rule with "isolate with `isolated_user`, or group with `xdist_group`".
  - Delete the "`-n` silently drops" trap.
  - Fix the "Also left unmarked" paragraph about `prod_regression`.

## Delivery

Four PRs, each from its own `refactor/` or `test/` branch, titled
`<type>(test-harness): …`.

1. **Stale markers and groups.** Remove the 21 stale markers, add the `cli_corporate_list`,
   `marketplace_thresholds`, `chat_disclaimer` and `web_search` groups, fix the docstring. No new code.
2. **`isolated_user` and the user-scoped tests.** User management, platform roles,
   assistant sharing, conversations, Headroom baselines, the budget member override and the
   public-git API tests, plus the two UI tests held back from PR1 (clone count badge,
   datasource integration refresh).
3. **Default-integration family.** Remove the broad cleanup, add the UI datasource login,
   move the public-git UI tests.
4. **Deployment-wide tests and marker removal.** The three rewrites, the
   `workspace_script_bridge` group, removing the hook, the collection guard, the guide.

## Verification

- For each PR, run the touched files on a non-prod stand twice: with
  `-n 4 --dist=loadgroup --reruns 0`, and sequentially. Both runs must pass. No prod runs.
- PR1: run the three medium-confidence stale cases (hide tool outputs, UI clone counters,
  generate workflow) three times each under `-n`.
- PR3: run the default-integration files together with the tests that use the session
  `jira_integration`, `gitlab_integration`, `ado_integration` and `github_integration`
  fixtures, to show they no longer delete each other's integrations.
- Every PR passes the checks in `.ai-run/guides/quality-gates.md`.

## Risks

- About 20 extra admin users per full run add Keycloak load. Module scope keeps the number
  low.
- `new_logged_in_user(admin=True)` needs role propagation. The fixture waits with
  `UserUtils.wait_until_user_management_effective`.
- Mocking in the model-status UI test removes one end-to-end check of backend behaviour; see
  above.
