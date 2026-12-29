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

"""Test data for the Users management 'Assign to Project' bulk dialog.

Toast texts come from the frontend store (store/user.ts, bulkAssignToProject).
"""

# 'Set as default project' ticked -> toast template
_ASSIGN_TO_PROJECT_TOASTS = {
    True: "Assigned {count} user(s) to project and set as default",
    False: "Assigned {count} user(s) to project successfully",
}


def assign_to_project_toast(count: int, set_as_default: bool) -> str:
    """Success toast of the Assign to Project dialog for `count` selected users."""
    return _ASSIGN_TO_PROJECT_TOASTS[set_as_default].format(count=count)
