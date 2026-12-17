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

"""Files the browser saves from a download, and a watch that sees whether it saved any."""

from pathlib import Path

from hamcrest import assert_that, empty, equal_to
from reportportal_client import step


class SavedDownload:
    """A file the browser saved after a download started by the page."""

    def __init__(self, download):
        self.download = download

    @step
    def should_be_named(self, filename: str):
        """The browser proposed exactly this file name."""
        assert_that(
            self.download.suggested_filename,
            equal_to(filename),
            "the saved file keeps the name it was uploaded with",
        )
        return self

    @step
    def should_hold(self, content: bytes):
        """The saved file holds exactly these bytes."""
        assert_that(
            Path(self.download.path()).read_bytes(),
            equal_to(content),
            "the saved file is the uploaded original",
        )
        return self


class DownloadWatch:
    """Records every download the page starts from the moment it is created."""

    def __init__(self, page):
        self.page = page
        self.started: list = []
        # A plain function: Playwright cannot wrap the builtin ``list.append``.
        page.on("download", lambda download: self.started.append(download))

    @step
    def should_have_saved_nothing(self):
        """The page started no download, so no file was saved.

        Call it after the failure message has appeared: the stubbed response has then been handled
        and the watch has seen the whole download attempt.
        """
        assert_that(
            [download.suggested_filename for download in self.started],
            empty(),
            "no file was saved",
        )
        return self
