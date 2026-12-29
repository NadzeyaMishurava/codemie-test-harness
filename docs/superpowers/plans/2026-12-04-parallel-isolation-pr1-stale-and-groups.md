# Parallel isolation PR1: stale markers and xdist groups

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let 72 more test items run under `-n` without adding new code: remove the `not_for_parallel_run` markers that were never needed, and turn the marker on corporate-list and marketplace-threshold tests into `xdist_group` markers.

**Architecture:** This changes only markers and the docstrings that describe them. The `pytest_collection_modifyitems` hook in `codemie_test_harness/tests/conftest.py` deselects every item carrying `not_for_parallel_run` when `-n` is set. Removing or replacing the marker is enough for the item to run in the parallel suite. `--dist=loadgroup`, which the suite command already uses, keeps every item of one `xdist_group` on a single worker.

**Tech Stack:** pytest 8, pytest-xdist (`--dist=loadgroup`), Poetry.

**Spec:** `docs/superpowers/specs/2026-12-04-parallel-isolation-design.md` (section "Delivery", item 1).

> **Execution outcome (read this before the tasks).** The tasks below are the plan as written; the merged change differs where stand runs showed the plan was wrong:
> - Task 2: `test_clone_count_badge_updates_after_ui_clone` and `test_integration_appears_and_disappears_after_refresh` kept their marker (they failed on the stand) and moved to PR2. 21 stale markers were removed, not 23; the UI set collects 13/15 under `-n`, not 15/15.
> - Task 3: `test_stale_policy_version_with_a_differing_type_is_409` also joined `cli_corporate_list`, because the classification policy version follows the corporate list.
> - Task 4: the docstring text in Step 3 was false (the CRUD and activity-log tests write the shared `chatDisclaimer` key). All `chatDisclaimer` writers now share `xdist_group("chat_disclaimer")`, all `features:webSearch` writers share `xdist_group("web_search")`, and the activity-log test filters on `entity_id` and checks the event carries the text it saved.
> - The `not_for_parallel_run` rule in `.ai-run/guides/testing/strategy.md` was rewritten in PR1, not PR4.

## Global Constraints

- The repository is public. Do not put a ticket key, internal host, personal e-mail or customer name in any tracked file, commit message, branch name or PR text.
- Commit and PR title format: `<type>(test-harness): <subject>`.
- Stage files by name. Never use `git add -A`.
- Run every command from the repository root, unless a step says otherwise.
- A collect-only run still runs the session cleanup against the stand configured in `codemie_test_harness/.env`. That stand must be a non-prod stand.
- No prod runs.
- Do not reorder existing markers. Change only the marker line this plan names.

## Baseline counts

Measured on 2026-12-04 with `poetry run pytest --collect-only -q -n 2 <files>`, run from `codemie_test_harness/tests`:

| File set | Before | After this PR |
|---|---|---|
| API stale set (Task 1) | `80/113 tests collected (33 deselected)` | `101/113 tests collected (12 deselected)`: the 12 left belong to PR2 |
| UI stale set (Task 2) | `7/15 tests collected (8 deselected)` | `15 tests collected`, none deselected |
| Analytics set (Task 3) | `16/58 tests collected (42 deselected)` | `58 tests collected`, none deselected |
| UI thresholds (Task 4) | `no tests collected (1 deselected)` | `1 test collected` |

---

### Task 1: Remove the stale markers from the API tests

Each test below creates and checks only its own fresh entities, so a parallel run cannot break it. The tests that stay marked in `headroom/`, `user/test_platform_roles.py` and `user/test_user_management.py` move to `isolated_user` in PR2. Do not touch them here.

**Files** (paths relative to `codemie_test_harness/tests/`):
- Modify: `assistant/marketplace/test_marketplace_clone_counter.py:92`
- Modify: `budgets/test_budget_delete.py:345`, docstring `:351-355`
- Modify: `headroom/test_headroom_compression.py:233`, `:282` (only these two; leave `:78` and `:148`)
- Modify: `integrations/test_settings_transfer.py:685`
- Modify: `projects/test_project_chargeback_attribution.py:281`
- Modify: `scheduler/test_scheduler_timezone.py:151`, docstring `:159`
- Modify: `workflow/test_generate_workflow.py:171`, `:246`, `:298`
- Modify: `workflow/chat_mode/test_workflow_execution_deletion.py:71`
- Modify: `user/test_platform_roles.py:115`, `:130`, `:145`, `:161` (leave `:35` and `:50`)
- Modify: `user/test_user_management.py:366` (leave `:161`, `:194`, `:321`, `:342`)

**Interfaces:** none. Later PRs rely only on the 12 items that stay marked in this file set.

- [ ] **Step 1: Record the baseline**

Run from `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 assistant/marketplace/test_marketplace_clone_counter.py budgets/test_budget_delete.py headroom/test_headroom_compression.py integrations/test_settings_transfer.py projects/test_project_chargeback_attribution.py scheduler/test_scheduler_timezone.py workflow/test_generate_workflow.py user/test_platform_roles.py user/test_user_management.py workflow/chat_mode/test_workflow_execution_deletion.py 2>&1 | grep collected
```

Expected: `80/113 tests collected (33 deselected)`

- [ ] **Step 2: Delete the marker lines**

Each sed address is a line number in the file before it is edited. Because sed reads all `-e` addresses in one pass, several addresses in one file do not shift each other. The `{/…/d;}` guard deletes a line only if it really is the marker. Run from `codemie_test_harness/tests` (BSD sed on macOS):

```bash
M='/@pytest.mark.not_for_parallel_run/d;'
sed -i '' -e "92{$M}"  assistant/marketplace/test_marketplace_clone_counter.py
sed -i '' -e "345{$M}" budgets/test_budget_delete.py
sed -i '' -e "233{$M}" -e "282{$M}" headroom/test_headroom_compression.py
sed -i '' -e "685{$M}" integrations/test_settings_transfer.py
sed -i '' -e "281{$M}" projects/test_project_chargeback_attribution.py
sed -i '' -e "151{$M}" scheduler/test_scheduler_timezone.py
sed -i '' -e "171{$M}" -e "246{$M}" -e "298{$M}" workflow/test_generate_workflow.py
sed -i '' -e "71{$M}"  workflow/chat_mode/test_workflow_execution_deletion.py
sed -i '' -e "115{$M}" -e "130{$M}" -e "145{$M}" -e "161{$M}" user/test_platform_roles.py
sed -i '' -e "366{$M}" user/test_user_management.py
git diff --stat
```

Expected: 10 files changed, 16 deletions.

- [ ] **Step 3: Fix the two docstrings that name the marker**

In `budgets/test_budget_delete.py`, in the docstring of `test_sync_does_not_recreate_a_deleted_budget`, replace

```
    brings it back. Sync is global, hence not_for_parallel_run; the shared counters are not
    asserted, only the deleted id.
```

with

```
    brings it back. Sync is global, so the shared counters are not asserted, only the
    deleted id; that keeps the test safe alongside parallel syncs.
```

In `scheduler/test_scheduler_timezone.py`, in the docstring of the `TestSchedulerTimezoneUpdate` class, delete this line together with the blank line before it:

```
    Marked not_for_parallel_run because it modifies shared integration state.
```

After the edit the docstring reads:

```
    """S-05: Update timezone on an existing integration and verify it persists.

    AC: AC-2
    """
```

- [ ] **Step 4: Check the remaining markers and the count**

```bash
grep -n not_for_parallel_run headroom/test_headroom_compression.py user/test_platform_roles.py user/test_user_management.py
```

Expected: exactly 8 lines: headroom `78`, `148`; platform roles `35`, `50`; user management `161`, `194`, `321`, `342`.

Then run the Step 1 command again. Expected: `101/113 tests collected (12 deselected)`

- [ ] **Step 5: Lint**

From the repository root:

```bash
poetry run ruff check . && poetry run ruff format --check .
```

Expected: `All checks passed!`, and no file would be reformatted.

- [ ] **Step 6: Run the unmarked tests in parallel on a non-prod stand**

From the repository root:

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 \
  "codemie_test_harness/tests/assistant/marketplace/test_marketplace_clone_counter.py::test_sequential_clones_each_increment_clone_count" \
  "codemie_test_harness/tests/budgets/test_budget_delete.py::test_sync_does_not_recreate_a_deleted_budget" \
  "codemie_test_harness/tests/headroom/test_headroom_compression.py::test_headroom_compresses_the_message_kind_its_flag_turns_on" \
  "codemie_test_harness/tests/headroom/test_headroom_compression.py::test_headroom_leaves_the_message_kind_its_flag_turns_off" \
  "codemie_test_harness/tests/integrations/test_settings_transfer.py::test_transfer_requires_admin_or_maintainer_role" \
  "codemie_test_harness/tests/projects/test_project_chargeback_attribution.py::test_clear_cost_center_on_cost_center_attributed_project_rejected" \
  "codemie_test_harness/tests/scheduler/test_scheduler_timezone.py::TestSchedulerTimezoneUpdate" \
  "codemie_test_harness/tests/workflow/test_generate_workflow.py" \
  "codemie_test_harness/tests/workflow/chat_mode/test_workflow_execution_deletion.py" \
  "codemie_test_harness/tests/user/test_platform_roles.py::test_admin_cannot_promote_user_to_admin" \
  "codemie_test_harness/tests/user/test_platform_roles.py::test_admin_cannot_set_maintainer_flag" \
  "codemie_test_harness/tests/user/test_platform_roles.py::test_maintainer_can_promote_user_to_admin" \
  "codemie_test_harness/tests/user/test_platform_roles.py::test_maintainer_can_set_maintainer_flag" \
  "codemie_test_harness/tests/user/test_user_management.py::test_deactivate_user_sets_inactive"
```

Expected: no failures. The 3 `test_generate_workflow.py` tests are already `xfail` because the endpoint is not deployed; they report `xfailed`, which counts as no failure. A test skipped by a `skipif` (the scheduler test on a sandbox stand) is also acceptable.

If a test fails, it is not stale after all. Put its marker back, write down the shared state it touched, and move it to the PR2 list. Do not mark it xfail.

- [ ] **Step 7: Commit**

```bash
git add codemie_test_harness/tests/assistant/marketplace/test_marketplace_clone_counter.py codemie_test_harness/tests/budgets/test_budget_delete.py codemie_test_harness/tests/headroom/test_headroom_compression.py codemie_test_harness/tests/integrations/test_settings_transfer.py codemie_test_harness/tests/projects/test_project_chargeback_attribution.py codemie_test_harness/tests/scheduler/test_scheduler_timezone.py codemie_test_harness/tests/workflow/test_generate_workflow.py codemie_test_harness/tests/workflow/chat_mode/test_workflow_execution_deletion.py codemie_test_harness/tests/user/test_platform_roles.py codemie_test_harness/tests/user/test_user_management.py
git commit -m "test(test-harness): run API tests that own their data in the parallel suite

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Remove the stale markers from the UI tests

Each of these tests works only on its own assistant, conversation, workflow or alias-unique integration. The hide-tool-outputs toggle is browser state per conversation, and does not persist: TC-03 first asserts the toggle is unchecked, right after TC-02 left it on.

**Files** (relative to `codemie_test_harness/tests/`):
- Modify: `ui/assistants/test_assistant_marketplace.py:254`
- Modify: `ui/assistants/test_assistant_marketplace_clone.py:81`, `:185`
- Modify: `ui/chats/test_hide_tool_outputs.py:81`, `:129`
- Modify: `ui/datasource/test_datasource_integration_refresh.py:31`
- Modify: `ui/workflows/test_workflow_execution_deletion.py:35`

**Interfaces:** none.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 ui/assistants/test_assistant_marketplace.py ui/assistants/test_assistant_marketplace_clone.py ui/chats/test_hide_tool_outputs.py ui/datasource/test_datasource_integration_refresh.py ui/workflows/test_workflow_execution_deletion.py 2>&1 | grep collected
```

Expected: `7/15 tests collected (8 deselected)`

- [ ] **Step 2: Delete the marker lines**

From `codemie_test_harness/tests`:

```bash
M='/@pytest.mark.not_for_parallel_run/d;'
sed -i '' -e "254{$M}" ui/assistants/test_assistant_marketplace.py
sed -i '' -e "81{$M}" -e "185{$M}" ui/assistants/test_assistant_marketplace_clone.py
sed -i '' -e "81{$M}" -e "129{$M}" ui/chats/test_hide_tool_outputs.py
sed -i '' -e "31{$M}" ui/datasource/test_datasource_integration_refresh.py
sed -i '' -e "35{$M}" ui/workflows/test_workflow_execution_deletion.py
grep -c not_for_parallel_run ui/assistants/test_assistant_marketplace.py ui/assistants/test_assistant_marketplace_clone.py ui/chats/test_hide_tool_outputs.py ui/datasource/test_datasource_integration_refresh.py ui/workflows/test_workflow_execution_deletion.py
```

Expected: every file shows `:0`.

- [ ] **Step 3: Check the count**

Run the Step 1 command again. Expected: `15 tests collected`, with no `deselected`.

- [ ] **Step 4: Lint**

```bash
poetry run ruff check . && poetry run ruff format --check .
```

Expected: both pass.

- [ ] **Step 5: Run the three medium-confidence files 3 times in parallel, then the other files once**

From the repository root:

```bash
for i in 1 2 3; do
  poetry run pytest -n 4 --dist=loadgroup --reruns 0 --ui-headless \
    codemie_test_harness/tests/ui/assistants/test_assistant_marketplace_clone.py \
    codemie_test_harness/tests/ui/chats/test_hide_tool_outputs.py \
    codemie_test_harness/tests/ui/assistants/test_assistant_marketplace.py || break
done
poetry run pytest -n 4 --dist=loadgroup --reruns 0 --ui-headless \
  codemie_test_harness/tests/ui/datasource/test_datasource_integration_refresh.py \
  codemie_test_harness/tests/ui/workflows/test_workflow_execution_deletion.py
```

Expected: all four runs pass. If a test fails in any loop iteration, put its marker back and move it to the PR2 list, noting the shared state it touched.

- [ ] **Step 6: Commit**

```bash
git add codemie_test_harness/tests/ui/assistants/test_assistant_marketplace.py codemie_test_harness/tests/ui/assistants/test_assistant_marketplace_clone.py codemie_test_harness/tests/ui/chats/test_hide_tool_outputs.py codemie_test_harness/tests/ui/datasource/test_datasource_integration_refresh.py codemie_test_harness/tests/ui/workflows/test_workflow_execution_deletion.py
git commit -m "test(test-harness): run UI tests that own their data in the parallel suite

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Put the corporate-list analytics tests in `xdist_group("cli_corporate_list")`

Background: `features:cliAnalytics.corporateOrganizations` is one list for the whole deployment. The session fixture `classification_run` (`analytics/conftest.py`) sets it once for the run, and the function fixture `corporate_list` replaces it for a single test. Under xdist, each worker that reaches these tests would run its own `classification_run` and overwrite the other workers' lists. With every user of the list in one group, the list has one owner.

This is safe for the tests outside the group. Every organization the group sends comes from `unique_organization()`. The ungrouped analytics tests either send no organization, or are 400 validation checks such as `test_invalid_organization_envelope_is_400_organization_invalid`, so the list's contents do not change their result.

Every `not_for_parallel_run` marker in these four files belongs to the group, so the substitution covers the whole file.

**Files** (relative to `codemie_test_harness/tests/analytics/`):
- Modify: `test_cli_analytics_classification.py` (7 markers: lines 80, 111, 155, 190, 242, 316, 440; module docstring lines 18-22)
- Modify: `test_cli_analytics_accounts.py` (4 markers: 73, 148, 186, 220)
- Modify: `test_cli_analytics_routing.py` (3 markers: 72, 137, 165)
- Modify: `test_cli_analytics_unlisted_sessions.py` (3 markers: 65, 146, 195)

**Interfaces:**
- Produces: the group name `cli_corporate_list`. Any future test that depends on or changes the corporate organization list must carry `@pytest.mark.xdist_group(name="cli_corporate_list")`.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 analytics/test_cli_analytics_classification.py analytics/test_cli_analytics_accounts.py analytics/test_cli_analytics_routing.py analytics/test_cli_analytics_unlisted_sessions.py 2>&1 | grep collected
```

Expected: `16/58 tests collected (42 deselected)`

- [ ] **Step 2: Replace the marker**

From `codemie_test_harness/tests/analytics`:

```bash
sed -i '' 's/^@pytest\.mark\.not_for_parallel_run$/@pytest.mark.xdist_group(name="cli_corporate_list")/' \
  test_cli_analytics_classification.py test_cli_analytics_accounts.py test_cli_analytics_routing.py test_cli_analytics_unlisted_sessions.py
grep -c 'xdist_group(name="cli_corporate_list")' test_cli_analytics_classification.py test_cli_analytics_accounts.py test_cli_analytics_routing.py test_cli_analytics_unlisted_sessions.py
grep -n '^@pytest.mark.not_for_parallel_run' test_cli_analytics_*.py
```

Expected: the counts are `7`, `4`, `3`, `3`, and the last grep prints nothing.

- [ ] **Step 3: Update the module docstring of `test_cli_analytics_classification.py`**

Replace

```
sessions. The corporate organization list is shared stand configuration, so the tests that
depend on it or change it are not_for_parallel_run; the run sets it once (`classification_run`)
and puts it back at the end, and a test that changes it puts the run's list back.
```

with

```
sessions. The corporate organization list is shared stand configuration, so the tests that
depend on it or change it share `xdist_group("cli_corporate_list")` and run on one worker; the
run sets it once (`classification_run`) and puts it back at the end, and a test that changes it
puts the run's list back.
```

- [ ] **Step 4: Check the count and the group distribution**

Run the Step 1 command again. Expected: `58 tests collected`, with no `deselected`.

Then check that the group sticks to one worker. From the repository root:

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 -v \
  codemie_test_harness/tests/analytics/test_cli_analytics_classification.py \
  codemie_test_harness/tests/analytics/test_cli_analytics_accounts.py \
  codemie_test_harness/tests/analytics/test_cli_analytics_routing.py \
  codemie_test_harness/tests/analytics/test_cli_analytics_unlisted_sessions.py \
  2>&1 | tee "${TMPDIR:-/tmp}/cli-group.log" | tail -5
grep '@cli_corporate_list' "${TMPDIR:-/tmp}/cli-group.log" | grep -o '\[gw[0-9]*\]' | sort -u
```

With `--dist=loadgroup`, xdist appends `@<group>` to a grouped node id in `-v` output.

Expected:
- The run has no failures. Tests skipped because `cli_analytics_enabled` is off on the stand are acceptable: the fixture skips them.
- The last command prints exactly one worker, for example `[gw2]`.

If CLI analytics is disabled on the stand, stop and tell the user. Do not mark around it.

- [ ] **Step 5: Lint**

```bash
poetry run ruff check . && poetry run ruff format --check .
```

Expected: both pass.

- [ ] **Step 6: Commit**

```bash
git add codemie_test_harness/tests/analytics/test_cli_analytics_classification.py codemie_test_harness/tests/analytics/test_cli_analytics_accounts.py codemie_test_harness/tests/analytics/test_cli_analytics_routing.py codemie_test_harness/tests/analytics/test_cli_analytics_unlisted_sessions.py
git commit -m "test(test-harness): group the corporate-list analytics tests on one worker

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Add the UI thresholds test to `marketplace_thresholds`, and fix the customer-config docstring

`ui/administration/test_marketplace_thresholds_config.py` saves and resets the deployment-wide `marketplaceThresholds` override. The API tests that touch the same key are already in `xdist_group(name="marketplace_thresholds")` (`administration/test_marketplace_thresholds_api.py:55,83`, and the activity-log test in `administration/test_customer_config_api.py`). The module docstring of `test_customer_config_api.py` says that the config-mutating tests carry `not_for_parallel_run`, but none of them do.

**Files** (relative to `codemie_test_harness/tests/`):
- Modify: `ui/administration/test_marketplace_thresholds_config.py:45`
- Modify: `administration/test_customer_config_api.py`, module docstring lines 24-30

**Interfaces:**
- Consumes: the existing group name `marketplace_thresholds`.

- [ ] **Step 1: Record the baseline**

From `codemie_test_harness/tests`:

```bash
poetry run pytest --collect-only -q -n 2 ui/administration/test_marketplace_thresholds_config.py 2>&1 | grep collected
```

Expected: `no tests collected (1 deselected)`

- [ ] **Step 2: Replace the marker**

In `ui/administration/test_marketplace_thresholds_config.py`, replace

```python
@pytest.mark.not_for_parallel_run
@pytest.mark.customer_configuration
```

with

```python
@pytest.mark.xdist_group(name="marketplace_thresholds")
@pytest.mark.customer_configuration
```

- [ ] **Step 3: Fix the docstring in `administration/test_customer_config_api.py`**

Replace

```
Tests that mutate shared deployment state (customer config overrides) are
marked ``not_for_parallel_run``, except ``test_activity_log_records_
marketplace_thresholds_save_and_reset``, which carries
``xdist_group(name="marketplace_thresholds")`` instead so it serializes with
the other ``marketplaceThresholds`` tests in test_marketplace_thresholds_api.py
without blocking the rest of the suite from running in parallel (see that
file's docstring, and strategy.md for the required ``--dist=loadgroup`` flag).
```

with

```
The CRUD and activity-log tests use their own component keys, so they run in
parallel. ``test_activity_log_records_marketplace_thresholds_save_and_reset``
writes the shared ``marketplaceThresholds`` override, so it carries
``xdist_group(name="marketplace_thresholds")`` and serializes with the other
tests of that key (test_marketplace_thresholds_api.py and the Config tab UI
test); strategy.md explains the required ``--dist=loadgroup`` flag.
```

Before saving, check that the first sentence is true. Run `grep -n "save_setting\|reset_setting\|component_id" administration/test_customer_config_api.py`. Every key the CRUD tests write must be unique to this file, or random. If one of them writes a key that another file also writes, describe that test as it is, and tell the user.

- [ ] **Step 4: Check the count and run the group together**

Run the Step 1 command again. Expected: `1 test collected`.

From the repository root:

```bash
poetry run pytest -n 4 --dist=loadgroup --reruns 0 --ui-headless -v \
  codemie_test_harness/tests/ui/administration/test_marketplace_thresholds_config.py \
  codemie_test_harness/tests/administration/test_marketplace_thresholds_api.py \
  codemie_test_harness/tests/administration/test_customer_config_api.py \
  2>&1 | tee "${TMPDIR:-/tmp}/thresholds.log" | tail -5
grep '@marketplace_thresholds' "${TMPDIR:-/tmp}/thresholds.log" | grep -o '\[gw[0-9]*\]' | sort -u
```

Expected: no failures, and exactly one worker id printed.

- [ ] **Step 5: Lint and commit**

```bash
poetry run ruff check . && poetry run ruff format --check .
git add codemie_test_harness/tests/ui/administration/test_marketplace_thresholds_config.py codemie_test_harness/tests/administration/test_customer_config_api.py
git commit -m "test(test-harness): serialize the thresholds UI test with the API tests of that key

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Open PR1

**Files:** none changed.

- [ ] **Step 1: Run the full sequential check of every PR1 file once**

This catches any test that passed only because it ran in parallel order. From the repository root:

```bash
poetry run pytest --reruns 0 --ui-headless \
  codemie_test_harness/tests/assistant/marketplace/test_marketplace_clone_counter.py \
  codemie_test_harness/tests/budgets/test_budget_delete.py \
  codemie_test_harness/tests/integrations/test_settings_transfer.py \
  codemie_test_harness/tests/projects/test_project_chargeback_attribution.py \
  codemie_test_harness/tests/scheduler/test_scheduler_timezone.py \
  codemie_test_harness/tests/workflow/chat_mode/test_workflow_execution_deletion.py \
  codemie_test_harness/tests/ui/assistants/test_assistant_marketplace_clone.py \
  codemie_test_harness/tests/ui/chats/test_hide_tool_outputs.py \
  codemie_test_harness/tests/ui/administration/test_marketplace_thresholds_config.py
```

Expected: no failures.

- [ ] **Step 2: Scan for internal references, ask the user, then push**

```bash
make scan-internal || true
git log --oneline main..HEAD
git push -u origin refactor/parallel-isolation
```

Ask the user before `git push` and `gh pr create`: both publish to the public repository. `make scan-internal` exits 2 when no scan configuration is set, which is acceptable. If it exits 1, there is a hit: remove it before pushing.

Expected: the log shows the spec commit, this plan's commit and the 4 task commits.

- [ ] **Step 3: Open the PR**

```bash
gh pr create --base main --title "test(test-harness): run stale and groupable not_for_parallel_run tests in the parallel suite" --body "$(cat <<'EOF'
First of four PRs that retire `not_for_parallel_run` (design: `docs/superpowers/specs/2026-12-04-parallel-isolation-design.md`).

- Removes the marker from 23 tests that only touch their own fresh entities, so `-n` runs them.
- Moves the 17 corporate-list analytics tests to `xdist_group("cli_corporate_list")`: one worker owns the deployment-wide list instead of each worker overwriting it.
- Adds the Config tab thresholds UI test to the existing `marketplace_thresholds` group.
- Fixes two docstrings that described markers the tests did not have.

Verified on a non-prod stand: touched files with `-n 4 --dist=loadgroup --reruns 0` and sequentially; the medium-confidence UI files 3x in parallel; each group stays on one worker.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
EOF
)"
```

Expected: the command prints the PR URL.
