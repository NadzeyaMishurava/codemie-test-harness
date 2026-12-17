# Parallel isolation PR4: deployment-wide tests and marker removal

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the last 4 `not_for_parallel_run` tests safe under `-n`, delete the marker and its deselect hook, and fail collection if the marker comes back, so one `-n 10 --dist=loadgroup` run selects every test.

**Architecture:** The skill content-limit test keeps its rules but lowers the limit only to values far above any skill content other tests create. The model-status UI test stops switching the real global default and serves a rewritten model catalog through `page.route`. Every test that runs a workspace script or reads skill files joins `xdist_group("workspace_script_bridge")`, so the two tests that switch the bridge off never overlap a test that needs it on. `pytest_collection_modifyitems` raises `pytest.UsageError` when any item carries the marker.

**Tech Stack:** pytest 8, pytest-xdist (`--dist=loadgroup`), pytest-playwright (`page.route`, `route.fetch`, `route.fulfill`), `codemie-sdk-python`, Poetry.

**Spec:** `docs/superpowers/specs/2026-12-04-parallel-isolation-design.md` ("The four deployment-wide tests", "Removing the marker", "Delivery" item 4, "Verification").

## Global Constraints

- The repository is public: no ticket key, internal host, personal e-mail, customer name or home path in tracked files, commits or PR text.
- Commit only the files you changed, staged by name. Never `git add -A`, `-u` or `.`; never `git stash`; never reset or check out files you did not change. Another session has uncommitted work in this checkout: `codemie_test_harness/tests/integrations/project/test_project_integrations.py`, `codemie_test_harness/tests/test_data/integrations_test_data.py`, `poetry.lock`, `docs/codemie/`, and an extra "Known-failure policy" section at the end of `.ai-run/guides/testing/strategy.md`. Leave all of it alone; when you change `strategy.md`, stage only your own hunks (`git diff -U0 <file>` → drop the foreign hunk → `git apply --cached --unidiff-zero <patch>`).
- Do not push and do not open a PR.
- Stand: `codemie_test_harness/.env` (non-prod preview). Never print secrets from `.env`. No prod runs.
- A feature disabled on the stand: stop and report, never skip around it.
- On weekends Keycloak tool tests and ReportPortal are off; their failures are environmental.
- Commit titles: `<type>(test-harness): <subject>`; body ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Run tests with `poetry run pytest ... -n 4 --dist=loadgroup --reruns 0` and once without `-n`. UI tests always add `--ui-headless` (the harness opens a visible browser otherwise). In zsh pass several paths through an array (`files=(a b); pytest "${files[@]}"`).
- Before each commit: `poetry run ruff check <files>` and `poetry run ruff format --check <files>`.

---

### Task 1: Skill content limit never drops below other tests' content

**Files:**
- Modify: `codemie_test_harness/tests/skill/test_skill_content_length_limit.py`

**Why it is safe after the change:** the largest skill content any other test creates is far below 15000 characters (the largest constant, `IMPORT_MD_CONTENT` in `test_data/skill_test_data.py`, is 607). The rules checked stay the same: over the limit is rejected, at the limit succeeds, existing content stays intact after the limit is lowered. The 30000 default is read while no override is set, as before.

- [ ] **Step 1: Measure M.** Confirm no other test creates skill content of 10000 characters or more:

```bash
cd codemie_test_harness/tests
grep -rnE "create_skill|skills\.create|skills\.update|update_skill|import_skill" --include='*.py' . | grep -v "skill/test_skill_content_length_limit.py" | wc -l
grep -rnE '"[^"]*" \* [0-9]{4,}|\* [0-9]{4,}' --include='*.py' skill ui/skills workspace_scripts test_data ui/test_data | grep -v timeout
```

Expected: the second command prints nothing. Open the content builders the callers use (`test_data/skill_test_data.py`, `test_data/skill_workspace_test_data.py`, `ui/test_data/skill_test_data.py`) and check no generated content reaches 10000 characters. If any does, stop and report the size instead of continuing.

- [ ] **Step 2: Rewrite the limits.** Replace 5000 with `RAISED_LIMIT = 20000` and 2000 with `LOWERED_LIMIT = 15000`, defined as module constants under the logger with this comment:

```python
# Other tests create skills with at most a few hundred characters of content, so a
# limit of 15000 or more never rejects them while this test runs in parallel with them.
RAISED_LIMIT = 20000
LOWERED_LIMIT = 15000
```

Every literal follows the constants: `generate_boundary_content(RAISED_LIMIT + 1)`, `generate_boundary_content(RAISED_LIMIT)`, `generate_boundary_content(LOWERED_LIMIT + 1)`, `generate_boundary_content(LOWERED_LIMIT)`, the expected messages become f-strings, for example:

```python
f"Value error, Skill content must not exceed {RAISED_LIMIT} characters (was {RAISED_LIMIT + 1})."
```

and the step comments/assert messages name the constants instead of 5000/2000. Remove `@pytest.mark.not_for_parallel_run`.

- [ ] **Step 3: Run.**

```bash
poetry run pytest codemie_test_harness/tests/skill/test_skill_content_length_limit.py -n 4 --dist=loadgroup --reruns 0 -q
poetry run pytest codemie_test_harness/tests/skill/test_skill_content_length_limit.py --reruns 0 -q
```

Expected: 1 passed each time. Then run it together with the skill suites it used to collide with: `files=(codemie_test_harness/tests/skill codemie_test_harness/tests/workspace_scripts/test_skill_bundle_limits.py)` under `-n 4`. Failures must not mention "Skill content must not exceed".

- [ ] **Step 4: Commit.**

```bash
git add codemie_test_harness/tests/skill/test_skill_content_length_limit.py
git commit -m "test(test-harness): keep the lowered skill content limit above other tests' content

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Reset-to-global UI test reads a served catalog instead of switching the global default

**Files:**
- Modify: `codemie_test_harness/tests/ui/budgets/test_project_models_tab_model_status.py` (module docstring lines 22–27, the TC_007 test at about line 378–434, imports)

**Facts from the frontend** (`ProjectModelsSection.tsx`, `store/appInfo.ts` of the UI):
- The Models tab loads its catalog with `GET v1/llm_models?include_all=true`. Each entry has `base_name`, `label`, `default` (bool), `status` (`enabled` / `disabled` / `deprecated`, missing = enabled), `forbidden_for_web`, `is_router`.
- "Reset to global settings" proposes `globalDefaultModel`: the first default candidate (not a router, not `forbidden_for_web`) that is platform-enabled and has `default: true`; else the first platform-enabled candidate.

**New test shape:**
- The test owns nothing platform-wide: no `saved_global_default`, no `set_default`, no `apply_status`, no `xdist_group(name="model_status")`, no `not_for_parallel_run`.
- Before opening the tab, route the catalog request and rewrite it: the status-test model gets `default: true, status: "disabled"`; one other enabled web model, `next_default`, gets `default: true`; every other entry gets `default: false`. `next_default` is picked from the real catalog: enabled, not a router, not `forbidden_for_web`, not the status-test model, not the project default the test sets, and not the first such entry in catalog order (so the test proves the UI follows `default`, not list order).
- Expectation: after "Reset to global settings" the default dropdown shows `next_default.label`, not the disabled model's label.

- [ ] **Step 1: Recon the request.** On the stand, open the Models tab of any project once with Playwright or the browser tool and confirm the catalog request URL contains `llm_models` and `include_all=true`, and that its JSON is a list with the fields above. If the shape differs, adapt the rewrite and note it in your report.

- [ ] **Step 2: Write the helper and the test.** Replace the TC_007 test and its comment block with:

```python
CATALOG_URL_PATTERN = re.compile(r".*/v1/llm_models\?(.*&)?include_all=true.*")


def _enabled_web_models(client) -> list[LLMModel]:
    """Catalog models (include_all, catalog order) the Models tab can offer as the default."""
    return [
        model
        for model in client.llms.list(include_all=True)
        if not model.is_router
        and model.forbidden_for_web is not True
        and (model.status or ModelStatus.ENABLED) == ModelStatus.ENABLED
    ]


def _serve_catalog_with_disabled_global_default(page, disabled_base_name, next_base_name):
    """Serve the Models tab a catalog whose global default is disabled.

    The disabled model and next_base_name are both flagged default; every other entry
    is not. Nothing on the platform changes: only this page sees the rewritten catalog.
    """

    def _rewrite(route):
        response = route.fetch()
        catalog = response.json()
        for entry in catalog:
            entry["default"] = entry["base_name"] in (disabled_base_name, next_base_name)
            if entry["base_name"] == disabled_base_name:
                entry["status"] = "disabled"
        route.fulfill(response=response, json=catalog)

    page.route(CATALOG_URL_PATTERN, _rewrite)


# @case models-tab-hides-disabled-models_TC_007
# The draft default is the first platform-enabled isDefault candidate
# (ProjectModelsSection.tsx:77). The catalog is served through page.route with the
# status-test model as a disabled global default, so the real global default never changes.
@pytest.mark.project
@pytest.mark.budget
@pytest.mark.ui
def test_reset_to_global_settings_proposes_the_next_enabled_model_for_a_disabled_global_default(
    page,
    client,
    project_admin_setup,
    admin_project_utils,
    status_test_model,
):
    project_name = project_admin_setup[0]
    disabled_default = status_test_model
    project_default = selectable_chat_models(
        client, exclude=(disabled_default.base_name,)
    )[0]
    candidates = [
        model
        for model in _enabled_web_models(client)
        if model.base_name not in (disabled_default.base_name, project_default.base_name)
    ]
    assert_that(
        len(candidates),
        greater_than_or_equal_to(2),
        "the stand needs two more enabled web models to serve as candidates",
    )
    next_default = candidates[1]
    admin_project_utils.set_default_model(project_name, project_default.base_name)
    _serve_catalog_with_disabled_global_default(
        page, disabled_default.base_name, next_default.base_name
    )

    models = _open_models_tab(page, project_name)
    models.should_have_default_model_selected(
        DEFAULT_SELECT_LABEL, project_default.label
    )
    models.reset_to_global_settings()
    models.should_have_default_model_selected(
        DEFAULT_SELECT_LABEL, next_default.label
    )
    models.should_not_have_default_model_selected(
        DEFAULT_SELECT_LABEL, disabled_default.label
    )
```

- [ ] **Step 3: Check the status comparison.** `client.llms.list(include_all=True)` is the SDK call for the same catalog (`utils/llm_utils.py:75` uses it). `LLMModel.status` is `ModelStatusValue | None`; confirm in `codemie_sdk/models/llm.py` that comparing it with `ModelStatus.ENABLED` works (enum or plain string); if `status` is a plain string, compare with `ModelStatus.ENABLED.value`.

- [ ] **Step 4: Tidy.** Add `import re`, `from codemie_sdk.models.llm import LLMModel` (next to the existing `ModelStatus` import) and `greater_than_or_equal_to` to the imports; drop `global_default_model_label` from the imports if nothing else uses it. Update the module docstring: replace the two sentences starting "The test that switches the global default also carries not_for_parallel_run" with: "The reset-to-global test changes nothing platform-wide: it serves the Models tab a rewritten catalog through ``page.route``." Leave `saved_global_default` and `LlmModelStatusUtils.set_default` in place: `llm/test_model_status_api.py` still uses them.

- [ ] **Step 5: Run.**

```bash
f=codemie_test_harness/tests/ui/budgets/test_project_models_tab_model_status.py
poetry run pytest "$f" -n 4 --dist=loadgroup --reruns 0 -q
poetry run pytest "$f" --reruns 0 -q
```

Expected: all pass both times. Then prove the route takes effect: temporarily make `_rewrite` flag only the disabled model as default and confirm the test fails on the `next_default` label (the UI then falls back to the first enabled candidate, which is `candidates[0]` or earlier). Revert that edit.

- [ ] **Step 6: Commit.**

```bash
git add codemie_test_harness/tests/ui/budgets/test_project_models_tab_model_status.py
git commit -m "test(test-harness): check reset-to-global against a served catalog, not the real global default

The backend rule that moves the default off a disabled global default no longer has a
test: it can only be checked by switching the platform-wide default.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: One worker for every test that needs the workspace script bridge

**Files:**
- Modify: every `test_*.py` in `codemie_test_harness/tests/workspace_scripts/` (17 files)
- Modify: `codemie_test_harness/tests/workspace_scripts/test_script_tool_calling_switch.py` (docstring, marker)
- Modify: `codemie_test_harness/tests/workspace_scripts/test_skill_files_gating.py` (marker)
- Modify: `codemie_test_harness/tests/workflow/direct_tools_calling/test_workflow_with_workspace_tools.py` (one test)

**Why:** the bridge switch is a customer-config setting for the whole deployment. With it off, scripts cannot call tools and skill files are not placed. Outside `workspace_scripts/`, only `test_workflow_execute_workspace_script_generates_simple_deck_presentation` runs a script; its script calls no tool, but it joins the group too, so no script test can overlap the switch.

- [ ] **Step 1: Check the outside list is still one test.**

```bash
cd codemie_test_harness/tests
grep -rlnE "EXECUTE_WORKSPACE_SCRIPT|execute_workspace_script|skill_workspace_utils|script_bridge" --include='*.py' . | grep -v "^./workspace_scripts/" | grep -vE "^./(enums|utils|test_data)/"
```

Expected: `ui/workflows/test_edit_workflow.py` (editor only, runs nothing) and `workflow/direct_tools_calling/test_workflow_with_workspace_tools.py`. Anything else that runs a script or reads skill files in a workspace: add it to the group the same way and list it in your report.

- [ ] **Step 2: Group the directory.** In each `workspace_scripts/test_*.py`:
  - with no `pytestmark`: add after the imports `pytestmark = pytest.mark.xdist_group(name="workspace_script_bridge")`;
  - with a `pytestmark = [...]` list: append `pytest.mark.xdist_group(name="workspace_script_bridge"),`.
  Check first that no test in the directory already has another `xdist_group` (`grep -rn xdist_group codemie_test_harness/tests/workspace_scripts`); one test can belong to one group only.

- [ ] **Step 3: The deck test.** Add `@pytest.mark.xdist_group(name="workspace_script_bridge")` above `test_workflow_execute_workspace_script_generates_simple_deck_presentation`.

- [ ] **Step 4: Drop the marker** from the two bridge-off tests and change the switch module docstring's last sentence to: "The switch is a global setting of the environment, so the test flips it for its own duration only and restores the YAML default afterwards; every test that runs a script or reads skill files shares ``xdist_group(name="workspace_script_bridge")``, so none overlaps it."

- [ ] **Step 5: Run.**

```bash
files=(codemie_test_harness/tests/workspace_scripts codemie_test_harness/tests/workflow/direct_tools_calling/test_workflow_with_workspace_tools.py)
poetry run pytest "${files[@]}" -n 4 --dist=loadgroup --reruns 0 -q
poetry run pytest "${files[@]}" --reruns 0 -q
```

Expected: both bridge-off tests pass in both runs; no other failure says "not available in this run" or misses skill files. Classify any other failure against the PR3 tip (`git worktree add`, run the same file, remove the worktree).

- [ ] **Step 6: Commit** the changed files by name: `test(test-harness): run every script test on the workspace_script_bridge worker`.

---

### Task 4: Chat disclaimer writers and the UI chat tests

**Files:**
- Read: `codemie_test_harness/tests/ui/chats/test_chat_disclaimer.py`, `ui/pageobject/components/chat_disclaimer_component.py`, the UI component in the frontend source if available.
- Modify only if Step 2 finds a failure caused by the banner: the page object that clicks under the banner.

**Why:** the `chat_disclaimer` group serializes the writers among themselves, but their banner is non-dismissible and shows on every chat page, including UI chat tests on other workers.

- [ ] **Step 1: Baseline.** `poetry run pytest codemie_test_harness/tests/ui/chats -n 4 --dist=loadgroup --reruns 0 -q -p no:randomly`; record the failures.

- [ ] **Step 2: With the banner on.** Enable the disclaimer through the API with the same data the test uses (`customer_config_utils.save_setting("chatDisclaimer", get_disclaimer_settings_data().as_settings)`) in a one-off script in the scratchpad, run the same command, then reset it (`reset_setting("chatDisclaimer")`) in a `finally`. Confirm afterwards the setting is back to its declaration default.

- [ ] **Step 3: Classify.** A test that fails only with the banner on is banner-caused. If none: change nothing in code. If some: fix the page object so it works with the banner shown (scroll into view, wait for the input, never dismiss the banner), rerun both ways, and commit `test(test-harness): keep chat UI steps working while the chat disclaimer shows`.

- [ ] **Step 4: Report** the two failure lists and the verdict; Task 5 records it in the guide.

---

### Task 5: Delete the marker and its hook, guard collection, update the guide

**Files:**
- Modify: `codemie_test_harness/tests/conftest.py:358-393` (`pytest_collection_modifyitems`)
- Modify: `.ai-run/guides/testing/strategy.md` (lines about 26–29, 65, 71, 73, 139)

- [ ] **Step 1: Check the marker is gone from tests.** `grep -rn "not_for_parallel_run" codemie_test_harness/tests --include='*.py'` must list only `tests/conftest.py`.

- [ ] **Step 2: Replace the hook.**

```python
RETIRED_PARALLEL_MARKER = "not_for_parallel_run"


def pytest_collection_modifyitems(config, items):
    """Fail the run if any test still carries the retired not_for_parallel_run marker.

    Every test runs under -n: a test that changes shared state gets its own users and
    projects (isolated_user, platform_user, project) or shares one worker with the tests
    that touch that state (xdist_group with --dist=loadgroup).
    """
    marked = [
        item.nodeid for item in items if item.get_closest_marker(RETIRED_PARALLEL_MARKER)
    ]
    if marked:
        raise pytest.UsageError(
            f"@pytest.mark.{RETIRED_PARALLEL_MARKER} is retired; isolate the test with "
            "isolated_user or fresh users/projects, or group it with xdist_group. Marked: "
            + ", ".join(marked)
        )
```

Remove imports that become unused (ruff tells you).

- [ ] **Step 3: Prove the guard.** Temporarily add `@pytest.mark.not_for_parallel_run` to one test, run `poetry run pytest <that file> --collect-only -q` and with `-n 2`: both must stop with the UsageError message. Revert, then `poetry run pytest codemie_test_harness/tests --collect-only -q -n 2 2>&1 | tail -3` shows no deselected tests.

- [ ] **Step 4: Guide.** In `.ai-run/guides/testing/strategy.md`:
  - Lines about 26–29: replace "yet carry `xdist_group` instead of `not_for_parallel_run`. That is the accepted pattern there: the group keeps them on one worker, `run_audit` waits out a run another worker started (HTTP 409), and `not_for_parallel_run` would drop them from every `-n` suite." with "and carry `xdist_group`: the group keeps them on one worker, and `run_audit` waits out a run another worker started (HTTP 409)."
  - Line 65, last two sentences: replace "Do not add `@pytest.mark.not_for_parallel_run` to new tests; the remaining uses are being migrated and the marker will be removed." with "There is no sequential-only marker: collection fails if a test carries the retired `not_for_parallel_run`. A test that changes deployment-wide state (customer config, the global default model, platform limits) either changes only values no other test depends on, serves the UI a rewritten response through `page.route`, or shares an `xdist_group` with every test that reads that state (`workspace_script_bridge`, `chat_disclaimer`, `model_status`)."
  - Delete the trap bullet "**`-n` silently drops `not_for_parallel_run` tests.** …".
  - Trap "Unknown markers are silent": replace "markers such as `not_for_parallel_run` are registered in neither" with "markers such as `project_integration` are registered in neither" (`grep -n project_integration pyproject.toml` prints nothing today; if it ever does, pick another marker that tests use and `pyproject.toml` does not register).
  - Line about 139: "tests with `not_for_parallel_run` or `xdist_group`" → "tests with `xdist_group`".
  - Add Task 4's verdict as one sentence to the `chat_disclaimer` example: either "its banner shows on every chat page while a writer runs; the UI chat tests work with it shown" or what was fixed.
  Stage only your hunks (see Global Constraints).

- [ ] **Step 5: Checks.** `poetry run ruff check codemie_test_harness/tests/conftest.py`, `ruff format --check`, the licence check from `.ai-run/guides/quality-gates.md`, and `grep -rn "not_for_parallel_run" . --include='*.py' --include='*.md' --include='*.toml' | grep -v "docs/superpowers"` lists only `tests/conftest.py` (the guard constant) and the guide's one mention.

- [ ] **Step 6: Commit:** `refactor(test-harness): fail collection on the retired not_for_parallel_run marker` (conftest and guide hunks, by name).

---

### Task 6: Combined verification

- [ ] Run the files PR4 touched together, `-n 4 --dist=loadgroup --reruns 0`, then sequentially: `skill/`, `ui/budgets/test_project_models_tab_model_status.py`, `workspace_scripts/`, `workflow/direct_tools_calling/test_workflow_with_workspace_tools.py`, `llm/test_model_status_api.py` (shares `model_status`).
- [ ] `poetry run pytest codemie_test_harness/tests --collect-only -q -n 2`: no deselection, no UsageError.
- [ ] Classify every failure: rerun alone once; if it still fails, run it on the PR3 tip in a temporary worktree. Write the report to `.superpowers/sdd/pr4-task-6-report.md`. No push, no PR.
