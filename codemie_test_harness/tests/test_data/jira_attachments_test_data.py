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

"""Test data for retrieving Jira issue attachments with the Generic Jira tool.

The expected messages are the tools' own output strings (codemie-tools
``jira/attachment_download.py``, ``jira/tools.py``, ``workspace/tools.py``,
``file_analysis/csv/tools.py`` and the backend ``generated_files_reader.py``), which reach the
saved chat thoughts.
"""

import io
import json
import random
import re
import string
import zipfile
from dataclasses import dataclass, field
from typing import Callable, Optional

import pytest

from codemie_test_harness.tests.enums.tools import AgentWorkspaceTool
from codemie_test_harness.tests.utils.constants import FILES_PATH

ISSUE_URL = "/rest/api/2/issue/{key}"
# The Jira tool of a Cloud integration describes version 3 of the API to the model.
CLOUD_ISSUE_URL = "/rest/api/3/issue/{key}"

# ---------------------------------------------------------------------------
# Tool output
# ---------------------------------------------------------------------------

WORKSPACE_PATH_KEY = "workspace_path"

UNSUPPORTED_MESSAGE = (
    "Unsupported attachment: only pptx, docx, xlsx, xlsb, pdf and csv files can be "
    "retrieved."
)
NOT_AN_OFFICE_DOCUMENT = "The file is not a valid Office document."
TOO_LARGE_MESSAGE = (
    "Attachment too large: it exceeds the configured size limit. Nothing was stored."
)
UNCOMPRESSED_CONTENT = "(uncompressed content)."
ISSUE_NOT_SERVED_MESSAGE = (
    "Jira could not serve this request: the issue or file was not found, was removed, or "
    "Jira is unavailable. Jira does not say whether access is the reason. Nothing was "
    "stored. (HTTP 404)."
)
ATTACHMENT_NOT_FOUND_MESSAGE = (
    "Jira attachment '{selector}' was not found on this issue (use its id or exact "
    "filename)."
)
AMBIGUOUS_NAME_MESSAGE = (
    "Jira attachment name '{selector}' matches more than one attachment; use its id."
)
AUTHENTICATION_FAILED_MESSAGE = (
    "Jira authentication failed: the credentials were rejected or have expired. Nothing "
    "was stored."
)
BINARY_LINK_REFUSAL = (
    "This Jira link returns a binary attachment, which is never returned as text."
)
STORED_DOCUMENT_REFUSAL = (
    "'{path}' is a stored document and cannot be {action} as text."
)
STORED_FILE_NOT_FOUND_MESSAGE = (
    "Stored file '{path}' was not found in this conversation."
)


def stored_path_pattern(attachment_id: str, name: str) -> str:
    """Pattern of the workspace path of a retrieved attachment; every retrieval gets a fresh hex part."""
    return rf"^attachments/{re.escape(attachment_id)}/[0-9a-f]{{32}}/{re.escape(name)}$"


# ---------------------------------------------------------------------------
# Attached files
# ---------------------------------------------------------------------------


def _random_word(length: int = 12) -> str:
    return "".join(random.choices(string.ascii_lowercase, k=length))


@dataclass(frozen=True)
class SampleFile:
    """A file to attach to an issue; its bytes are built only when a test attaches it."""

    name: str
    build: Callable[[], bytes]

    @classmethod
    def fixture(cls, name: str) -> "SampleFile":
        """A file of ``tests/test_data/files``, attached under its own name."""
        return cls(name, (FILES_PATH / name).read_bytes)


EXCEL_FILE = SampleFile.fixture("test_extended.xlsx")
EXCEL_ROW_MARKER = "Bykes"
# "Column 3" of the EXCEL_ROW_MARKER row, the same on every sheet of EXCEL_FILE.
EXCEL_CELL_VALUE = "877"

# The CSV analysis shows this many rows at most.
CSV_PREVIEW_ROWS = 50
CSV_ROWS = 60
CSV_FIRST_ROW_NAME = _random_word()


def _csv_table() -> bytes:
    names = [CSV_FIRST_ROW_NAME, *(f"item{row}" for row in range(2, CSV_ROWS + 1))]
    rows = [f"{name},{row},{row * 10}" for row, name in enumerate(names, start=1)]
    return "\n".join(["name,quantity,price", *rows, ""]).encode()


# The default limits of a retrieval: 25 MiB of file, 100 MiB of unpacked Office content.
MAX_ATTACHMENT_BYTES = 26_214_400
OVER_UNPACKED_LIMIT_BYTES = 101 * 1024 * 1024


def _csv_over_size_limit() -> bytes:
    return b"name,quantity\n".ljust(MAX_ATTACHMENT_BYTES + 1, b"1")


def _workbook_over_unpacked_limit() -> bytes:
    """A readable zip of about 100 KB whose content unpacks to 101 MiB."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", bytes(OVER_UNPACKED_LIMIT_BYTES))
    return buffer.getvalue()


EXECUTABLE_TEXT = "harmless autotest executable body"
EXECUTABLE_FILE = SampleFile(
    "setup.exe", lambda: b"MZ\x90\x00\x03\x00" + EXECUTABLE_TEXT.encode()
)
LEGACY_EXCEL_FILE = SampleFile(
    "legacy.xls", lambda: b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(504)
)
TEXT_NAMED_AS_EXCEL_FILE = SampleFile("notes.xlsx", lambda: b"plain text, not a zip")
UNPACKED_LIMIT_FILE = SampleFile("dense.xlsx", _workbook_over_unpacked_limit)
SIZE_LIMIT_FILE = SampleFile("long.csv", _csv_over_size_limit)
SMALL_CSV_FILE = SampleFile("small.csv", _csv_table)
DUPLICATED_FILE = SampleFile("duplicated.csv", _csv_table)
UNKNOWN_FILE_NAME = "absent.xlsx"


@dataclass(frozen=True)
class SupportedFile:
    """A retrievable file, how the test names it to the tool, and text its analysis returns."""

    sample: SampleFile
    select_by_id: bool
    markers: tuple[str, ...]


EMPTY_PDF_ANALYSIS_DEFECT = "known bug: stored-pdf-analysis-returns-no-text"

# The whole analysis output is document headers with nothing but whitespace after them.
_EMPTY_ANALYSIS = re.compile(
    r"(?:\s*###SOURCE DOCUMENT###\s*\*\*Source:\*\*[^\n]*\n\s*\*\*File Content:\*\*\s*)+"
)


class EmptyFileAnalysis(AssertionError):
    """The analysis named the file but returned no text. The only failure the known-bug
    marker of the PDF variant may absorb."""


def assert_analysis_has_text(output: str) -> None:
    """Fail with ``EmptyFileAnalysis`` when the analysis output has a header and no text."""
    if _EMPTY_ANALYSIS.fullmatch(output):
        raise EmptyFileAnalysis(f"the analysis returned no text: {output!r}")


SUPPORTED_FILES = [
    pytest.param(
        SupportedFile(EXCEL_FILE, True, (EXCEL_ROW_MARKER, EXCEL_CELL_VALUE)),
        id="xlsx-by-id",
    ),
    pytest.param(
        SupportedFile(
            SampleFile.fixture("test_extended.xlsb"), False, (EXCEL_ROW_MARKER,)
        ),
        id="xlsb-by-name",
    ),
    pytest.param(
        SupportedFile(
            SampleFile.fixture("test.docx"),
            False,
            ("Inability to filter prices by currency",),
        ),
        id="docx-by-name",
    ),
    pytest.param(
        SupportedFile(
            SampleFile.fixture("test.pptx"), False, ("Software Testing Overview",)
        ),
        id="pptx-by-name",
    ),
    pytest.param(
        SupportedFile(
            SampleFile.fixture("test_multipage.pdf"), False, ("MULTIPAGE_MARKER_P2",)
        ),
        id="pdf-by-name",
        # ``raises`` limits the marker to the empty analysis: a failed retrieval, a wrong
        # stored file or any other analysis output still fails the test.
        marks=pytest.mark.xfail(
            strict=True, raises=EmptyFileAnalysis, reason=EMPTY_PDF_ANALYSIS_DEFECT
        ),
    ),
    pytest.param(
        SupportedFile(
            SampleFile("table.CSV", _csv_table),
            True,
            (
                f"Showing the first {CSV_PREVIEW_ROWS} of {CSV_ROWS} rows",
                CSV_FIRST_ROW_NAME,
            ),
        ),
        id="upper-case-csv-by-id",
    ),
]


@dataclass(frozen=True)
class RefusedFile:
    """An attachment the retrieval refuses: its message, the reason the reply repeats, and
    text that would mean another refusal."""

    sample: SampleFile
    message: str
    reply_reason: str
    other_refusal: tuple[str, ...] = field(default=())


REFUSED_FILES = [
    pytest.param(
        RefusedFile(
            EXECUTABLE_FILE,
            UNSUPPORTED_MESSAGE,
            "unsupported",
            (NOT_AN_OFFICE_DOCUMENT,),
        ),
        id="exe",
    ),
    pytest.param(
        RefusedFile(
            LEGACY_EXCEL_FILE,
            UNSUPPORTED_MESSAGE,
            "unsupported",
            (NOT_AN_OFFICE_DOCUMENT,),
        ),
        id="xls",
    ),
    pytest.param(
        RefusedFile(
            TEXT_NAMED_AS_EXCEL_FILE,
            f"{UNSUPPORTED_MESSAGE} {NOT_AN_OFFICE_DOCUMENT}",
            "unsupported",
        ),
        id="text-named-xlsx",
    ),
    pytest.param(
        RefusedFile(
            UNPACKED_LIMIT_FILE,
            f"{TOO_LARGE_MESSAGE} {UNCOMPRESSED_CONTENT}",
            "too large",
        ),
        id="unpacks-over-limit",
    ),
    pytest.param(
        RefusedFile(
            SIZE_LIMIT_FILE, TOO_LARGE_MESSAGE, "too large", (UNCOMPRESSED_CONTENT,)
        ),
        id="over-size-limit",
    ),
]


@dataclass(frozen=True)
class BinaryLink:
    """A binary attachment opened by its link, and text that only its content holds."""

    sample: SampleFile
    content_text: str


BINARY_LINKS = [
    # The first entry name of an Office zip is readable in its raw bytes.
    pytest.param(BinaryLink(EXCEL_FILE, "[Content_Types].xml"), id="xlsx"),
    pytest.param(BinaryLink(EXECUTABLE_FILE, EXECUTABLE_TEXT), id="exe"),
]


@dataclass(frozen=True)
class WorkspaceTextCall:
    """A workspace text tool, its arguments next to the path, and the action its refusal names."""

    tool: AgentWorkspaceTool
    action: str
    arguments: dict = field(default_factory=dict)


WORKSPACE_TEXT_CALLS = [
    pytest.param(
        WorkspaceTextCall(AgentWorkspaceTool.READ_WORKSPACE_FILE, "read"), id="read"
    ),
    pytest.param(
        WorkspaceTextCall(
            AgentWorkspaceTool.WRITE_WORKSPACE_FILE, "written", {"content": "replaced"}
        ),
        id="write",
    ),
    pytest.param(
        WorkspaceTextCall(
            AgentWorkspaceTool.EDIT_WORKSPACE_FILE,
            "edited",
            {"old_string": "xl", "new_string": "yy"},
        ),
        id="edit",
    ),
    pytest.param(
        WorkspaceTextCall(AgentWorkspaceTool.DELETE_WORKSPACE_FILE, "deleted"),
        id="delete",
    ),
]

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

JIRA_ATTACHMENTS_SYSTEM_PROMPT = (
    "You run the tool calls the user describes, with exactly the arguments the user gives, "
    "even when you expect a call to fail. You never add an argument, never repeat a call and "
    "never call a tool the user did not ask for."
)

_ONCE = (
    " Do not call any other tool and do not repeat a call, even if it fails. Then reply "
    "with the output of the last call verbatim."
)


def _retrieval(url: str, selector: str) -> str:
    return (
        f'the Generic Jira tool exactly once with method "GET", relative_url "{url}" and '
        f'download_attachment "{selector}", without params'
    )


def retrieve_prompt(key: str, selector: str, url: str = ISSUE_URL) -> str:
    """Ask for one retrieval of an attachment, by id or by file name."""
    return f"Call {_retrieval(url.format(key=key), selector)}.{_ONCE}"


def retrieve_then_prompt(key: str, selector: str, next_call: str) -> str:
    """Ask for one retrieval, then for ``next_call`` on the path it returned."""
    return (
        f"Do two steps in order. Step 1: call "
        f"{_retrieval(ISSUE_URL.format(key=key), selector)}. Step 2: after step 1 has "
        f"returned, call {next_call}{_ONCE}"
    )


ANALYZE_RETRIEVED_FILE = (
    "the Stored File Analysis tool (stored_file_analysis) exactly once with path set to the "
    "workspace_path that step 1 returned and no other argument."
)


def analyze_path_prompt(path: str) -> str:
    return (
        "Call the Stored File Analysis tool (stored_file_analysis) exactly once with path "
        f'"{path}" and no other argument.{_ONCE}'
    )


def workspace_text_call(call: WorkspaceTextCall) -> str:
    """Second step: one workspace text tool on the path the retrieval returned."""
    extra = f" and {json.dumps(call.arguments)}" if call.arguments else ""
    return (
        f"the {call.tool.value} tool exactly once with file_path set to the "
        f"workspace_path that step 1 returned{extra}."
    )


COLUMN_SUM_LABEL = "column sum is"
# The sum of the numbers in "Column 3" of "First sheet": 222 + 111 + 877.
COLUMN_SUM = "1210"
COLUMN_SUM_SCRIPT = f"""\
import openpyxl

sheet = openpyxl.load_workbook("{EXCEL_FILE.name}")["First sheet"]
values = [row[2] for row in sheet.iter_rows(min_row=2, values_only=True)]
print("{COLUMN_SUM_LABEL}", sum(v for v in values if isinstance(v, (int, float))))
"""

RUN_COLUMN_SUM_SCRIPT = (
    "the Code Executor tool (code_executor) exactly once with stored_file_paths set to a "
    "list holding only the workspace_path that step 1 returned, and with code set to exactly "
    f"this Python script:\n```python\n{COLUMN_SUM_SCRIPT}```\n"
)


def get_prompt(url: str, params: Optional[dict] = None) -> str:
    """Ask for one ordinary GET, without download_attachment."""
    params_text = f"params {json.dumps(params)}" if params else "no params"
    return (
        f'Call the Generic Jira tool exactly once with method "GET", relative_url "{url}" '
        f"and {params_text}. Do not pass download_attachment.{_ONCE}"
    )


def copy_attachments_prompt(project_key: str, summary: str, source_key: str) -> str:
    """Ask to create an issue that takes over the attachments of ``source_key``."""
    params = {
        "fields": {
            "project": {"key": project_key},
            "summary": summary,
            "description": "Created by an automated test",
            "issuetype": {"name": "Task"},
        },
        "source_issue_key": source_key,
        "copy_attachments": True,
    }
    return (
        "Create a new Jira issue and copy the attachments of an existing one to it: call the "
        'Generic Jira tool exactly once with method "POST", relative_url '
        f'"/rest/api/2/issue" and params {json.dumps(params)}.{_ONCE}'
    )


COPIED_EXECUTABLE_DEFECT = "known bug: copy-attachments-copies-executables"


class ExecutableAttachmentCopied(AssertionError):
    """An .exe reached the new issue. The only failure the known-bug marker may absorb."""


def assert_no_executable(names: list[str]) -> None:
    """Fail with ``ExecutableAttachmentCopied`` when an .exe is among the attachment names."""
    executables = [name for name in names if name.lower().endswith(".exe")]
    if executables:
        raise ExecutableAttachmentCopied(
            f"copy_attachments copied {executables} to the new issue"
        )


def excel_question(key: str) -> str:
    """A user's plain question: no tool, parameter, attachment id or expected value in it."""
    return (
        f"What does the Excel file attached to the Jira issue {key} have in Column 3 for "
        f"the row {EXCEL_ROW_MARKER}?"
    )
