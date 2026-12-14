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

"""Test data for the user-selectable date and time format (Profile > Date & Time).

The seven formats, their ids and labels are the ones the UI offers; the stored id lives under
the localStorage key `app-date-format`. A moment is rendered the way the UI renders it: in the
browser's local zone, in English, with the date pattern and the clock of the format.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from tzlocal import get_localzone

STORAGE_KEY = "app-date-format"
DEFAULT_FORMAT_ID = "mdy-slash"
# A value the UI does not know: it falls back to the default format and leaves the key alone.
UNKNOWN_FORMAT_ID = "unknown-format"
STORAGE_WARNING = (
    "Date and time format will not be remembered after you close this browser tab"
)
# The Profile options read '<label> – <example>' (en dash). The example is this moment in UTC.
EXAMPLE_MOMENT = datetime(2026, 6, 17, 18, 25)
OPTION_SEPARATOR = "–"


@dataclass(frozen=True)
class DateFormat:
    """One format of the Profile Date & Time Select."""

    id: str
    label: str
    date_strftime: str
    date_shape: str
    twelve_hour: bool = False

    @property
    def time_shape(self) -> str:
        return r"\d{1,2}:\d{2} (?:AM|PM)" if self.twelve_hour else r"\d{2}:\d{2}"

    @property
    def shape(self) -> re.Pattern:
        """Date and time of this format as a pattern, for values the test cannot compute."""
        return re.compile(rf"{self.date_shape}, {self.time_shape}")

    @property
    def date_only_shape(self) -> re.Pattern:
        return re.compile(self.date_shape)

    def render(self, moment: datetime) -> str:
        """The moment (already in the browser zone) as this format writes it."""
        date_part = moment.strftime(self.date_strftime)
        if self.twelve_hour:
            hour = moment.hour % 12 or 12
            suffix = "AM" if moment.hour < 12 else "PM"
            return f"{date_part}, {hour}:{moment.minute:02d} {suffix}"
        return f"{date_part}, {moment:%H:%M}"

    @property
    def strptime(self) -> str:
        """strptime pattern of a 24-hour format's date and time, for reading a shown value back."""
        if self.twelve_hour:
            raise ValueError(f"{self.id} has a 12-hour clock; read it by shape")
        return f"{self.date_strftime}, %H:%M"

    @property
    def picker_shape(self) -> re.Pattern:
        """A date picker input in this format: date and time with a space between (no comma)."""
        return re.compile(rf"{self.date_shape} {self.time_shape}")

    @property
    def option_text(self) -> str:
        """The Profile option: label, en dash, example."""
        return f"{self.label} {OPTION_SEPARATOR} {self.render(EXAMPLE_MOMENT)}"


MDY_SLASH = DateFormat(
    "mdy-slash", "MM/DD/YYYY, HH:mm", "%m/%d/%Y", r"\d{2}/\d{2}/\d{4}"
)
DMY_SLASH = DateFormat(
    "dmy-slash", "DD/MM/YYYY, HH:mm", "%d/%m/%Y", r"\d{2}/\d{2}/\d{4}"
)
DMY_DOT = DateFormat("dmy-dot", "DD.MM.YYYY, HH:mm", "%d.%m.%Y", r"\d{2}\.\d{2}\.\d{4}")
YMD_DASH = DateFormat("ymd-dash", "YYYY-MM-DD, HH:mm", "%Y-%m-%d", r"\d{4}-\d{2}-\d{2}")
MON_DD_YYYY = DateFormat(
    "mon-dd-yyyy", "MMM DD, YYYY, HH:mm", "%b %d, %Y", r"[A-Z][a-z]{2} \d{2}, \d{4}"
)
DD_MON_YYYY = DateFormat(
    "dd-mon-yyyy", "DD MMM YYYY, HH:mm", "%d %b %Y", r"\d{2} [A-Z][a-z]{2} \d{4}"
)
MDY_SLASH_12H = DateFormat(
    "mdy-slash-12h",
    "MM/DD/YYYY, h:mm A",
    "%m/%d/%Y",
    r"\d{2}/\d{2}/\d{4}",
    twelve_hour=True,
)

ALL_FORMATS = (
    MDY_SLASH,
    DMY_SLASH,
    DMY_DOT,
    YMD_DASH,
    MON_DD_YYYY,
    DD_MON_YYYY,
    MDY_SLASH_12H,
)
DEFAULT_FORMAT = MDY_SLASH
# The formats that differ most from the default in date order, separator and clock.
NON_DEFAULT_FORMATS = (DMY_DOT, YMD_DASH, MDY_SLASH_12H)

# Activity Events keeps this shape whatever the user picks: 'MM/DD/YYYY, HH:mm:ss'.
ACTIVITY_EVENT_TIMESTAMP = re.compile(r"\d{2}/\d{2}/\d{4}, \d{2}:\d{2}:\d{2}")
# The Activity Events pickers stay 'MM/DD/YYYY HH:mm' (24 h).
ACTIVITY_EVENT_PICKER_VALUE = re.compile(r"\d{2}/\d{2}/\d{4} \d{2}:\d{2}")


def to_local(moment_utc: datetime) -> datetime:
    """An API timestamp (UTC, naive or aware) in the zone of the test machine.

    The UI shows dates in the browser zone, which is the machine zone of the test run.
    """
    if moment_utc.tzinfo is None:
        moment_utc = moment_utc.replace(tzinfo=timezone.utc)
    return moment_utc.astimezone(get_localzone())


# Aliases of UTC a machine may report. The browser's timezone list (Intl.supportedValuesOf)
# offers only the canonical "UTC", so the form has no option under these names.
_UTC_ALIASES = {
    "Etc/UTC",
    "Etc/UCT",
    "Etc/Universal",
    "Etc/Zulu",
    "UCT",
    "Universal",
    "Zulu",
}


def local_zone_option() -> str:
    """The test machine's zone under the name the timezone dropdown offers it."""
    zone = str(get_localzone())
    return "UTC" if zone in _UTC_ALIASES else zone


def next_daily_run(hour: int, zone: str) -> datetime:
    """The next time the daily cron '0 <hour> * * *' fires, as the scheduler form previews it.

    The form parses the cron in the browser zone (the machine zone of the test run) and then
    shows that moment in the zone picked in the form, so a '0 9 * * *' cron in Asia/Tokyo reads
    the 09:00 of the browser zone converted to Tokyo, not 09:00 Tokyo.
    """
    now = datetime.now(get_localzone())
    candidate = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate.astimezone(ZoneInfo(zone))


# The note after a date such as 'Last indexed': '(just now)', '(5 min ago)', '(2h ago)'.
RELATIVE_NOTE = r"\((?:just now|\d+ min ago|\d+h ago|\d+ days? ago)\)"
