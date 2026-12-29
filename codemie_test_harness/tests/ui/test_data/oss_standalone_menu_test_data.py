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

"""
Menu items of an OSS standalone deployment, and the items only the full platform has.

OSS standalone offers integrations, analytics and project and user administration only.
The full-platform lists were read on the preview stand (admin account) on 2026-12-10;
the unknown-item checks use them to tell an item the full platform has from a new one.
"""

# Left menu of OSS standalone, in display order.
OSS_LEFT_MENU_ITEMS = ["Integrations", "Analytics"]

# Settings sidebar items of OSS standalone for a platform admin, in display order.
OSS_SETTINGS_ITEMS = ["Profile", "Projects management", "Users management"]

# Expandable Settings groups of OSS standalone; the full platform has the same one.
OSS_SETTINGS_GROUPS = ["Administration"]

# Settings sidebar items the full platform adds; none of them belongs on OSS standalone.
FULL_PLATFORM_SETTINGS_ITEMS = [
    "Activity events",
    "Budgets management",
    "Categories management",
    "Cost centers management",
    "Customer Configuration",
    "Marketplace management",
    "MCPs management",
    "Model management",
    "Providers management",
]
