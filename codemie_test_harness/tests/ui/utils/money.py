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

"""Money as the dashboards write it."""

import re
from collections.abc import Callable

from codemie_test_harness.tests.utils.base_utils import poll_until

# The dashboards round to cents, so a figure shown is within half a cent of the exact one.
MONEY_TOLERANCE = 0.0051
MONEY_RE = re.compile(r"-?\$-?[\d,]+(?:\.\d+)?")


def format_money(value: float) -> str:
    """An amount the way the dashboards render it: '$1,234.50'."""
    return f"${value:,.2f}"


def parse_money(text: str) -> float | None:
    """The first amount in ``text`` ('$1,234.50' -> 1234.5), or None when it holds none.

    A dash or em dash standing where an amount belongs, and the pending-sync text, hold no
    amount.
    """
    match = MONEY_RE.search(text or "")
    if match is None:
        return None
    return float(match.group().replace("$", "").replace(",", ""))


def spend_part(text: str) -> str:
    """The part of a 'spend / hard limit' text before the slash (the whole text without one)."""
    return (text or "").split("/")[0]


def assert_money_close(
    shown: str,
    expected: float,
    where: str,
    tolerance: float = MONEY_TOLERANCE,
) -> None:
    """Assert the amount in ``shown`` equals ``expected`` within ``tolerance``.

    The message says which place shows what, and what the API said: a dash where spend
    exists is the place hiding it.
    """
    amount = parse_money(spend_part(shown))
    if amount is None:
        raise AssertionError(
            f"{where} hides the spend: it shows {shown!r} (no amount) where the API "
            f"says {expected} ({format_money(expected)})."
        )
    if abs(amount - expected) > tolerance:
        raise AssertionError(
            f"{where} shows {shown!r}, which is {amount}, where the API says "
            f"{expected} ({format_money(expected)}), more than {tolerance} apart."
        )


def wait_money_close(
    read_text: Callable[[], str],
    expected: float,
    where: str,
    tolerance: float = MONEY_TOLERANCE,
    timeout: float = 20.0,
) -> None:
    """Poll ``read_text`` until its amount equals ``expected`` within ``tolerance``, then
    assert it, so a figure that never shows fails with ``assert_money_close``'s message."""
    shown = poll_until(
        read_text,
        lambda text: _is_close(text, expected, tolerance),
        timeout=timeout,
        interval=0.5,
    )
    assert_money_close(shown, expected, where, tolerance)


def _is_close(text: str, expected: float, tolerance: float) -> bool:
    amount = parse_money(spend_part(text))
    return amount is not None and abs(amount - expected) <= tolerance


def require_money(text: str, what: str) -> float:
    """The amount in ``text``; fails naming ``what`` when the text holds none."""
    amount = parse_money(text)
    if amount is None:
        raise AssertionError(f"{what} should show an amount, it shows {text!r}")
    return amount
