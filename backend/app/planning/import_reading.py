"""Reading uploaded files: the first step of the data import.

The import is split into files by what each one does:

    import_reading.py    reading        any .csv or .xlsx -> rows of text, with every safety limit
    import_values.py     values         "$1,240.50", "11/02/2026" ... -> numbers and dates
    import_recognise.py  recognising    what each sheet holds and which column is which
    import_ai.py         AI help        optional, off by default: suggestions for sheets the rules can't place
    import_plan.py       planning       rows -> clean records: everything the import wants to add or update
    import_apply.py      applying       the plan -> a database, with a report of exactly what changed
    import_session.py    the workflow   upload, analyse, demo, accept, reject, undo and the history

Uploaded files are untrusted, so before anything is looked at:
- the number of files, the size of each file and the number of rows are limited;
- an .xlsx file (a zip archive) is refused if it would unpack to more than MAX_UNPACKED_BYTES;
- spreadsheet XML is read with defusedxml, which refuses XML tricks that exhaust memory;
- every text value that is used has a maximum length and may not contain line breaks or control characters
  (a row with such a value is skipped and listed, see clean_text).
Values are only ever passed to the database as ? parameters.

Nothing here assumes a layout: a file can have any name, a title above the header, a semicolon, tab or
pipe instead of commas, and Windows text (UTF-16 or Windows-1252). What the columns mean is decided later.
"""

import base64
import binascii
import csv
import io
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

import defusedxml  # noqa: F401  openpyxl switches to it automatically when it is installed
from openpyxl import load_workbook

# The columns of the downloadable templates. The import itself no longer needs these names.
TEMPLATES = {
    "locations": (
        ["name", "type", "city"],
        [["East DC", "warehouse", "Newark, NJ"], ["Online Store", "online", "Columbus, OH"]],
    ),
    "suppliers": (
        ["name", "country", "quoted_lead_days", "min_order_value", "contact_email"],
        [["Acme Supply", "USA", "14", "1000", ""]],
    ),
    "products": (
        ["sku", "name", "category", "price", "case_pack", "primary_supplier"],
        [["ABC-100", "Widget", "Hardware", "19.99", "12", "Acme Supply"]],
    ),
    "supplier_costs": (["supplier", "sku", "unit_cost"], [["Acme Supply", "ABC-100", "8.40"]]),
    "inventory": (["sku", "location", "on_hand"], [["ABC-100", "East DC", "240"]]),
    "sales": (["date", "sku", "location", "qty"], [["2026-11-02", "ABC-100", "East DC", "7"]]),
    "purchase_orders": (
        [
            "po_ref",
            "supplier",
            "location",
            "status",
            "ordered_date",
            "expected_date",
            "received_date",
            "sku",
            "qty",
            "unit_cost",
            "received_qty",
            "defect_qty",
        ],
        [
            [
                "PO-1001",
                "Acme Supply",
                "East DC",
                "received",
                "2026-10-06",
                "2026-10-20",
                "2026-10-21",
                "ABC-100",
                "120",
                "8.40",
                "120",
                "0",
            ]
        ],
    ),
}

MEGABYTE = 1024 * 1024
MAX_FILES = 10
MAX_FILE_BYTES = 75 * MEGABYTE  # one uploaded file
MAX_UNPACKED_BYTES = 400 * MEGABYTE  # everything inside one .xlsx once unpacked
MAX_ARCHIVE_ENTRIES = 2000
MAX_ROWS_PER_TABLE = 3_000_000  # rows in one sheet
MAX_SHEETS_PER_FILE = 40
MAX_COLUMNS = 200
MAX_TEXT_LENGTH = 200  # any single value that is used: a name, an SKU, a city...


def template_csv(name: str) -> str:
    header, example = TEMPLATES[name]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(header)
    w.writerows(example)
    return out.getvalue()


class ImportErrors(Exception):
    """Problems found in the uploaded files, as messages for the person importing."""

    def __init__(self, errors: list[str]):
        super().__init__(f"{len(errors)} problem(s) found")
        self.errors = errors


@dataclass
class Sheet:
    """One table of text as it appears in a file: every row, including any title above the header."""

    file: str
    sheet: str  # worksheet name; empty for a CSV file
    grid: list[list[str]]
    numbers: list[int]  # the row number in the file of each row of the grid (empty rows are left out of the grid)

    @property
    def label(self) -> str:
        return f"{self.file} ({self.sheet})" if self.sheet else self.file


Progress = Callable[[float, str], None]


def clean_text(value: str) -> str:
    """A value that will be stored: one short line of ordinary text. Raises ValueError otherwise."""
    if len(value) > MAX_TEXT_LENGTH:
        raise ValueError(f"longer than {MAX_TEXT_LENGTH} characters")
    if any(unicodedata.category(ch) in ("Cc", "Zl", "Zp") for ch in value):
        raise ValueError("contains a line break or control character")
    return value


# ---------------------------------------------------------------- limits


def decode_upload(file: dict) -> bytes:
    try:
        raw = base64.b64decode(file["content_base64"], validate=True)
    except (binascii.Error, ValueError):
        raise ImportErrors([f"{file['name']}: the file didn't upload correctly. Please try again."]) from None
    if len(raw) > MAX_FILE_BYTES:
        raise ImportErrors([f"{file['name']}: files can be at most {MAX_FILE_BYTES // MEGABYTE} MB"])
    return raw


def check_upload_names(files: list[dict]) -> None:
    """Cheap checks done before a file is stored: how many, and that each is a .csv or .xlsx file."""
    if len(files) > MAX_FILES:
        raise ImportErrors([f"Upload at most {MAX_FILES} files at once"])
    errors = [
        f"{file['name']}: only .csv and .xlsx files are supported"
        for file in files
        if not file["name"].lower().endswith((".csv", ".xlsx"))
    ]
    if errors:
        raise ImportErrors(errors)


def precheck_upload(name: str, raw: bytes) -> None:
    """Quick checks done when a file arrives, so an obviously unusable file is refused straight away."""
    if name.lower().endswith(".xlsx"):
        _check_archive(name, raw)
    else:
        decode_text(name, raw)


def _check_archive(name: str, raw: bytes) -> None:
    """An .xlsx file is a zip archive. Refuse one that is damaged or would unpack to an enormous size."""
    try:
        entries = zipfile.ZipFile(io.BytesIO(raw)).infolist()
    except zipfile.BadZipFile:
        raise ImportErrors([f"{name}: this isn't a valid .xlsx file"]) from None
    if len(entries) > MAX_ARCHIVE_ENTRIES or sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES:
        raise ImportErrors([f"{name}: the workbook is too large to import. Use CSV files instead."])


def _limited(name: str, table_rows) -> list[list[str]]:
    """Collect rows, stopping with an error instead of filling memory if there are too many."""
    collected = []
    for table_row in table_rows:
        if len(collected) >= MAX_ROWS_PER_TABLE:
            raise ImportErrors([f"{name}: more than {MAX_ROWS_PER_TABLE:,} rows. Split the data into several imports."])
        collected.append(table_row)
    return collected


# ---------------------------------------------------------------- text files


def decode_text(name: str, raw: bytes) -> str:
    """Windows text: UTF-8 (with or without a byte-order mark), UTF-16 from Excel's "Unicode Text", or
    Windows-1252, the old default of Excel on Windows."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            raise ImportErrors([f"{name}: this isn't a readable text file"]) from None
    if b"\x00" in raw:
        raise ImportErrors([f"{name}: this isn't a text file. Save it as CSV and try again."])
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def detect_delimiter(text: str) -> str:
    """The separator that splits the first lines into the same number of columns most often."""
    best, best_score = ",", (0, 0)
    lines = [line for line in text.splitlines()[:60] if line.strip()]
    for delimiter in (",", ";", "\t", "|"):
        counts = [len(r) for r in csv.reader(lines, delimiter=delimiter) if r]
        usual = Counter(c for c in counts if c >= 2).most_common(1)
        if usual:
            width, rows = usual[0]
            score = (rows, width)
            if score > best_score:
                best, best_score = delimiter, score
    return best


def _read_csv(name: str, raw: bytes) -> list[Sheet]:
    text = decode_text(name, raw)
    numbers: list[int] = []

    def lines():
        for line in reader:  # noqa: B023 (reader is set before lines() is first used)
            if any(c.strip() for c in line):
                numbers.append(reader.line_num)
                yield [cell.strip() for cell in line[:MAX_COLUMNS]]

    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=detect_delimiter(text))
        grid = _limited(name, lines())
    except csv.Error:  # for example one enormous "value" that is really a damaged or non-CSV file
        raise ImportErrors([f"{name}: this isn't a valid CSV file"]) from None
    return [Sheet(name, "", grid, numbers)]


# ---------------------------------------------------------------- spreadsheets


def cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return (value.isoformat()[:10] if hasattr(value, "isoformat") else str(value)).strip()


def _read_workbook(name: str, raw: bytes) -> list[Sheet]:
    _check_archive(name, raw)
    sheets = []
    workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    for worksheet in workbook.worksheets[:MAX_SHEETS_PER_FILE]:
        if getattr(worksheet, "sheet_state", "visible") != "visible":
            continue
        numbers: list[int] = []

        def lines(worksheet=worksheet, numbers=numbers):
            for number, cells in enumerate(worksheet.iter_rows(values_only=True), start=1):
                if any(value not in (None, "") for value in cells):
                    numbers.append(number)
                    yield [cell_text(value) for value in cells[:MAX_COLUMNS]]

        grid = _limited(f"{name} ({worksheet.title})", lines())
        if grid:
            sheets.append(Sheet(name, worksheet.title, grid, numbers))
    return sheets


# ---------------------------------------------------------------- all files


def read_files(files: list[dict], progress: Progress | None = None) -> list[Sheet]:
    """files: [{name, content_base64}] -> every sheet of every file, as rows of text."""
    check_upload_names(files)
    sheets: list[Sheet] = []
    for number, file in enumerate(files):
        raw = decode_upload(file)
        if progress:
            progress(number / len(files), f"Reading {file['name']}")
        sheets.extend(read_bytes(file["name"], raw))
    return sheets


def read_bytes(name: str, raw: bytes) -> list[Sheet]:
    if name.lower().endswith(".xlsx"):
        return _read_workbook(name, raw)
    if name.lower().endswith(".csv"):
        return _read_csv(name, raw)
    raise ImportErrors([f"{name}: only .csv and .xlsx files are supported"])
