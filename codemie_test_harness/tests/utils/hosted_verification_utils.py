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

"""Checks shared by the hosted application tests: how a call is refused and what a download holds."""

from typing import Any, Callable, Optional

import pytest
from hamcrest import assert_that, equal_to, none, starts_with
from requests import HTTPError

from codemie_test_harness.tests.test_data.hosted_application_test_data import (
    APPLICATION_NOT_FOUND_MESSAGE,
    ATTACHMENT_DISPOSITION,
    HIDDEN_FROM_READER,
    NOT_FOUND_CODE,
    HostedArtifact,
)
from codemie_test_harness.tests.utils.hosted_application_utils import (
    DownloadedOriginal,
    error_code,
    error_message,
    error_status,
)

JSON_CONTENT_TYPE = "application/json"


def should_refuse(
    call: Callable[[], Any],
    status: int,
    code: Optional[str],
    message: str,
    what: str,
) -> HTTPError:
    """``call`` fails with exactly this status, platform error code and message; returns the error."""
    with pytest.raises(HTTPError) as refused:
        call()
    assert_that(error_status(refused.value), equal_to(status), f"{what}: the status")
    assert_that(error_code(refused.value), equal_to(code), f"{what}: the error code")
    assert_that(error_message(refused.value), equal_to(message), f"{what}: the message")
    return refused.value


def should_refuse_download(
    call: Callable[[], Any], status: int, code: str, message: str, what: str
) -> None:
    """The download ``call`` opens is refused with a JSON error, and no file is announced."""

    def open_and_close() -> None:
        with call():
            pass

    response = should_refuse(open_and_close, status, code, message, what).response
    assert_that(
        response.headers.get("Content-Type", ""),
        starts_with(JSON_CONTENT_TYPE),
        f"{what}: the answer is a JSON error",
    )
    assert_that(
        response.headers.get("Content-Disposition"),
        none(),
        f"{what}: no file is announced",
    )


def should_be_hidden(call: Callable[[], Any], what: str) -> None:
    """The download ``call`` opens is answered as if the application did not exist: 404 NOT_FOUND."""
    should_refuse_download(
        call,
        HIDDEN_FROM_READER,
        NOT_FOUND_CODE,
        APPLICATION_NOT_FOUND_MESSAGE,
        what,
    )


def should_be_the_original(
    downloaded: DownloadedOriginal,
    artifact: HostedArtifact,
    content_type: str,
    what: str,
) -> None:
    """The download is the uploaded file: its bytes, its name, its kind as the type, as an attachment."""
    assert_that(downloaded.content, equal_to(artifact.content), f"{what}: the bytes")
    assert_that(downloaded.filename, equal_to(artifact.filename), f"{what}: the name")
    assert_that(
        downloaded.content_type,
        starts_with(content_type),
        f"{what}: the type follows the kind of the artifact",
    )
    assert_that(
        downloaded.disposition,
        starts_with(ATTACHMENT_DISPOSITION),
        f"{what}: the file is sent as an attachment",
    )
