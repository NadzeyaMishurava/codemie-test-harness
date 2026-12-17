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

"""Project-level `cli_analytics_enabled` - read visibility, write authorisation, create.

Every visibility cell asserts exactly one of four kinds, because "no access" and "hidden field"
are different facts: the key PRESENT with the written value, the key ABSENT from the raw JSON
(not null, not false), an exact HTTP status, or the project NOT LISTED. Raw JSON is read through
`ProjectFlagUtils`, never through SDK models (they turn a missing key into None).

Roles: global admin and maintainer (the writers), project admin of the target project, project
admin of the other project only, member of both, auditor (member of neither), unrelated user.
State changes use the global admin.

The list filter `cli_analytics_enabled` (true / false) is read through the SDK list call and
its raw rows: the filter lists only the projects whose setting the viewer may see, so a global
viewer gets every matching project, a project admin only the administered ones, and a plain
member or an auditor nothing.

Evidence limits (black box, only what the API returns): the AC-1 default of already existing
projects (migration) and the AC-4 defensive write check are backend-side and covered by backend
tests, not here. Scenario ids (TC-009..TC-014) refer to the approved test plan.
"""

import pytest
from hamcrest import (
    assert_that,
    empty,
    equal_to,
    greater_than,
    has_entries,
    has_entry,
    has_item,
    has_items,
    has_length,
    instance_of,
    is_,
    none,
    not_,
    only_contains,
    same_instance,
)

from codemie_test_harness.tests import autotest_entity_prefix
from codemie_test_harness.tests.test_data.project_cli_analytics_test_data import (
    ABSENT,
    FIELD_VARIANTS,
    FILTER_VALUES,
    GLOBAL_SCOPE_FILTER_CASES,
    NON_WRITER_ROLES,
    PROJECT_ADMIN_FILTER_CASES,
    VISIBILITY_CASES,
    WRITER_ROLES,
)
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.project_utils import (
    ProjectUtils,
    requires_ai_attribution_list_filter,
)
from codemie_test_harness.tests.utils.project_visibility_utils import (
    CLI_ANALYTICS_KEY as KEY,
    assert_view,
)

pytestmark = [
    pytest.mark.api,
    pytest.mark.cli_analytics,
    pytest.mark.project,
    pytest.mark.oss_standalone,
]


@pytest.mark.parametrize(
    "route,which,role_api,state,expected", VISIBILITY_CASES, indirect=["role_api"]
)
def test_flag_visibility_per_route_role_and_state(
    roles_world, role_api, route, which, state, expected
):
    """TC-009 (AC-3, AC-4): the flag is shown with the written value only to the global admin,
    the maintainer and the project admin of that project; for the other roles the key is absent
    or the request is denied. The target carries `state`, the other project the opposite."""
    roles_world.require_route(route)
    roles_world.write_states(state)
    name = roles_world.project(which)

    view = role_api.view(route, name)

    assert_view(
        view,
        expected,
        roles_world.shown_flag(which, state),
        f"{route} of {name} as the requested role with the flag {state}",
    )


@pytest.mark.parametrize(
    "role_api", ["global_admin", "maintainer", "project_admin"], indirect=True
)
@pytest.mark.parametrize("state", [True, False], ids=["flag_on", "flag_off"])
def test_every_visible_route_shows_the_value_just_written(roles_world, role_api, state):
    """TC-009 values-equal-written (AC-2, AC-3): detail, list and, where mounted, the legacy
    route all show the value the global admin just changed to."""
    roles_world.admin.write_flag(roles_world.target, not state)
    roles_world.admin.write_flag(roles_world.target, state)

    values = role_api.visible_values(roles_world.target, roles_world.legacy_mounted)

    assert_that(
        values,
        has_entries(detail=same_instance(state), list=same_instance(state)),
        f"detail and list must show {state}",
    )
    assert_that(
        list(values.values()),
        only_contains(same_instance(state)),
        f"every route must show {state}, got {values}",
    )


@pytest.mark.parametrize("role_api", WRITER_ROLES, indirect=True)
def test_writer_sets_repeats_and_clears_the_flag(roles_world, role_api):
    """TC-010 (AC-2, AC-4): true persists, an unchanged value is accepted, an explicit null is
    a no-op, false persists."""
    target = roles_world.target
    roles_world.admin.write_flag(target, False)

    set_true = role_api.patch_project(target, {KEY: True})
    assert_that(set_true.status_code, equal_to(200), f"set true: {set_true.text}")
    assert_that(set_true.json(), has_entry(KEY, same_instance(True)), "set true answer")
    assert_that(
        roles_world.admin.read(target),
        has_entry(KEY, same_instance(True)),
        "true must persist on re-read",
    )

    repeat_true = role_api.patch_project(target, {KEY: True})
    assert_that(
        repeat_true.status_code, equal_to(200), f"unchanged true: {repeat_true.text}"
    )
    assert_that(
        roles_world.admin.read(target),
        has_entry(KEY, same_instance(True)),
        "an unchanged true must stay true",
    )

    explicit_null = role_api.patch_project(target, {KEY: None})
    assert_that(explicit_null.status_code, equal_to(200), f"null: {explicit_null.text}")
    assert_that(
        roles_world.admin.read(target),
        has_entry(KEY, same_instance(True)),
        "an explicit null must change nothing",
    )

    set_false = role_api.patch_project(target, {KEY: False})
    assert_that(set_false.status_code, equal_to(200), f"set false: {set_false.text}")
    assert_that(
        set_false.json(), has_entry(KEY, same_instance(False)), "set false answer"
    )
    assert_that(
        roles_world.admin.read(target),
        has_entry(KEY, same_instance(False)),
        "false must persist on re-read",
    )

    repeat_false = role_api.patch_project(target, {KEY: False})
    assert_that(
        repeat_false.status_code, equal_to(200), f"unchanged false: {repeat_false.text}"
    )
    assert_that(
        roles_world.admin.read(target),
        has_entry(KEY, same_instance(False)),
        "an unchanged false must stay false",
    )


@pytest.mark.parametrize("role_api", NON_WRITER_ROLES, indirect=True)
@pytest.mark.parametrize("start,sent", FIELD_VARIANTS)
def test_non_writer_patch_with_the_flag_is_denied_and_applies_nothing(
    roles_world, role_api, start, sent
):
    """TC-011 (AC-4): any body carrying the field, even unchanged or null, gets 403 and the
    description sent in the same PATCH is not applied."""
    base_description = f"base {get_random_name()}"
    roles_world.admin.write_flag(
        roles_world.target, start, description=base_description
    )

    response = role_api.patch_project(
        roles_world.target, {"description": "must-not-apply", KEY: sent}
    )

    assert_that(response.status_code, equal_to(403), f"body={response.text!r}")
    assert_that(
        roles_world.admin.read(roles_world.target),
        has_entries(
            description=base_description, cli_analytics_enabled=same_instance(start)
        ),
        "nothing of the denied PATCH may be applied",
    )


@pytest.mark.parametrize("role_api", ["project_admin"], indirect=True)
@pytest.mark.parametrize("state", [True, False], ids=["flag_on", "flag_off"])
def test_project_admin_edits_other_fields_and_leaves_the_flag(
    roles_world, role_api, state
):
    """TC-011 (AC-5): a project admin PATCH without the flag succeeds, applies the other field
    and keeps the flag."""
    roles_world.admin.write_flag(roles_world.target, state)
    new_description = f"edited {get_random_name()}"

    response = role_api.patch_project(
        roles_world.target, {"description": new_description}
    )

    assert_that(response.status_code, equal_to(200), f"body={response.text!r}")
    assert_that(response.json(), has_entry(KEY, same_instance(state)), "answer")
    assert_that(
        roles_world.admin.read(roles_world.target),
        has_entries(
            description=new_description, cli_analytics_enabled=same_instance(state)
        ),
        "the description is applied and the flag unchanged",
    )


@pytest.mark.parametrize(
    "role_api", ["project_admin", "other_project_admin"], indirect=True
)
def test_platform_admin_label_alone_is_no_global_writer(roles_world, role_api):
    """TC-011 (AC-4): a user who holds only the platform_admin label (not an admin, admin of
    some project) cannot write the flag."""
    email = role_api.client.users.about_me().email
    assert_that(
        roles_world.admin.has_platform_admin_label(email),
        is_(True),
        f"{email} does not carry the platform_admin label, the case proves nothing",
    )
    roles_world.admin.write_flag(roles_world.target, False)

    response = role_api.patch_project(roles_world.target, {KEY: True})

    assert_that(response.status_code, equal_to(403), f"body={response.text!r}")
    assert_that(
        roles_world.admin.read(roles_world.target),
        has_entry(KEY, same_instance(False)),
        "the flag must stay false",
    )


@pytest.mark.parametrize(
    "role_api,expected_status",
    [
        pytest.param("global_admin", 400, id="global_admin_is_rejected"),
        pytest.param("maintainer", 400, id="maintainer_is_rejected"),
        pytest.param("member", 403, id="owner_without_global_write_is_denied"),
    ],
    indirect=["role_api"],
)
def test_personal_project_cannot_be_enabled(roles_world, role_api, expected_status):
    """TC-012 (AC-4): enabling a personal project is rejected for a writer, and denied (403,
    before the personal-project rule) for its owner without global write; it stays false."""
    response = role_api.patch_project(roles_world.member_email, {KEY: True})

    assert_that(
        response.status_code, equal_to(expected_status), f"body={response.text!r}"
    )
    assert_that(
        roles_world.admin.read(roles_world.member_email),
        has_entry(KEY, same_instance(False)),
        "a personal project must stay disabled",
    )


def test_ordinary_creator_creates_a_project_without_the_field(
    roles_world, ordinary_creator_api
):
    """TC-013 (AC-1, AC-3, AC-4): an ordinary creator becomes project admin of the new project,
    sees it disabled and still cannot change the flag."""
    name = get_random_name()

    created = ordinary_creator_api.create_project({"name": name})

    assert_that(created.status_code, equal_to(201), f"body={created.text!r}")
    assert_that(created.json(), has_entry(KEY, same_instance(False)), "create answer")
    assert_that(
        ordinary_creator_api.read(name),
        has_entry(KEY, same_instance(False)),
        "the creator sees the project disabled",
    )
    denied = ordinary_creator_api.patch_project(name, {KEY: True})
    assert_that(denied.status_code, equal_to(403), f"body={denied.text!r}")
    assert_that(
        roles_world.admin.read(name),
        has_entry(KEY, same_instance(False)),
        "the denied write must not change the flag",
    )


@pytest.mark.parametrize("value", [True, False, None], ids=["true", "false", "null"])
def test_ordinary_creator_with_the_field_is_denied_before_any_mutation(
    roles_world, ordinary_creator_api, value
):
    """TC-013 (AC-4): create with the field gets 403 and no project exists afterwards."""
    name = get_random_name()

    response = ordinary_creator_api.create_project({"name": name, KEY: value})

    assert_that(response.status_code, equal_to(403), f"body={response.text!r}")
    assert_that(
        roles_world.admin.get_project(name).status_code,
        equal_to(404),
        "the project must not exist after the denied create",
    )
    assert_that(
        roles_world.admin.view("list", name).body,
        none(),
        "the project must not be listed after the denied create",
    )


@pytest.mark.parametrize("role_api", WRITER_ROLES, indirect=True)
def test_writer_created_project_defaults_to_disabled(roles_world, role_api):
    """TC-014 (AC-1): a project created by a writer without the field reads false."""
    name = get_random_name()

    response = role_api.create_project({"name": name})

    assert_that(response.status_code, equal_to(201), f"body={response.text!r}")
    assert_that(response.json(), has_entry(KEY, same_instance(False)), "create answer")
    assert_that(
        roles_world.admin.read(name),
        has_entry(KEY, same_instance(False)),
        "the default must be false on re-read",
    )


@pytest.mark.parametrize("role_api", WRITER_ROLES, indirect=True)
@pytest.mark.parametrize(
    "value", [True, False], ids=["explicit_true", "explicit_false"]
)
def test_writer_created_project_keeps_the_explicit_value(roles_world, role_api, value):
    """TC-014 (AC-2): the explicit value given on create persists on re-read."""
    name = get_random_name()

    response = role_api.create_project({"name": name, KEY: value})

    assert_that(response.status_code, equal_to(201), f"body={response.text!r}")
    assert_that(response.json(), has_entry(KEY, same_instance(value)), "create answer")
    assert_that(
        roles_world.admin.read(name),
        has_entry(KEY, same_instance(value)),
        "the explicit value must persist",
    )


def test_every_listed_project_exposes_a_boolean(roles_world):
    """TC-014 (AC-1): the global admin sees a boolean on the first page of the project list and
    on the world's own projects. Bounded sample, not every project of the shared stand (its
    total changes under parallel workers); the migration of already existing projects is
    backend-side and not asserted here."""
    items = roles_world.admin.list_sample([roles_world.target, roles_world.other])

    assert_that(items, has_length(greater_than(0)), "the project list is empty")
    assert_that(
        items,
        only_contains(has_entry(KEY, instance_of(bool))),
        f"every sampled project must expose {KEY} as a boolean",
    )


@pytest.mark.parametrize("role_api", ["global_admin"], indirect=True)
@pytest.mark.parametrize(
    "value", [True, False], ids=["sdk_sets_true", "sdk_sets_false"]
)
def test_sdk_update_round_trips_the_flag(roles_world, role_api, value):
    """TC-014 (AC-2): ProjectUtils.update_project carries the flag end to end. The value is
    read back twice: from the raw JSON (the wire contract) and through the SDK model
    (ProjectDetailResponse.cli_analytics_enabled), so a model that drops or mis-parses the
    field fails here."""
    projects = ProjectUtils(role_api.client)
    roles_world.admin.write_flag(roles_world.target, not value)

    projects.update_project(roles_world.target, cli_analytics_enabled=value)

    assert_that(
        roles_world.admin.read(roles_world.target),
        has_entry(KEY, same_instance(value)),
        "the value set through the SDK must persist",
    )
    assert_that(
        projects.get_project_detail(roles_world.target).cli_analytics_enabled,
        same_instance(value),
        "the SDK model must read back the value that was written",
    )


# `get_random_name` starts every project name of this session with this text, and the two world
# projects are created that way. A list scoped with it holds the session's projects (a few
# pages) instead of the whole stand, whose disabled list is tens of thousands of projects.
SESSION_SCOPE = f"autotest-{autotest_entity_prefix}"

# Most pages a list walk scoped with SESSION_SCOPE may take (100 projects each) before it
# fails fast instead of outlasting the test timeout.
SCOPED_MAX_PAGES = 100


@requires_ai_attribution_list_filter
def test_enabled_filter_lists_only_enabled_projects_and_follows_a_setting_change(
    roles_world,
):
    """The enabled filter returns only enabled projects, its total counts the filtered
    projects, and a project leaves the result when its setting is turned off. The lists are
    scoped to the session's projects, so only the world projects take part: a stand-wide
    list changes under the other workers while it is read. The total is compared with the
    rows of the same single-page response, which is one consistent read."""
    # @case show-ai-attribution-status-and_TC_001
    roles_world.write_states(True)
    projects = ProjectUtils(roles_world.clients["global_admin"])

    response = projects.list_projects(
        search=SESSION_SCOPE, cli_analytics_enabled=True, per_page=100
    )
    total = response.pagination.total
    listed = response.data

    names = [item.name for item in listed]
    assert_that(
        [item.cli_analytics_enabled for item in listed],
        only_contains(same_instance(True)),
        "every project of the enabled filter must be enabled",
    )
    assert_that(names, has_item(roles_world.target), "the enabled project is listed")
    assert_that(
        names, not_(has_item(roles_world.other)), "the disabled project is not listed"
    )
    assert_that(
        total, equal_to(len(listed)), "the total must count the filtered projects"
    )

    roles_world.admin.write_flag(roles_world.target, False)

    after_change = projects.list_all_projects(
        search=SESSION_SCOPE,
        cli_analytics_enabled=True,
        per_page=100,
        max_pages=SCOPED_MAX_PAGES,
    )

    assert_that(
        [item.name for item in after_change],
        not_(has_item(roles_world.target)),
        "a project whose setting was turned off must leave the enabled list",
    )


@requires_ai_attribution_list_filter
def test_disabled_filter_lists_only_disabled_projects_and_no_filter_lists_both(
    roles_world,
):
    """The disabled filter returns only disabled projects (the personal project of a user too,
    which is always disabled), the enabled filter lists the other world project, and the same
    call without the parameter lists both. The lists are scoped by name: the session's projects
    for the world projects, the user's e-mail for the personal project. A stand-wide list is
    tens of thousands of projects that other workers flip while this test runs."""
    # @case show-ai-attribution-status-and_TC_002
    roles_world.write_states(True)
    projects = ProjectUtils(roles_world.clients["global_admin"])

    disabled = projects.list_all_projects(
        search=SESSION_SCOPE,
        cli_analytics_enabled=False,
        per_page=100,
        max_pages=SCOPED_MAX_PAGES,
    )
    enabled = projects.list_all_projects(
        search=SESSION_SCOPE,
        cli_analytics_enabled=True,
        per_page=100,
        max_pages=SCOPED_MAX_PAGES,
    )
    unfiltered = projects.list_all_projects(
        search=SESSION_SCOPE, per_page=100, max_pages=SCOPED_MAX_PAGES
    )
    personal_disabled = projects.list_all_projects(
        search=roles_world.member_email,
        cli_analytics_enabled=False,
        per_page=100,
        max_pages=SCOPED_MAX_PAGES,
    )
    personal_enabled = projects.list_all_projects(
        search=roles_world.member_email,
        cli_analytics_enabled=True,
        per_page=100,
        max_pages=SCOPED_MAX_PAGES,
    )

    disabled_names = [item.name for item in disabled]
    enabled_names = [item.name for item in enabled]
    assert_that(
        [item.cli_analytics_enabled for item in disabled + personal_disabled],
        only_contains(same_instance(False)),
        "every project of the disabled filter must be disabled",
    )
    assert_that(
        disabled_names,
        has_item(roles_world.other),
        "the disabled project is listed as disabled",
    )
    assert_that(
        [item.name for item in personal_disabled],
        has_item(roles_world.member_email),
        "the personal project is listed as disabled",
    )
    assert_that(
        disabled_names,
        not_(has_item(roles_world.target)),
        "the enabled project is not in the disabled list",
    )
    assert_that(
        enabled_names,
        has_item(roles_world.target),
        "the enabled project is in the enabled list",
    )
    assert_that(
        enabled_names,
        not_(has_item(roles_world.other)),
        "the disabled project is not in the enabled list",
    )
    assert_that(
        [item.name for item in personal_enabled],
        not_(has_item(roles_world.member_email)),
        "the personal project is not in the enabled list",
    )
    assert_that(
        [item.name for item in unfiltered],
        has_items(roles_world.target, roles_world.other),
        "without the parameter both world projects are listed",
    )


@pytest.mark.parametrize("role_api", ["project_admin"], indirect=True)
@pytest.mark.parametrize("filter_value,lists_target", PROJECT_ADMIN_FILTER_CASES)
@requires_ai_attribution_list_filter
def test_project_admin_filtered_list_holds_only_the_administered_project(
    roles_world, role_api, filter_value, lists_target
):
    """A project admin gets only the project they administer for the value it has, and nothing
    for the other value: the project of another admin never comes back, enabled or not. The
    list is scoped to the session's projects, so the admin's own personal project (named after
    the e-mail) cannot join the comparison."""
    # @case show-ai-attribution-status-and_TC_003
    roles_world.write_states(True)
    projects = ProjectUtils(role_api.client)

    listed = projects.list_all_projects(
        search=SESSION_SCOPE,
        cli_analytics_enabled=filter_value,
        per_page=100,
        max_pages=SCOPED_MAX_PAGES,
    )

    assert_that(
        [item.name for item in listed],
        equal_to([roles_world.target] if lists_target else []),
        f"the project admin's list for cli_analytics_enabled={filter_value}",
    )


@pytest.mark.parametrize("role_api", ["maintainer"], indirect=True)
@pytest.mark.parametrize(
    "filter_value,listed_which,left_out_which", GLOBAL_SCOPE_FILTER_CASES
)
@requires_ai_attribution_list_filter
def test_maintainer_filtered_list_holds_the_projects_of_the_requested_value(
    roles_world, role_api, filter_value, listed_which, left_out_which
):
    """A maintainer's scope is global, so the filter lists the matching world project of
    either state and never the one with the other value. The list is scoped to the session's
    projects: the stand-wide disabled list is tens of thousands of projects."""
    # @case show-ai-attribution-status-and_TC_003
    roles_world.write_states(True)
    projects = ProjectUtils(role_api.client)

    names = [
        item.name
        for item in projects.list_all_projects(
            search=SESSION_SCOPE,
            cli_analytics_enabled=filter_value,
            per_page=100,
            max_pages=SCOPED_MAX_PAGES,
        )
    ]

    assert_that(
        names,
        has_item(roles_world.project(listed_which)),
        f"the {listed_which} project matches cli_analytics_enabled={filter_value}",
    )
    assert_that(
        names,
        not_(has_item(roles_world.project(left_out_which))),
        f"the {left_out_which} project does not match cli_analytics_enabled={filter_value}",
    )


@pytest.mark.parametrize("role_api", ["member", "auditor"], indirect=True)
@pytest.mark.parametrize("filter_value", FILTER_VALUES)
@requires_ai_attribution_list_filter
def test_plain_member_and_auditor_filtered_list_is_empty(
    roles_world, role_api, filter_value
):
    """A plain member and an auditor see the setting of no project, so the filter for true and
    for false returns an empty list with a total of 0, although both world projects exist and
    one of them has each value. The list is scoped to the session's projects, so the viewer's
    own personal project (named after the e-mail) cannot join the comparison."""
    # @case show-ai-attribution-status-and_TC_004
    roles_world.write_states(True)

    response = ProjectUtils(role_api.client).list_projects(
        search=SESSION_SCOPE, cli_analytics_enabled=filter_value, per_page=100
    )

    assert_that(response.data, empty(), "the filtered list must be empty")
    assert_that(response.pagination.total, equal_to(0), "the total must be 0")


@pytest.mark.parametrize("role_api", ["member", "auditor"], indirect=True)
def test_plain_member_and_auditor_unfiltered_list_omits_the_status_key(
    roles_world, role_api
):
    """The same viewers still get the project in the unfiltered list, but its row carries no
    cli_analytics_enabled key (not false, not null)."""
    # @case show-ai-attribution-status-and_TC_004
    roles_world.write_states(True)

    view = role_api.view("list", roles_world.target)

    assert_view(
        view,
        ABSENT,
        True,
        f"unfiltered list row of {roles_world.target} as the requested role",
    )
