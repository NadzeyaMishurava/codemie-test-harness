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
UI tests for the password minimum length on the Sign Up page of an OSS standalone deployment.

The backend enforces a configurable minimum password length and publishes it in the public
``GET /v1/config`` as the ``passwordMinLength`` component. The Sign Up form must show and
enforce that same minimum, not a fixed one of its own.
"""

import pytest
from hamcrest import all_of, assert_that, greater_than, instance_of

from codemie_test_harness.tests.ui.pageobject.sign_up_page import SignUpPage
from codemie_test_harness.tests.utils.base_utils import get_random_name
from codemie_test_harness.tests.utils.env_resolver import EnvironmentResolver

pytestmark = pytest.mark.skipif(
    not EnvironmentResolver.is_oss_standalone(),
    reason="The Sign Up page exists only on an OSS standalone deployment",
)

# The minimum the Sign Up form used before it read the backend's. A backend minimum at or below
# it cannot tell a form that follows the backend from one that ignores it.
FORMER_CLIENT_MIN_LENGTH = 8
PRECONDITION_MESSAGE = (
    "GET /v1/config must publish passwordMinLength as an integer above the former client "
    f"minimum of {FORMER_CLIENT_MIN_LENGTH}: None means the backend does not publish it, "
    f"a value of {FORMER_CLIENT_MIN_LENGTH} or less means the stand's minimum cannot tell "
    "a form that follows the backend from one that ignores it"
)


@pytest.fixture(autouse=True)
def login(page):
    """Override tests/ui/conftest.py login — the Sign Up page is used signed out."""


@pytest.fixture
def password_min_length(customer_config_utils):
    """The minimum password length the backend publishes in GET /v1/config, or None."""
    component = customer_config_utils.get_config_component("passwordMinLength")
    return (component or {}).get("settings", {}).get("value")


def _username() -> str:
    """A unique username the Sign Up form accepts (letters, digits and "-" only)."""
    return get_random_name().replace("_", "-")


def _password_of_length(length: int) -> str:
    """A password with a number, an uppercase and a lowercase letter, of the given length."""
    return ("Aa1" + "b" * length)[:length]


@pytest.mark.oss_standalone
@pytest.mark.ui
def test_sign_up_shows_backend_password_min_length(page, password_min_length):
    sign_up = SignUpPage(page).navigate_to()
    sign_up.show_password_requirements()

    assert_that(  # repro:precondition
        password_min_length,
        all_of(instance_of(int), greater_than(FORMER_CLIENT_MIN_LENGTH)),
        PRECONDITION_MESSAGE,
    )
    sign_up.should_show_min_length_requirement(password_min_length)  # repro:symptom


@pytest.mark.oss_standalone
@pytest.mark.ui
def test_sign_up_blocks_password_shorter_than_backend_min_length(
    page, password_min_length
):
    """Sign Up is enabled for a password of exactly the minimum and disabled one character below it.

    Only the password changes between the two checks, so the disabled state comes from its length,
    not from an empty form or a minimum that has not loaded yet.
    """
    sign_up = SignUpPage(page).navigate_to()

    assert_that(  # repro:precondition
        password_min_length,
        all_of(instance_of(int), greater_than(FORMER_CLIENT_MIN_LENGTH)),
        PRECONDITION_MESSAGE,
    )
    name = _username()
    sign_up.fill_form(
        name, f"{name}@example.com", _password_of_length(password_min_length)
    )
    sign_up.should_have_sign_up_enabled()  # repro:precondition

    sign_up.change_password(_password_of_length(password_min_length - 1))
    sign_up.should_have_sign_up_disabled()  # repro:symptom
