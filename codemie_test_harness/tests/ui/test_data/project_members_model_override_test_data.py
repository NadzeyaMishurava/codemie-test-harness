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

"""UI test data for the model override sign of the project Members tab."""

from dataclasses import dataclass

# Accessible name of the sign in a member's row: "<prefix> <name or e-mail>".
SIGN_NAME_PREFIX = "Open model override for"

# Title of the popup the sign opens: "<prefix> — <name or e-mail>" (an em dash).
POPUP_TITLE_PREFIX = "Model Override —"

# Items of the row action menu and of the "Bulk Actions" menu that open the same popup.
OVERRIDE_MODELS_ITEM = "Override models"
BULK_ACTIONS_TEXT = "Bulk Actions"


@dataclass(frozen=True)
class OverriddenMember:
    """A plain project member with a model override of two models, as the popup shows it.

    `display_name` is what the table and the popup call the member (the name, else the e-mail);
    the labels are the model labels the popup lists, not the base names the API takes.
    """

    email: str
    display_name: str
    model_labels: tuple[str, ...]
    default_model_label: str
