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

"""Utility functions for project management tests."""

import inspect
import json
import logging
import time
from functools import cache
from typing import Callable, List, Optional
from uuid import UUID

import pytest
import requests
from codemie_sdk.models.integration import IntegrationType
from codemie_sdk.models.user import UserBudgetAssignmentInfo
from codemie_sdk.services.project import ProjectService
from codemie_sdk.models.project import (
    BulkAssignmentResponse,
    BulkAssignmentUserItem,
    BulkSetDefaultResponse,
    CsvImportValidationResponse,
    PaginatedProjectListResponse,
    ProjectAllowedModelsResponse,
    ProjectAssignmentResponse,
    ProjectBudgetItem,
    ProjectCreateResponse,
    ProjectDeleteResponse,
    ProjectDetailResponse,
    ProjectListItem,
    ProjectOwnershipUpdateResponse,
    ProjectUpdateResponse,
)
from codemie_test_harness.tests.utils.admin_project_budget_utils import (
    AdminProjectBudgetUtils,
)
from codemie_test_harness.tests.utils.base_utils import BaseUtils, poll_until
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver

_BUDGET_SPENDING_POLL_INTERVAL = 10
_USERS_PER_PAGE = 100
logger = logging.getLogger(__name__)


@cache
def sdk_lists_projects_by_ai_attribution() -> bool:
    """Whether the installed SDK's `list_projects` accepts the `cli_analytics_enabled` filter.

    Read once from the signature, so a test that needs the filter is skipped on an SDK release
    that predates it and runs unchanged as soon as the installed SDK has the parameter."""
    return (
        "cli_analytics_enabled"
        in inspect.signature(ProjectService.list_projects).parameters
    )


# Marker for the tests that send the `cli_analytics_enabled` list filter through the SDK.
requires_ai_attribution_list_filter = pytest.mark.skipif(
    not sdk_lists_projects_by_ai_attribution(),
    reason=(
        "installed codemie-sdk-python's list_projects has no cli_analytics_enabled; "
        "needs the SDK release that includes it"
    ),
)


class ProjectUtils(BaseUtils):
    """Helper class for project management operations."""

    def __init__(self, client):
        super().__init__(client)
        self._user_email_cache: dict[str, str] = {}

    def create_project(
        self,
        name: str,
        description: Optional[str] = None,
        cost_center_id: Optional[UUID] = None,
        display_name: Optional[str] = None,
        cli_analytics_enabled: Optional[bool] = None,
    ) -> ProjectCreateResponse:
        """Create a new project.

        Args:
            name: Project name
            description: Project description (optional — omitted entirely when None)
            cost_center_id: Optional cost center ID
            display_name: Human-friendly display name (max 150 chars)
            cli_analytics_enabled: Enable CLI analytics ingestion (None = not sent)

        Returns:
            ProjectCreateResponse with created project details
        """
        return self.client.projects.create_project(
            name=name,
            description=description,
            cost_center_id=cost_center_id,
            display_name=display_name,
            cli_analytics_enabled=cli_analytics_enabled,
        )

    def list_projects(
        self,
        search: Optional[str] = None,
        page: int = 0,
        per_page: int = 20,
        include_counters: bool = True,
        include_budgets: bool = False,
        has_assigned_budgets: bool = False,
        sort_by: Optional[str] = None,
        sort_order: str = "asc",
        cost_center_ids: Optional[List[UUID]] = None,
        cli_analytics_enabled: Optional[bool] = None,
        budget_category: Optional[str] = None,
    ) -> PaginatedProjectListResponse:
        """List projects with pagination and filters.

        Args:
            search: Optional search string to filter projects by name
            page: Page number (0-indexed)
            per_page: Number of results per page (10-100)
            include_counters: Whether to include member and assistant counts
            include_budgets: Whether to include compact assigned budget summaries
            has_assigned_budgets: Return only projects with at least one active
                assigned project budget
            sort_by: Field to sort by ('name' or 'created_at')
            sort_order: Sort order ('asc' or 'desc')
            cost_center_ids: Return only projects assigned to any of these cost centers
            cli_analytics_enabled: Return only projects whose AI Attribution (CLI analytics)
                setting matches; the setting is visible to the caller only for the projects in
                their scope. None sends no filter
            budget_category: Return only projects with an assigned budget in this category

        Returns:
            PaginatedProjectListResponse with list of projects and pagination info
        """
        # Forwarded only when set, so callers that do not filter keep working on an SDK
        # release that predates the cost_center_ids, cli_analytics_enabled and budget_category
        # parameters.
        optional_filters = {
            **({"cost_center_ids": cost_center_ids} if cost_center_ids else {}),
            **(
                {"cli_analytics_enabled": cli_analytics_enabled}
                if cli_analytics_enabled is not None
                else {}
            ),
            **({"budget_category": budget_category} if budget_category else {}),
        }
        return self.client.projects.list_projects(
            search=search,
            page=page,
            per_page=per_page,
            include_counters=include_counters,
            include_budgets=include_budgets,
            has_assigned_budgets=has_assigned_budgets,
            sort_by=sort_by,
            sort_order=sort_order,
            **optional_filters,
        )

    def list_all_projects(
        self,
        search: Optional[str] = None,
        per_page: int = 10,
        include_counters: bool = True,
        include_budgets: bool = False,
        has_assigned_budgets: bool = False,
        sort_by: Optional[str] = None,
        sort_order: str = "asc",
        cost_center_ids: Optional[List[UUID]] = None,
        cli_analytics_enabled: Optional[bool] = None,
        max_pages: Optional[int] = None,
        budget_category: Optional[str] = None,
    ) -> List[ProjectListItem]:
        """List every project matching the given filters, across all pages.

        The walk is uncapped by default. A stand-wide list (thousands of projects on a shared
        stand) takes one request per page, so a test that must stay fast scopes the call with
        `search` or a filter and passes `max_pages` to fail fast instead of outlasting its
        timeout.

        Args:
            search: Optional search string to filter projects by name
            per_page: Page size used while paginating (10-100)
            include_counters: Whether to include member and assistant counts
            include_budgets: Whether to include compact assigned budget summaries
            has_assigned_budgets: Return only projects with at least one active
                assigned project budget
            sort_by: Field to sort by ('name' or 'created_at')
            sort_order: Sort order ('asc' or 'desc')
            cost_center_ids: Return only projects assigned to any of these cost centers
            cli_analytics_enabled: Return only projects whose AI Attribution setting matches
            max_pages: Most pages the walk may request before it fails (None = no cap)
            budget_category: Return only projects with an assigned budget in this category

        Returns:
            All matching projects, collected across every page

        Raises:
            AssertionError: `max_pages` is given and the list needs more pages; the message
                names the total the stand reported
        """
        page = 0
        all_projects: List[ProjectListItem] = []
        while True:
            response = self.list_projects(
                search=search,
                page=page,
                per_page=per_page,
                include_counters=include_counters,
                include_budgets=include_budgets,
                has_assigned_budgets=has_assigned_budgets,
                sort_by=sort_by,
                sort_order=sort_order,
                cost_center_ids=cost_center_ids,
                cli_analytics_enabled=cli_analytics_enabled,
                budget_category=budget_category,
            )
            all_projects.extend(response.data)
            # An empty page ends the walk too: a total larger than the rows that exist would
            # otherwise page forever.
            if not response.data or len(all_projects) >= response.pagination.total:
                break
            page += 1
            if max_pages is not None and page >= max_pages:
                raise AssertionError(
                    f"list_all_projects needs more than {max_pages} pages of {per_page} "
                    f"(total={response.pagination.total}, search={search!r}, "
                    f"cli_analytics_enabled={cli_analytics_enabled!r}): scope the call "
                    "or pass a larger max_pages"
                )
        return all_projects

    def _project_category_budget(
        self, project_name: str, budget_category: str
    ) -> Optional[ProjectBudgetItem]:
        """The project's budget of the given category that has a spending figure, if any."""
        projects = self.list_projects(
            include_budgets=True, search=project_name, per_page=10
        )
        if not projects.data:
            return None
        return next(
            (
                b
                for b in projects.data[0].budgets
                if b.budget_category == budget_category
                and b.current_spending is not None
            ),
            None,
        )

    def wait_for_project_budget_spending_above(
        self,
        project_name: str,
        budget_category: str,
        threshold: float,
        timeout: int = 600,
    ) -> Optional[ProjectBudgetItem]:
        """Poll until the given budget category's current_spending exceeds threshold.

        Pass the spend the test expects as the threshold (minus its tolerance), so the
        poll does not return on a stale or partial figure before the ledger catches up.

        On timeout it returns the latest budget it read (None if there was none),
        so the caller's assertion shows the real figure.
        """
        budget = poll_until(
            lambda: self._project_category_budget(project_name, budget_category),
            lambda item: item is not None and item.current_spending > threshold,
            timeout=timeout,
            interval=_BUDGET_SPENDING_POLL_INTERVAL,
        )
        if budget is None or budget.current_spending <= threshold:
            logger.warning(
                "Ledger spending for %s/%s did not exceed %.6f within %ss — "
                "returning latest observed value",
                project_name,
                budget_category,
                threshold,
                timeout,
            )
        return budget

    def get_project_budget_spending(
        self, project_name: str, budget_category: str
    ) -> float:
        """The project's current ledger spending of the budget category, read now.

        A project holds no figure for a category until the first request of that kind is
        charged, so a missing figure reads as 0.0 rather than as an error.
        """
        budget = self._project_category_budget(project_name, budget_category)
        return 0.0 if budget is None else budget.current_spending

    def _users_holding_budget(self, budget_id: str, user_id: Optional[str]):
        """Users to inspect for a budget assignment.

        A default budget is held by hundreds of users, so paging the budget filter
        can miss the user; look the user up by e-mail instead, paging through every
        user whose e-mail contains it. A custom budget has a single holder, so the
        budget filter is enough.
        """
        if user_id is None:
            return self.client.users.list_admin_users(
                filters=json.dumps({"budgets": [budget_id]}), per_page=_USERS_PER_PAGE
            ).data
        if user_id not in self._user_email_cache:
            self._user_email_cache[user_id] = self.client.users.get_admin_user(
                user_id
            ).email
        email = self._user_email_cache[user_id]
        page = 0
        while True:
            response = self.client.users.list_admin_users(
                page=page, search=email, per_page=_USERS_PER_PAGE
            )
            found = [user for user in response.data if user.id == user_id]
            if found or len(response.data) < _USERS_PER_PAGE:
                return found
            page += 1

    def get_member_budget_spending(
        self, budget_id: str, category: str, user_id: str
    ) -> float:
        """The user's current ledger spending for the budget and category.

        A user holds no assignment for a category until the first request of that kind is
        charged, so a missing assignment reads as 0.0 rather than as an error.
        """
        for user in self._users_holding_budget(budget_id, user_id):
            for assignment in user.budget_assignments:
                if (
                    assignment.budget_id == budget_id
                    and assignment.category == category
                    and assignment.current_spending is not None
                ):
                    return assignment.current_spending
        return 0.0

    def wait_for_member_budget_spending_above(
        self,
        budget_id: str,
        category: str,
        threshold: float,
        user_id: Optional[str] = None,
        timeout: int = 600,
    ) -> Optional[UserBudgetAssignmentInfo]:
        """Poll until the user's assignment of the given budget and category has a
        current_spending above threshold.

        Pass the spend the test expects as the threshold (minus its tolerance), so the
        poll does not return on a stale or partial figure before the ledger catches up.
        With a user_id the user is looked up directly; without one, the budget's first
        page of holders is searched. On timeout it returns the latest assignment read
        (None if there was none), so the caller's assertion shows the real figure.
        """
        seen: List[str] = []

        def read_assignment() -> Optional[UserBudgetAssignmentInfo]:
            seen.clear()
            match = None
            for user in self._users_holding_budget(budget_id, user_id):
                for assignment in user.budget_assignments:
                    seen.append(
                        f"{assignment.category}:{assignment.budget_id} "
                        f"spend={assignment.current_spending} "
                        f"unavailable={assignment.spend_unavailable}"
                    )
                    if (
                        match is None
                        and assignment.budget_id == budget_id
                        and assignment.category == category
                        and assignment.current_spending is not None
                    ):
                        match = assignment
            return match

        assignment = poll_until(
            read_assignment,
            lambda item: item is not None and item.current_spending > threshold,
            timeout=timeout,
            interval=_BUDGET_SPENDING_POLL_INTERVAL,
        )
        if assignment is None or assignment.current_spending <= threshold:
            logger.warning(
                "Ledger spending for budget %s/%s did not exceed %.6f within %ss — "
                "returning latest observed value; user %s holds: %s",
                budget_id,
                category,
                threshold,
                timeout,
                user_id,
                seen or "no budget assignments",
            )
        return assignment

    def get_project_detail(
        self,
        project_name: str,
    ) -> ProjectDetailResponse:
        """Get project detail with member list.

        Args:
            project_name: Name of the project

        Returns:
            ProjectDetailResponse with project details and member list
        """
        return self.client.projects.get_project_detail(
            project_name=project_name,
        )

    def enable_member_budget_tracking(self, project_name: str) -> ProjectUpdateResponse:
        """Enable per-member spend limit enforcement for a project."""
        return self.set_enforce_member_spend_limits(project_name, True)

    def set_enforce_member_spend_limits(
        self, project_name: str, enabled: bool
    ) -> ProjectUpdateResponse:
        """Set the enforce_member_spend_limits flag for a project."""
        return self.client.projects.update_project(
            project_name=project_name,
            enforce_member_spend_limits=enabled,
        )

    def update_project(
        self,
        project_name: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        clear_description: bool = False,
        cost_center_id: Optional[UUID] = None,
        clear_cost_center: bool = False,
        display_name: Optional[str] = None,
        chargeback_attribution: Optional[str] = None,
        cli_analytics_enabled: Optional[bool] = None,
    ) -> ProjectUpdateResponse:
        """Update a project.

        Args:
            project_name: Current project name
            name: New project name (optional)
            description: New project description (optional)
            clear_description: Set to True to remove the description (mutually
                exclusive with passing `description`)
            cost_center_id: New cost center ID (optional)
            clear_cost_center: Whether to clear the cost center
            display_name: Human-friendly display name (max 150 chars)
            chargeback_attribution: Chargeback attribution mode ("project" or "cost_center")
            cli_analytics_enabled: Enable/disable CLI analytics ingestion (None = not sent)

        Returns:
            ProjectUpdateResponse with updated project details
        """
        try:
            return self.client.projects.update_project(
                project_name=project_name,
                name=name,
                description=description,
                clear_description=clear_description,
                cost_center_id=cost_center_id,
                clear_cost_center=clear_cost_center,
                display_name=display_name,
                chargeback_attribution=chargeback_attribution,
                cli_analytics_enabled=cli_analytics_enabled,
            )
        except requests.HTTPError as error:
            message = self._error_message(error)
            if not message:
                raise
            raise requests.HTTPError(
                f"{error} - {message}", response=error.response
            ) from error

    @staticmethod
    def _error_message(error: requests.HTTPError) -> Optional[str]:
        """The message text of the API error body ({"error": {"message": ...}}), or None."""
        try:
            body = error.response.json()
        except (AttributeError, ValueError):
            return None
        detail = body.get("error") if isinstance(body, dict) else None
        message = detail.get("message") if isinstance(detail, dict) else None
        return message if isinstance(message, str) and message else None

    def wait_until_cli_analytics_setting_writable(
        self,
        project_name: str,
        consecutive: int = 4,
        timeout: int = 120,
        interval: int = 2,
    ) -> None:
        """Wait until this client's admin/maintainer role lets it change the CLI analytics setting.

        A replica that still caches the user without the role answers PATCH
        /v1/projects/{name} with 403. The probe patches `project_name`, which the caller
        created for it and deletes afterwards, so it never touches a project the test does not
        own. Only a successful PATCH counts: a 401 or a gateway 5xx says nothing about the
        role. Several in a row make it unlikely that one fresh replica gave them all.
        """
        deadline = time.monotonic() + timeout
        streak = 0
        status = None
        while time.monotonic() < deadline:
            try:
                self.update_project(project_name, cli_analytics_enabled=True)
                status = 200
            except requests.HTTPError as e:
                status = e.response.status_code
            streak = streak + 1 if status == 200 else 0
            if streak >= consecutive:
                return
            time.sleep(interval)
        raise TimeoutError(
            f"CLI analytics setting did not become writable in time, last status: {status}"
        )

    def set_default_model(
        self, project_name: str, default_model: str
    ) -> ProjectAllowedModelsResponse:
        """Set the model a project starts on, keeping its model restriction."""
        return self.client.projects.update_allowed_models(
            project_name, default_model=default_model
        )

    def restrict_models(
        self, project_name: str, allowed_models: list[str], default_model: str
    ) -> ProjectAllowedModelsResponse:
        """Limit the project to an explicit list of models, starting on the default one."""
        return self.client.projects.update_allowed_models(
            project_name, allowed_models=allowed_models, default_model=default_model
        )

    def save_model_settings(self, project_name: str) -> ProjectAllowedModelsResponse:
        """Save the model settings with no field, which keeps the stored ones."""
        return self.client.projects.update_allowed_models(project_name)

    def reset_model_settings(self, project_name: str) -> ProjectAllowedModelsResponse:
        """Remove the project's model restriction and default model."""
        return self.client.projects.reset_allowed_models(project_name)

    def set_user_model_override(
        self,
        project_name: str,
        user_id: str,
        allowed_models: list[str],
        default_model: Optional[str] = None,
    ):
        """Set (replace) the models one project member may use."""
        return self.client.projects.set_user_model_override(
            project_name, user_id, allowed_models, default_model
        )

    def delete_user_model_override(self, project_name: str, user_id: str) -> None:
        """Remove the model override of one project member."""
        self.client.projects.delete_user_model_override(project_name, user_id)

    def delete_project_with_all_members(self, project_name: str) -> None:
        """Remove every member, then delete the project.

        Projects created through the admin endpoint have no creator, so any remaining
        member blocks DELETE with 409 (unlike delete_project_cascade, nobody is spared).
        """
        for member in self.get_project_detail(project_name).members:
            self.remove_user_from_project(project_name, member.user_id)
        self.delete_project(project_name)

    def delete_project(self, project_name: str) -> ProjectDeleteResponse:
        """Delete a project.

        Args:
            project_name: Name of the project to delete

        Returns:
            ProjectDeleteResponse with deletion confirmation
        """
        return self.client.projects.delete_project(project_name=project_name)

    def assign_user_to_project(
        self,
        project_name: str,
        user_id: str,
        is_project_admin: bool,
    ) -> ProjectAssignmentResponse:
        """Assign a user to a project."""
        return self.client.projects.assign_user_to_project(
            project_name=project_name,
            user_id=user_id,
            is_project_admin=is_project_admin,
        )

    def set_default_for_members(
        self, project_name: str, user_ids: List[str]
    ) -> BulkSetDefaultResponse:
        """Make the project the default project of these members (project admin route)."""
        return self.client.projects.set_default_for_members(
            project_name=project_name, user_ids=user_ids
        )

    def transfer_ownership(
        self,
        project_name: str,
        user_id: str,
    ) -> ProjectOwnershipUpdateResponse:
        """Transfer ownership of a project to another active user."""
        return self.client.projects.transfer_ownership(
            project_name=project_name,
            user_id=user_id,
        )

    def wait_for_project_member(
        self, project_name: str, user_id: str, timeout: int = 60
    ) -> None:
        """Poll until user_id appears in the project member list."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            detail = self.get_project_detail(project_name)
            if any(m.user_id == user_id for m in detail.members):
                return
            time.sleep(5)

    def update_user_project_assignment(
        self,
        project_name: str,
        user_id: str,
        is_project_admin: bool,
    ) -> ProjectAssignmentResponse:
        """Update a user's project assignment role."""
        return self.client.projects.update_user_project_assignment(
            project_name=project_name,
            user_id=user_id,
            is_project_admin=is_project_admin,
        )

    def remove_all_project_members(self, project_name: str) -> None:
        """Remove all members from a project (required before deletion)."""
        detail = self.get_project_detail(project_name)
        for member in detail.members:
            try:
                self.remove_user_from_project(project_name, member.user_id)
            except Exception as e:
                logger.warning(
                    "Could not remove member %s from project %s (skipped): %s",
                    member.user_id,
                    project_name,
                    e,
                )

    def remove_all_project_integrations(self, project_name: str) -> None:
        """Remove all integration settings for a project (required before deletion)."""
        integrations = self.client.integrations.list(
            setting_type=IntegrationType.PROJECT,
            filters={"project": project_name},
            per_page=100,
        )
        for integration in integrations:
            try:
                self.client.integrations.delete(
                    setting_id=integration.id,
                    setting_type=IntegrationType.PROJECT,
                )
            except Exception as e:
                logger.warning(
                    "Could not remove integration %s from project %s (skipped): %s",
                    integration.id,
                    project_name,
                    e,
                )

    def _delete_matching(
        self,
        label: str,
        fetch,
        delete,
        get_id,
        get_name,
        project_name: str,
        per_page: int = 100,
    ) -> None:
        """Repeatedly fetch and delete matching entities until none remain.

        Loops rather than assuming one page is enough, and catches per-item
        failures (logged, not raised) so one bad delete doesn't abort the
        rest — same convention as remove_all_project_members/
        remove_all_project_integrations above.
        """
        while True:
            entities = fetch(per_page)
            if not entities:
                break
            for entity in entities:
                try:
                    delete(entity)
                except Exception as e:
                    logger.warning(
                        "Could not delete %s %s (%s) from project %s (skipped): %s",
                        label,
                        get_name(entity),
                        get_id(entity),
                        project_name,
                        e,
                    )
            if len(entities) < per_page:
                break

    def delete_project_budgets(self, project_name: str) -> None:
        """Delete every budget group assigned to a project (required before
        deletion — DELETE /v1/projects/{name} 409s if any remain). Project
        budgets are only ever created via budget groups now, and deleting a
        group cascades to all of its category budgets.

        OSS standalone has no budgets/budget groups at all (403 on every
        call), so this is a no-op there.
        """
        if EnvironmentResolver.is_oss_standalone():
            return

        budget_utils = AdminProjectBudgetUtils(self.client)

        response = self.client.project_budget_groups.list_by_project(project_name)
        for group in response.get("items", []):
            try:
                budget_utils.delete_budget_group(group["group_id"])
            except Exception as e:
                logger.warning(
                    "Could not delete budget group %s from project %s (skipped): %s",
                    group["group_id"],
                    project_name,
                    e,
                )

    def delete_project_scoped_entities(self, project_name: str) -> None:
        """Delete every assistant, workflow, datasource, and skill scoped to
        a project (required before deletion — DELETE /v1/projects/{name}
        409s if any remain). Fixtures use this cascade instead of a
        one-off sweep script.

        OSS standalone only has integrations: none of these entity types
        exist there (404 on every call), so this is a no-op there.
        """
        if EnvironmentResolver.is_oss_standalone():
            return

        def _fetch_assistants(per_page):
            # scope="visible_to_user" surfaces assistants owned by/visible to
            # this client; scope="marketplace" surfaces shared assistants
            # regardless of this client's project membership. Neither alone
            # covers every assistant in the project, so union both by id.
            by_id = {}
            for scope in ("visible_to_user", "marketplace"):
                for a in self.client.assistants.list(
                    filters={"project": [project_name]},
                    scope=scope,
                    per_page=per_page,
                ):
                    by_id[a.id] = a
            return list(by_id.values())

        self._delete_matching(
            "assistant",
            _fetch_assistants,
            lambda a: self.client.assistants.delete(assistant_id=a.id),
            get_id=lambda a: a.id,
            get_name=lambda a: a.name,
            project_name=project_name,
        )

        def _fetch_workflows(per_page):
            # Same split as assistants: a workflow published to the marketplace is
            # returned only with scope="marketplace", and the project still counts it,
            # so DELETE /v1/projects/{name} 409s while it remains.
            by_id = {}
            for scope in (None, "marketplace"):
                for w in self.client.workflows.list_page(
                    filters={"project": [project_name]},
                    scope=scope,
                    per_page=per_page,
                ).data:
                    by_id[w.id] = w
            return list(by_id.values())

        self._delete_matching(
            "workflow",
            _fetch_workflows,
            lambda w: self.client.workflows.delete(workflow_id=w.id),
            get_id=lambda w: w.id,
            get_name=lambda w: w.name,
            project_name=project_name,
        )
        self._delete_matching(
            "datasource",
            lambda per_page: self.client.datasources.list(
                filters={"project": [project_name]}, per_page=per_page
            ),
            lambda d: self.client.datasources.delete(datasource_id=d.id),
            get_id=lambda d: d.id,
            get_name=lambda d: d.name,
            project_name=project_name,
        )
        self._delete_matching(
            "skill",
            lambda per_page: self.client.skills.list(
                filters={"project": [project_name]}, per_page=per_page
            ).skills,
            lambda s: self.client.skills.delete(s.id),
            get_id=lambda s: s.id,
            get_name=lambda s: s.name,
            project_name=project_name,
        )

    def remove_extra_project_members(self, project_name: str) -> None:
        """Unassign every project member except the creator.

        created_by is the reliable signal here, confirmed live: it is set to
        whoever called create_project and still reads back correctly on a
        later get_project_detail. When it is unset, or no longer among the
        members (e.g. the creator was already removed, directly or by an
        earlier partial run of this method), there is no member left to
        spare — every one is extra. Admin-created projects always have
        created_by=None (see delete_project_with_all_members), so a single
        remaining member there is a leftover assignment, not a creator to
        protect; the previous "spare whoever is left when <=1 member remains"
        shortcut treated that member as the creator and left DELETE
        /v1/projects/{name} 409ing on "assigned users" forever.
        """
        detail = self.get_project_detail(project_name)
        member_ids = {m.user_id for m in detail.members}
        creator_id = detail.created_by if detail.created_by in member_ids else None
        for member in detail.members:
            if member.user_id == creator_id:
                continue
            try:
                self.remove_user_from_project(project_name, member.user_id)
            except Exception as e:
                logger.warning(
                    "Could not remove member %s from project %s (skipped): %s",
                    member.user_id,
                    project_name,
                    e,
                )

    def delete_project_cascade(self, project_name: str) -> None:
        """Fully tear down a project for deletion: unassign every member
        except the creator, delete every budget/budget-group and every
        assistant/workflow/datasource/skill scoped to it, then delete the
        project itself.

        Integrations are intentionally NOT removed first — DELETE
        /v1/projects/{name} does not block on them.
        """
        self.remove_extra_project_members(project_name)
        self.delete_project_budgets(project_name)
        self.delete_project_scoped_entities(project_name)
        self.delete_project(project_name)

    def delete_project_cascade_quietly(self, project_name: str) -> None:
        """``delete_project_cascade`` for a finalizer: a project the test already deleted,
        or any other failure, is logged and never masks the test's own result."""
        try:
            self.delete_project_cascade(project_name)
        except Exception as e:
            logger.warning(f"Failed to delete project {project_name}: {e}")

    def delete_project_with_all_members_quietly(self, project_name: str) -> None:
        """``delete_project_with_all_members`` for a finalizer: any failure is logged and
        never masks the test's own result."""
        try:
            self.delete_project_with_all_members(project_name)
        except Exception as e:
            logger.warning(f"Failed to delete project {project_name}: {e}")

    def delete_matching_projects(
        self, name_predicate: Callable[[str], bool], search: Optional[str] = None
    ) -> int:
        """Cascade-delete every project whose name satisfies name_predicate.

        `search` narrows the initial list_all_projects call server-side
        (e.g. to this session's own random prefix); name_predicate is
        always re-checked client-side since search is a substring match,
        not a full naming-pattern match. Per-project failures are logged
        and skipped so one bad delete doesn't abort the rest of the sweep.

        Projects whose name contains "@" are never touched, regardless of
        name_predicate: on this platform, personal projects are named
        after a real user's email (e.g. "someone@example.com"), and a bare
        substring predicate (a session's random 3-letter prefix, or any
        other loose match) can coincidentally match one by chance on a
        shared, multi-tenant environment. This guard is unconditional —
        callers cannot opt out of it.
        """
        projects = self.list_all_projects(search=search)
        count = 0
        for project in projects:
            if "@" in project.name:
                if name_predicate(project.name):
                    logger.warning(
                        "Refusing to delete project %s: looks like a real user's "
                        "email-based project, not a test artifact (matched by "
                        "predicate but excluded unconditionally)",
                        project.name,
                    )
                continue
            if not name_predicate(project.name):
                continue
            try:
                self.delete_project_cascade(project.name)
                count += 1
            except Exception as e:
                logger.warning(
                    "Could not delete project %s (skipped): %s", project.name, e
                )
        return count

    def remove_user_from_project(
        self,
        project_name: str,
        user_id: str,
    ) -> ProjectAssignmentResponse:
        """Remove a user from a project."""
        return self.client.projects.remove_user_from_project(
            project_name=project_name,
            user_id=user_id,
        )

    def bulk_assign_users_to_project(
        self,
        project_name: str,
        users: list[BulkAssignmentUserItem],
        set_as_default: bool = False,
    ) -> BulkAssignmentResponse:
        """Bulk assign users to a project; with set_as_default it also becomes their default."""
        return self.client.projects.bulk_assign_users_to_project(
            project_name=project_name,
            users=users,
            set_as_default=set_as_default,
        )

    def bulk_remove_users_from_project(
        self,
        project_name: str,
        user_ids: list[str],
    ) -> BulkAssignmentResponse:
        """Bulk remove users from a project."""
        return self.client.projects.bulk_remove_users_from_project(
            project_name=project_name,
            user_ids=user_ids,
        )

    def validate_users_from_csv(
        self,
        project_name: str,
        file_content: bytes,
        filename: str = "users.csv",
    ) -> CsvImportValidationResponse:
        """Validate CSV file for user import."""
        return self.client.projects.validate_users_from_csv(
            project_name=project_name,
            file_content=file_content,
            filename=filename,
        )

    def import_users_from_csv(
        self,
        project_name: str,
        file_content: bytes,
        filename: str = "users.csv",
    ) -> BulkAssignmentResponse:
        """Import users from CSV file."""
        return self.client.projects.import_users_from_csv(
            project_name=project_name,
            file_content=file_content,
            filename=filename,
        )
