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

"""Hosted applications API: usage analytics of one application and of the Insights list.

An open is a successful ``published_view`` launch. Period figures and the Insights list come from
the metrics store, so the tests poll until the opens they made show up; all-time figures and the
application projection are read from the database and are current at once.
"""

import json

import pytest
from hamcrest import (
    assert_that,
    equal_to,
    greater_than_or_equal_to,
    contains_exactly,
    has_length,
    is_,
    is_not,
    all_of,
    only_contains,
    none,
    not_none,
    contains_string,
)
from requests import HTTPError

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    APPLICATION_NOT_FOUND_MESSAGE,
    HIDDEN_FROM_READER,
    NOT_FOUND_CODE,
)
from codemie_test_harness.tests.test_data.hosted_usage_test_data import (
    NO_ACTIVE_VERSION_CODE,
    NO_ACTIVE_VERSION_STATUS,
    SORT_ORDERS,
    USAGE_REFUSED_ROLES,
    USAGE_SOURCES,
    USAGE_VIEWERS,
    USAGE_VIEWS,
    SortOrder,
    UsageSource,
    UsageView,
    UsageViewer,
    MANAGER_AND_AUDITOR_ROLES,
)
from codemie_test_harness.tests.utils.hosted_application_utils import (
    error_code,
    error_message,
    error_status,
)
from codemie_test_harness.tests.utils.hosted_usage_utils import (
    live_published_app,
    open_app,
    opened_at,
    person_client,
    preview_app,
    raw_body,
    row_of,
    usage_of,
    usage_rows,
    wait_for_hidden_name,
    wait_for_opens,
    wait_for_rows,
)

CAPABILITY = "features:hostedApplications"


def should_be_refused_as_missing(call, app_id: str) -> None:
    """The call answers 404 NOT_FOUND 'Application not found', as for an application that does not exist."""
    with pytest.raises(HTTPError) as refused:
        call(app_id)
    assert_that(
        error_status(refused.value),
        equal_to(HIDDEN_FROM_READER),
        "the usage route answers not found",
    )
    assert_that(
        error_code(refused.value), equal_to(NOT_FOUND_CODE), "with the not-found code"
    )
    assert_that(
        error_message(refused.value),
        equal_to(APPLICATION_NOT_FOUND_MESSAGE),
        "and the message of a missing application",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_opens_by_two_users_count_three_opens_and_two_unique_users_and_preview_counts_nothing(
    sharing_world,
):
    # @case hosted-app-usage-analytics_TC_001
    world = sharing_world(shared=False, published=True)
    creator = world.creator
    reader_a = world.person("marketplace_viewer")
    reader_b = world.people.user()

    preview_app(creator, world.app_id)
    assert_that(
        usage_of(creator.client, world.app_id).all_time_unique_users,
        equal_to(0),
        "a preview opens nothing",
    )
    open_app(reader_a, world.app_id)
    first = opened_at(usage_of(creator.client, world.app_id))
    open_app(reader_b, world.app_id)
    open_app(reader_a, world.app_id)

    usage = wait_for_opens(creator.client, world.app_id, 3)
    assert_that(usage.opens, equal_to(3), "three opens in the period")
    assert_that(usage.unique_users, equal_to(2), "by two distinct users")
    assert_that(usage.all_time_unique_users, equal_to(2), "two users ever opened it")
    assert_that(
        opened_at(usage),
        greater_than_or_equal_to(first),
        "the last open never moves back",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_refused_launches_count_nothing(sharing_world):
    # @case hosted-app-usage-analytics_TC_002
    world = sharing_world(shared=False)
    creator = world.creator
    outsider = world.people.user()
    unreleased = creator.apps.create_app(world.project)

    with pytest.raises(HTTPError) as no_access:
        outsider.service.launch(world.app_id)
    with pytest.raises(HTTPError) as no_version:
        creator.service.launch(unreleased.id)

    assert_that(
        error_status(no_access.value),
        equal_to(HIDDEN_FROM_READER),
        "a user without access is refused as not found",
    )
    assert_that(
        error_status(no_version.value),
        equal_to(NO_ACTIVE_VERSION_STATUS),
        "an application with no live version is refused as a conflict",
    )
    assert_that(
        error_code(no_version.value),
        equal_to(NO_ACTIVE_VERSION_CODE),
        "with its own code",
    )
    assert_that(
        usage_of(creator.client, world.app_id).all_time_unique_users,
        equal_to(0),
        "a refused launch is recorded for nobody",
    )
    assert_that(
        usage_of(creator.client, unreleased.id).all_time_unique_users,
        equal_to(0),
        "a launch refused for want of a live version is recorded for nobody",
    )

    grantee = world.person("named_grantee")
    open_app(grantee, world.app_id)
    admin = world.person("platform_admin")
    wait_for_rows(admin.client, {world.app_id: 1}, users=[grantee.email])

    counted = usage_of(creator.client, world.app_id)
    assert_that(counted.opens, equal_to(1), "only the permitted open counts")
    assert_that(counted.unique_users, equal_to(1), "by one user")
    assert_that(
        row_of(usage_rows(admin.client, users=[outsider.email]), world.app_id),
        is_(none()),
        "the refused launch of the outsider left no row",
    )
    assert_that(
        usage_of(creator.client, unreleased.id).opens,
        equal_to(0),
        "the application with no live version stays at zero",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_unique_users_count_is_absent_while_unpublished_zero_when_published_then_counts_distinct_openers(
    sharing_world,
):
    # @case hosted-app-usage-analytics_TC_004
    world = sharing_world(shared=False, published=False)
    creator = world.creator
    assert_that(
        creator.apps.get_app(world.app_id).unique_users_count,
        is_(none()),
        "an unpublished application has no count",
    )

    creator.apps.publish(world.app_id)
    assert_that(
        creator.apps.get_app(world.app_id).unique_users_count,
        equal_to(0),
        "a published application nobody opened counts zero",
    )

    reader_a = world.person("marketplace_viewer")
    reader_b = world.people.user()
    open_app(reader_a, world.app_id, times=2)
    open_app(reader_b, world.app_id)

    assert_that(
        reader_a.service.get_application(world.app_id).unique_users_count,
        equal_to(2),
        "a reader sees the two distinct openers, not the three opens",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("view", USAGE_VIEWS, ids=[item.id for item in USAGE_VIEWS])
@pytest.mark.hosted_applications
@pytest.mark.api
def test_usage_response_has_zero_filled_buckets_of_the_view_and_period_uniques(
    sharing_world, view: UsageView
):
    # @case hosted-app-usage-analytics_TC_006
    world = sharing_world(shared=False, published=True)
    reader_a = world.person("marketplace_viewer")
    reader_b = world.people.user()
    open_app(reader_a, world.app_id, times=2)
    open_app(reader_b, world.app_id)

    usage = wait_for_opens(world.creator.client, world.app_id, 3, view.view)

    assert_that(usage.view, equal_to(view.view), "the answer names the view asked for")
    assert_that(usage.interval, equal_to(view.interval), "buckets are a day or a week")
    assert_that(usage.buckets, has_length(view.buckets), "one bucket per day or week")
    starts = [bucket.start for bucket in usage.buckets]
    assert_that(
        starts, equal_to(sorted(set(starts))), "buckets are distinct and ordered"
    )
    assert_that(
        sum(bucket.opens for bucket in usage.buckets),
        equal_to(usage.opens),
        "the bucket opens add up to the period opens",
    )
    assert_that(
        len([bucket for bucket in usage.buckets if bucket.opens == 0]),
        greater_than_or_equal_to(view.buckets - 2),
        "every bucket before the opens is present and zero",
    )
    assert_that(usage.unique_users, equal_to(2), "the period counts distinct users")


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("role", MANAGER_AND_AUDITOR_ROLES)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_owner_project_admin_platform_admin_and_auditor_read_usage_across_all_users(
    sharing_world, request, role
):
    # @case hosted-app-usage-analytics_TC_007
    world = sharing_world(shared=True, published=True)
    open_app(world.person("project_member"), world.app_id)
    open_app(world.person("marketplace_viewer"), world.app_id)
    reader = person_client(world, role, request)

    usage = wait_for_opens(reader, world.app_id, 2)

    assert_that(usage.opens, equal_to(2), "both opens, whoever made them")
    assert_that(
        usage.unique_users, equal_to(2), "by two users, one outside the project"
    )
    assert_that(usage.all_time_unique_users, equal_to(2), "and two ever")


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("role", USAGE_REFUSED_ROLES)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_user_who_cannot_manage_the_application_gets_the_missing_application_answer(
    sharing_world, role
):
    # @case hosted-app-usage-analytics_TC_008
    world = sharing_world(shared=True, published=True)
    reader = world.person(role)
    assert_that(
        reader.service.get_application(world.app_id).id,
        equal_to(world.app_id),
        "the person can read the application",
    )

    should_be_refused_as_missing(
        reader.client.analytics.get_hosted_application_usage, world.app_id
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_unknown_application_id_gets_the_missing_application_answer(hosted_owner):
    # @case hosted-app-usage-analytics_TC_008
    should_be_refused_as_missing(
        hosted_owner.client.analytics.get_hosted_application_usage,
        "00000000-0000-4000-8000-000000000000",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "source", USAGE_SOURCES, ids=[item.id for item in USAGE_SOURCES]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_usage_responses_carry_no_opener_name_email_or_id(
    sharing_world, source: UsageSource
):
    # @case hosted-app-usage-analytics_TC_009
    world = sharing_world(shared=False, published=True)
    opener = world.people.user()
    open_app(opener, world.app_id)
    admin = world.person("platform_admin")
    wait_for_rows(admin.client, {world.app_id: 1}, users=[opener.email])
    wait_for_opens(world.creator.client, world.app_id, 1)

    body = raw_body(
        world.person(source.role).client,
        source.endpoint.format(app_id=world.app_id),
        source.params_for(opener.email),
    )

    if source.scope:
        body = json.dumps(json.loads(body)[source.scope], ensure_ascii=False)

    assert_that(
        body,
        all_of(
            *[
                is_not(contains_string(identity))
                for identity in (opener.email, opener.name, opener.user_id)
            ]
        ),
        f"the {source.id} names no opener (e-mail, name or id)",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize("order", SORT_ORDERS, ids=[item.id for item in SORT_ORDERS])
@pytest.mark.hosted_applications
@pytest.mark.api
def test_insights_list_ranks_by_the_sort_key_and_omits_unopened_and_preview_only_apps(
    hosted_people, order: SortOrder
):
    # @case hosted-app-usage-analytics_TC_010
    owner = hosted_people.user()
    admin = hosted_people.platform_admin()
    first, second = hosted_people.user(), hosted_people.user()
    apps = {
        label: live_published_app(owner, owner.personal_project)
        for label in ("busy", "wide", "never", "preview")
    }
    open_app(first, apps["busy"].id, times=3)
    open_app(first, apps["wide"].id)
    open_app(second, apps["wide"].id)
    preview_app(owner, apps["preview"].id)
    # The owner is in the filter too, so a counted preview would show as a row.
    people = [first.email, second.email, owner.email]

    rows = wait_for_rows(
        admin.client,
        {apps["busy"].id: 3, apps["wide"].id: 2},
        sort=order.sort,
        users=people,
    )

    ours = {app.id: label for label, app in apps.items()}
    assert_that(
        [ours[row["app_id"]] for row in rows if row["app_id"] in ours],
        contains_exactly(*order.labels),
        f"the list is ordered by {order.sort}",
    )
    assert_that(
        row_of(rows, apps["busy"].id)["unique_users"],
        equal_to(1),
        "three opens by one user",
    )
    assert_that(
        row_of(rows, apps["wide"].id)["unique_users"],
        equal_to(2),
        "two opens by two users",
    )
    assert_that(
        row_of(rows, apps["never"].id),
        is_(none()),
        "the application nobody opened has no row",
    )
    assert_that(
        row_of(rows, apps["preview"].id),
        is_(none()),
        "the application only previewed has no row",
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.parametrize(
    "viewer", USAGE_VIEWERS, ids=[item.id for item in USAGE_VIEWERS]
)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_insights_list_shows_each_viewer_only_the_opens_their_analytics_role_permits(
    sharing_world, request, viewer: UsageViewer
):
    # @case hosted-app-usage-analytics_TC_011
    world = sharing_world(shared=True, published=False)
    openers = [world.person("project_member"), world.person("named_grantee")]
    for opener in openers:
        open_app(opener, world.app_id)
    reader = person_client(world, viewer.role, request)

    rows = wait_for_rows(
        reader,
        {world.app_id: viewer.opens},
        users=[opener.email for opener in openers],
    )

    row = row_of(rows, world.app_id)
    assert_that(
        row["opens"], equal_to(viewer.opens), "only the opens of the role's scope"
    )
    assert_that(
        row["unique_users"], equal_to(viewer.unique_users), "and their distinct users"
    )
    assert_that(
        row["manageable"], is_(viewer.manageable), "manageable follows the role"
    )
    assert_that(
        row["name"], equal_to(world.app_name), "the viewer may read the application"
    )
    assert_that(row["project"], equal_to(world.project), "and sees its project")
    assert_that(
        row["owner"], equal_to(world.creator.name), "and its owner's display name"
    )


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_row_stays_with_name_project_and_owner_hidden_once_the_viewer_lost_access(
    sharing_world,
):
    # @case hosted-app-usage-analytics_TC_012
    world = sharing_world(shared=False, published=False)
    grantee = world.person("named_grantee")
    open_app(grantee, world.app_id)
    wait_for_rows(grantee.client, {world.app_id: 1})

    world.creator.service.unshare(world.app_id, [grantee.user_id])

    rows = wait_for_hidden_name(grantee.client, world.app_id)
    row = row_of(rows, world.app_id)
    assert_that(row, is_(not_none()), "the row stays in the list")
    assert_that(
        [row["name"], row["project"], row["owner"]],
        only_contains(none()),
        "the name, project and owner are hidden",
    )
    assert_that(row["manageable"], is_(False), "the viewer manages nothing")
    assert_that(row["opens"], equal_to(1), "the opens stay")
    assert_that(row["unique_users"], equal_to(1), "and so do the distinct users")


@pytest.mark.requires_capability(CAPABILITY)
@pytest.mark.hosted_applications
@pytest.mark.api
def test_purged_application_has_no_usage_route_and_no_row_in_the_insights_list(
    sharing_world,
):
    # @case hosted-app-usage-analytics_TC_013
    world = sharing_world(shared=False, published=True)
    admin = world.person("platform_admin")
    opener = world.person("marketplace_viewer")
    open_app(opener, world.app_id)
    wait_for_rows(admin.client, {world.app_id: 1}, users=[opener.email])

    world.creator.apps.delete_app(world.app_id)
    status = world.creator.apps.wait_until_purged(world.app_id)

    assert_that(status.state, equal_to("purged"), "the purge ends")
    should_be_refused_as_missing(
        admin.client.analytics.get_hosted_application_usage, world.app_id
    )
    assert_that(
        row_of(usage_rows(admin.client, users=[opener.email]), world.app_id),
        is_(none()),
        "the purged application is not listed",
    )
