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

"""UI test data for reopening an MCP server saved in Global mode (a catalog link)."""

from codemie_test_harness.tests.test_data.mcp_link_test_data import (
    CATALOG_STDIO_COMMAND,
)

# A server added through the UI always carries a description, and Step 1 blocks Next
# without one ("Description is required"), so the SDK-created link gets one too.
GLOBAL_LINK_DESCRIPTION = "Catalog stdio server linked in Global mode"

# The read-only Global field shows the catalog config as JSON.stringify(config, null, 2)
# (MCPToolkitForm/useMCPForm.ts), so the stdio command appears as this line.
GLOBAL_CONFIG_COMMAND_LINE = f'"command": "{CATALOG_STDIO_COMMAND}"'

# Placeholder of the read-only field while the catalog entry loads (MCPConfigSection.tsx).
LOADING_GLOBAL_CONFIG_PLACEHOLDER = "Loading global configuration..."

# The command/url XOR error of the MCP config schema (formSchema.test.ts).
COMMAND_URL_XOR_ERROR = (
    'Configuration must include exactly one of "command" or "url" (not both)'
)
